"""Checks this PC and prints what works, what is missing and what that affects."""
from __future__ import annotations

import subprocess
import sys

import psutil

from . import asr, llm, tagger, voices
from .config import SettingsStore
from .media import MediaError, tool
from .recorder import free_gb


def report() -> int:
    s = SettingsStore().get()
    bad = 0

    def line(ok: bool | None, name: str, text: str) -> None:
        print(f"[{'ok' if ok else '--' if ok is None else 'MISSING'}] {name}: {text}")

    m = psutil.virtual_memory()
    line(True, "Processor", f"{psutil.cpu_count(logical=False)} cores, {psutil.cpu_count()} threads")
    line(m.total > 12e9 or None, "Memory", f"{m.total / 1e9:.1f} GB, {m.available / 1e9:.1f} GB free now")
    if sys.platform == "win32":
        try:
            g = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController).Name -join ', '"], capture_output=True, text=True, timeout=30)
            line(True, "Graphics", g.stdout.strip() or "unknown")
        except (OSError, subprocess.TimeoutExpired):
            line(None, "Graphics", "could not be read")
    line(free_gb(s.recordings_path()) > s.min_free_gb, "Disk", f"{free_gb(s.recordings_path()):.0f} GB free for recordings at {s.recordings_path()}")
    for t in ("ffmpeg", "ffprobe"):
        try:
            line(True, t, tool(t))
        except MediaError as e:
            bad += 1
            line(False, t, str(e))
    r = asr.resolve(s)
    if r["ready"]:
        line(True, "Speech recognition", f"{r['engine']} on the {'graphics card (Vulkan)' if r['gpu'] else 'processor'}, model {r['model']}")
        if not r["gpu"]:
            line(None, "", "No usable graphics card (Vulkan) was found, so long streams are transcribed only around loud moments.")
    else:
        bad += 1
        line(False, "Speech recognition", r["reason"])
    line(voices.find_model() is not None or None, "Voice model", "installed" if voices.find_model() else "not installed (loudness is then judged against one shared average)")
    line(tagger.find_model() is not None or None, "Sound tagger", "installed" if tagger.find_model() else "not installed (optional)")
    x = llm.status(s)
    line(x["ready"] or None, "Language model", x["reason"] or "ready")
    print("\nReady." if not bad else f"\n{bad} required part(s) missing. Run Install.bat again.")
    return 1 if bad else 0
