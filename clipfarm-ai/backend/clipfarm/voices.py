"""Who is speaking. Groups stretches of speech by voice, so loudness is judged against that person's own normal.

On a real stream the microphone is far louder than friends on voice chat. Measured against one shared average,
the streamer talking normally looks like shouting.
"""
from __future__ import annotations

from pathlib import Path
from typing import Callable

import numpy as np

from .audio import FPS, Analysis, runs
from .config import models_dir
from .media import SR

SAME = 0.28         # average cosine similarity at which two groups count as one person
CORE = 260          # units clustered exactly; the rest join the nearest group


def find_model() -> Path | None:
    return next((p for p in models_dir().rglob("*.onnx") if "speaker" in p.as_posix().lower() and "campplus" in p.name.lower()), None)


def units_from_words(segs: list[dict]) -> list[tuple[float, float]]:
    out: list[list[float]] = []
    for s in segs:
        ws = [(w["s"], w["e"]) for w in s.get("words") or [] if w["e"] > w["s"]] or [(s["start"], s["end"])]
        for a, b in ws:
            if out and a - out[-1][1] < 0.3 and b - out[-1][0] < 4:
                out[-1][1] = max(out[-1][1], b)
            else:
                out.append([a, b])
    return [(a, min(b, a + 8)) for a, b in out if b - a > 0.6]


def units_from_sound(a: Analysis) -> list[tuple[float, float]]:
    out = []
    for s, e in runs(a.voiced & (a.speechy > 0.15), int(0.6 * FPS), int(0.25 * FPS)):
        for k in range(s, e, int(4 * FPS)):
            if e - k > 0.6 * FPS:
                out.append((k / FPS, min(e, k + int(4 * FPS)) / FPS))
    return out


def cluster(E: np.ndarray, size: np.ndarray) -> np.ndarray:
    """Average-link clustering of the longest units; others join a group only when they resemble it."""
    core = np.sort(np.argsort(-size)[:CORE])
    M = E[core] @ E[core].T
    k = len(core)
    S, n, alive = M.copy(), np.ones(k), np.ones(k, bool)
    np.fill_diagonal(S, -9)
    own = [[i] for i in range(k)]
    while alive.sum() > 1:
        i, j = divmod(int(S.argmax()), k)
        if S[i, j] < SAME:
            break
        row = (S[i] * n[i] + S[j] * n[j]) / (n[i] + n[j])
        S[i], S[:, i] = row, row
        S[i, i] = -9
        S[j], S[:, j] = -9, -9
        n[i] += n[j]
        alive[j] = False
        own[i] += own[j]
    groups = [core[own[i]] for i in np.flatnonzero(alive)]
    C = np.stack([E[g].mean(0) for g in groups])
    sim = E @ C.T
    lab = sim.argmax(1)
    lab[sim.max(1) < SAME * 0.8] = -1
    return lab


def rank(size: np.ndarray, level: np.ndarray, lab: np.ndarray) -> int:
    """The streamer talks a lot and sits closest to the microphone."""
    ks = [k for k in np.unique(lab) if k >= 0]
    top = max(np.median(level[lab == k]) for k in ks if size[lab == k].sum() > 0.03 * size.sum() or k == max(ks, key=lambda q: size[lab == q].sum()))
    return max(ks, key=lambda k: size[lab == k].sum() * 2 ** (min(0, np.median(level[lab == k]) - top) / 6))


def own_shouts(E: np.ndarray, size: np.ndarray, level: np.ndarray, lab: np.ndarray) -> np.ndarray:
    """A shouting voice resembles its calm self less, so the streamer's outbursts tend to land in small groups of
    their own. Small groups as loud as the streamer's microphone that still lean towards that voice are theirs."""
    if (lab >= 0).sum() == 0:
        return lab
    me = rank(size, level, lab)
    mine, total = np.median(level[lab == me]), size[lab == me].sum()
    c = E[lab == me].mean(0)
    c /= np.linalg.norm(c)
    out = lab.copy()
    for k in np.unique(lab):
        m = lab == k
        if k == me:
            continue
        if k < 0:       # unplaced stretches one by one
            out[m & (level > mine - 4) & (E @ c > 0.15)] = me
        elif size[m].sum() < 0.15 * total and np.median(level[m]) > mine - 6:
            v = E[m].mean(0)
            if v @ c / np.linalg.norm(v) > 0.2:
                out[m] = me
    return out


def label(a: Analysis, units: list[tuple[float, float]], read: Callable[[float, float], np.ndarray], step: Callable[[float], None] = lambda p: None) -> dict | None:
    """Mark every frame with its speaker (0 is the streamer). None when voices cannot be told apart."""
    import sherpa_onnx as so
    model = find_model()
    if not model or len(units) < 8:
        return None
    ex = so.SpeakerEmbeddingExtractor(so.SpeakerEmbeddingExtractorConfig(model=str(model), num_threads=2))
    E, kept, level = [], [], []
    buf, b0, b1 = np.zeros(0, np.float32), 0.0, 0.0
    for i, (s, e) in enumerate(units):
        if e > b1 or s < b0:
            b0, b1 = s, s + 120
            buf = read(b0, 120)
            step(i / len(units))
        x = buf[int((s - b0) * SR): int((e - b0) * SR)]
        pk = float(np.abs(x).max()) if len(x) else 0
        if len(x) < 0.5 * SR or pk < 0.003:
            continue
        st = ex.create_stream()
        st.accept_waveform(SR, x / pk * 0.5)
        st.input_finished()
        v = np.array(ex.compute(st), np.float32)
        E.append(v / np.linalg.norm(v))
        kept.append((s, e))
        level.append(10 * np.log10(float(np.mean(x ** 2)) + 1e-9))
    if len(E) < 8:
        return None
    E_, size, level = np.stack(E), np.array([e - s for s, e in kept]), np.array(level)
    lab = cluster(E_, size)
    lab = own_shouts(E_, size, level, lab)
    people = []
    for k in range(lab.max() + 1):
        m = lab == k
        if m.any():
            people.append({"k": k, "seconds": float(size[m].sum()), "level": float(np.median(level[m]))})
    if not people:
        return None
    me = rank(size, level, lab)
    people.sort(key=lambda p: (p["k"] != me, -p["seconds"]))
    order = {p["k"]: i for i, p in enumerate(people)}
    who = np.full(a.n, -1, np.int16)
    for (s, e), k in zip(kept, lab):
        who[int(max(0, s - 0.15) * FPS): int((e + 0.15) * FPS)] = order.get(int(k), 999)
    a.set_voices(who)
    return {"people": [{"seconds": round(p["seconds"]), "level": round(p["level"], 1)} for p in people if p["seconds"] >= 5][:12]}
