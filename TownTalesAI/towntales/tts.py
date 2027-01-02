"""Kokoro narration with exact word timings.

The timestamped Kokoro export also returns how long each phoneme lasts, so word
timings come from the voice model itself instead of a second speech recogniser.
"""
from __future__ import annotations

import json
import os
import re
import sys
import warnings
from functools import lru_cache
from pathlib import Path

import numpy as np

from . import config

RATE = 24000
FRAME = 600  # samples per duration unit

# Blends of Kokoro's own voices, weighted toward the low, steady ones.
VOICES = {
    "auto": {"label": "The Friend, light and lively", "mix": {"am_fenrir": 0.7, "af_bella": 0.3}, "manner": "am_fenrir", "british": False},
    "storyteller": {"label": "The Storyteller, low and even", "mix": {"am_puck": 0.6, "af_sky": 0.25, "am_liam": 0.15}, "british": False},
    "onyx_deep": {"label": "The Caretaker, deep and slow", "mix": {"am_onyx": 0.75, "bm_george": 0.25}, "british": False},
    "onyx": {"label": "The Night Host, low radio voice", "mix": {"am_onyx": 1.0}, "british": False},
    "george": {"label": "The Archivist, British and dry", "mix": {"bm_george": 0.7, "bm_lewis": 0.3}, "british": True},
    "fenrir": {"label": "The Stranger, rough edge", "mix": {"am_fenrir": 0.6, "am_onyx": 0.4}, "british": False},
    "michael": {"label": "The Neighbor, plain and close", "mix": {"am_michael": 0.8, "am_onyx": 0.2}, "british": False},
    "nicole": {"label": "The Whisperer, hushed woman", "mix": {"af_nicole": 1.0}, "british": False},
    "emma": {"label": "The Widow, British woman", "mix": {"bf_emma": 1.0}, "british": True},
}

# What each kind of character sounds like: blend, speed, semitones.
CAST = {
    "boy": ({"am_puck": 0.3, "af_sky": 0.7}, 1.05, 3.0),
    "girl": ({"af_sky": 0.6, "af_bella": 0.4}, 1.04, 3.5),
    "man": ({"am_eric": 0.6, "am_michael": 0.4}, 1.02, -0.5),
    "woman": ({"af_heart": 1.0}, 1.0, 0.0),
    "old_man": ({"bm_george": 0.5, "bm_daniel": 0.5}, 0.88, -2.0),
    "old_woman": ({"bf_emma": 0.5, "bf_isabella": 0.5}, 0.88, 0.5),
    "creature": ({"am_onyx": 0.6, "bm_fable": 0.4}, 0.92, -3.0),
}
VOICES |= {f"cast_{k}": {"label": "", "mix": m, "british": "b" in {n[0] for n in m}} for k, (m, _, _) in CAST.items()}


@lru_cache(maxsize=1)
def _vocab() -> dict[str, int]:
    return json.loads((Path(__file__).parent / "assets" / "kokoro_vocab.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _session():
    import onnxruntime as ort
    path = config.MODELS / "kokoro" / "model.onnx"
    if not path.exists():
        raise RuntimeError("The narrator voice is not downloaded yet. Open Settings and choose Download models.")
    o = ort.SessionOptions()
    o.intra_op_num_threads = max(2, (os.cpu_count() or 4))
    o.log_severity_level = 3
    return ort.InferenceSession(str(path), o, providers=["CPUExecutionProvider"])


@lru_cache(maxsize=2)
def _g2p(british: bool):
    folder = str(config.MODELS / "spacy")
    if folder not in sys.path:
        sys.path.insert(0, folder)
    warnings.filterwarnings("ignore", message=r".*\[W095\].*")
    from misaki import en, espeak
    return en.G2P(trf=False, british=british, fallback=espeak.EspeakFallback(british=british))


@lru_cache(maxsize=16)
def _style(voice: str) -> np.ndarray:
    """Half of a Kokoro style is the sound of the voice, half its melody and timing. "manner" takes the second from one voice."""
    load = lambda name: np.fromfile(config.MODELS / "kokoro" / "voices" / f"{name}.bin", dtype=np.float32).reshape(-1, 1, 256)  # noqa: E731
    out = None
    for name, w in VOICES[voice]["mix"].items():
        v = load(name)
        out = v * w if out is None else out + v * w
    if manner := VOICES[voice].get("manner"):
        out[:, :, 128:] = load(manner)[:, :, 128:]
    return out


def synthesize(text: str, voice: str, speed: float, pitch: float) -> tuple[np.ndarray, list[dict]]:
    """Returns mono float audio at 24 kHz and [{w, s, e}] in seconds."""
    _, tokens = _g2p(VOICES[voice]["british"])(text)
    vocab = _vocab()
    ids, owner = [0], [-1]  # owner maps each phoneme back to its token
    for i, t in enumerate(tokens):
        for ch in (t.phonemes or ""):
            if ch in vocab:
                ids.append(vocab[ch])
                owner.append(i)
        if t.whitespace and ids[-1] != vocab[" "]:
            ids.append(vocab[" "])
            owner.append(-1)
    ids.append(0)
    owner.append(-1)
    if len(ids) > 510:
        raise ValueError("This scene's text is too long to narrate in one breath. Split the scene in two.")
    if len(ids) < 4:
        raise ValueError(f'There is nothing to narrate in "{text}".')

    # A pitch drop is done by slowing playback, so ask Kokoro to talk faster first.
    ratio = 2 ** (pitch / 12)
    style = _style(voice)
    sess = _session()
    feeds = {"input_ids": np.array([ids], dtype=np.int64), "style": style[min(len(ids) - 2, len(style) - 1)].astype(np.float32),
             "speed": np.array([speed / ratio], dtype=np.float32)}
    wave, durations = sess.run(None, feeds)[:2]
    wave = np.asarray(wave, dtype=np.float32).reshape(-1)
    dur = np.asarray(durations).reshape(-1).astype(np.float64)
    unit = len(wave) / dur.sum()  # one duration step, in samples
    ends = np.cumsum(dur) * unit
    starts = ends - dur * unit

    spans: dict[int, list[float]] = {}
    for k, o in enumerate(owner):
        if o >= 0:
            spans.setdefault(o, [starts[k], ends[k]])[1] = ends[k]

    # Tokens without a space between them ("don" + "'t", "house" + ".") are one written word.
    words, cur, s, e = [], "", None, None
    for i, t in enumerate(tokens):
        cur += t.text
        spoken = i in spans and re.search(r"[A-Za-z0-9]", t.text)
        if spoken:
            s = spans[i][0] if s is None else s
            e = spans[i][1]
        if t.whitespace or i == len(tokens) - 1:
            if s is not None:
                words.append([cur, s, e])
            elif words and cur.strip():
                words[-1][0] += cur
            cur, s, e = "", None, None

    # Trim silence at both ends, keeping a short natural edge.
    loud = np.flatnonzero(np.abs(wave) > 0.008)
    a, b = (max(0, loud[0] - 480), min(len(wave), loud[-1] + 1920)) if len(loud) else (0, len(wave))
    wave = wave[a:b]
    if ratio != 1:
        from scipy.signal import resample_poly
        up, down = round(1000 / ratio), 1000
        wave = resample_poly(wave, up, down).astype(np.float32)
        scale = up / down
    else:
        scale = 1.0
    fade = min(len(wave), 240)
    wave[:fade] *= np.linspace(0, 1, fade)
    wave[-fade:] *= np.linspace(1, 0, fade)
    limit = len(wave) / RATE
    timed = [{"w": w, "s": round(float(np.clip((s0 - a) * scale / RATE, 0, limit)), 3),
              "e": round(float(np.clip((e0 - a) * scale / RATE, 0, limit)), 3)} for w, s0, e0 in words]
    return wave, timed
