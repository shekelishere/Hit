"""Scene images through stable-diffusion.cpp, with reference pictures for consistency.

Before any scene is drawn, each person gets a portrait and the town gets an
establishing shot. Those pictures are fed back into FLUX.2 klein as references
for every scene that needs them, which holds faces, clothes and streets steady
far better than repeating a description.
"""
from __future__ import annotations

import queue
import re
import subprocess
import threading
from pathlib import Path
from typing import Callable

from . import config, engines, models

STYLE = ("Cinematic 35mm film still from a slow-burn psychological horror movie, photorealistic, natural skin and "
         "fabric texture, motivated low-key light, deep shadows, thin haze in the air, muted color, subtle film grain, "
         "shallow depth of field, vertical composition")
STEPS = 4


def _used_refs(scene: dict, bible: dict) -> list[dict]:
    return [p for p in bible["people"] if p["id"] in scene["people"]]


def scene_prompt(scene: dict, bible: dict) -> str:
    people = _used_refs(scene, bible)
    parts = [scene["visual"].rstrip(".") + "."]
    for n, p in enumerate(people, 1):
        parts.append(f"{p['id']} is the same person as in reference image {n}: {p['look'].rstrip('.')}.")
    parts.append(f"The place matches reference image {len(people) + 1}: {bible['setting'].rstrip('.')}.")
    parts.append(f"Colors and light: {bible['palette'].rstrip('.')}. {STYLE}. No text, no lettering, no captions, no watermark.")
    return " ".join(parts)


def person_prompt(person: dict, bible: dict) -> str:
    return (f"Portrait of one person, waist up, facing the camera with a neutral face, plain dark wall behind: {person['look'].rstrip('.')}. "
            f"Colors and light: {bible['palette'].rstrip('.')}. {STYLE}. No text.")


def place_prompt(bible: dict) -> str:
    return (f"Empty establishing shot with no people: {bible['setting'].rstrip('.')}. "
            f"Colors and light: {bible['palette'].rstrip('.')}. {STYLE}. No text, no lettering.")


def generate(prompt: str, size: tuple[int, int], seed: int, refs: list[Path], out: Path,
             report: Callable[[float, str], None], cancelled: Callable[[], bool]) -> None:
    exe = engines.require("sd")
    need = [models.BY_KEY[k] for k in ("image", "image_text", "image_vae")]
    for f in need:
        if not f.present():
            raise RuntimeError(f"{f.label} is not downloaded yet. Open Settings and choose Download models.")
    tmp = out.with_name(out.stem + ".new.png")
    tmp.unlink(missing_ok=True)
    cmd = [str(exe), "--diffusion-model", str(need[0].path), "--llm", str(need[1].path), "--vae", str(need[2].path),
           "-p", prompt, "--cfg-scale", "1.0", "--steps", str(STEPS), "-W", str(size[0]), "-H", str(size[1]),
           "-s", str(seed % 2**31), "--attn-type", "off,diffusion=flash", "-o", str(tmp)]
    if engines.has_gpu():
        # 8 GB card that also drives the desktop: leave it 1 GB and decode in tiles.
        cmd += ["--max-vram", "-1", "--vae-tiling"]
    for r in refs:
        cmd += ["-r", str(r)]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=exe.parent, **config.popen_flags())
    lines: queue.Queue = queue.Queue()

    def pump():
        buf = b""
        while chunk := proc.stdout.read1(4096):
            *done, buf = re.split(rb"[\r\n]", buf + chunk)
            for d in done:
                lines.put(d.decode("utf-8", "replace"))
        lines.put(buf.decode("utf-8", "replace"))
        lines.put(None)

    threading.Thread(target=pump, daemon=True).start()
    tail: list[str] = []
    try:
        report(0.02, "Loading the image model")
        while True:
            if cancelled():
                raise InterruptedError
            try:
                line = lines.get(timeout=0.5)
            except queue.Empty:
                continue
            if line is None:
                break
            if line.strip():
                tail = (tail + [line.strip()])[-12:]
            m = re.search(r"\|\s*(\d+)/(\d+)\s*-", line)  # the engine's own step counter
            if m and int(m[2]) == STEPS:
                report(0.15 + 0.7 * int(m[1]) / STEPS, f"Step {m[1]} of {STEPS}")
        proc.wait()
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    (config.LOGS / "image-engine.log").write_text("\n".join(tail), encoding="utf-8")
    if proc.returncode or not tmp.exists():
        text = " ".join(tail)
        if re.search(r"out of (device )?memory|ErrorOutOfDeviceMemory|failed to allocate", text, re.I):
            raise RuntimeError("The graphics card ran out of memory. Close games or other GPU apps, or set Image size to Draft in Settings, then retry.")
        raise RuntimeError(f"The image engine stopped (code {proc.returncode}): {' '.join(tail[-3:])[:300]}")
    tmp.replace(out)
