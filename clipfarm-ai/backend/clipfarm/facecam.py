"""Optional facecam reading with OpenCV. Runs only on candidate moments, at 5 frames per second."""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from .config import Region
from .media import MediaError, Source, popen_kw, probe, tool

FPS = 5


def _grab(src: Source, start: float, dur: float, tmp: Path, crop: Region | None, width: int, fps: float = FPS) -> np.ndarray:
    v = probe(src.part_at(start).path)["video"]
    if not v:
        raise MediaError("This recording has no video.")
    W, H = v["width"], v["height"]
    vf = []
    if crop:
        cw, ch = max(16, int(W * min(crop.w, 1 - crop.x)) // 2 * 2), max(16, int(H * min(crop.h, 1 - crop.y)) // 2 * 2)
        vf.append(f"crop={cw}:{ch}:{int(W * crop.x)}:{int(H * crop.y)}")
        W, H = cw, ch
    h = max(2, round(width * H / W) // 2 * 2)
    vf += [f"fps={fps}", f"scale={width}:{h}", "format=gray"]
    args, ss = src.input_args(start, start + dur, tmp)
    try:
        p = subprocess.run([tool("ffmpeg"), "-v", "error", "-nostdin", "-ss", f"{ss:.3f}", *args, "-t", f"{dur:.3f}", "-an",
                            "-vf", ",".join(vf), "-f", "rawvideo", "pipe:1"], capture_output=True, stdin=subprocess.DEVNULL, timeout=300, **popen_kw())
    finally:
        src.cleanup(args)
    n = len(p.stdout) // (width * h)
    return np.frombuffer(p.stdout[: n * width * h], np.uint8).reshape(n, h, width)


class FaceReader:
    def __init__(self) -> None:
        import cv2
        self.cv2 = cv2
        d = cv2.data.haarcascades
        self.face = cv2.CascadeClassifier(d + "haarcascade_frontalface_default.xml")
        self.smile = cv2.CascadeClassifier(d + "haarcascade_smile.xml")

    def faces(self, img: np.ndarray, size: int = 40):
        return self.face.detectMultiScale(self.cv2.equalizeHist(img), 1.12, 6, minSize=(size, size))

    def locate(self, src: Source, tmp: Path) -> Region | None:
        """Look for a face that stays in the same corner across the recording."""
        hits = []
        for k in range(16):
            t = src.duration * (k + 0.5) / 16
            try:
                fr = _grab(src, t, 0.5, tmp, None, 960, 2)
            except (MediaError, subprocess.TimeoutExpired):
                continue
            if len(fr):
                h, w = fr[0].shape
                hits += [((x + fw / 2) / w, (y + fh / 2) / h, fw / w, fh / h) for x, y, fw, fh in self.faces(fr[0], 28)]
        if len(hits) < 4:
            return None
        a = np.array(hits)
        near = [(np.abs(a[:, :2] - p[:2]).max(1) < 0.06) for p in a]
        k = int(np.argmax([m.sum() for m in near]))
        if near[k].sum() < 5:
            return None
        cx, cy, fw, fh = np.median(a[near[k]], axis=0)
        x, y = max(0.0, cx - fw * 1.6), max(0.0, cy - fh * 1.4)
        return Region(x=x, y=y, w=min(1 - x, fw * 3.2), h=min(1 - y, fh * 3.2))

    def read(self, src: Source, start: float, end: float, reaction: float, region: Region, tmp: Path) -> dict | None:
        fr = _grab(src, start, end - start, tmp, region, 240)
        if len(fr) < FPS * 4:
            return None
        cv2 = self.cv2
        small = np.stack([cv2.GaussianBlur(f, (5, 5), 0) for f in fr]).astype(np.float32)
        mv = np.abs(np.diff(small, axis=0)).mean((1, 2))
        t = start + (np.arange(len(fr))) / FPS
        boxes, smiles = [], []
        for f in fr:
            b = self.faces(f)
            if len(b):
                x, y, w, h = max(b, key=lambda r: r[2] * r[3])
                boxes.append((x + w / 2, y + h / 2, w))
                smiles.append(len(self.smile.detectMultiScale(f[y + h // 2:y + h, x:x + w], 1.5, 22, minSize=(w // 4, h // 8))) > 0)
            else:
                boxes.append(None)
                smiles.append(False)
        pre = t < reaction - 1
        post = (t >= reaction - 1) & (t <= reaction + 10)
        if not pre.any() or not post.any():
            return None
        seen = np.array([b is not None for b in boxes])
        tags: list[str] = []
        score = 0.0
        base = np.median(mv[pre[1:]]) if pre[1:].any() else np.median(mv)
        peak = float(np.percentile(mv[post[1:]], 90)) if post[1:].any() else 0
        ratio = peak / max(base, 0.6)
        if ratio > 2.5:
            tags.append("sudden movement")
            score += min(45, 15 * (ratio - 1.5))
        if seen[pre].mean() > 0.6:
            gone = seen[post].mean() < 0.35
            ys = np.array([b[1] if b else np.nan for b in boxes])
            size = np.nanmedian([b[2] if b else np.nan for b in boxes])
            with np.errstate(all="ignore"):
                drop = np.nanmax(ys[post]) - np.nanmedian(ys[pre]) if seen[post].any() else 0
            if drop > 0.45 * size:
                tags.append("head dropping")
                score += 25
            if gone:
                still = np.median(mv[post[1:]]) < max(base * 0.6, 0.4)
                tags.append("left the frame" if still else "face hidden (hands, head down or turned away)")
                score += 30
        s0, s1 = np.array(smiles)[pre].mean(), np.array(smiles)[post].mean()
        if s1 > 0.35 and s1 > s0 + 0.25:
            tags.append("possible visible laughter")
            score += 30
        return {"score": min(100.0, score), "tags": tags, "face_seen": round(float(seen.mean()), 2)}
