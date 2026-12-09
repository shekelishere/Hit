"""Finds files that can be deleted, and deletes them.

Nothing here touches the UI, so it can be tested on its own.
"""

from __future__ import annotations

import glob
import hashlib
import os
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from send2trash import send2trash

from . import system

DAY = 24 * 60 * 60
MB = 1024 * 1024

DUPLICATE_MIN_SIZE = 1 * MB
LARGE_FILE_SIZE = 500 * MB
OLD_DOWNLOAD_SIZE = 50 * MB
OLD_DOWNLOAD_AGE = 90 * DAY
OLD_INSTALLER_AGE = 7 * DAY

INSTALLER_EXTENSIONS = {
    ".exe", ".msi", ".msix", ".msixbundle", ".appx", ".appxbundle", ".iso", ".img",
    ".dmg", ".pkg", ".deb", ".rpm", ".appimage", ".apk",
}

SKIP_DIRS = {
    "node_modules", ".git", "__pycache__", "venv", ".venv", "$recycle.bin",
    "appdata", "library", "system volume information", "windowsapps",
}

Progress = Callable[[float, str], None]


@dataclass
class Item:
    path: str
    size: int
    mtime: float
    recommended: bool = False
    #: Shown under the name, e.g. "Chrome cache" or the containing folder.
    note: str = ""
    #: Duplicate set number, or -1.
    group: int = -1
    #: The copy Alpha suggests keeping in a duplicate set.
    keep: bool = False
    #: "file" (a single file), "junk" (a cache/temp folder's contents) or "recycle".
    kind: str = "file"
    #: Junk only: delete files older than this many seconds.
    min_age: float = 0
    #: Send to the Recycle Bin instead of deleting for good (the user's own files).
    recycle: bool = False

    @property
    def name(self) -> str:
        if self.kind == "junk":
            return self.note
        if self.kind == "recycle":
            return "Recycle Bin"
        return os.path.basename(self.path)


@dataclass
class Category:
    key: str
    title: str
    advice: str
    #: True: the user's files go to the Recycle Bin. False: deleted for good (caches, temp files).
    to_recycle_bin: bool
    items: list[Item] = field(default_factory=list)

    @property
    def total_size(self) -> int:
        return sum(i.size for i in self.items)

    @property
    def recommended(self) -> list[Item]:
        return [i for i in self.items if i.recommended]

    @property
    def recommended_size(self) -> int:
        return sum(i.size for i in self.recommended)

    @property
    def grouped(self) -> bool:
        return self.key == "duplicates"


def recommended_total(categories: list[Category]) -> tuple[int, int]:
    """(bytes, count) of everything recommended, counting files listed twice once."""
    seen: dict[str, int] = {}
    for category in categories:
        for item in category.recommended:
            seen[item.kind + ":" + item.path] = item.size
    return sum(seen.values()), len(seen)


# --- Junk locations -----------------------------------------------------------

@dataclass
class JunkLocation:
    name: str
    paths: list[str]
    min_age: float = 0


def default_junk_locations() -> list[JunkLocation]:
    home = Path.home()
    if system.IS_WINDOWS:
        local = os.environ.get("LOCALAPPDATA", str(home / "AppData" / "Local"))
        roaming = os.environ.get("APPDATA", str(home / "AppData" / "Roaming"))
        windir = os.environ.get("WINDIR", r"C:\Windows")
        programdata = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
        temp = os.environ.get("TEMP", str(Path(local) / "Temp"))

        def chromium(base: str) -> list[str]:
            profiles = [base + "\\Default"] + glob.glob(base + "\\Profile *")
            return [p + sub for p in profiles for sub in ("\\Cache", "\\Code Cache", "\\GPUCache", "\\Service Worker\\CacheStorage")]

        return [
            JunkLocation("Temporary files", [temp], min_age=DAY),
            JunkLocation("Windows temporary files", [windir + "\\Temp"], min_age=DAY),
            JunkLocation("Old Windows Update downloads", [windir + "\\SoftwareDistribution\\Download"], min_age=7 * DAY),
            JunkLocation("Crash dumps and error reports", [
                local + "\\CrashDumps",
                local + "\\Microsoft\\Windows\\WER",
                programdata + "\\Microsoft\\Windows\\WER\\ReportArchive",
                programdata + "\\Microsoft\\Windows\\WER\\ReportQueue",
            ]),
            JunkLocation("Chrome cache", chromium(local + "\\Google\\Chrome\\User Data")),
            JunkLocation("Edge cache", chromium(local + "\\Microsoft\\Edge\\User Data")),
            JunkLocation("Brave cache", chromium(local + "\\BraveSoftware\\Brave-Browser\\User Data")),
            JunkLocation("Opera cache", [local + "\\Opera Software\\Opera Stable\\Cache", local + "\\Opera Software\\Opera GX Stable\\Cache"]),
            JunkLocation("Firefox cache", glob.glob(local + "\\Mozilla\\Firefox\\Profiles\\*\\cache2")),
            JunkLocation("Discord cache", [roaming + "\\discord\\" + s for s in ("Cache", "Code Cache", "GPUCache")]),
            JunkLocation("Spotify cache", [local + "\\Spotify\\Data", local + "\\Spotify\\Browser\\Cache"]),
            JunkLocation("Steam web cache", [local + "\\Steam\\htmlcache"]),
            JunkLocation("VS Code cache", [roaming + "\\Code\\" + s for s in ("Cache", "CachedData", "Code Cache", "GPUCache")]),
            JunkLocation("Graphics shader caches", [local + "\\D3DSCache", local + "\\NVIDIA\\DXCache", local + "\\NVIDIA\\GLCache", local + "\\AMD\\DxCache"]),
            JunkLocation("Developer package caches", [local + "\\npm-cache", local + "\\pip\\cache", local + "\\Yarn\\Cache"]),
        ]
    if system.IS_MAC:
        return [JunkLocation("App caches", [str(home / "Library" / "Caches")])]
    cache = Path(os.environ.get("XDG_CACHE_HOME", home / ".cache"))
    return [
        JunkLocation("Thumbnail cache", [str(cache / "thumbnails")]),
        JunkLocation("Chrome cache", glob.glob(str(cache / "google-chrome" / "*" / "Cache")) + glob.glob(str(cache / "chromium" / "*" / "Cache"))),
        JunkLocation("Firefox cache", glob.glob(str(cache / "mozilla" / "firefox" / "*" / "cache2"))),
        JunkLocation("Developer package caches", [str(cache / "pip"), str(home / ".npm" / "_cacache"), str(cache / "yarn")]),
    ]


def _eligible_size(path: str, min_age: float, now: float) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                st = os.lstat(os.path.join(root, name))
            except OSError:
                continue
            if now - st.st_mtime >= min_age:
                total += st.st_size
    return total


def clean_folder(path: str, min_age: float = 0) -> int:
    """Delete the contents of a cache/temp folder (not the folder itself).

    Files in use are skipped. Returns bytes freed.
    """
    freed = 0
    now = time.time()
    for root, dirs, files in os.walk(path, topdown=False):
        for name in files:
            full = os.path.join(root, name)
            try:
                st = os.lstat(full)
                if now - st.st_mtime < min_age:
                    continue
                os.remove(full)
                freed += st.st_size
            except OSError:
                pass
        if root != path:
            try:
                os.rmdir(root)  # only succeeds when empty
            except OSError:
                pass
    return freed


# --- Scanning -----------------------------------------------------------------

@dataclass
class _File:
    path: str
    size: int
    mtime: float


def _partial_hash(path: str, size: int) -> bytes | None:
    chunk = 64 * 1024
    try:
        with open(path, "rb") as f:
            head = f.read(chunk)
            if size > 2 * chunk:
                f.seek(-chunk, os.SEEK_END)
            tail = f.read(chunk)
    except OSError:
        return None
    return hashlib.blake2b(head + tail, digest_size=16).digest()


def _full_hash(path: str) -> bytes | None:
    h = hashlib.blake2b(digest_size=32)
    try:
        with open(path, "rb") as f:
            while block := f.read(1024 * 1024):
                h.update(block)
    except OSError:
        return None
    return h.digest()


class Scanner:
    def __init__(
        self,
        folders: list[Path] | None = None,
        downloads: Path | None = None,
        junk: list[JunkLocation] | None = None,
        include_recycle_bin: bool = True,
        progress: Progress | None = None,
        cancelled: Callable[[], bool] | None = None,
    ):
        self.folders = folders if folders is not None else system.user_folders()
        self.downloads = downloads if downloads is not None else system.user_folder("Downloads")
        self.junk = junk if junk is not None else default_junk_locations()
        self.include_recycle_bin = include_recycle_bin
        self.progress = progress or (lambda fraction, message: None)
        self.cancelled = cancelled or (lambda: False)
        self.now = time.time()

    def scan(self) -> list[Category]:
        self.progress(0.0, "Looking for temporary files…")
        junk = self._scan_junk()
        if self.cancelled():
            return []

        files = self._walk_user_folders()
        if self.cancelled():
            return []

        duplicates = self._find_duplicates(files)
        if self.cancelled():
            return []

        categories = [junk]
        if self.include_recycle_bin:
            size, count = system.recycle_bin_size()
            categories.append(Category(
                "recycle", "Recycle Bin",
                "Files you deleted are kept here until you empty it. Emptying it is the fastest way to get space back.",
                to_recycle_bin=False,
                items=[Item("Recycle Bin", size, self.now, recommended=True, kind="recycle",
                            note=f"{count} item{'s' if count != 1 else ''}")] if size > 0 else [],
            ))
        categories += [
            self._installers(files),
            duplicates,
            self._old_downloads(files),
            self._large_files(files),
        ]
        self.progress(1.0, "Done")
        return categories

    def _scan_junk(self) -> Category:
        items = []
        for i, location in enumerate(self.junk):
            if self.cancelled():
                break
            self.progress(0.15 * i / max(len(self.junk), 1), f"Checking {location.name.lower()}…")
            for path in location.paths:
                if not os.path.isdir(path):
                    continue
                size = _eligible_size(path, location.min_age, self.now)
                if size > 0:
                    items.append(Item(path, size, self.now, recommended=True, note=location.name,
                                      kind="junk", min_age=location.min_age))
        # One row per location: merge e.g. several browser profiles.
        merged: dict[str, Item] = {}
        extra_paths: dict[str, list[str]] = defaultdict(list)
        for item in items:
            if item.note in merged:
                merged[item.note].size += item.size
                extra_paths[item.note].append(item.path)
            else:
                merged[item.note] = item
        result = []
        for name, item in merged.items():
            item.path = os.pathsep.join([item.path] + extra_paths[name])
            result.append(item)
        result.sort(key=lambda i: -i.size)
        return Category(
            "junk", "Temporary & Cache Files",
            "Files apps and Windows keep for a while and rebuild when needed. All safe to delete; "
            "close your browser first so its cache can be cleared too.",
            to_recycle_bin=False, items=result,
        )

    def _walk_user_folders(self) -> list[_File]:
        files: list[_File] = []
        count = 0
        stack = [str(f) for f in reversed(self.folders)]  # walk folders in the given order
        while stack:
            if self.cancelled():
                return files
            folder = stack.pop()
            try:
                entries = list(os.scandir(folder))
            except OSError:
                continue
            for entry in entries:
                try:
                    if entry.is_symlink():
                        continue
                    if entry.is_dir():
                        if entry.name.lower() not in SKIP_DIRS and not system.is_hidden(entry):
                            stack.append(entry.path)
                        continue
                    if not entry.is_file():
                        continue
                    st = entry.stat()
                except OSError:
                    continue
                if system.is_cloud_only(st):
                    continue
                files.append(_File(entry.path, st.st_size, st.st_mtime))
                count += 1
                if count % 500 == 0:
                    self.progress(0.15 + 0.15 * min(count / 50000, 1), f"Looked at {count:,} files…")
        return files

    def _find_duplicates(self, files: list[_File]) -> Category:
        by_size: dict[int, list[_File]] = defaultdict(list)
        for f in files:
            if f.size >= DUPLICATE_MIN_SIZE:
                by_size[f.size].append(f)
        candidates = [self._without_hard_links(group) for group in by_size.values() if len(group) > 1]
        candidates = [group for group in candidates if len(group) > 1]

        total_bytes = sum(f.size for group in candidates for f in group) or 1
        done_bytes = 0
        sets: list[list[_File]] = []
        for group in candidates:
            if self.cancelled():
                break
            by_partial: dict[bytes, list[_File]] = defaultdict(list)
            for f in group:
                key = _partial_hash(f.path, f.size)
                if key is not None:
                    by_partial[key].append(f)
            for partial in by_partial.values():
                if len(partial) < 2:
                    continue
                by_full: dict[bytes, list[_File]] = defaultdict(list)
                for f in partial:
                    self.progress(0.3 + 0.65 * done_bytes / total_bytes, f"Comparing {os.path.basename(f.path)}…")
                    key = _full_hash(f.path)
                    done_bytes += f.size
                    if key is not None:
                        by_full[key].append(f)
                sets += [s for s in by_full.values() if len(s) > 1]

        downloads = str(self.downloads).lower()
        items: list[Item] = []
        sets.sort(key=lambda s: -s[0].size * (len(s) - 1))
        for number, dupes in enumerate(sets):
            # Keep the copy outside Downloads, then the oldest (the original), then the shortest path.
            best = min(dupes, key=lambda f: (f.path.lower().startswith(downloads), f.mtime, len(f.path)))
            for f in [best] + [d for d in dupes if d is not best]:
                items.append(Item(
                    f.path, f.size, f.mtime,
                    recommended=f is not best,
                    note=os.path.dirname(f.path),
                    group=number,
                    keep=f is best,
                    recycle=True,
                ))
        return Category(
            "duplicates", "Duplicate Files",
            "Identical files saved in more than one place. Alpha keeps one copy of each (the original, "
            "outside Downloads) and marks the rest. Marked files go to the Recycle Bin.",
            to_recycle_bin=True, items=items,
        )

    @staticmethod
    def _without_hard_links(group: list[_File]) -> list[_File]:
        """Hard links are one file under two names: deleting one frees nothing.

        Needs a full stat: on Windows, os.scandir reports every file ID as 0.
        """
        seen: set[tuple[int, int]] = set()
        unique = []
        for f in group:
            try:
                st = os.stat(f.path)
            except OSError:
                continue
            ident = (st.st_dev, st.st_ino)
            if st.st_ino and ident in seen:
                continue
            seen.add(ident)
            unique.append(f)
        return unique

    def _in_downloads(self, f: _File) -> bool:
        try:
            return Path(f.path).is_relative_to(self.downloads)
        except (ValueError, OSError):
            return False

    def _installers(self, files: list[_File]) -> Category:
        items = [
            Item(f.path, f.size, f.mtime,
                 recommended=self.now - f.mtime > OLD_INSTALLER_AGE,
                 note=os.path.dirname(f.path), recycle=True)
            for f in files
            if self._in_downloads(f) and os.path.splitext(f.path)[1].lower() in INSTALLER_EXTENSIONS
        ]
        items.sort(key=lambda i: -i.size)
        return Category(
            "installers", "Old Installers",
            "Setup files in Downloads. Once a program is installed you don't need its installer, "
            "so ones older than a week are marked. They go to the Recycle Bin.",
            to_recycle_bin=True, items=items,
        )

    def _old_downloads(self, files: list[_File]) -> Category:
        items = [
            Item(f.path, f.size, f.mtime,
                 recommended=self.now - f.mtime > OLD_DOWNLOAD_AGE,
                 note=os.path.dirname(f.path), recycle=True)
            for f in files
            if self._in_downloads(f)
            and f.size >= OLD_DOWNLOAD_SIZE
            and os.path.splitext(f.path)[1].lower() not in INSTALLER_EXTENSIONS
        ]
        items.sort(key=lambda i: -i.size)
        return Category(
            "downloads", "Big Downloads",
            "Files over 50 MB in Downloads. Ones you haven't touched in 3 months are marked. "
            "They go to the Recycle Bin.",
            to_recycle_bin=True, items=items,
        )

    def _large_files(self, files: list[_File]) -> Category:
        items = [Item(f.path, f.size, f.mtime, note=os.path.dirname(f.path), recycle=True)
                 for f in files if f.size >= LARGE_FILE_SIZE]
        items.sort(key=lambda i: -i.size)
        return Category(
            "large", "Large Files",
            "Your biggest files (over 500 MB), largest first. Nothing is marked: pick the ones you "
            "don't need, or move them to an external drive.",
            to_recycle_bin=True, items=items,
        )


# --- Deleting -----------------------------------------------------------------

@dataclass
class DeleteResult:
    freed: int = 0
    deleted: list[Item] = field(default_factory=list)
    failed: list[tuple[Item, str]] = field(default_factory=list)
    #: Bytes moved to the Recycle Bin (freed only once it's emptied).
    recycled: int = 0


def delete_items(items: list[Item], progress: Progress | None = None) -> DeleteResult:
    """Delete items: caches and temp files for good, the user's own files to the Recycle Bin."""
    progress = progress or (lambda fraction, message: None)
    result = DeleteResult()
    for n, item in enumerate(items):
        progress(n / max(len(items), 1), f"Deleting {item.name}…")
        try:
            if item.kind == "junk":
                freed = sum(clean_folder(p, item.min_age) for p in item.path.split(os.pathsep))
                result.freed += freed
                result.deleted.append(item)
            elif item.kind == "recycle":
                if system.empty_recycle_bin():
                    result.freed += item.size
                    result.deleted.append(item)
                else:
                    result.failed.append((item, "Windows couldn't empty the Recycle Bin."))
            else:
                st = os.stat(item.path)
                if st.st_size != item.size or abs(st.st_mtime - item.mtime) > 2:
                    result.failed.append((item, "The file changed since the scan; scan again."))
                    continue
                if item.recycle:
                    send2trash(item.path)
                    result.recycled += item.size
                else:
                    os.remove(item.path)
                    result.freed += item.size
                result.deleted.append(item)
        except FileNotFoundError:
            result.deleted.append(item)  # already gone
        except Exception as e:  # noqa: BLE001 - report every failure to the user
            result.failed.append((item, str(e) or type(e).__name__))
    progress(1.0, "Done")
    return result


def without(categories: list[Category], deleted: list[Item]) -> list[Category]:
    """Categories with deleted items removed (a file can appear in more than one)."""
    gone_files = {i.path for i in deleted if i.kind == "file"}
    gone_ids = {id(i) for i in deleted}
    out = []
    for c in categories:
        items = [i for i in c.items if id(i) not in gone_ids and not (i.kind == "file" and i.path in gone_files)]
        if c.grouped:
            counts: dict[int, int] = defaultdict(int)
            for i in items:
                counts[i.group] += 1
            items = [i for i in items if counts[i.group] > 1]
        out.append(Category(c.key, c.title, c.advice, c.to_recycle_bin, items))
    return out
