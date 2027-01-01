"""Local audio analysis: frame features, a moving baseline of the streamer's normal voice, and reactions.

Signal processing only (numpy). Labels such as "laughter" or "desk slam" are heuristics, so every event
carries a confidence. The optional neural tagger in tagger.py double-checks candidates.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable, Iterable

import numpy as np

from .media import SR

HOP = 320            # 20 ms
WIN = 1024
FPS = SR / HOP       # 50 frames per second
NFFT = 2048
KEYS = ["db", "harm", "f0", "voice", "high", "low", "flat", "cent", "flux", "clip"]

_win = np.hanning(WIN).astype(np.float32)
_freq = np.fft.rfftfreq(NFFT, 1 / SR)
_wac = np.fft.irfft(np.abs(np.fft.rfft(_win, NFFT)) ** 2)[: NFFT // 2]
_wac = np.maximum(_wac / _wac[0], 1e-3)
_lo, _hi = int(SR / 800), int(SR / 75)


def _bank(n: int = 20) -> np.ndarray:
    mel = lambda f: 2595 * np.log10(1 + f / 700)
    inv = lambda m: 700 * (10 ** (m / 2595) - 1)
    pts = inv(np.linspace(mel(80), mel(7600), n + 2))
    b = np.zeros((n, len(_freq)), np.float32)
    for i in range(n):
        a, c, d = pts[i:i + 3]
        b[i] = np.clip(np.minimum((_freq - a) / (c - a), (d - _freq) / (d - c)), 0, None)
    return b


_mel = _bank()
_dct = np.cos(np.pi / 20 * (np.arange(20) + 0.5)[None, :] * np.arange(1, 13)[:, None]).astype(np.float32)


def _frames(x: np.ndarray, prev: np.ndarray | None) -> tuple[dict[str, np.ndarray], np.ndarray, np.ndarray]:
    n = (len(x) - WIN) // HOP + 1
    idx = np.lib.stride_tricks.sliding_window_view(x, WIN)[::HOP][:n]
    out = {k: [] for k in KEYS}
    mf = []
    last = prev
    for s in range(0, n, 1500):
        fr = idx[s:s + 1500]
        P = np.abs(np.fft.rfft(fr * _win, NFFT)) ** 2
        P = P.astype(np.float32) + 1e-10
        tot = P.sum(1)
        out["db"].append(10 * np.log10(np.mean(fr ** 2, axis=1) + 1e-10))
        ac = np.fft.irfft(P, axis=1)[:, : _hi + 2]
        ac = ac / ac[:, :1] / _wac[: _hi + 2]
        seg = ac[:, _lo:_hi]
        pk = seg.max(1)
        # The first strong local maximum avoids octave-down errors.
        loc = (seg[:, 1:-1] >= seg[:, :-2]) & (seg[:, 1:-1] >= seg[:, 2:]) & (seg[:, 1:-1] > 0.85 * pk[:, None])
        first = np.where(loc.any(1), loc.argmax(1) + 1, seg.argmax(1))
        out["harm"].append(np.clip(pk, 0, 1))
        out["f0"].append(SR / (first + _lo))
        out["voice"].append(P[:, (_freq >= 250) & (_freq < 3500)].sum(1) / tot)
        out["high"].append(P[:, _freq >= 3500].sum(1) / tot)
        out["low"].append(P[:, _freq < 200].sum(1) / tot)
        out["flat"].append(np.exp(np.mean(np.log(P[:, 6:900]), 1)) / P[:, 6:900].mean(1))
        out["cent"].append((P * _freq).sum(1) / tot)
        M = np.log(P @ _mel.T + 1e-8)
        d = np.diff(np.vstack([last if last is not None else M[:1], M]), axis=0)
        last = M[-1:]
        out["flux"].append(np.clip(d, 0, None).mean(1))
        mf.append(M @ _dct.T)
        out["clip"].append((np.abs(fr) > 0.985).mean(1))
    return {k: np.concatenate(v).astype(np.float32) for k, v in out.items()}, np.concatenate(mf).astype(np.float32), last


def extract(chunks: Iterable[np.ndarray], progress: Callable[[float], None] | None = None) -> dict[str, np.ndarray]:
    """Feature extraction over a stream of PCM chunks. Memory stays bounded by one chunk."""
    acc: dict[str, list] = {k: [] for k in KEYS}
    mfcc, peaks = [], []
    tail, prev, seen = np.zeros(0, np.float32), None, 0
    for c in chunks:
        seen += len(c)
        x = np.concatenate([tail, c])
        if len(x) < WIN:
            tail = x
            continue
        f, m, prev = _frames(x, prev)
        n = len(f["db"])
        for k in KEYS:
            acc[k].append(f[k])
        mfcc.append(m)
        env = np.abs(x[: n * HOP]).reshape(n, HOP).max(1)
        peaks.append(env)
        tail = x[n * HOP:].copy()
        if progress:
            progress(seen / SR)
    if not acc["db"]:
        raise ValueError("The audio is too short to analyse.")
    out = {k: np.concatenate(v) for k, v in acc.items()}
    out["mfcc"] = np.concatenate(mfcc)
    out["peak"] = np.concatenate(peaks)
    out["seconds"] = np.array([seen / SR])
    return out


def save(path: Path, f: dict) -> None:
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **{k: (v.astype(np.float16) if k not in ("seconds", "f0", "cent", "db") else v) for k, v in f.items()})
    tmp.replace(path)


def load(path: Path) -> dict:
    with np.load(path) as z:
        return {k: z[k].astype(np.float32) for k in z.files}


def join(parts: list[dict], durations: list[float]) -> dict:
    """Put per-file features on one timeline, padding or trimming each to its file's real duration."""
    out: dict[str, list] = {}
    pos = 0.0
    for f, d in zip(parts, durations):
        n = round((pos + d) * FPS) - round(pos * FPS)
        pos += d
        for k, v in f.items():
            if k == "seconds":
                continue
            v = v[:n]
            if len(v) < n:
                fill = -100 if k == "db" else 0
                v = np.concatenate([v, np.full((n - len(v), *v.shape[1:]), fill, v.dtype)])
            out.setdefault(k, []).append(v)
    r = {k: np.concatenate(v) for k, v in out.items()}
    r["seconds"] = np.array([pos])
    return r


def smooth(x: np.ndarray, n: int) -> np.ndarray:
    if n <= 1 or len(x) == 0:
        return x
    c = np.cumsum(np.insert(x.astype(np.float64), 0, 0))
    i = np.arange(len(x))
    a, b = np.maximum(i - n // 2, 0), np.minimum(i + n - n // 2, len(x))
    return ((c[b] - c[a]) / (b - a)).astype(np.float32)


def runs(mask: np.ndarray, min_len: int = 1, gap: int = 0) -> list[tuple[int, int]]:
    if not mask.any():
        return []
    d = np.diff(np.concatenate([[0], mask.astype(np.int8), [0]]))
    s, e = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
    out: list[list[int]] = []
    for a, b in zip(s, e):
        if out and a - out[-1][1] <= gap:
            out[-1][1] = int(b)
        else:
            out.append([int(a), int(b)])
    return [(a, b) for a, b in out if b - a >= min_len]


class Analysis:
    """Everything the clip engine needs to know about the sound of a recording."""

    BLOCK = 10  # seconds per baseline step

    def __init__(self, f: dict):
        self.f = f
        self.n = len(f["db"])
        self.seconds = self.n / FPS
        self.who: np.ndarray | None = None      # speaker per frame: 0 streamer, 1+ others, -1 nobody
        self._classify()
        self._baseline()
        self._speaker()
        self.events = sorted(self._events(), key=lambda e: e["start"])

    def set_voices(self, who: np.ndarray) -> None:
        """Judge each person against their own normal voice from here on."""
        self.who = who[: self.n]
        self._baseline()
        self.voices = 2 if (self.who > 0).any() else 1
        self.main_voice = np.where(self.who == 0, 0.97, np.where(self.who > 0, 0.08, np.nan)).astype(np.float32)
        self.events = sorted(self._events(), key=lambda e: e["start"])

    # -- what kind of sound -------------------------------------------------
    def _classify(self) -> None:
        f = self.f
        db = f["db"]
        active = db[db > -75]
        self.floor = float(np.percentile(active, 10)) if len(active) else -60.0
        self.voiced = (f["harm"] > 0.55) & (f["f0"] > 85) & (f["f0"] < 650) & (f["voice"] > 0.35) \
            & (db > max(-60.0, self.floor + 3)) & (f["flat"] < 0.25)
        # Speech breaks up into syllables; music holds its level. Measure level movement over 1.5 s.
        w = int(1.5 * FPS)
        m = smooth(np.maximum(db, -70), w)
        self.mod = np.sqrt(np.maximum(smooth((np.maximum(db, -70) - m) ** 2, w), 0))
        vf = smooth(self.voiced.astype(np.float32), w)
        steady = smooth((self.mod < 3.2).astype(np.float32), int(6 * FPS))
        loud = smooth((db > -45).astype(np.float32), int(6 * FPS))
        self.music = np.clip((steady - 0.5) * 2, 0, 1) * (loud > 0.9)
        self.speechy = np.clip(vf * 1.8, 0, 1) * np.clip((self.mod - 1.5) / 3, 0, 1) * (1 - 0.7 * self.music)
        # Impulses: sharp broadband onsets.
        d = db - np.concatenate([[db[0]] * 3, db[:-3]])
        self.onset = (d > 14) & (f["flux"] > 0.6) & (db > self.floor + 12)
        noisy = (f["flat"] > 0.12) & (f["harm"] < 0.6)
        imp = np.zeros(self.n, bool)
        for a, b in runs(self.onset, 1, 2):
            e = min(self.n, a + 6)
            if noisy[a:e].mean() > 0.4:
                imp[a] = True
        self.impulse = imp
        self.gun = np.clip(smooth(imp.astype(np.float32), int(2 * FPS)) * FPS / 3, 0, 1)

    # -- the streamer's normal voice ------------------------------------------
    def _baseline(self) -> None:
        """Median level and pitch of voiced sound over the previous ten minutes, refreshed every 10 s."""
        db, f0 = self.f["db"], self.f["f0"]
        step = int(self.BLOCK * FPS)
        blocks = max(1, int(np.ceil(self.n / step)))
        use = self.voiced & (self.speechy > 0.25)
        if self.who is not None and (self.voiced & (self.who == 0)).sum() >= FPS * 3:
            use = self.voiced & (self.who == 0)
        elif use.sum() < FPS * 3:
            use = self.voiced
        idx = np.flatnonzero(use)
        rows = []
        for b in range(blocks):
            end = (b + 1) * step
            lo, hi = np.searchsorted(idx, [max(0, end - int(600 * FPS)), end])
            sel = idx[lo:hi]
            need = int(40 * FPS)
            if len(sel) < need:  # not enough history yet: look ahead instead of guessing
                sel = idx[max(0, hi - need): max(0, hi - need) + 2 * need]
            if len(sel) < 25:
                rows.append((np.nan, np.nan, np.nan, np.nan))
                continue
            d, p = db[sel], f0[sel]
            md, mp = np.median(d), np.median(p)
            rows.append((md, max(3.0, 1.48 * np.median(np.abs(d - md))), mp,
                         max(1.5, 1.48 * np.median(np.abs(12 * np.log2(p / mp))))))
        r = np.array(rows, dtype=np.float32)
        self.has_voice = not np.isnan(r[:, 0]).all()
        if self.has_voice:
            for c in range(4):
                bad = np.isnan(r[:, c])
                r[bad, c] = np.interp(np.flatnonzero(bad), np.flatnonzero(~bad), r[~bad, c])
        else:
            r[:] = (self.floor + 15, 6, 150, 3)
        x = (np.arange(blocks) + 0.5) * step
        i = np.arange(self.n)
        self.base_db, self.base_sd, self.base_f0, self.base_f0sd = (np.interp(i, x, r[:, c]).astype(np.float32) for c in range(4))
        if self.who is not None:
            other = (self.who > 0) & self.voiced
            if other.sum() >= FPS * 2:
                typical = np.median(db[other]), np.median(f0[other])
                for k in np.unique(self.who[self.who > 0]):
                    m = self.who == k
                    v = m & self.voiced
                    # Someone heard only briefly may have been shouting the whole time, so use the typical guest.
                    self.base_db[m], self.base_f0[m] = (np.median(db[v]), np.median(f0[v])) if v.sum() >= FPS * 15 else typical
        self.over = db - self.base_db                                  # dB above normal talking
        self.semi = np.where(self.voiced, 12 * np.log2(np.maximum(f0, 1) / self.base_f0), 0).astype(np.float32)
        f_flat = self.f["flat"]
        lift = np.clip((self.over - 5) / 11, 0, 1)
        pitch = np.clip((self.semi - 2) / 9, 0, 1)
        self.near_voice = smooth(self.voiced.astype(np.float32), 30)
        human = np.where(self.voiced, 1.0, np.clip((self.near_voice - 0.12) / 0.2, 0, 1)) * (f_flat < 0.25) * (1 - 0.7 * self.gun)
        inten = human * (lift * 0.7 + pitch * 0.3 * (lift > 0.1))
        self.intensity = smooth(inten * (1 - 0.8 * self.music), int(0.4 * FPS))

    # -- whose voice --------------------------------------------------------------
    def _speaker(self) -> None:
        """Group voiced stretches by timbre. The voice heard most is assumed to be the streamer; everything
        about this is reported as a likelihood because game audio and teammates share one track."""
        self.main_voice = np.full(self.n, np.nan, np.float32)
        self.voices = 1
        segs = [(a, b) for a, b in runs(self.voiced, int(0.3 * FPS), int(0.2 * FPS))]
        if len(segs) < 12:
            return
        X = np.array([np.concatenate([self.f["mfcc"][a:b][self.voiced[a:b]].mean(0),
                                      [6 * np.log2(np.median(self.f["f0"][a:b][self.voiced[a:b]]) / 150)]]) for a, b in segs])
        # The first cepstral coefficients follow loudness and effort, so weight them down.
        scale = X.std(0) + 1e-6
        X = (X - X.mean(0)) / scale
        X[:, 0] *= 0.3
        w = np.array([b - a for a, b in segs], float)
        c = np.stack([X[0], X[np.argmax(((X - X[0]) ** 2).sum(1))]])
        for _ in range(30):
            d = ((X[:, None] - c[None]) ** 2).sum(2)
            lab = d.argmin(1)
            if len(set(lab)) < 2:
                return
            new = np.stack([np.average(X[lab == k], axis=0, weights=w[lab == k]) for k in (0, 1)])
            if np.allclose(new, c):
                break
            c = new
        spread = np.sqrt(((X - c[lab]) ** 2).sum(1).mean())
        sep = np.sqrt(((c[0] - c[1]) ** 2).sum()) / (spread + 1e-6)
        if sep < 1.35:   # one consistent voice
            return
        self.voices = 2
        main = int(w[lab == 1].sum() > w[lab == 0].sum())
        margin = np.sqrt(d[:, 1 - main]) - np.sqrt(d[:, main])
        p = 1 / (1 + np.exp(-margin * 1.5))
        for (a, b), v in zip(segs, p):
            self.main_voice[a:b] = v

    def speaker(self, a: float, b: float) -> float | None:
        """Likelihood 0-1 that the voice in this range is the main one; None when it cannot be judged."""
        s = self.main_voice[int(a * FPS): int(b * FPS) + 1]
        s = s[~np.isnan(s)]
        return float(np.median(s)) if len(s) >= 10 else None

    # -- reactions -------------------------------------------------------------------
    def _ev(self, kind: str, a: int, b: int, strength: float, conf: float, **detail) -> dict:
        return {"type": kind, "start": a / FPS, "end": b / FPS, "strength": round(float(np.clip(strength, 0, 1)), 3),
                "confidence": round(float(np.clip(conf, 0, 1)), 3), **detail}

    def _events(self) -> list[dict]:
        ev: list[dict] = []
        f, db = self.f, self.f["db"]
        # Shouting: loud, voiced, held.
        # Real screaming is rough, so only part of it looks cleanly voiced.
        hot = (smooth(self.over, 10) > 8) & (self.near_voice > 0.22) & (smooth(f["flat"], 25) < 0.2) & (self.music < 0.6) & (self.gun < 0.7)
        shouts = []
        for a, b in runs(hot, int(0.3 * FPS), int(0.35 * FPS)):
            over = float(np.percentile(self.over[a:b], 80))
            semi = float(np.percentile(self.semi[a:b][self.voiced[a:b]], 70)) if self.voiced[a:b].any() else 0.0
            length = (b - a) / FPS
            # Raising your voice means louder and higher. Loud alone may be game or music bleed.
            s = np.clip((over - 7) / 11, 0, 1) * 0.6 + np.clip(semi / 9, 0, 1) * 0.25 + np.clip(length / 1.5, 0, 1) * 0.15
            conf = 0.45 + 0.35 * np.clip(semi / 5, 0, 1) + 0.2 * float(f["harm"][a:b].mean()) - 0.3 * float(self.gun[a:b].mean())
            e = self._ev("scream" if s > 0.55 and semi > 2 else "raised_voice", a, b, s, conf, db_over=round(over, 1), semitones=round(semi, 1))
            shouts.append(e)
            ev.append(e)
        # Repeated shouting.
        i = 0
        while i < len(shouts):
            j = i
            while j + 1 < len(shouts) and shouts[j + 1]["start"] - shouts[i]["start"] < 14:
                j += 1
            if j - i >= 2:
                ev.append(self._ev("repeated_shouting", int(shouts[i]["start"] * FPS), int(shouts[j]["end"] * FPS),
                                   0.4 + 0.12 * (j - i), min(x["confidence"] for x in shouts[i:j + 1]), count=j - i + 1))
            i = j + 1
        # Rapid volume rise against the preceding four seconds.
        lvl = np.maximum(db, self.floor)
        now = smooth(lvl, 25)
        before = np.concatenate([np.full(25, lvl[: 200].mean()), smooth(lvl, 200)])[: self.n]
        before = np.concatenate([np.full(100, before[0]), before])[: self.n]
        jump = (now - before > 13) & (self.over > 5) & (smooth(self.voiced.astype(np.float32), 25) > 0.4)
        for a, b in runs(jump, 5, 50):
            ev.append(self._ev("volume_jump", a, b, (float((now - before)[a:b].max()) - 11) / 16, 0.7 - 0.3 * float(self.gun[a:b].mean())))
        # Pitch well above normal while talking.
        hi = smooth(np.where(self.voiced, self.semi, 0), 25) > 6
        for a, b in runs(hi & (self.over > 0), int(0.4 * FPS), 15):
            ev.append(self._ev("pitch_jump", a, b, float(self.semi[a:b].max()) / 16, 0.5))
        # Voice cracks: quick pitch breaks inside loud voiced speech.
        st = np.abs(np.diff(self.semi, prepend=self.semi[:1]))
        ok = self.voiced & np.roll(self.voiced, 1) & (self.over > 6) & (f["harm"] > 0.7)
        crack = ok & (st > 4.5) & (st < 11)
        for a, b in runs(crack, 1, 20):
            k = int(crack[a:b].sum())
            if k >= 2:
                ev.append(self._ev("voice_crack", a, b, 0.3 + 0.1 * k, 0.4, count=k))
        ev += self._laughter()
        ev += self._impacts()
        # Distortion: samples pinned at full scale.
        pinned = runs(smooth(f["clip"], 10) > 0.01, 5, 25)
        allowed = max(3, int(self.seconds / 150))
        if len(pinned) > allowed:   # a microphone set too loud clips all the time; only its worst moments say anything
            pinned = sorted(sorted(pinned, key=lambda r: -float(f["clip"][r[0]:r[1]].sum()))[:allowed])
        for a, b in pinned:
            ev.append(self._ev("mic_distortion", a, b, float(f["clip"][a:b].mean()) * 8 + 0.3, 0.8))
        # Escalation: loudness climbing across 6-20 s of talking.
        sec = int(FPS)
        k = self.n // sec
        if k >= 8:
            v = self.voiced[: k * sec].reshape(k, sec)
            o = np.where(v, self.over[: k * sec].reshape(k, sec), np.nan)
            with np.errstate(all="ignore"):
                import warnings
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    m = np.nanpercentile(o, 75, axis=1)
            last = -99
            for t in range(8, k):
                y = m[t - 8:t]
                g = ~np.isnan(y)
                if g.sum() >= 5 and t - last > 10:
                    sl = np.polyfit(np.flatnonzero(g), y[g], 1)[0]
                    if sl > 1.3 and g[-3:].any() and np.nanmax(y[-3:]) > 7:
                        ev.append(self._ev("escalation", (t - 8) * sec, t * sec, sl / 3, 0.6))
                        last = t
        # Silence right after or before something intense.
        quiet = smooth((self.voiced & (self.over > -12)).astype(np.float32), 25) < 0.04
        big = [e for e in shouts if e["strength"] > 0.45]
        for a, b in runs(quiet, int(4 * FPS), 5):
            if (b - a) / FPS > 45:
                continue
            s, e = a / FPS, b / FPS
            after = any(-0.5 <= s - x["end"] < 6 for x in big)
            pre = any(-0.5 <= x["start"] - e < 4 for x in big)
            if after or pre:
                ev.append(self._ev("silence_before" if pre else "silence_after", a, b, min(1, (e - s) / 10), 0.6))
        return ev

    def _laughter(self) -> list[dict]:
        """Laughter: a run of short, high-pitched voiced bursts at a steady 3-8 Hz. Thresholds were chosen on
        ESC-50 laughter against real Hebrew speech (see docs/TESTING.md); recall is only moderate, so the
        confidence stays low until the transcript or the audio tagger agrees."""
        W, H = 100, 25
        if self.n < W:
            return []
        env = np.maximum(self.f["db"], self.floor)
        starts = np.arange(0, self.n - W + 1, H)
        t = np.linspace(-1, 1, W)
        A = np.stack([np.ones(W), t, t * t], 1)
        proj = A @ np.linalg.pinv(A)
        fr = np.fft.rfftfreq(500, 1 / FPS)
        lo, mid, tight = fr < 20, (fr >= 2.5) & (fr < 8), (fr >= 3) & (fr < 8)
        rise = np.diff(self.voiced.astype(np.int8), prepend=0) == 1
        E_ = np.lib.stride_tricks.sliding_window_view(env, W)[::H]
        Vv = np.lib.stride_tricks.sliding_window_view(self.voiced, W)[::H]
        Rr = np.lib.stride_tricks.sliding_window_view(rise, W)[::H]
        ok = np.zeros(len(starts), bool)
        q = np.zeros(len(starts), np.float32)
        for s in range(0, len(starts), 4000):
            x = E_[s:s + 4000]
            loud = np.percentile(x, 90, axis=1) - self.floor
            x = x - x @ proj.T
            depth = x.std(1)
            P = np.abs(np.fft.rfft(x * np.hanning(W), 500)) ** 2
            band = P[:, mid].sum(1) / np.maximum(P[:, lo].sum(1), 1e-9)
            peak = P[:, tight].max(1) / np.maximum(P[:, tight].mean(1), 1e-9)
            v = Vv[s:s + 4000]
            bursts = Rr[s:s + 4000].sum(1)
            length = v.sum(1) / np.maximum(bursts, 1)
            ok[s:s + 4000] = (bursts >= 5) & (length < 7) & (band > 0.35) & (peak > 3) & (depth > 2.5) & (depth < np.where(band > 0.7, 16, 13)) & (loud > 12)
            q[s:s + 4000] = band
        for i in np.flatnonzero(ok):
            v = self.voiced[starts[i]:starts[i] + W]
            if np.median(self.semi[starts[i]:starts[i] + W][v]) <= 6 or self.gun[starts[i]:starts[i] + W].mean() > 0.6:
                ok[i] = False
        out = []
        for a, b in runs(ok, 2, 1):
            s, e = int(starts[a]), int(starts[b - 1] + W)
            out.append(self._ev("laughter", s, e, 0.3 + float(q[a:b].mean()) * 0.4 + (e - s) / FPS / 15, 0.45))
        return out

    def _impacts(self) -> list[dict]:
        out = []
        t = np.flatnonzero(self.impulse)
        if not len(t):
            return out
        g = np.split(t, np.flatnonzero(np.diff(t) > 0.6 * FPS) + 1)
        f = self.f
        for k in g:
            a, b = int(k[0]), int(k[-1]) + 8
            b = min(b, self.n)
            gaps = np.diff(k) / FPS
            low = float(f["low"][a:b].mean())
            loud = float(self.over[a:b].max())
            near = float(self.intensity[max(0, a - 150): min(self.n, b + 150)].max())
            if len(k) >= 5 and len(k) / ((b - a) / FPS) > 5:
                regular = gaps.std() / max(gaps.mean(), 1e-3) < 0.25
                if regular:
                    continue  # evenly spaced bursts are automatic gunfire
                if float(f["cent"][a:b].mean()) > 2200 and near > 0.25:
                    out.append(self._ev("keyboard_smash", a, b, 0.4 + near / 2, 0.35, count=len(k)))
            elif len(k) <= 3 and low > 0.25 and loud > 4 and near > 0.3 and self.gun[a] < 0.7:
                out.append(self._ev("desk_slam", a, b, 0.4 + near / 2, 0.35))
        return out

    # -- summaries --------------------------------------------------------------------
    def mean(self, arr: np.ndarray, a: float, b: float) -> float:
        s = arr[max(0, int(a * FPS)): max(1, int(b * FPS))]
        return float(s.mean()) if len(s) else 0.0

    def top(self, arr: np.ndarray, a: float, b: float, q: float = 95) -> float:
        s = arr[max(0, int(a * FPS)): max(1, int(b * FPS))]
        return float(np.percentile(s, q)) if len(s) else 0.0

    def quiet_point(self, t: float, lo: float, hi: float) -> float:
        """Quietest moment between lo and hi, preferring one close to t."""
        a, b = max(0, int(lo * FPS)), min(self.n, int(hi * FPS))
        if b - a < 5:
            return t
        lvl = smooth(np.maximum(self.f["db"], self.floor), 9)[a:b]
        cost = lvl + 2.0 * np.abs(np.arange(a, b) / FPS - t)
        return (a + int(cost.argmin())) / FPS

    def speech_ranges(self, pad: float = 0.6) -> list[tuple[float, float]]:
        v = smooth(self.voiced.astype(np.float32), 25) > 0.12
        r = runs(v, 8, int(1.5 * FPS))
        return [(max(0, a / FPS - pad), min(self.seconds, b / FPS + pad)) for a, b in r]
