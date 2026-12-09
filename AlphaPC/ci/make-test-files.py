"""Puts realistic test files in the current user's folders (CI only)."""
import os
import time
from pathlib import Path

home = Path.home()


def w(rel, data=b"", size=None, age=0):
    p = home / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)
        if size:
            f.truncate(size)
    if age:
        t = time.time() - age * 86400
        os.utime(p, (t, t))


photo = os.urandom(3 * 1024 * 1024)
w("Pictures/Trips/beach.jpg", photo, age=400)
w("Downloads/beach.jpg", photo, age=20)
w("Desktop/beach (2).jpg", photo, age=3)
w("Downloads/ChromeSetup.exe", os.urandom(1_500_000), age=40)
w("Downloads/vlc-3.0.21-win64.exe", os.urandom(4_000_000), age=2)
w("Downloads/project-backup.zip", os.urandom(10), size=800 * 1024**2, age=120)
w("Videos/wedding-full.mov", os.urandom(10), size=2 * 1024**3, age=500)
print("Test files created in", home)
