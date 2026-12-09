"""Everything that depends on the operating system.

Windows is the main target. macOS and Linux get sensible equivalents so the
app can be developed and tested anywhere.
"""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

if IS_WINDOWS:
    import ctypes
    import winreg
    from ctypes import wintypes


@dataclass
class Drive:
    path: str
    label: str
    total: int
    free: int

    @property
    def used(self) -> int:
        return max(self.total - self.free, 0)

    @property
    def used_fraction(self) -> float:
        return self.used / self.total if self.total else 0.0


def drives() -> list[Drive]:
    """Fixed (internal) drives with their space."""
    if IS_WINDOWS:
        roots = []
        kernel32 = ctypes.windll.kernel32
        mask = kernel32.GetLogicalDrives()
        for i in range(26):
            if mask & (1 << i):
                root = f"{chr(65 + i)}:\\"
                if kernel32.GetDriveTypeW(root) == 3:  # DRIVE_FIXED
                    roots.append(root)
    else:
        roots = ["/"]
    result = []
    for root in roots:
        try:
            usage = shutil.disk_usage(root)
        except OSError:
            continue
        label = root.rstrip("\\") if IS_WINDOWS else "Main disk"
        result.append(Drive(root, label, usage.total, usage.free))
    return result


# --- User folders ---------------------------------------------------------

_KNOWN_FOLDERS = {
    "Desktop": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}",
    "Documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}",
    "Downloads": "{374DE290-123F-4565-9164-39C4925E467B}",
    "Music": "{4BD8D571-6D19-48D3-BE97-422220080E43}",
    "Pictures": "{33E28130-4E1E-4676-835A-98395C3BC3BB}",
    "Videos": "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}",
}


def _windows_known_folder(guid: str) -> Path | None:
    class GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.DWORD),
            ("Data2", wintypes.WORD),
            ("Data3", wintypes.WORD),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    g = GUID()
    if ctypes.windll.ole32.CLSIDFromString(ctypes.c_wchar_p(guid), ctypes.byref(g)) != 0:
        return None
    out = ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(out)) != 0:
        return None
    path = out.value
    ctypes.windll.ole32.CoTaskMemFree(out)
    return Path(path) if path else None


def user_folder(name: str) -> Path:
    """Desktop, Documents, Downloads, Music, Pictures or Videos (follows OneDrive redirection)."""
    if IS_WINDOWS:
        found = _windows_known_folder(_KNOWN_FOLDERS[name])
        if found:
            return found
    return Path.home() / name


def user_folders() -> list[Path]:
    seen = []
    for name in _KNOWN_FOLDERS:
        path = user_folder(name)
        if path.is_dir() and path not in seen:
            seen.append(path)
    return seen


# --- Files ---------------------------------------------------------------

_CLOUD_ONLY = 0x00001000 | 0x00040000 | 0x00400000  # OFFLINE | RECALL_ON_OPEN | RECALL_ON_DATA_ACCESS


def is_cloud_only(stat: os.stat_result) -> bool:
    """OneDrive/Dropbox placeholders: reading them would download the file."""
    return bool(getattr(stat, "st_file_attributes", 0) & _CLOUD_ONLY)


def is_hidden(entry: os.DirEntry) -> bool:
    if entry.name.startswith("."):
        return True
    if IS_WINDOWS:
        try:
            attrs = entry.stat(follow_symlinks=False).st_file_attributes
            return bool(attrs & (0x2 | 0x4))  # HIDDEN | SYSTEM
        except OSError:
            return True
    return False


def show_in_folder(path: str) -> None:
    if IS_WINDOWS:
        subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
    elif IS_MAC:
        subprocess.Popen(["open", "-R", path])
    else:
        subprocess.Popen(["xdg-open", os.path.dirname(path) or path])


def open_target(target: str) -> bool:
    """Open a settings page (ms-settings:...), program or URL."""
    try:
        if IS_WINDOWS:
            os.startfile(target)  # noqa: S606 - opening Windows settings/tools
        elif IS_MAC:
            subprocess.Popen(["open", target])
        else:
            subprocess.Popen(["xdg-open", target])
        return True
    except OSError:
        return False


# --- Recycle Bin -----------------------------------------------------------

def _linux_trash() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "Trash"


def recycle_bin_size() -> tuple[int, int]:
    """(bytes, item count) waiting in the Recycle Bin / Trash."""
    if IS_WINDOWS:
        class SHQUERYRBINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("i64Size", ctypes.c_int64), ("i64NumItems", ctypes.c_int64)]

        info = SHQUERYRBINFO()
        info.cbSize = ctypes.sizeof(info)
        if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info)) == 0:
            return info.i64Size, info.i64NumItems
        return 0, 0
    trash = Path.home() / ".Trash" if IS_MAC else _linux_trash() / "files"
    total, count = 0, 0
    if trash.is_dir():
        for entry in trash.iterdir():
            count += 1
            total += folder_size(entry) if entry.is_dir() else _size(entry)
    return total, count


def empty_recycle_bin() -> bool:
    if IS_WINDOWS:
        flags = 0x1 | 0x2 | 0x4  # no confirmation, no progress UI, no sound
        result = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, flags)
        return result in (0, -2147418113)  # S_OK, or E_UNEXPECTED when already empty
    trash = Path.home() / ".Trash" if IS_MAC else _linux_trash()
    ok = True
    for sub in (["."] if IS_MAC else ["files", "info"]):
        folder = trash / sub
        if not folder.is_dir():
            continue
        for entry in folder.iterdir():
            try:
                if entry.is_dir() and not entry.is_symlink():
                    shutil.rmtree(entry)
                else:
                    entry.unlink()
            except OSError:
                ok = False
    return ok


def _size(path: Path) -> int:
    try:
        return path.lstat().st_size
    except OSError:
        return 0


def folder_size(path: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            total += _size(Path(root) / name)
    return total


# --- Installed apps (Windows) ------------------------------------------------

@dataclass
class InstalledApp:
    name: str
    publisher: str
    size: int
    install_date: str
    uninstall_command: str


def installed_apps() -> list[InstalledApp]:
    if not IS_WINDOWS:
        return []
    places = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    ]
    apps: dict[str, InstalledApp] = {}
    for hive, key_path in places:
        try:
            key = winreg.OpenKey(hive, key_path)
        except OSError:
            continue
        with key:
            for i in range(winreg.QueryInfoKey(key)[0]):
                try:
                    with winreg.OpenKey(key, winreg.EnumKey(key, i)) as sub:
                        values = {}
                        for j in range(winreg.QueryInfoKey(sub)[1]):
                            name, value, _ = winreg.EnumValue(sub, j)
                            values[name] = value
                except OSError:
                    continue
                name = str(values.get("DisplayName", "")).strip()
                command = str(values.get("UninstallString", "")).strip()
                if not name or not command or values.get("SystemComponent") == 1 or values.get("ParentKeyName"):
                    continue
                size_kb = values.get("EstimatedSize", 0)
                app = InstalledApp(
                    name=name,
                    publisher=str(values.get("Publisher", "")).strip(),
                    size=int(size_kb) * 1024 if isinstance(size_kb, int) else 0,
                    install_date=str(values.get("InstallDate", "")),
                    uninstall_command=command,
                )
                if name not in apps or app.size > apps[name].size:
                    apps[name] = app
    return sorted(apps.values(), key=lambda a: (-a.size, a.name.lower()))


def split_command(command: str) -> tuple[str, str]:
    """Split an UninstallString into (program, arguments)."""
    command = command.strip()
    if command.startswith('"'):
        end = command.find('"', 1)
        if end > 0:
            return command[1:end], command[end + 1:].strip()
    lower = command.lower()
    for ext in (".exe", ".cmd", ".bat"):
        pos = lower.find(ext)
        if pos > 0:
            cut = pos + len(ext)
            return command[:cut], command[cut:].strip()
    parts = shlex.split(command, posix=False) if command else [""]
    return parts[0], " ".join(parts[1:])


def run_uninstaller(app: InstalledApp) -> bool:
    """Start the app's own uninstaller (Windows asks for permission if needed)."""
    if not IS_WINDOWS:
        return False
    program, args = split_command(app.uninstall_command)
    result = ctypes.windll.shell32.ShellExecuteW(None, "open", program, args or None, None, 1)
    return result > 32
