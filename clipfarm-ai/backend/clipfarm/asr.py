"""Hebrew speech recognition through whisper.cpp.

Two interchangeable backends run the same GGML model files (for example ivrit.ai's):
  whisper.cpp  its whisper-server program; the Vulkan build uses AMD, Intel or NVIDIA graphics cards
  python       pywhispercpp, CPU only
Both run in a separate process, so all model memory is released as soon as a chunk is finished.

whisper-server is used and not whisper-cli because the Windows command line program reads its arguments in the
system code page, which destroys Hebrew prompts and breaks model paths under a Hebrew user name.
"""
from __future__ import annotations

import io
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path
from typing import Callable

import httpx
import numpy as np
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


_starts: dict[str, bool] = {}
_said: dict[str, str] = {}


def server_path() -> str | None:
    """None when it is missing or cannot start, for example without a Vulkan driver. Then the processor is used."""
    try:
        path = tool("whisper-server")
    except MediaError:
        return None
    if path not in _starts:
        try:
            r = subprocess.run([path, "--help"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=60, **popen_kw())
            _starts[path], _said[path] = r.returncode == 0, r.stdout.decode("utf-8", "replace")
        except (OSError, subprocess.TimeoutExpired):
            _starts[path] = False
    return path if _starts[path] else None


def has_gpu(path: str) -> bool:
    """A Vulkan build is installed, and it did not say that this PC lacks a usable graphics device."""
    said = _said.get(path, "")
    return any("vulkan" in f.name.lower() for f in Path(path).parent.glob("*ggml*")) \
        and "No devices found" not in said and "Device type is CPU" not in said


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
    srv = server_path()
    if s.asr_engine in ("auto", "whisper.cpp") and srv:
        return {"ready": True, "engine": "whisper.cpp", "gpu": has_gpu(srv), "model": model}
    if s.asr_engine == "whisper.cpp":
        return {"ready": False, "reason": "whisper-server is missing from the tools folder or cannot start. Update the graphics driver and run Install.bat again."}
    if python_available():
        return {"ready": True, "engine": "python", "gpu": False, "model": model}
    return {"ready": False, "reason": "No speech recognition engine is installed. Run Install.bat again."}


def transcribe(wav: Path, s: Settings, cancel: threading.Event | None = None,
               progress: Callable[[float], None] | None = None) -> list[dict]:
    """Segments with start, end, text, prob and word timings, relative to the start of the file."""
    r = resolve(s)
    if not r["ready"]:
        raise AsrError(r["reason"])
    cancel = cancel or threading.Event()
    run = _with_server if r["engine"] == "whisper.cpp" else _with_worker
    return clean(run(r["model"], wav, s, cancel, progress or (lambda p: None)), s.asr_prompt)


def _stop(p: subprocess.Popen) -> None:
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(5)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def _why(log: Path) -> str:
    lines = [l for l in log.read_text("utf-8", "replace").splitlines() if l.strip()] if log.exists() else []
    return next((l for l in reversed(lines) if "error" in l.lower() or "failed" in l.lower()), lines[-1] if lines else "")


def pieces(x: np.ndarray, sr: int = 16000, lo: float = 20, hi: float = 29) -> list[tuple[int, int]]:
    """Cut into stretches that each fit one Whisper window, at the quietest quarter second available."""
    out, a, step = [], 0, sr // 20
    while len(x) - a > hi * sr:
        i, j = int(a + lo * sr), int(a + hi * sr)
        e = np.add.reduceat(x[i:j] ** 2, np.arange(0, j - i, step))
        k = int(np.argmin(np.convolve(e, np.ones(5), "valid"))) + 2
        out.append((a, i + k * step + step // 2))
        a = out[-1][1]
    if len(x) - a > sr // 10:
        out.append((a, len(x)))
    return out


def _with_server(model: str, wav: Path, s: Settings, cancel: threading.Event, progress: Callable[[float], None]) -> list[dict]:
    with wave.open(str(wav)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
    with socket.socket() as k:
        k.bind(("127.0.0.1", 0))
        port = k.getsockname()[1]
    m, log = Path(model), wav.with_suffix(".log")
    form = {"response_format": "verbose_json", "language": s.language, "temperature": "0.0", "suppress_nst": "true",
            "no_language_probabilities": "true", "max_len": "1000",  # its default of 60 cuts words in half
            "prompt": s.asr_prompt, "max_context": "128" if s.asr_prompt else "0"}
    out: list[dict] = []
    with open(log, "wb") as lf:
        # Started inside the model folder with a bare file name, so no folder name has to survive the code page.
        p = subprocess.Popen([server_path(), "-m", m.name, "--host", "127.0.0.1", "--port", str(port), "-t", str(s.asr_threads), "-l", s.language, "-sns"],
                             cwd=m.parent, stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **popen_kw())
        # A request blocks until its piece is done; ending the program is what makes Stop take effect at once.
        done = threading.Event()

        def watch():
            while not done.wait(0.1):
                if cancel.is_set():
                    _stop(p)
                    return
        threading.Thread(target=watch, daemon=True).start()
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=httpx.Timeout(900, connect=5)) as c:
                end = time.time() + 300
                while True:
                    if cancel.is_set():
                        raise Cancelled()
                    if p.poll() is not None or time.time() > end:
                        raise AsrError(f"The speech model could not be loaded. {_why(log)}".strip())
                    try:
                        if c.get("/health").status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(0.2)
                for a, b in pieces(x):
                    y = x[a:b]
                    if np.abs(y).max() > 0.002:
                        buf = io.BytesIO()
                        with wave.open(buf, "wb") as w:
                            w.setnchannels(1)
                            w.setsampwidth(2)
                            w.setframerate(16000)
                            w.writeframes((y * 32767).astype("<i2").tobytes())
                        r = c.post("/inference", data=form, files={"file": ("a.wav", buf.getvalue(), "audio/wav")})
                        if r.status_code != 200:
                            raise AsrError(f"Speech recognition answered with code {r.status_code}.")
                        out += parse(from_server(r.json()), a / 16000, (b - a) / 16000)
                    progress(b / len(x))
        except (httpx.HTTPError, ValueError) as e:
            if cancel.is_set():
                raise Cancelled() from e
            raise AsrError(f"Speech recognition stopped. {_why(log)}".strip()) from e
        finally:
            done.set()
            _stop(p)
    log.unlink(missing_ok=True)
    return out


def from_server(j: dict) -> dict:
    """whisper-server's answer in the shape the CPU worker writes."""
    ms = lambda v: int(round(v * 1000))
    return {"transcription": [{"text": g["text"], "offsets": {"from": ms(g["start"]), "to": ms(g["end"])},
                               "tokens": [{"text": w["word"], "p": w["probability"], "offsets": {"from": ms(w.get("start", g["start"])), "to": ms(w.get("end", g["end"]))}}
                                          for w in g.get("words") or []]} for g in j.get("segments", [])]}


def _with_worker(model: str, wav: Path, s: Settings, cancel: threading.Event, progress: Callable[[float], None]) -> list[dict]:
    js, log = wav.with_suffix(".json"), wav.with_suffix(".log")
    js.unlink(missing_ok=True)
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(Path(__file__).resolve().parents[1]), os.environ.get("PYTHONPATH", "")])}
    with open(log, "wb") as lf:
        p = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "clipfarm.asr_worker", model, str(wav), s.language, str(s.asr_threads), str(js), s.asr_prompt],
                             stdout=lf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env, **popen_kw())
        while p.poll() is None:
            if cancel.wait(0.1):
                _stop(p)
                raise Cancelled()
    if p.returncode != 0 or not js.exists():
        raise AsrError(f"Speech recognition stopped (code {p.returncode}). {_why(log)}".strip())
    raw = json.loads(js.read_text("utf-8", errors="replace"))
    js.unlink(missing_ok=True)
    log.unlink(missing_ok=True)
    return parse(raw)


def parse(j: dict, at: float = 0.0, limit: float = 1e9) -> list[dict]:
    """at: where this piece starts. limit: its length; Whisper pads to 30 seconds and may time words past the end."""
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
        t = lambda v: round(at + min(v, limit), 2)
        segs.append({"start": t(x["offsets"]["from"] / 1000), "end": t(x["offsets"]["to"] / 1000), "text": text,
                     "prob": round(sum(ps) / len(ps), 3) if ps else x.get("prob"),
                     "words": [{"w": w["w"], "s": t(w["s"]), "e": t(w["e"]), "p": round(sum(w["ps"]) / len(w["ps"]), 2)} for w in words]})
    return segs


# Whisper tends to invent these over silence or music.
GHOSTS = re.compile(r"^(תודה רבה( על הצפייה)?|תודה על הצפייה|כתוביות.*|תורגם על ידי.*|thanks for watching.*|subtitles by.*|you|\.+|♪.*)[.! ]*$", re.I)


def clean(segs: list[dict], prompt: str = "") -> list[dict]:
    """Drop empty segments, echoes of the prompt, known silence hallucinations with weak confidence, and runaway repetition loops."""
    out: list[dict] = []
    rep = 0
    for s in segs:
        t = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", s["text"]).strip().lstrip(",.;:!? ")
        if not re.search(r"\w", t):
            continue
        prob = s["prob"] if s["prob"] is not None else 0.6
        if GHOSTS.match(t) and prob < 0.75:
            continue
        if prompt and len(t) > 0.5 * len(prompt) and fuzz.partial_ratio(t, prompt) > 85:
            continue
        rep = rep + 1 if out and fuzz.ratio(out[-1]["text"], t) > 95 else 0
        if rep >= 3:  # people do repeat themselves; three identical lines are kept, a loop is not
            continue
        s["text"], s["prob"] = t, prob
        s["end"] = max(s["end"], s["start"] + 0.2)
        out.append(s)
    return out
