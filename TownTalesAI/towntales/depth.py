"""Depth maps (near = 1, far = 0) used for parallax and for fog that sits behind people."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from . import config


def imread(path: Path, flags=cv2.IMREAD_COLOR) -> np.ndarray:
    # cv2.imread cannot open non-ASCII Windows paths such as C:\Users\Zoë.
    img = cv2.imdecode(np.fromfile(path, np.uint8), flags)
    if img is None:
        raise RuntimeError(f"Could not read the image {path.name}.")
    return img


def imwrite(path: Path, img: np.ndarray, params=()) -> None:
    ok, buf = cv2.imencode(path.suffix, img, list(params))
    if not ok:
        raise RuntimeError(f"Could not write {path.name}.")
    buf.tofile(path)


@lru_cache(maxsize=1)
def _session():
    import onnxruntime as ort
    path = config.MODELS / "depth" / "model.onnx"
    if not path.exists():
        raise RuntimeError("The depth model is not downloaded yet. Open Settings and choose Download models.")
    o = ort.SessionOptions()
    o.intra_op_num_threads = max(2, (os.cpu_count() or 4))
    o.log_severity_level = 3
    return ort.InferenceSession(str(path), o, providers=["CPUExecutionProvider"])


def estimate(image: Path, out: Path) -> None:
    img = cv2.cvtColor(imread(image), cv2.COLOR_BGR2RGB)
    h, w = img.shape[:2]
    k = 518 / min(h, w) * 0.76  # short side near 392 keeps the CPU pass around a second
    nw, nh = (max(14, round(v * k / 14) * 14) for v in (w, h))
    x = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
    s = _session()
    d = np.asarray(s.run(None, {s.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0]).squeeze()
    lo, hi = np.percentile(d, [1, 99])
    d = np.clip((d - lo) / (hi - lo + 1e-6), 0, 1).astype(np.float32)
    # Grow near objects slightly, then soften, so parallax stretches background and never cuts a face.
    d = cv2.dilate(d, np.ones((7, 7), np.uint8))
    d = cv2.GaussianBlur(d, (0, 0), 5)
    imwrite(out, (d * 65535).astype(np.uint16))
