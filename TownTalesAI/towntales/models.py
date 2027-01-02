"""Model and engine downloads: disk check first, resumable, checksum verified.

Command line:
    python -m towntales.models status
    python -m towntales.models install [--story-model qwen3-4b]
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

import httpx

from . import config

HF = "https://huggingface.co"
SAFETY_MARGIN = 5 * 1024**3  # left free for Windows, renders and temp files


@dataclass(frozen=True)
class ModelFile:
    key: str
    label: str
    repo: str
    remote: str
    local: str
    size: int
    license: str
    group: str  # "core", "stills", or the story model id it belongs to

    @property
    def path(self) -> Path:
        return config.MODELS / self.local

    @property
    def url(self) -> str:
        return f"{HF}/{self.repo}/resolve/main/{self.remote}"

    def present(self) -> bool:
        # The download only gets its final name after size and hash checks.
        return self.path.is_file() and self.path.stat().st_size > 0


KOKORO = "onnx-community/Kokoro-82M-v1.0-ONNX-timestamped"
VOICE_FILES = ["am_onyx", "am_michael", "am_fenrir", "bm_george", "bm_lewis", "bm_daniel", "af_nicole", "bf_emma",
               "am_puck", "am_liam", "am_eric", "af_heart", "af_bella", "af_sky", "bf_isabella", "bm_fable"]

FILES: list[ModelFile] = [
    ModelFile("image", "Image model (FLUX.2 klein 4B)", "unsloth/FLUX.2-klein-4B-GGUF",
              "flux-2-klein-4b-Q4_K_M.gguf", "flux-2-klein-4b-Q4_K_M.gguf", 2_604_300_000, "Apache-2.0", "stills"),
    ModelFile("image_text", "Image prompt reader (Qwen3 4B)", "unsloth/Qwen3-4B-GGUF",
              "Qwen3-4B-Q4_K_M.gguf", "Qwen3-4B-Q4_K_M.gguf", 2_497_300_000, "Apache-2.0", "qwen3-4b"),
    ModelFile("image_vae", "Image decoder (FLUX.2 VAE)", "Comfy-Org/Flux-2-Klein-4B",
              "split_files/vae/flux2-vae.safetensors", "flux2-vae.safetensors", 336_211_292, "Apache-2.0", "stills"),
    ModelFile("tts", "Narrator (Kokoro 82M)", KOKORO, "onnx/model.onnx", "kokoro/model.onnx",
              325_500_000, "Apache-2.0", "core"),
    *[ModelFile(f"voice_{v}", f"Voice {v}", KOKORO, f"voices/{v}.bin", f"kokoro/voices/{v}.bin",
                522_240, "Apache-2.0", "core") for v in VOICE_FILES],
    ModelFile("g2p", "Pronunciation tagger (spaCy English)", "spacy/en_core_web_sm",
              "en_core_web_sm-any-py3-none-any.whl", "en_core_web_sm.whl", 12_800_000, "MIT", "core"),
    ModelFile("depth", "Depth for camera parallax (Depth Anything V2 Small)", "onnx-community/depth-anything-v2-small",
              "onnx/model.onnx", "depth/model.onnx", 99_100_000, "Apache-2.0", "stills"),
    ModelFile("story", "Story writer (Qwen3.5 9B)", "unsloth/Qwen3.5-9B-GGUF",
              "Qwen3.5-9B-Q4_K_M.gguf", "Qwen3.5-9B-Q4_K_M.gguf", 5_680_522_464, "Apache-2.0", "qwen3.5-9b"),
]
BY_KEY = {f.key: f for f in FILES}

STORY_MODELS = {
    "qwen3.5-9b": {"label": "Qwen3.5 9B, better stories (5.7 GB)", "file": "story"},
    "qwen3-4b": {"label": "Qwen3 4B, smaller and quicker (2.5 GB)", "file": "image_text"},
}


class DownloadError(RuntimeError):
    pass


def wants_stills() -> bool:
    from . import db
    return db.get_settings()["image_style"] != "stage"


def wanted(story_model: str, stills: bool | None = None) -> list[ModelFile]:
    """The animated stage needs no picture models, so those are only fetched for the still-picture styles."""
    groups = {"core", story_model} | ({"stills", "qwen3-4b"} if (wants_stills() if stills is None else stills) else set())
    return [f for f in FILES if f.group in groups]


def missing(story_model: str, stills: bool | None = None) -> list[ModelFile]:
    return [f for f in wanted(story_model, stills) if not f.present()]


def free_bytes() -> int:
    config.ensure_dirs()
    return shutil.disk_usage(config.MODELS).free


def _part(f: ModelFile) -> Path:
    return f.path.with_name(f.path.name + ".part")


def bytes_needed(files: Iterable[ModelFile]) -> int:
    return sum(max(0, f.size - (_part(f).stat().st_size if _part(f).exists() else 0)) for f in files)


def gb(n: float) -> str:
    return f"{n / 1e9:.1f} GB"


def check_disk(files: Iterable[ModelFile]) -> None:
    need, free = bytes_needed(files), free_bytes()
    if need + SAFETY_MARGIN > free:
        raise DownloadError(
            f"Not enough disk space on {config.MODELS.anchor or '/'}. The downloads need {gb(need)} plus "
            f"{gb(SAFETY_MARGIN)} of working room, and {gb(free)} is free. "
            f"Free up {gb(need + SAFETY_MARGIN - free)} and try again.")


Progress = Callable[[str, int, int], None]


def fetch(url: str, dest: Path, progress: Callable[[int, int], None] | None = None,
          cancelled: Callable[[], bool] = lambda: False, expected_sha: str | None = None) -> None:
    """Download with resume and retries. Verifies SHA-256 when the server publishes one."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    sha = expected_sha
    last: Exception | None = None
    for attempt in range(6):
        if cancelled():
            raise InterruptedError
        try:
            have = part.stat().st_size if part.exists() else 0
            headers = {"Range": f"bytes={have}-"} if have else {}
            with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(30, read=60)) as client:
                with client.stream("GET", url, headers=headers) as r:
                    for hop in [*r.history, r]:
                        tag = hop.headers.get("x-linked-etag", "").strip('"')
                        if sha is None and len(tag) == 64:
                            sha = tag
                    if r.status_code == 416:  # the .part file already holds everything
                        total = have
                    else:
                        r.raise_for_status()
                        if r.status_code != 206:
                            have = 0
                        total = have + int(r.headers.get("content-length", 0))
                        if total and shutil.disk_usage(dest.parent).free < (total - have) + 200_000_000:
                            raise DownloadError(f"The disk filled up while downloading {dest.name}.")
                        done, last_tick = have, 0.0
                        with open(part, "ab" if have else "wb") as out:
                            for chunk in r.iter_bytes(1 << 20):
                                out.write(chunk)
                                done += len(chunk)
                                now = time.monotonic()
                                if now - last_tick > 0.4:
                                    last_tick = now
                                    if cancelled():
                                        raise InterruptedError
                                    if progress:
                                        progress(done, total)
                        if total and done != total:
                            raise httpx.ReadError("connection closed early")
            if sha:
                h = hashlib.sha256()
                with open(part, "rb") as fh:
                    while block := fh.read(1 << 22):
                        h.update(block)
                if h.hexdigest() != sha:
                    part.unlink()
                    raise httpx.ReadError("checksum mismatch, starting over")
            os.replace(part, dest)
            if progress:
                progress(dest.stat().st_size, dest.stat().st_size)
            return
        except httpx.HTTPError as e:
            last = e
            time.sleep(min(30, 2 ** attempt))
    raise DownloadError(f"Could not download {dest.name}: {last}. Check the internet connection and try again; "
                        "the download continues where it stopped.")


def _post_install(f: ModelFile) -> None:
    if f.key == "g2p":
        target = config.MODELS / "spacy"
        shutil.rmtree(target, ignore_errors=True)
        with zipfile.ZipFile(f.path) as z:
            z.extractall(target)


def download_models(story_model: str, progress: Progress | None = None,
                    cancelled: Callable[[], bool] = lambda: False) -> None:
    todo = missing(story_model)
    check_disk(todo)
    total = sum(f.size for f in todo) or 1
    base = 0
    for f in todo:
        fetch(f.url, f.path, (lambda d, t, b=base, l=f.label: progress(l, b + d, total)) if progress else None, cancelled)
        _post_install(f)
        base += f.size


def _console_progress(label: str, done: int, total: int) -> None:
    sys.stdout.write(f"\r  {label[:46]:46} {min(100, done * 100 // total):3d}%  {gb(done)} of {gb(total)}   ")
    sys.stdout.flush()


def main() -> int:
    from . import engines
    ap = argparse.ArgumentParser(prog="towntales.models")
    ap.add_argument("command", choices=["status", "install"])
    ap.add_argument("--story-model", choices=list(STORY_MODELS))
    a = ap.parse_args()
    config.ensure_dirs()
    from . import db
    db.init()
    story = a.story_model or db.get_settings()["story_model"]
    if a.command == "install" and not a.story_model and not db.setting_is_set("story_model"):
        # First install: take the better writer when the disk has room for it.
        need = bytes_needed(missing("qwen3.5-9b"))
        story = "qwen3.5-9b" if need + SAFETY_MARGIN < free_bytes() else "qwen3-4b"
    todo = missing(story)
    print(f"Models folder: {config.MODELS}")
    print(f"Free disk space: {gb(free_bytes())}. Still to download: {gb(bytes_needed(todo))}.")
    if a.command == "status":
        for f in wanted(story):
            print(f"  [{'ok' if f.present() else '--'}] {f.label} ({gb(f.size)}, {f.license})")
        for name in engines.needed():
            print(f"  [{'ok' if engines.find(name) else '--'}] {engines.ENGINES[name]['label']}")
        return 0
    try:
        check_disk(todo)
        engines.install_all(_console_progress)
        print()
        download_models(story, _console_progress)
        print("\nEverything is downloaded.")
    except DownloadError as e:
        print(f"\nERROR: {e}")
        return 1
    db.update_settings({"story_model": story})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
