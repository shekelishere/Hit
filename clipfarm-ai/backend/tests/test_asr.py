"""Speech engine glue. A stand-in whisper-server checks the protocol; the last test uses the real engine when installed."""
import os
import sys
import threading
from pathlib import Path

import numpy as np
import pytest

from clipfarm import asr
from clipfarm.config import Settings
from clipfarm.media import write_wav

FAKE = '''#!%s
import json, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
a = sys.argv
port = int(a[a.index("--port") + 1])
assert "/" not in a[a.index("-m") + 1]
open(a[a.index("-m") + 1])
class H(BaseHTTPRequestHandler):
    def log_message(self, *_): pass
    def do_GET(self): self.send_response(200); self.end_headers(); self.wfile.write(b"{}")
    def do_POST(self):
        b = self.rfile.read(int(self.headers["Content-Length"]))
        if b"SLOW" in b: time.sleep(60)
        ok = "כוס אמק".encode() in b
        j = {"segments": [{"text": " יא זין" if ok else " no prompt", "start": 1.0, "end": 40.0, "words": [
            {"word": " \\ufffd", "start": 1.0, "end": 1.2, "probability": .9}, {"word": "\\ufffd", "start": 1.2, "end": 1.4, "probability": .7},
            {"word": " זין", "start": 1.5, "end": 40.0, "probability": .8}]}]}
        out = json.dumps(j).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
HTTPServer(("127.0.0.1", port), H).serve_forever()
''' % sys.executable


@pytest.fixture
def fake(tmp_path, monkeypatch):
    if sys.platform == "win32":
        pytest.skip("the stand-in is a script")
    exe = tmp_path / "whisper-server"
    exe.write_text(FAKE, "utf-8")
    exe.chmod(0o755)
    d = tmp_path / "מודלים"      # a Hebrew folder name must not reach the program's arguments
    d.mkdir()
    (d / "ggml-ivrit.bin").write_bytes(b"x")
    monkeypatch.setattr(asr, "server_path", lambda: str(exe))
    return lambda **k: Settings(whisper_model=str(d / "ggml-ivrit.bin"), **k)


def noise(sec):
    return (np.random.default_rng(1).normal(0, .1, int(sec * 16000))).astype(np.float32)


def test_pieces_cut_at_pauses_and_cover_everything():
    x = noise(100)
    x[24 * 16000: int(24.5 * 16000)] = 0
    p = asr.pieces(x)
    assert p[0][0] == 0 and p[-1][1] == len(x) and all(a[1] == b[0] for a, b in zip(p, p[1:]))
    assert all((b - a) / 16000 <= 29.01 for a, b in p)
    assert 24 <= p[0][1] / 16000 <= 24.5


def test_server_protocol(fake, tmp_path):
    w = tmp_path / "a.wav"
    x = noise(40)
    x[22 * 16000: 23 * 16000] = 0
    write_wav(w, x)
    seen = []
    s = asr.transcribe(w, fake(), progress=seen.append)
    assert [g["text"] for g in s] == ["יא זין", "יא זין"]
    assert 22 <= s[0]["end"] <= 23 and s[1]["start"] > 23 and s[1]["end"] <= 40
    assert [q["w"] for q in s[0]["words"]] == ["יא", "זין"]
    assert seen[-1] == 1.0


def test_silence_is_not_sent(fake, tmp_path):
    w = tmp_path / "a.wav"
    write_wav(w, np.zeros(16000 * 5, np.float32))
    assert asr.transcribe(w, fake()) == []


def test_stop_takes_effect_during_a_piece(fake, tmp_path):
    import time
    w = tmp_path / "a.wav"
    write_wav(w, noise(5))
    c = threading.Event()
    threading.Timer(1.0, c.set).start()
    t = time.time()
    with pytest.raises(asr.Cancelled):
        asr.transcribe(w, fake(asr_prompt="SLOW"), c)
    assert time.time() - t < 6


def test_broken_model_gives_a_reason(fake, tmp_path):
    s = fake()
    Path(s.whisper_model).chmod(0)
    if os.access(s.whisper_model, os.R_OK):      # root ignores permissions
        Path(asr.server_path()).write_text("#!/bin/sh\necho 'error: failed to load model'\nexit 3\n")
    w = tmp_path / "a.wav"
    write_wav(w, noise(3))
    with pytest.raises(asr.AsrError, match="could not be loaded"):
        asr.transcribe(w, s)


def seg(t, p=.9, a=0.0):
    return {"start": a, "end": a + 1, "text": t, "prob": p, "words": []}


def test_clean():
    pr = Settings().asr_prompt
    got = asr.clean([seg("כוס אמא שלך"), seg(pr[4:]), seg("תודה רבה", .4), seg("[מוזיקה]"), seg("תודה רבה", .9), *[seg("לא") for _ in range(9)]], pr)
    assert [g["text"] for g in got] == ["כוס אמא שלך", "תודה רבה", "לא", "לא", "לא"]


@pytest.mark.skipif(not asr.resolve(Settings())["ready"], reason="no speech model installed")
def test_real_engine_on_silence_and_noise(tmp_path):
    w = tmp_path / "a.wav"
    write_wav(w, noise(6) * .02)
    from clipfarm.lexicon import Lexicon, words
    text = " ".join(g["text"] for g in asr.transcribe(w, Settings()))
    assert not [q for q in Lexicon.load(tmp_path / "none").find(words(text)) if q["group"] == "profanity"]


@pytest.mark.skipif(sys.platform == "win32", reason="the stand-in is a script")
@pytest.mark.parametrize("says,code,found,gpu", [
    ("ggml_vulkan: Found 1 Vulkan devices:\nggml_vulkan: 0 = AMD Radeon RX 6650 XT (AMD proprietary driver) | uma: 0", 0, True, True),
    ("ggml_vulkan: No devices found.", 0, True, False),
    ("ggml_vulkan: 0 = llvmpipe\nggml_vulkan: Warning: Device type is CPU. This is probably not the device you want.", 0, True, False),
    ("", 53, False, False)])
def test_graphics_card_detection(tmp_path, monkeypatch, says, code, found, gpu):
    d = tmp_path / "whisper"
    d.mkdir()
    (d / "ggml-vulkan.dll").write_bytes(b"")
    (d / "whisper-server").write_text(f"#!/bin/sh\ncat <<'X'\n{says}\nX\nexit {code}\n")
    (d / "whisper-server").chmod(0o755)
    monkeypatch.setenv("CLIPFARM_TOOLS", str(tmp_path))
    p = asr.server_path()
    assert bool(p) == found
    assert not p or asr.has_gpu(p) == gpu
