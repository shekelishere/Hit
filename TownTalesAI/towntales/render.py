"""Turns stills into moving shots: depth parallax, drifting fog, weather, grain, captions.

Frames are composed on the CPU in parallel threads and streamed straight into
ffmpeg, so a render needs no temporary frame files.
"""
from __future__ import annotations

import re
import subprocess
import threading
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from . import config
from .depth import imread
from .subtitles import Captions

W, H, FPS = config.WIDTH, config.HEIGHT, config.FPS
Q = 4                    # fog, light and camera maps are computed at quarter size
MARGIN = 1.14            # the source picture is this much larger than the frame
FADE = 0.4               # seconds of crossfade between shots


@lru_cache(maxsize=1)
def ffmpeg() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def probe(path: Path) -> dict:
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", **config.popen_flags())
    d = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    v = re.search(r"Video: (\w+).*?, (\d{2,5})x(\d{2,5}).*?([\d.]+) fps", r.stderr)
    return {"duration": int(d[1]) * 3600 + int(d[2]) * 60 + float(d[3]) if d else 0,
            "codec": v[1] if v else None, "width": int(v[2]) if v else 0, "height": int(v[3]) if v else 0,
            "fps": float(v[4]) if v else 0, "has_audio": "Audio:" in r.stderr}


@lru_cache(maxsize=1)
def amf_works() -> bool:
    """AMD's hardware encoder, tried for real because listing it proves nothing."""
    r = subprocess.run([ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "color=black:s=1080x1920:r=30:d=0.3",
                        "-c:v", "h264_amf", "-f", "null", "-"], capture_output=True, **config.popen_flags())
    return r.returncode == 0


def encoder_args(encoder: str, quality: str) -> list[str]:
    if encoder in ("auto", "amf") and amf_works():
        qp = {"draft": 27, "high": 20, "max": 17}[quality]
        return ["-c:v", "h264_amf", "-quality", "quality", "-rc", "cqp", "-qp_i", str(qp), "-qp_p", str(qp + 2), "-profile:v", "high"]
    crf, preset = {"draft": (25, "veryfast"), "high": (19, "faster"), "max": (16, "medium")}[quality]
    return ["-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-profile:v", "high", "-level", "4.2"]


def _tile_noise(size: int, power: float, seed: int) -> np.ndarray:
    """Seamlessly repeating cloud texture, 0 to 1."""
    rng = np.random.default_rng(seed)
    f = np.hypot(*np.meshgrid(np.fft.fftfreq(size) * size, np.fft.fftfreq(size) * size))
    f[0, 0] = 1
    spec = np.fft.fft2(rng.standard_normal((size, size))) * f ** -power
    spec[0, 0] = 0
    n = np.real(np.fft.ifft2(spec))
    lo, hi = np.percentile(n, [2, 98])
    return np.clip((n - lo) / (hi - lo), 0, 1).astype(np.float32)


def _streaks(size: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = (rng.random((size, size)) > 0.9975).astype(np.float32) * rng.uniform(0.4, 1, (size, size)).astype(np.float32)
    k = np.zeros((31, 31), np.float32)
    cv2.line(k, (18, 0), (12, 30), 1, 1)
    n = cv2.filter2D(np.tile(n, (2, 2)), -1, k)[size // 2:size // 2 + size, size // 2:size // 2 + size]
    return np.clip(n, 0, 1)


@lru_cache(maxsize=1)
def _textures() -> dict:
    rng = np.random.default_rng(3)
    y, x = np.mgrid[0:H // Q, 0:W // Q].astype(np.float32)
    r = np.hypot((x / (W / Q) - 0.5) * 1.0, (y / (H / Q) - 0.48) * 1.15)
    return {
        "fog1": _tile_noise(512, 1.7, 11), "fog2": _tile_noise(512, 1.5, 12), "rain": _streaks(512, 13),
        "vignette": np.clip(1.08 - 0.95 * np.clip(r - 0.28, 0, None) ** 1.25, 0.25, 1).astype(np.float32),
        "low": (0.55 + 0.45 * (y / (H / Q)) ** 1.4).astype(np.float32),
        "grain": cv2.GaussianBlur(rng.standard_normal((H + 256, W + 256)).astype(np.float32), (0, 0), 0.7),
        "x": x * Q, "y": y * Q,
    }


def _sample(tex: np.ndarray, ox: float, oy: float, scale: float) -> np.ndarray:
    m = np.float32([[scale, 0, ox % tex.shape[1]], [0, scale, oy % tex.shape[0]]])
    return cv2.warpAffine(tex, m, (W // Q, H // Q), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_WRAP)


def _ease(t: float) -> float:
    return t * t * (3 - 2 * t) * 0.55 + t * 0.45  # moving from the first frame, settling gently


def camera(move: str, t: float, clock: float, amount: float) -> tuple[float, float, float, float, float, float]:
    """zoom, offset x/y in source pixels, and parallax x/y/z strength."""
    e = _ease(min(1, max(0, t)))
    c = e * 2 - 1
    zoom, ox, oy, px, py, pz = 1.02, 0.0, 0.0, 0.0, 0.0, 0.0
    if move == "push_in":
        zoom, pz = 1.0 + 0.13 * e, 0.07 * c
    elif move == "pull_out":
        zoom, pz = 1.13 - 0.13 * e, -0.07 * c
    elif move in ("pan_left", "pan_right"):
        s = -1 if move == "pan_left" else 1
        ox, px = s * 58 * c, s * 30 * c
    elif move in ("tilt_up", "tilt_down"):
        s = -1 if move == "tilt_up" else 1
        oy, py = s * 92 * c, s * 30 * c
    elif move == "orbit":
        zoom, px, pz = 1.04 + 0.05 * e, 46 * c, 0.03 * c
        ox = -18 * c
    shake = 3.2 if move == "handheld" else 1.0
    if move == "handheld":
        zoom, pz = 1.03 + 0.06 * e, 0.04 * c
    ox += shake * (2.1 * np.sin(clock * 1.3) + 1.2 * np.sin(clock * 2.9 + 1))
    oy += shake * (1.9 * np.sin(clock * 1.1 + 2) + 1.1 * np.sin(clock * 3.3))
    return 1 + (zoom - 1) * amount, ox * amount, oy * amount, px * amount, py * amount, pz * amount


class Shot:
    def __init__(self, scene: dict, image: Path, depth: Path, start: float, end: float, n: int):
        self.scene, self.image_path, self.depth_path = scene, image, depth
        self.start, self.end, self.n = start, end, n
        self.lock = threading.Lock()
        self.image = None

    def load(self) -> None:
        with self.lock:
            if self.image is not None:
                return
            img = imread(self.image_path)
            sw, sh = int(W * MARGIN), int(H * MARGIN)
            k = max(sw / img.shape[1], sh / img.shape[0])
            img = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_LANCZOS4)
            y, x = (img.shape[0] - sh) // 2, (img.shape[1] - sw) // 2
            img = img[y:y + sh, x:x + sw]
            img = cv2.addWeighted(img, 1.35, cv2.GaussianBlur(img, (0, 0), 2.2), -0.35, 0)
            d = imread(self.depth_path, cv2.IMREAD_UNCHANGED).astype(np.float32) / 65535
            d = cv2.resize(d, None, fx=img.shape[1] / d.shape[1] * 1.0, fy=img.shape[0] / d.shape[0], interpolation=cv2.INTER_LINEAR)
            a, b = (sh - H) // 2, (sw - W) // 2
            self.depth = cv2.resize(d[a:a + H, b:b + W], (W // Q, H // Q), interpolation=cv2.INTER_AREA)
            self.image = img

    def unload(self) -> None:
        with self.lock:
            self.image = self.depth = None


class Renderer:
    def __init__(self, shots: list[Shot], captions: Captions | None, seconds: float, fog: float, grain: float, motion: float):
        self.shots, self.captions, self.seconds = shots, captions, seconds
        self.fog, self.grain, self.motion = fog, grain, motion
        self.total = round(seconds * FPS)

    def _view(self, shot: Shot, t: float) -> np.ndarray:
        """One shot at absolute time t, as uint8 BGR, before light and weather."""
        shot.load()
        tx = _textures()
        span = shot.end - shot.start + FADE
        zoom, ox, oy, px, py, pz = camera(shot.scene["camera"], (t - shot.start + FADE / 2) / span, t + shot.n * 7, self.motion)
        if shot.n == 0 and t < 0.45:  # the opening frame lands with a fast pull
            zoom *= 1 + 0.10 * (1 - t / 0.45) ** 3
        z = zoom * (1 + pz * (shot.depth - 0.35))
        rel = shot.depth - 0.35
        mx = (tx["x"] - W / 2) / z + W * MARGIN / 2 + ox + px * rel
        my = (tx["y"] - H / 2) / z + H * MARGIN / 2 + oy + py * rel
        mx = cv2.resize(mx.astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
        my = cv2.resize(my.astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)
        return cv2.remap(shot.image, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)

    def _weather(self, shot: Shot, t: float) -> tuple[np.ndarray, np.ndarray]:
        """Quarter-size light multiplier and added light for a shot."""
        tx, kind = _textures(), shot.scene["atmosphere"]
        strength = {"heavy_fog": 0.85, "fog": 0.5, "rain": 0.28, "snow": 0.34, "dust": 0.2, "clear": 0.08}[kind] * self.fog
        n = _sample(tx["fog1"], 9 * t + shot.n * 90, 3 * t, 0.9) * 0.6 + _sample(tx["fog2"], -14 * t, 5 * t + shot.n * 50, 1.6) * 0.4
        far = 0.3 + 0.7 * (1 - shot.depth)
        a = np.clip(strength * far * tx["low"] * (0.15 + 1.25 * n), 0, 0.75)
        flicker = 1 + 0.018 * np.sin(t * 9.1 + shot.n) * np.sin(t * 2.3) + (0.02 if kind == "clear" else 0.01) * np.sin(t * 23.0)
        light = (1 - a) * tx["vignette"] * flicker
        glow = a * 92
        if kind == "rain":
            glow = glow + 46 * _sample(tx["rain"], t * 90, -t * 1500, 1.0) + 26 * _sample(tx["rain"], 200 + t * 60, -t * 1050, 1.7)
        elif kind in ("snow", "dust"):
            rng = np.random.default_rng(shot.n)
            count = 110 if kind == "snow" else 55
            bx, by, sp, sz = rng.random((4, count))
            drift = np.sin(t * (0.5 + sp) + bx * 20) * 10
            x = (bx * W / Q + drift + t * (6 if kind == "snow" else 3)) % (W / Q)
            y = (by * H / Q + t * (26 + 40 * sp if kind == "snow" else -5 - 6 * sp)) % (H / Q)
            layer = np.zeros((H // Q, W // Q), np.float32)
            for i in range(count):
                v = (150 if kind == "snow" else 70) * (0.4 + 0.6 * sz[i]) * (1 if kind == "snow" else 0.5 + 0.5 * np.sin(t * 1.7 + i))
                cv2.circle(layer, (int(x[i] * 8), int(y[i] * 8)), int((0.7 + 1.1 * sz[i]) * 8), float(max(0, v)), -1, cv2.LINE_AA, 3)
            glow = glow + cv2.GaussianBlur(layer, (0, 0), 0.9)
        return light.astype(np.float32), glow.astype(np.float32)

    def frame(self, i: int) -> np.ndarray:
        t = i / FPS
        k = next((n for n, s in enumerate(self.shots) if t < s.end), len(self.shots) - 1)
        shot = self.shots[k]
        img = self._view(shot, t)
        light, glow = self._weather(shot, t)
        last = len(self.shots) - 1
        into = t - shot.start
        if k > 0 and k != last and into < FADE:  # crossfade from the previous shot
            prev = self.shots[k - 1]
            a = 0.5 - 0.5 * np.cos(np.pi * into / FADE)
            img = cv2.addWeighted(img, a, self._view(prev, t), 1 - a, 0)
            pl, pg = self._weather(prev, t)
            light, glow = light * a + pl * (1 - a), glow * a + pg * (1 - a)
        gain = 1.0
        if k == last and k > 0 and into < 0.5:  # hard cut out of black for the twist
            gain = 0.0 if into < 0.09 else min(1.0, (into - 0.09) / 0.3)
        if self.seconds - t < 0.5:
            gain *= max(0.0, (self.seconds - t) / 0.5)
        light = cv2.resize(light * gain, (W, H), interpolation=cv2.INTER_LINEAR)
        glow = cv2.resize(glow * gain, (W, H), interpolation=cv2.INTER_LINEAR)
        if self.grain:
            rng = np.random.default_rng(i)
            gy, gx = rng.integers(0, 256, 2)
            glow = glow + _textures()["grain"][gy:gy + H, gx:gx + W] * (9 * self.grain * (0.3 + 0.7 * gain))
        f = img.astype(np.float32)
        f *= light[..., None]
        f += cv2.merge([glow * 1.06, glow, glow * 0.95])
        out = cv2.convertScaleAbs(np.maximum(f, 0, out=f))
        if self.captions:
            self.captions.draw(out, t)
        return out

    def run(self, audio: Path, out: Path, encoder: str, quality: str,
            report: Callable[[float, str], None], cancelled: Callable[[], bool], threads: int) -> None:
        cv2.setNumThreads(1)
        tmp = out.with_name(out.stem + ".part.mp4")
        cmd = [ffmpeg(), "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
               "-i", str(audio), "-map", "0:v", "-map", "1:a", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
               *encoder_args(encoder, quality), "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
               "-color_trc", "bt709", "-color_range", "tv", "-g", str(FPS * 2), "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
               "-t", f"{self.total / FPS:.3f}", "-movflags", "+faststart", str(tmp)]
        log = open(config.LOGS / "video-encoder.log", "w+b")
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=log, stderr=log, **config.popen_flags())
        pool, pending, nxt = ThreadPoolExecutor(threads), deque(), 0
        try:
            for i in range(self.total):
                while nxt < self.total and len(pending) < threads * 2:
                    pending.append(pool.submit(self.frame, nxt))
                    nxt += 1
                try:
                    proc.stdin.write(pending.popleft().result().data)
                except (BrokenPipeError, OSError):
                    break
                if i % 10 == 0:
                    if cancelled():
                        raise InterruptedError
                    report((i + 1) / self.total, f"Frame {i + 1} of {self.total}")
                    for s in self.shots:  # pictures already shown are dropped from memory
                        if s.end + FADE + 1 < i / FPS and s.image is not None:
                            s.unload()
            try:
                proc.stdin.close()
            except OSError:
                pass
            code = proc.wait(120)
            if code:
                log.seek(0)
                raise RuntimeError(f"Video encoding failed: {log.read().decode(errors='replace')[-300:]}")
            tmp.replace(out)
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            log.close()
            tmp.unlink(missing_ok=True)
