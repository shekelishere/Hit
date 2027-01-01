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
    return np.zeros((1, 2)), 0.0


LEVELS = {"boom": 1.0, "riser": 0.75, "whoosh": 0.6, "heartbeat": 0.95, "door_creak": 0.5, "knock": 0.9, "footsteps": 0.55, "bell": 0.7,
          "whisper": 0.7, "static": 0.4, "wind_gust": 0.6, "drip": 0.6, "thunder": 1.0, "scrape": 0.5}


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
        mood: str, music_file: Path | None, music_volume: float, sfx_volume: float, seed: int, out: Path) -> None:
    """Place narration, effects and score, duck the score under the voice, master to -14 LUFS."""
    n = int(seconds * SR)
    rng = np.random.default_rng(seed + 7)
    voice = np.zeros(n)
    for start, clip in voices:
        y = resample_poly(clip.astype(np.float64), SR // tts.RATE, 1)
        i = int(start * SR)
        m = min(len(y), n - i)
        voice[i:i + m] += y[:m]
    voice = _filt(voice, "high", 55)
    voice = voice + 0.35 * _filt(voice, "low", 190)          # chest
    voice = voice + 0.18 * _filt(voice, "high", 4200)        # consonants
    level = np.sqrt(np.mean(voice[np.abs(voice) > 0.01] ** 2)) if (np.abs(voice) > 0.01).any() else 1
    voice = np.tanh(voice * (0.16 / level) * 1.3) / 1.3
    wet = _reverb(voice, rng, 1.3, 2600, 0.10)

    fx = np.zeros((n, 2))
    for at, name in cues:
        y, lead = sfx(name, rng)
        if y.ndim == 1:
            y = np.stack([y, y], 1)
        i = max(0, int((at - lead) * SR))
        m = min(len(y), n - i)
        if m > 0:
            fx[i:i + m] += y[:m]

    bed = load_track(music_file, seconds) if music_file else score(mood, seconds, twist_at, seed)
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
