"""Original score, sound effects and the final mix.

Everything is synthesised here, so there is nothing to license or credit. Each
project seed gives a different piece. A track of your own in data/music can
replace the score.
"""
from __future__ import annotations

import re
import subprocess
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt

from . import config, tts

SR = 48000
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac"}


def _filt(x, kind, freq, order=2):
    return sosfilt(butter(order, freq, kind, fs=SR, output="sos"), x, axis=0)


def _env(n, attack, release):
    e = np.ones(n)
    a, r = min(n, int(attack * SR)), min(n, int(release * SR))
    e[:a] *= np.linspace(0, 1, a) ** 1.5
    if r:
        e[-r:] *= np.linspace(1, 0, r) ** 1.5
    return e


def _norm(x, peak=1.0):
    m = np.abs(x).max()
    return x * (peak / m) if m > 1e-9 else x


def _reverb(x, rng, seconds=3.0, dark=2800, wet=0.5):
    """Stereo reverb from a synthetic, exponentially decaying room response."""
    n = int(seconds * SR)
    ir = rng.standard_normal((n, 2)) * np.exp(-6.9 * np.arange(n) / n)[:, None]
    ir = _filt(ir, "low", dark)
    ir /= np.sqrt((ir ** 2).sum(0)) + 1e-9
    if x.ndim == 1:
        x = np.stack([x, x], 1)
    tail = np.stack([fftconvolve(x[:, c], ir[:, c]) for c in (0, 1)], 1)[:len(x)]
    return x * (1 - wet) + tail * wet


def _noise(n, rng, lo, hi):
    return _filt(rng.standard_normal(n), "band", [lo, hi])


# --- sound effects: each returns (mono or stereo audio, offset in seconds before the cue) ---
def _sfx(name: str, rng: np.random.Generator) -> tuple[np.ndarray, float]:
    def t(s):
        return np.arange(int(s * SR)) / SR

    if name == "boom":
        x = t(3.2)
        f = 34 + 52 * np.exp(-x * 9)
        y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-x * 1.5)
        y += 0.35 * _noise(len(x), rng, 40, 400) * np.exp(-x * 7)
        return _reverb(_norm(np.tanh(y * 1.8)), rng, 2.5, 900, 0.35), 0.0
    if name == "riser":
        x = t(2.6)
        g = (x / x[-1]) ** 2.6
        y = _noise(len(x), rng, 300, 5000) * g + 0.5 * np.sin(2 * np.pi * np.cumsum(90 + 420 * g) / SR) * g
        return _reverb(_norm(y), rng, 1.5, 4000, 0.3), 2.6
    if name == "whoosh":
        x = t(0.9)
        g = np.exp(-((x - 0.42) / 0.15) ** 2)
        pan = np.clip(x / 0.9, 0, 1)
        y = _noise(len(x), rng, 250, 3200) * g
        return _norm(np.stack([y * np.cos(pan * 1.57), y * np.sin(pan * 1.57)], 1), 0.7), 0.42
    if name == "heartbeat":
        out = np.zeros(int(3.6 * SR))
        for k in range(4):
            for off, amp in ((0, 1.0), (0.27, 0.65)):
                x = t(0.25)
                b = np.sin(2 * np.pi * (48 + 30 * np.exp(-x * 40)) * x) * np.exp(-x * 17) * amp
                i = int((k * 0.88 + off) * SR)
                out[i:i + len(b)] += b[:len(out) - i]
        return _norm(_filt(out, "low", 220), 0.95), 0.0
    if name == "door_creak":
        x = t(1.9)
        rate = 26 + 34 * np.sin(np.pi * x / 1.9) ** 2 + 5 * np.sin(2 * np.pi * 1.7 * x)
        saw = 2 * (np.cumsum(rate) / SR % 1) - 1
        pulses = np.diff(saw, prepend=0) < -1
        y = np.zeros(len(x))
        y[pulses] = rng.uniform(0.5, 1, pulses.sum())
        y = sum(_filt(y, "band", [f * 0.93, f * 1.07]) * a for f, a in ((520, 1), (1130, 0.7), (2350, 0.35)))
        return _reverb(_norm(y * _env(len(x), 0.2, 0.5)), rng, 2, 3500, 0.35) * 0.6, 0.0
    if name == "knock":
        out = np.zeros(int(1.7 * SR))
        for k in range(3):
            x = t(0.22)
            b = (np.sin(2 * np.pi * 140 * x) + 0.6 * np.sin(2 * np.pi * 310 * x)) * np.exp(-x * 34)
            b += 0.5 * _noise(len(x), rng, 500, 2500) * np.exp(-x * 110)
            i = int(k * 0.42 * SR)
            out[i:i + len(b)] += b * (1 - 0.08 * k)
        return _reverb(_norm(out), rng, 1.6, 3000, 0.3), 0.0
    if name == "footsteps":
        out = np.zeros(int(3.0 * SR))
        for k in range(5):
            x = t(0.2)
            b = _noise(len(x), rng, 70, 900) * np.exp(-x * 32) + 0.35 * _noise(len(x), rng, 1500, 5000) * np.exp(-((x - 0.05) / 0.02) ** 2)
            i = int((k * 0.56 + rng.uniform(0, 0.03)) * SR)
            out[i:i + len(b)] += b * rng.uniform(0.75, 1)
        return _reverb(_norm(out), rng, 2.2, 2200, 0.4) * 0.6, 0.0
    if name == "bell":
        x = t(5.0)
        y = sum(a * np.sin(2 * np.pi * 174 * r * x + p) * np.exp(-x * d) for r, a, d, p in
                ((0.5, 0.6, 0.5, 0), (1, 1, 0.7, 1), (1.19, 0.7, 0.9, 2), (1.5, 0.4, 1.2, 0), (2, 0.5, 1.5, 1), (2.74, 0.3, 2.4, 2), (4.1, 0.15, 4, 0)))
        return _reverb(_norm(y), rng, 4, 2600, 0.45) * 0.7, 0.0
    if name == "whisper":
        x = t(2.4)
        y = np.zeros(len(x))
        for f in (900, 1700, 2900, 4300):
            g = np.interp(x, np.linspace(0, 2.4, 22), rng.uniform(0, 1, 22) ** 2)
            y += _noise(len(x), rng, f * 0.8, f * 1.25) * g
        pan = 0.5 + 0.45 * np.sin(2 * np.pi * 0.4 * x)
        y = _norm(y * _env(len(x), 0.3, 0.7))
        return _reverb(np.stack([y * (1 - pan), y * pan], 1), rng, 2.5, 6000, 0.5) * 0.9, 0.0
    if name == "static":
        x = t(1.5)
        gate = np.repeat(rng.uniform(0, 1, int(1.5 * 40) + 1) > 0.35, SR // 40)[:len(x)]
        y = _noise(len(x), rng, 700, 7000) * (0.25 + 0.75 * _filt(gate.astype(float), "low", 200))
        y += 0.15 * np.sin(2 * np.pi * 1040 * x)
        return _norm(y * _env(len(x), 0.02, 0.3), 0.45), 0.0
    if name == "wind_gust":
        x = t(4.5)
        y = sum(_noise(len(x), rng, f, f * 1.5) * (0.4 + np.interp(x, np.linspace(0, 4.5, 9), rng.uniform(0, 1, 9))) for f in (220, 420, 800))
        return _norm(y * _env(len(x), 1.4, 2.0), 0.6), 0.3
    if name == "drip":
        out = np.zeros(int(3.0 * SR))
        for k in range(3):
            x = t(0.12)
            f = rng.uniform(900, 1400)
            b = np.sin(2 * np.pi * (f * x + f * 2.2 * x ** 2)) * np.exp(-x * 42)
            i = int((k * 0.95 + rng.uniform(0, 0.1)) * SR)
            out[i:i + len(b)] += b
        return _reverb(_norm(out), rng, 3, 5000, 0.5) * 0.7, 0.0
    if name == "thunder":
        x = t(4.5)
        rumble = _noise(len(x), rng, 28, 190) * (np.exp(-x * 0.9) + 0.5 * np.exp(-((x - 1.5) / 0.5) ** 2))
        crack = _noise(len(x), rng, 300, 3500) * np.exp(-x * 11) * 0.5
        return _reverb(_norm(np.tanh(2 * _norm(rumble)) + crack), rng, 3, 1500, 0.35), 0.0
    if name == "scrape":
        x = t(1.8)
        am = 0.5 + 0.5 * np.interp(x, np.linspace(0, 1.8, 90), rng.uniform(0, 1, 90))
        y = (_noise(len(x), rng, 1100, 1500) + 0.6 * _noise(len(x), rng, 2600, 3300)) * am * _env(len(x), 0.3, 0.5)
        return _reverb(_norm(y), rng, 2, 4000, 0.35) * 0.55, 0.0
    if name == "pop":
        x = t(0.16)
        return np.sin(2 * np.pi * np.cumsum(320 + 900 * (x / 0.16) ** 0.6) / SR) * np.exp(-x * 24) * _env(len(x), 0.004, 0.03), 0.0
    if name in ("ding", "chime", "magic"):
        notes = {"ding": [(0, 1568)], "chime": [(0, 1047), (0.09, 1319), (0.18, 1568), (0.27, 2093)], "magic": [(i * 0.055, 1175 * 2 ** (s / 12)) for i, s in enumerate([0, 2, 4, 7, 9, 12, 14, 16, 19])]}[name]
        out = np.zeros(int(2.4 * SR))
        for at, f in notes:
            x = t(1.8)
            b = (np.sin(2 * np.pi * f * x) + 0.3 * np.sin(2 * np.pi * f * 2.76 * x) * np.exp(-x * 6)) * np.exp(-x * (3.4 if name != "magic" else 6)) * _env(len(x), 0.003, 0.2)
            i = int(at * SR)
            out[i:i + len(b)] += b[:len(out) - i]
        return _reverb(_norm(out), rng, 1.6, 8000, 0.25), 0.0
    if name == "boing":
        x = t(0.8)
        f = 210 + 90 * np.sin(2 * np.pi * (13 - 6 * x) * x) * np.exp(-x * 3) + 120 * x
        y = np.sin(2 * np.pi * np.cumsum(f) / SR)
        return np.tanh(1.6 * (y + 0.4 * np.sin(4 * np.pi * np.cumsum(f) / SR))) * np.exp(-x * 4.5), 0.0
    if name == "applause":
        out = np.zeros(int(2.4 * SR))
        for at in np.sort(rng.uniform(0, 2.1, 230)):
            x = t(0.03)
            i = int(at * SR)
            out[i:i + len(x)] += rng.standard_normal(len(x)) * np.exp(-x * 190) * rng.uniform(0.3, 1)
        return _reverb(_norm(_filt(out, "band", [700, 4200]) * _env(len(out), 0.25, 0.9)), rng, 1.0, 5000, 0.3), 0.0
    if name == "phone_ring":
        x = t(1.9)
        gate = ((x % 0.95) < 0.62).astype(float)
        y = np.sign(np.sin(2 * np.pi * 21 * x)) * 0.5 + 0.5
        y = (np.sin(2 * np.pi * 1180 * x) + np.sin(2 * np.pi * 1480 * x)) * (0.35 + 0.65 * _filt(y, "low", 300, 1)) * _filt(gate, "low", 60, 1)
        return _reverb(_norm(y), rng, 0.8, 5000, 0.2), 0.0
    if name in ("bark", "meow"):
        if name == "bark":
            out = np.zeros(int(0.9 * SR))
            for at in (0, 0.34):
                x = t(0.19)
                f = 480 - 260 * (x / 0.19) + 160 * np.sin(np.pi * x / 0.19)
                saw = 2 * (np.cumsum(f) / SR % 1) - 1
                b = (_filt(saw, "band", [450, 1900]) + 0.25 * _noise(len(x), rng, 600, 3000)) * np.sin(np.pi * x / 0.19) ** 0.6
                i = int(at * SR)
                out[i:i + len(b)] += b
            return _reverb(_norm(out), rng, 0.7, 4000, 0.15), 0.0
        x = t(0.85)
        u = x / 0.85
        saw = 2 * (np.cumsum(560 + 330 * np.sin(np.pi * u ** 0.7)) / SR % 1) - 1
        y = _filt(saw, "band", [700, 1500]) * (1 - u) + _filt(saw, "band", [1300, 2900]) * u
        return _reverb(_norm(y * np.sin(np.pi * u) ** 0.7), rng, 0.7, 5000, 0.15), 0.0
    if name == "splash":
        x = t(1.1)
        return _reverb(_norm(_noise(len(x), rng, 500, 6500) * np.exp(-x * 5) + 0.7 * _noise(len(x), rng, 120, 700) * np.exp(-x * 9)), rng, 1.0, 5000, 0.25), 0.0
    if name == "tick":
        out = np.zeros(int(2.2 * SR))
        for k in range(4):
            x = t(0.04)
            b = (np.sin(2 * np.pi * (2300 if k % 2 else 1800) * x) + 0.5 * rng.standard_normal(len(x))) * np.exp(-x * 170)
            i = int(k * 0.5 * SR)
            out[i:i + len(b)] += b
        return _reverb(_norm(out), rng, 0.6, 6000, 0.2), 0.0
    return np.zeros((1, 2)), 0.0


LEVELS = {"boom": 1.0, "riser": 0.75, "whoosh": 0.6, "heartbeat": 0.95, "door_creak": 0.5, "knock": 0.9, "footsteps": 0.55, "bell": 0.7,
          "whisper": 0.7, "static": 0.4, "wind_gust": 0.6, "drip": 0.6, "thunder": 1.0, "scrape": 0.5,
          "pop": 0.5, "ding": 0.35, "chime": 0.42, "magic": 0.4, "boing": 0.45, "applause": 0.5, "phone_ring": 0.45, "bark": 0.6, "meow": 0.45, "splash": 0.55, "tick": 0.5}


def sfx(name: str, rng: np.random.Generator) -> tuple[np.ndarray, float]:
    """An effect at its set peak level, and how many seconds before the cue it starts."""
    x, lead = _sfx(name, rng)
    return _norm(x, LEVELS.get(name, 1.0)), lead


# --- score ---
SCALES = {  # semitones above the root
    "dread": [0, 1, 3, 6, 7, 8], "sorrow": [0, 2, 3, 7, 8, 10], "ritual": [0, 1, 5, 6, 7, 11], "static": [0, 1, 2, 6, 7, 11]}


def _piano(freq, rng, length=4.0, soft=0.6):
    x = np.arange(int(length * SR)) / SR
    y = np.zeros(len(x))
    for k in range(1, 8):
        f = freq * k * np.sqrt(1 + 0.0004 * k * k)
        y += np.sin(2 * np.pi * f * x + rng.uniform(0, 6)) * np.exp(-x * (0.7 + 0.55 * k)) * soft ** (k - 1)
    y[:96] *= np.linspace(0, 1, 96)
    return y


def score(mood: str, seconds: float, twist_at: float, seed: int) -> np.ndarray:
    """A stereo bed that tightens toward twist_at, drops out just before it, then returns lower."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    x = np.arange(n) / SR
    root = float(rng.choice([36.71, 38.89, 41.20, 43.65]))  # D1 to F1
    scale = SCALES[mood]
    rise = np.clip(x / max(1, twist_at), 0, 1)
    out = np.zeros((n, 2))

    # Sub drone, beating slowly against itself.
    for ch, d in enumerate((0.0, 0.11)):
        out[:, ch] += 0.5 * np.sin(2 * np.pi * (root + d) * x) * (0.8 + 0.2 * np.sin(2 * np.pi * 0.07 * x))
        out[:, ch] += 0.16 * np.sin(2 * np.pi * (root * 2 + d * 1.7) * x)

    # Detuned string-like pad; one chord roughly every 8 seconds.
    step = 8.0
    for i in range(int(np.ceil(seconds / step))):
        a = int(i * step * SR)
        b = min(n, a + int((step + 3) * SR))
        m = b - a
        xx = np.arange(m) / SR
        notes = [0, scale[2 + i % 2], scale[3 + (i * 2) % 3]]
        for deg in notes:
            f = root * 4 * 2 ** (deg / 12)
            for ch in (0, 1):
                det = rng.uniform(-0.006, 0.006, 3)
                saw = sum(2 * ((f * (1 + d) * xx + rng.random()) % 1) - 1 for d in det) / 3
                out[a:b, ch] += _filt(saw, "low", 520 + 90 * i) * _env(m, 2.8, 3.0) * 0.085
    if mood in ("dread", "static"):  # a high dissonance that only arrives with the tension
        hi = root * 16 * 2 ** (scale[1] / 12)
        for ch, d in enumerate((0, 1.3)):
            out[:, ch] += 0.03 * np.sin(2 * np.pi * (hi + d) * x + 2 * np.sin(2 * np.pi * 5.1 * x)) * rise ** 2

    # Sparse notes.
    lead = np.zeros(n)
    at = 1.6
    while at < seconds - 2:
        deg = int(rng.choice(scale)) + 12 * int(rng.integers(0, 2))
        f = root * 8 * 2 ** (deg / 12)
        if mood == "ritual":
            xx = np.arange(int(3.5 * SR)) / SR
            note = (np.sin(2 * np.pi * f * xx) + 0.5 * np.sin(2 * np.pi * f * 2.76 * xx)) * np.exp(-xx * 1.6)
        elif mood == "static":
            xx = np.arange(int(2.5 * SR)) / SR
            note = np.sin(2 * np.pi * f * xx + 3 * np.sin(2 * np.pi * f * 1.41 * xx) * np.exp(-xx * 3)) * np.exp(-xx * 2)
        else:
            note = _piano(f, rng)
        i = int(at * SR)
        m = min(len(note), n - i)
        lead[i:i + m] += note[:m] * rng.uniform(0.08, 0.15)
        at += float(rng.choice([2.0, 2.67, 4.0])) * (1.25 - 0.45 * min(1, at / max(1, twist_at)))
    out += _reverb(lead, rng, 4.5, 2400, 0.6)

    # Room air.
    air = np.stack([_noise(n, rng, 180, 900) for _ in range(2)], 1)
    swell = np.interp(x, np.linspace(0, seconds, max(4, int(seconds / 3))), rng.uniform(0.3, 1, max(4, int(seconds / 3))))
    out += air * swell[:, None] * 0.03

    out *= (0.72 + 0.4 * rise)[:, None]
    gate = np.interp(x, [0, twist_at - 0.55, twist_at - 0.2, twist_at, twist_at + 0.5], [1, 1, 0.12, 0.12, 0.9])
    out *= gate[:, None] * _env(n, 1.2, 1.8)[:, None]
    return _norm(out, 0.8)


def playful(seconds: float, turn_at: float, twist_at: float, seed: int) -> np.ndarray:
    """A bouncy plucked tune that stops at the turn, then a slow piano over warm strings to the end."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    key = float(rng.choice([130.81, 146.83, 155.56, 174.61]))
    hz = lambda semis: key * 2 ** (semis / 12)  # noqa: E731
    dry, wet = np.zeros((n, 2)), np.zeros(n)

    def put(buf, at, y, gain, pan=0.0):
        i = int(at * SR)
        m = min(len(y), n - i)
        if i < 0 or m <= 0:
            return
        if buf.ndim == 1:
            buf[i:i + m] += y[:m] * gain
        else:
            buf[i:i + m, 0] += y[:m] * gain * (1 - pan) / 1.4
            buf[i:i + m, 1] += y[:m] * gain * (1 + pan) / 1.4

    def pluck(f, length=0.5):
        x = np.arange(int(length * SR)) / SR
        y = sum(np.sin(2 * np.pi * f * k * x) * np.exp(-x * (7 + 5 * k)) / k ** 1.3 for k in range(1, 6))
        y[:48] *= np.linspace(0, 1, 48)
        return y

    def bell(f, length=1.2):
        x = np.arange(int(length * SR)) / SR
        return (np.sin(2 * np.pi * f * x) + 0.35 * np.sin(2 * np.pi * f * 4 * x) * np.exp(-x * 9)) * np.exp(-x * 4.2)
    chords = [[0, 4, 7], [9, 12, 16], [5, 9, 12], [7, 11, 14]]
    beat = 60 / 116
    riff = [rng.choice([0, 1, 2, 2], 8) for _ in range(2)]
    t, b = 0.0, 0
    while t < turn_at - 0.15:
        c = chords[(b // 4) % 4]
        put(dry, t, pluck(hz(c[0] - 12), 0.45), 0.5)
        for k in (1, 2):
            put(dry, t + beat / 2, pluck(hz(c[k]), 0.3), 0.17, 0.3 * (2 * k - 3))
        r = riff[(b // 8) % 2][b % 8]
        put(dry, t, bell(hz(c[r] + 12), 0.9), 0.15, -0.25)
        if rng.random() < 0.55:
            put(dry, t + beat / 2, bell(hz(c[(r + 1) % 3] + 12), 0.7), 0.1, 0.25)
        x = np.arange(int(0.09 * SR)) / SR
        put(dry, t + beat / 2, _filt(rng.standard_normal(len(x)), "high", 6000) * np.exp(-x * 70), 0.05)
        if b % 2:
            put(dry, t, _filt(rng.standard_normal(len(x)), "band", [1200, 3200]) * np.exp(-x * 45), 0.13)
        else:
            put(dry, t, np.sin(2 * np.pi * (58 + 60 * np.exp(-x * 50)) * x) * np.exp(-x * 26), 0.42)
        t, b = t + beat, b + 1
    # The turn: a short breath of silence, then the same chords, slowly and in the relative minor.
    slow = [[-3, 0, 4, 9], [5, 9, 12, 17], [0, 4, 7, 16], [7, 11, 14, 19]]
    t, b, span = turn_at + 0.35, 0, 3.3
    while t < seconds - 0.4:
        c = slow[b % 4]
        for k, semis in enumerate(c):
            put(wet, t + k * span / 8, _piano(hz(semis + (0 if k else -12)), rng, 4.0, 0.42), 0.17 if k else 0.24)
        if t > twist_at - 0.3 or b % 2:
            put(wet, t + span * 0.6, _piano(hz(c[rng.integers(1, 4)] + 12), rng, 3.5, 0.35), 0.13)
        m = min(n - int(t * SR), int((span + 1.6) * SR))
        if m > SR // 2:
            xx = np.arange(m) / SR
            pad = sum(_filt(2 * ((hz(s) * (1 + d) * xx) % 1) - 1, "low", 900) for s in c[:3] for d in (-0.003, 0.004))
            i = int(t * SR)
            lift = 0.02 + 0.03 * min(1, max(0, t - turn_at) / max(1, twist_at - turn_at))
            dry[i:i + m] += (pad * _env(m, 1.3, 1.5))[:, None] * lift
        t, b = t + span, b + 1
    out = dry * 0.9 + _reverb(dry.mean(1), rng, 1.2, 5000, 0.9) * 0.25 + _reverb(wet, rng, 3.2, 3600, 0.35) * 1.5
    return _norm(out * _env(n, 0.02, 1.6)[:, None], 0.8)


def storybook(seconds: float, turn_at: float, lift_at: float, end_at: float, seed: int) -> np.ndarray:
    """The default score. Light, high, staccato notes under the jokes with no bass or drums, thinner after the turn,
    silence just before the big moment at lift_at, a warm wide swell there, soft chords, and the swell again after the last word."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    key = float(rng.choice([130.81, 138.59, 146.83, 155.56]))  # a root between C3 and E flat 3
    hz = lambda semis: key * 2 ** (semis / 12)  # noqa: E731
    light, warm, drums = np.zeros((n, 2)), np.zeros((n, 2)), np.zeros(n)

    def put(buf, at, y, gain, pan=0.0):
        i = int(at * SR)
        m = min(len(y), n - i)
        if i < 0 or m <= 0:
            return
        if buf.ndim == 1:
            buf[i:i + m] += y[:m] * gain
        else:
            buf[i:i + m, 0] += y[:m] * gain * (1 - pan) / 1.4
            buf[i:i + m, 1] += y[:m] * gain * (1 + pan) / 1.4

    def pizz(f, length=0.34):
        x = np.arange(int(length * SR)) / SR
        y = sum(np.sin(2 * np.pi * f * k * x) * np.exp(-x * (11 + 6 * k)) / k ** 1.5 for k in range(1, 5))
        y[:72] *= np.linspace(0, 1, 72)
        return y

    def chime(f, length=0.8):
        x = np.arange(int(length * SR)) / SR
        return (np.sin(2 * np.pi * f * x) + 0.22 * np.sin(2 * np.pi * f * 3.98 * x) * np.exp(-x * 14)) * np.exp(-x * 6.5) * np.minimum(1, x * 900)

    chords = [[[0, 4, 7], [5, 9, 12], [9, 12, 16], [7, 11, 14]], [[0, 4, 7], [4, 7, 11], [5, 9, 12], [7, 11, 14]]][int(rng.integers(2))]
    steps = [[0, 3, 6, 8, 11, 14], [0, 2, 5, 8, 10, 13], [0, 3, 4, 8, 11, 12]]  # which sixteenths of a bar are played
    tune = [[(int(rng.choice(steps[(a + b) % 3])), int(rng.integers(0, 4))) for _ in range(2)] for a in range(2) for b in range(4)]
    bar, t, b, hush = 4 * 60 / 112, 0.0, 0, max(turn_at, lift_at - 1.9)
    while t < hush:
        c, late = chords[b % 4], t >= turn_at - 0.2
        for k, st in enumerate(steps[b % 3]):
            at = t + st * bar / 16
            if at > hush - 0.3 or late and k % 2 or not late and turn_at - 0.25 < at < turn_at + 0.4:
                continue
            put(light, at, pizz(hz(c[(k * 2) % 3] + 24)), 0.20 if late else 0.27, 0.35 * (-1) ** k)
            if not late and k in (1, 4):
                put(light, at, pizz(hz(c[(k + 1) % 3] + 24)), 0.13, -0.3)
        for st, tone in tune[b % 8]:
            at = t + st * bar / 16
            if at < hush - 0.5:
                put(light, at, chime(hz((c + [c[0] + 12])[tone] + 36)), 0.075 if late else 0.095, 0.15)
        t, b = t + bar, b + 1

    half = 2 * 60 / 78  # the swell changes chord every two beats
    climb = [[[5, 9, 12, 19], [7, 11, 14, 19], [9, 12, 16, 19], [4, 7, 12, 16]], [[9, 12, 16, 19], [5, 9, 12, 19], [0, 7, 12, 16], [7, 11, 14, 19]]][int(rng.integers(2))]
    top = [int(x) for x in rng.integers(1, 4, 8)]

    def swell(start, stop, power):
        """power 1 is the full sound with bass and drums, 0.3 only soft keys and strings."""
        t, k = start, 0
        while t < stop - 0.25:
            c, length = climb[k % 4], min(half, stop - t)
            m = min(n - int(t * SR), int((length + 0.7) * SR))
            if m < SR // 8:
                break
            x = np.arange(m) / SR
            env = np.minimum(1, x / (0.05 if power > 0.6 else 0.35)) * np.clip((length + 0.7 - x) / 0.75, 0, 1)
            for side in (0, 1):  # a slightly different string section on each side
                pad = sum(2 * ((hz(s) * (1 + d + side * 0.0017) * x + rng.random()) % 1) - 1 for s in c for d in (-0.0045, 0.0005, 0.005))
                i = int(t * SR)
                warm[i:i + m, side] += _filt(pad, "low", 900 + 1700 * power) * env * 0.032 * (0.45 + 0.55 * power)
            if power > 0.6:
                low = c[0] - 24 if c[0] >= 5 else c[0] - 12
                bass = np.sin(2 * np.pi * hz(low) * x) + 0.6 * np.sin(2 * np.pi * hz(low + 12) * x) + 0.18 * np.sin(2 * np.pi * hz(low + 24) * x)
                put(warm, t, np.tanh(bass * 1.2) * env, 0.20 * power)
            for e in range(4):
                put(warm, t + e * half / 4, _piano(hz(c[(e * 2 + k) % 4] + 12), rng, 1.8, 0.42), 0.055 + 0.03 * power, 0.25 * (-1) ** e)
            put(warm, t, _piano(hz(c[top[k % 8]] + 24), rng, 2.6, 0.4), 0.05 + 0.06 * power)
            if power > 0.6:
                x = np.arange(int(0.34 * SR)) / SR
                kick = np.sin(2 * np.pi * (50 * x + 1.7 * (1 - np.exp(-x * 32)))) * np.exp(-x * 11)
                snap = _noise(len(x), rng, 900, 6500) * np.exp(-x * 17)
                put(drums, t, kick, 0.55 * power)
                put(drums, t + half * 0.625, kick, 0.33 * power)
                if k % 2:
                    put(drums, t, snap, 0.16 * power)
            t, k = t + half, k + 1

    first = min(lift_at + 4 * half, end_at - 0.5)
    if first - lift_at > half * 0.8:
        swell(lift_at, first, 0.85)
        if end_at - first > 0.6:
            swell(first, end_at, 0.3)
    swell(end_at, seconds + 0.2, 1.0)
    light *= 0.68
    out = light + _reverb(light.mean(1), rng, 1.1, 6500, 1.0) * 0.16 + warm + _reverb(warm.mean(1), rng, 2.4, 4200, 1.0) * 0.5 + drums[:, None]
    return np.tanh(out * _env(n, 0.01, 0.9)[:, None])


def load_track(path: Path, seconds: float) -> np.ndarray:
    from .render import ffmpeg
    r = subprocess.run([ffmpeg(), "-v", "error", "-stream_loop", "-1", "-i", str(path), "-t", f"{seconds:.3f}",
                        "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True, **config.popen_flags())
    if r.returncode or not r.stdout:
        raise RuntimeError(f"Could not read the music file {path.name}: {r.stderr.decode(errors='replace')[:200]}")
    x = np.frombuffer(r.stdout, np.float32).reshape(-1, 2).astype(np.float64)
    n = int(seconds * SR)
    x = np.pad(x, ((0, max(0, n - len(x))), (0, 0)))[:n]
    return _norm(x * _env(n, 0.8, 1.8)[:, None], 0.8)


def write_wav(path: Path, audio: np.ndarray, rate: int) -> None:
    data = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1 if data.ndim == 1 else data.shape[1])
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data.tobytes())


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float64) / 32768
        return (x.reshape(-1, w.getnchannels()) if w.getnchannels() > 1 else x), w.getframerate()


def mix(voices: list[tuple[float, np.ndarray]], cues: list[tuple[float, str]], seconds: float, twist_at: float,
        mood: str, music_file: Path | None, music_volume: float, sfx_volume: float, seed: int, out: Path, turn_at: float | None = None,
        lift_at: float | None = None, end_at: float | None = None) -> None:
    """Place narration, effects and score, duck the score under the voice, master to -14 LUFS."""
    n = int(seconds * SR)
    rng = np.random.default_rng(seed + 7)
    voice = np.zeros(n)
    for start, clip in voices:
        y = resample_poly(clip.astype(np.float64), SR // tts.RATE, 1)
        i = int(start * SR)
        m = min(len(y), n - i)
        voice[i:i + m] += y[:m]
    voice = _filt(voice, "high", 75)
    voice = voice - 0.5 * _filt(voice, "low", 170, 1)        # light and close, without a radio boom
    voice = voice + 0.12 * _filt(voice, "high", 4200)        # consonants
    level = np.sqrt(np.mean(voice[np.abs(voice) > 0.01] ** 2)) if (np.abs(voice) > 0.01).any() else 1
    voice = np.tanh(voice * (0.16 / level) * 1.3) / 1.3
    wet = _reverb(voice, rng, 0.5, 5000, 0.03)

    fx = np.zeros((n, 2))
    for at, name in cues:
        y, lead = sfx(name, rng)
        if y.ndim == 1:
            y = np.stack([y, y], 1)
        i = max(0, int((at - lead) * SR))
        m = min(len(y), n - i)
        if m > 0:
            fx[i:i + m] += y[:m]

    if music_file:
        bed = load_track(music_file, seconds)
    elif mood == "storybook":
        turn = seconds * 0.45 if turn_at is None else turn_at
        last = seconds - 1.5 if end_at is None else end_at
        bed = storybook(seconds, turn, lift_at if lift_at is not None else turn + 0.6 * (twist_at - turn), last, seed)
    elif mood == "playful":
        bed = playful(seconds, seconds * 0.45 if turn_at is None else turn_at, twist_at, seed)
    else:
        bed = score(mood, seconds, twist_at, seed)
    if mood == "storybook" and not music_file:
        bed = bed * 4.3  # its loudness follows the story, so it is not held down like a steady bed
    talk = np.sqrt(np.maximum(0, _filt(voice ** 2, "low", 3, 1)))
    duck = 1 - 0.55 * np.clip(talk / 0.09, 0, 1)
    master = wet + bed * duck[:, None] * 0.42 * music_volume + fx * (0.6 + 0.4 * duck)[:, None] * 0.34 * sfx_volume
    master *= _env(n, 0.01, 0.5)[:, None]
    raw = out.with_suffix(".premaster.wav")
    write_wav(raw, master * min(1.0, 0.97 / np.abs(master).max()), SR)

    # Two-pass loudness: measure, then apply linear gain with a true-peak ceiling.
    from .render import ffmpeg
    target = "I=-14:TP=-1.5:LRA=11"
    probe = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(raw), "-af", f"loudnorm={target}:print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", **config.popen_flags())
    m = {k: v for k, v in re.findall(r'"(input_i|input_tp|input_lra|input_thresh|target_offset)"\s*:\s*"([^"]+)"', probe.stderr)}
    measured = (f":measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
                f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true") if len(m) == 5 else ""
    r = subprocess.run([ffmpeg(), "-y", "-v", "error", "-i", str(raw), "-af", f"loudnorm={target}{measured}", "-ar", str(SR), str(out)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", **config.popen_flags())
    raw.unlink(missing_ok=True)
    if r.returncode:
        raise RuntimeError(f"Mastering the audio failed: {r.stderr[:300]}")
