"""Draws the animated 3D scenes.

The stage itself is a web page (frontend/src/stage). It runs unseen in Microsoft
Edge, which every Windows 11 PC has, so the graphics card does the drawing and
nothing needs to be installed. Finished frames come back over a private local
port and go straight into ffmpeg.
"""
from __future__ import annotations

import json
import logging
import mimetypes
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable
from urllib.parse import parse_qs, urlparse

from . import config, render

W, H, FPS = config.WIDTH, config.HEIGHT, config.FPS
QUIET = 75     # seconds without the next picture before its page counts as stuck and is opened again
TRIES = 4      # times one page may be opened in a row without a single new picture


def browser() -> str | None:
    """Edge on Windows, otherwise any Chromium. TOWNTALES_BROWSER overrides."""
    if p := os.environ.get("TOWNTALES_BROWSER"):
        return p if Path(p).exists() else None
    if config.IS_WINDOWS:
        roots = [os.environ.get(k) for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
        for tail in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe"):
            for root in filter(None, roots):
                if (Path(root) / tail).exists():
                    return str(Path(root) / tail)
        return None
    for name in ("microsoft-edge", "google-chrome", "chromium", "chromium-browser"):
        if p := shutil.which(name):
            return p
    return "/opt/pw-browsers/chromium" if Path("/opt/pw-browsers/chromium").exists() else None


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        """The browser drops its connections when it is closed at the end, which is not worth a traceback."""
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)

    def __init__(self, job: dict, stills: dict[str, Path], lanes: int):
        super().__init__(("127.0.0.1", 0), _Handler)
        self.key, self.job, self.stills, self.lanes = secrets.token_urlsafe(18), job, stills, lanes
        self.frames: dict[int, bytes] = {}
        self.cond, self.next, self.saved = threading.Condition(), 0, set()
        self.tags: dict[int, str] = {}     # the page now drawing each lane; anything an older one sends is refused
        self.errors: dict[int, str] = {}
        self.gpu = None
        self.closing = False


class _Handler(BaseHTTPRequestHandler):
    server: _Server
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def reply(self, body: bytes = b"ok", kind: str = "text/plain", code: int = 200):
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        s, u = self.server, urlparse(self.path)
        if u.path == f"/render/{s.key}/job":
            lane = int(parse_qs(u.query).get("lane", ["0"])[0])
            with s.cond:  # a page that was opened again carries on where the last one stopped
                start = s.next + (lane - s.next) % s.lanes
                while start in s.frames:
                    start += s.lanes
                job = {**s.job, "from": start, "step": s.lanes}
                job["stills"] = [x for i, x in enumerate(s.job["stills"]) if i % s.lanes == lane and x["name"] not in s.saved]
            return self.reply(json.dumps(job).encode(), "application/json")
        file = (config.FRONTEND / u.path.lstrip("/")).resolve()
        if config.FRONTEND.resolve() in file.parents and file.is_file():
            kind = "text/javascript" if file.suffix == ".js" else mimetypes.guess_type(file.name)[0] or "application/octet-stream"
            return self.reply(file.read_bytes(), kind)
        self.reply(b"not found", code=404)

    def do_POST(self):
        s, u = self.server, urlparse(self.path)
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if not u.path.startswith(f"/render/{s.key}/"):
            return self.reply(b"not found", code=404)
        (tag, what), q = u.path.split("/")[-2:], parse_qs(u.query)
        with s.cond:
            if tag not in s.tags.values():
                return self.reply(b"replaced", code=410)
            if what == "frame":
                n = int(q["n"][0])
                # A fast lane waits here, so unfinished frames never pile up in memory.
                while n > s.next + 48 and not s.closing:
                    s.cond.wait(1)
                if n >= s.next:
                    s.frames[n] = body
            elif what == "still" and q["name"][0] in s.stills:
                s.stills[q["name"][0]].write_bytes(body)
                s.saved.add(q["name"][0])
            elif what == "hello":
                s.gpu = body.decode(errors="replace")
            elif what == "error":
                s.errors[int(tag.split("-")[0])] = body.decode(errors="replace")[:600]
            s.cond.notify_all()
        self.reply()


def _launch(exe: str, url: str, profile: str) -> subprocess.Popen:
    args = [exe, "--headless=new", f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check", "--disable-extensions",
            "--disable-background-timer-throttling", "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows",
            "--disable-sync", "--disable-component-update", "--disable-background-networking", "--mute-audio", "--force-device-scale-factor=1",
            "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader", "--force_high_performance_gpu", "--remote-debugging-port=0", "--proxy-server=direct://"]
    if not config.IS_WINDOWS and hasattr(os, "geteuid") and os.geteuid() == 0:
        args.append("--no-sandbox")
    return subprocess.Popen([*args, url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **config.popen_flags())


def _close(p: subprocess.Popen) -> None:
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(8)
        except subprocess.TimeoutExpired:
            p.kill()


def run(script: dict, stills: dict[str, tuple[float, Path]], report: Callable[[float, str], None], cancelled: Callable[[], bool],
        audio: Path | None = None, out: Path | None = None, encoder: str = "auto", quality: str = "high",
        size: tuple[int, int] = (W, H), lanes: int | None = None) -> str:
    """Draws stills, and with `out` the whole film. Returns the name of the graphics card used."""
    exe = browser()
    if not exe:
        raise RuntimeError("Microsoft Edge was not found. The animated scenes are drawn with it. Install it from microsoft.com/edge and try again.")
    if not (config.FRONTEND / "stage.html").exists():
        raise RuntimeError("The stage files are missing. Download TownTales AI again.")
    total = round(script["seconds"] * FPS) if out else 0
    lanes = lanes or (2 if out else 1)
    job = {"script": script, "width": size[0], "height": size[1], "fps": FPS, "quality": quality, "to": total,
           "stills": [{"name": n, "time": t} for n, (t, _) in stills.items()]}
    srv = _Server(job, {n: p for n, (_, p) in stills.items()}, lanes)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    profiles, pages, proc, log = [], [], None, None
    tmp = out.with_name(out.stem + ".part.mp4") if out else None
    try:
        opened = [0] * lanes

        def open_page(lane: int) -> None:
            opened[lane] += 1
            with srv.cond:
                srv.tags[lane] = f"{lane}-{len(profiles)}"
                srv.errors.pop(lane, None)
            profiles.append(tempfile.mkdtemp(prefix="towntales-stage-"))
            page = _launch(exe, f"http://127.0.0.1:{srv.server_port}/stage.html?key={srv.key}&lane={lane}&tag={srv.tags[lane]}", profiles[-1])
            if lane < len(pages):
                _close(pages[lane])
                pages[lane] = page
            else:
                pages.append(page)

        for lane in range(lanes):
            open_page(lane)
        if out:
            log = open(config.LOGS / "video-encoder.log", "w+b")
            proc = subprocess.Popen([render.ffmpeg(), "-y", "-v", "error", "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", str(FPS), "-i", "-",
                                     "-i", str(audio), "-map", "0:v", "-map", "1:a",
                                     "-vf", f"scale={W}:{H}:flags=lanczos:in_range=pc:in_color_matrix=bt601:out_range=tv:out_color_matrix=bt709,format=yuv420p",
                                     *render.encoder_args(encoder, quality), "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
                                     "-color_trc", "bt709", "-color_range", "tv", "-g", str(FPS * 2), "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                                     "-t", f"{total / FPS:.3f}", "-movflags", "+faststart", str(tmp)],
                                    stdin=subprocess.PIPE, stdout=log, stderr=log, **config.popen_flags())
        def wait_for(ready: Callable[[], bool], lane: int) -> None:
            since = time.monotonic()
            while True:
                with srv.cond:
                    if ready():
                        opened[lane] = 1
                        return
                    srv.cond.wait(0.5)
                    if ready():
                        continue
                    error = srv.errors.get(lane)
                if cancelled():
                    raise InterruptedError
                if error or time.monotonic() - since > QUIET:
                    if opened[lane] >= TRIES:
                        raise RuntimeError(f"The 3D stage stopped: {error}" if error else "The 3D stage stopped answering. Update your graphics driver, then try again.")
                    logging.warning("stage page %s %s, opening it again", lane, f"failed ({error})" if error else "went quiet")
                    open_page(lane)
                    since = time.monotonic()
        parts = len(stills) + total
        for i in range(len(stills)):
            wait_for(lambda: job["stills"][i]["name"] in srv.saved, i % lanes)
            report((i + 1) / parts, f"Setting the stage, scene {i + 1} of {len(stills)}")
        began = time.monotonic()
        for n in range(total):
            wait_for(lambda: n in srv.frames, n % lanes)
            with srv.cond:
                data, srv.next = srv.frames.pop(n), n + 1
                srv.cond.notify_all()
            try:
                proc.stdin.write(data)
            except OSError:
                break
            if n % 6 == 0:
                left = (time.monotonic() - began) / (n + 1) * (total - n - 1)
                note = f", about {left / 60:.0f} min left" if n > 60 and left > 90 else ""
                report((len(stills) + n + 1) / parts, f"Frame {n + 1} of {total}{note}")
        if out:
            try:
                proc.stdin.close()
            except OSError:
                pass
            if proc.wait(180):
                log.seek(0)
                raise RuntimeError(f"Video encoding failed: {log.read().decode(errors='replace')[-300:]}")
            tmp.replace(out)
        logging.info("stage drawn by %s", srv.gpu)
        return srv.gpu or "unknown"
    finally:
        with srv.cond:
            srv.closing = True
            srv.cond.notify_all()
        for p in [*pages, *([proc] if proc else [])]:
            _close(p)
        srv.shutdown()
        srv.server_close()
        if log:
            log.close()
        if tmp:
            tmp.unlink(missing_ok=True)
        for d in profiles:
            shutil.rmtree(d, ignore_errors=True)


def test() -> str:
    """Draws one small picture to prove the stage works here. Returns the name of the graphics card."""
    with tempfile.TemporaryDirectory() as d:
        shot = {"id": "test", "text": "", "speaker": "Narrator", "place": "street", "time": "day", "weather": "none", "cast": [], "feature": "none", "camera": "wide", "effect": "none",
                "start": 0, "end": 1}
        script = {"people": [], "shots": [shot], "words": [], "seconds": 1, "seed": 1, "subtitles": {"on": False, "size": 80, "y": 0.5, "color": "#ffffff"}}
        out = Path(d) / "test.jpg"
        name = run(script, {"test": (0.5, out)}, lambda f, m: None, lambda: False, size=(270, 480), quality="draft")
        if not out.exists():
            raise RuntimeError("no picture came back")
        return name
