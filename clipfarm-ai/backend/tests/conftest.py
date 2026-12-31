import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
SR = 16000

# Tests use an empty tools folder, so put the installed FFmpeg where they can still find it.
from clipfarm.media import MediaError, tool  # noqa: E402
try:
    os.environ["PATH"] = str(Path(tool("ffmpeg")).parent) + os.pathsep + os.environ["PATH"]
except MediaError:
    pass


def voice(seconds, f0=125.0, level=0.05, seed=0, rate=4.5):
    """Speech-like test signal: harmonics with moving formants, irregular syllables and pauses."""
    r = np.random.default_rng(seed)
    n = int(seconds * SR)
    t = np.arange(n) / SR
    pitch = f0 * (1 + 0.08 * np.interp(t, np.arange(0, seconds + 1, .4), r.uniform(-1, 1, len(np.arange(0, seconds + 1, .4)))))
    ph = 2 * np.pi * np.cumsum(pitch) / SR
    x = np.zeros(n)
    form = np.interp(t, np.arange(0, seconds + 1, .15), r.uniform(400, 1500, len(np.arange(0, seconds + 1, .15))))
    for k in range(1, 22):
        f = k * pitch
        x += np.sin(k * ph) * (np.exp(-((f - form) / 350) ** 2) + 0.35 * np.exp(-((f - 2400) / 500) ** 2) + 0.05)
    env = np.zeros(n)
    p = 0.0
    while p < seconds:
        d = r.uniform(.09, .26)
        a, b = int(p * SR), min(n, int((p + d) * SR))
        env[a:b] = np.hanning(max(2, b - a)) * r.uniform(.6, 1)
        p += d + r.uniform(.02, .12) + (r.uniform(.3, .7) if r.random() < .12 else 0)
    y = x * env
    y /= np.sqrt((y[env > .1] ** 2).mean()) + 1e-9
    return (y * level).astype(np.float32)


def laugh(seconds, f0=290, level=0.08):
    t = np.arange(int(seconds * SR)) / SR
    ph = (t * 5) % 1
    env = np.where(ph < .45, np.sin(np.pi * ph / .45), 0) ** 1.5
    x = sum(np.sin(2 * np.pi * f0 * k * (t + .002 * np.sin(2 * np.pi * 5 * t))) / k for k in range(1, 9))
    return (x * env * level * 2 + np.random.default_rng(3).normal(0, level * .03, len(t))).astype(np.float32)


def gunfire(seconds, rate=9, level=.5):
    r = np.random.default_rng(5)
    x = np.zeros(int(seconds * SR))
    for p in np.arange(0, seconds - .1, 1 / rate):
        a = int(p * SR)
        x[a:a + 1600] += r.normal(0, 1, 1600) * np.exp(-np.arange(1600) / 260)
    return (x * level * .4).astype(np.float32)


def music(seconds, level=.12):
    t = np.arange(int(seconds * SR)) / SR
    x = sum(np.sin(2 * np.pi * f * t + i) for i, f in enumerate((220, 277, 330, 440, 554)))
    return (x / 5 * level * 2).astype(np.float32)


@pytest.fixture(scope="session")
def scene():
    """90 s calm talk, silence, a shouted meltdown, then calm talk again."""
    x = np.concatenate([voice(60, seed=1), np.zeros(SR), voice(3.5, f0=235, level=.42, seed=2), voice(25, seed=4)])
    return np.clip(x + np.random.default_rng(0).normal(0, .0006, len(x)), -1, 1).astype(np.float32)


def make_video(path, x, size="320x180", extra=()):
    from clipfarm.media import tool, write_wav
    w = Path(str(path) + ".wav")
    write_wav(w, x)
    subprocess.run([tool("ffmpeg"), "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=30:duration={len(x) / SR}", "-i", str(w),
                    "-c:v", "libx264", "-preset", "ultrafast", "-g", "60", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-shortest", *extra, str(path)], check=True)
    w.unlink()
    return path


@pytest.fixture
def app(tmp_path, monkeypatch):
    for k, d in (("CLIPFARM_DATA", "data"), ("CLIPFARM_MODELS", "models"), ("CLIPFARM_TOOLS", "tools")):
        monkeypatch.setenv(k, str(tmp_path / d))
    from clipfarm.app import App
    a = App()
    a.settings.update({"min_free_gb": 1, "min_free_ram_gb": 0.2})
    yield a
    a.shutdown()


os.environ.setdefault("PYTHONUTF8", "1")
