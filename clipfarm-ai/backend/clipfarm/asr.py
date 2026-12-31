"""Hebrew speech recognition through whisper.cpp.

Two interchangeable backends run the same GGML model files (for example ivrit.ai's):
  whisper-cli  external program; the Vulkan build uses AMD, Intel or NVIDIA graphics cards
  python       pywhispercpp, CPU only
Both run in a separate process, so all model memory is released as soon as a chunk is finished.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable

from rapidfuzz import fuzz

from .config import Settings, models_dir
from .media import MediaError, popen_kw, tool


class AsrError(RuntimeError):
    pass


class Cancelled(RuntimeError):
    pass


PREFERRED = ["ivrit", "large-v3-turbo", "large-v3", "medium", "small", "base", "tiny"]


def list_models() -> list[dict]:
    out = []
    for p in models_dir().rglob("*.bin"):
        n = p.name.lower()
        if "vad" in n or "for-tests" in n:
            continue
        rank = next((i for i, k in enumerate(PREFERRED) if k in str(p.relative_to(models_dir())).lower()), 99)
        out.append({"path": str(p), "name": str(p.relative_to(models_dir())).replace("\\", "/"), "size": p.stat().st_size, "rank": rank})
    return sorted(out, key=lambda m: (m["rank"], -m["size"]))


def cli_path() -> str | None:
    try:
        return tool("whisper-cli")
    except MediaError:
        return None


_gpu: dict[str, bool] = {}


def cli_has_gpu(path: str) -> bool:
    """Vulkan builds ship ggml-vulkan next to the program."""
    if path not in _gpu:
        folder = Path(path).parent
        _gpu[path] = any("vulkan" in f.name.lower() for f in folder.glob("*ggml*"))
    return _gpu[path]


def python_available() -> bool:
    import importlib.util
    return importlib.util.find_spec("pywhispercpp") is not None


def resolve(s: Settings) -> dict:
    """What would be used right now, and if nothing can be, why."""
    if s.asr_engine == "off":
        return {"ready": False, "reason": "Speech recognition is turned off in Settings."}
    models = list_models()
    model = s.whisper_model or (models[0]["path"] if models else "")
    if not model or not os.path.exists(model):
        return {"ready": False, "reason": "No Whisper model is installed. Run Install.bat, or put a GGML .bin model in the models folder."}
    cli = cli_path()
    if s.asr_engine in ("auto", "whisper-cli") and cli:
        return {"ready": True, "engine": "whisper-cli", "gpu": cli_has_gpu(cli), "model": model}
    if s.asr_engine == "whisper-cli":
        return {"ready": False, "reason": "whisper-cli was not found in the tools folder. Run Install.bat again."}
    if python_available():
        return {"ready": True, "engine": "python", "gpu": False, "model": model}
    return {"ready": False, "reason": "No speech recognition engine is installed. Run Install.bat again."}


def _wait(p: subprocess.Popen, cancel: threading.Event | None, on_line: Callable[[str], None] | None = None) -> list[str]:
    tail: list[str] = []

    def pump():
        for raw in p.stdout:
            line = raw.decode("utf-8", "replace").rstrip()
            tail.append(line)
            del tail[:-40]
            if on_line:
                on_line(line)

    t = threading.Thread(target=pump, daemon=True)
    t.start()
    while p.poll() is None:
        if cancel is not None and cancel.is_set():
            p.terminate()
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
            raise Cancelled()
        time.sleep(0.1)
    t.join(3)
    return tail


def transcribe(wav: Path, s: Settings, cancel: threading.Event | None = None,
               progress: Callable[[float], None] | None = None) -> list[dict]:
    """Segments with start, end, text, prob and word timings, relative to the start of the file."""
    r = resolve(s)
    if not r["ready"]:
        raise AsrError(r["reason"])
    out = wav.with_suffix("")
    js = Path(str(out) + ".json")
    js.unlink(missing_ok=True)
    if r["engine"] == "whisper-cli":
        cmd = [cli_path(), "-m", r["model"], "-f", str(wav), "-l", s.language, "-t", str(s.asr_threads),
               "-ojf", "-of", str(out), "-pp", "-sns"]
        # Without carried-over context a hallucination cannot repeat itself through the whole chunk.
        cmd += ["--prompt", s.asr_prompt] if s.asr_prompt else ["-mc", "0"]
    else:
        cmd = [sys.executable, "-X", "utf8", "-m", "clipfarm.asr_worker", r["model"], str(wav), s.language, str(s.asr_threads), str(js), s.asr_prompt]

    def line(l: str) -> None:
        m = re.search(r"progress\s*=\s*(\d+)%", l)
        if m and progress:
            progress(int(m[1]) / 100)

    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(Path(__file__).resolve().parents[1]), os.environ.get("PYTHONPATH", "")])}
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, **popen_kw())
    tail = _wait(p, cancel, line)
    if p.returncode != 0 or not js.exists():
        why = next((l for l in reversed(tail) if "error" in l.lower() or "failed" in l.lower()), tail[-1] if tail else "")
        raise AsrError(f"Speech recognition stopped (code {p.returncode}). {why}".strip())
    raw = json.loads(js.read_text("utf-8", errors="replace"))
    js.unlink(missing_ok=True)
    return clean(parse(raw))


def parse(j: dict) -> list[dict]:
    segs = []
    for x in j.get("transcription", []):
        text = x.get("text", "").strip()
        words: list[dict] = []
        for tk in x.get("tokens", []):
            tx = tk.get("text", "")
            if tx.startswith("[_") or tx.startswith("<|") or not tx:
                continue
            o = tk.get("offsets", {})
            a, b, p = o.get("from", 0) / 1000, o.get("to", 0) / 1000, tk.get("p", 0)
            if words and not tx.startswith(" "):
                w = words[-1]
                w["w"] += tx
                w["e"] = max(w["e"], b)
                w["ps"].append(p)
            else:
                words.append({"w": tx.strip(), "s": a, "e": b, "ps": [p]})
        # A token can hold half of a UTF-8 letter; rebuild the words from the segment text when that happens.
        plain = text.split()
        if len(words) == len(plain):
            for w, t in zip(words, plain):
                w["w"] = t
        elif any("\ufffd" in w["w"] for w in words):
            words = []
        ps = [p for w in words for p in w["ps"]]
        segs.append({"start": x["offsets"]["from"] / 1000, "end": x["offsets"]["to"] / 1000, "text": text,
                     "prob": round(sum(ps) / len(ps), 3) if ps else x.get("prob"),
                     "words": [{"w": w["w"], "s": round(w["s"], 2), "e": round(w["e"], 2), "p": round(sum(w["ps"]) / len(w["ps"]), 2)} for w in words]})
    return segs


# Whisper tends to invent these over silence or music.
GHOSTS = re.compile(r"^(תודה רבה( על הצפייה)?|תודה על הצפייה|כתוביות.*|תורגם על ידי.*|thanks for watching.*|subtitles by.*|you|\.+|♪.*)[.! ]*$", re.I)


def clean(segs: list[dict]) -> list[dict]:
    """Drop empty segments, known silence hallucinations with weak confidence, and runaway repetition loops."""
    out: list[dict] = []
    rep = 0
    for s in segs:
        t = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", s["text"]).strip()
        if not re.search(r"\w", t):
            continue
        prob = s["prob"] if s["prob"] is not None else 0.6
        if GHOSTS.match(t) and prob < 0.75:
            continue
        rep = rep + 1 if out and fuzz.ratio(out[-1]["text"], t) > 95 else 0
        if rep >= 3:  # people do repeat themselves; three identical lines are kept, a loop is not
            continue
        s["text"], s["prob"] = t, prob
        s["end"] = max(s["end"], s["start"] + 0.2)
        out.append(s)
    return out
