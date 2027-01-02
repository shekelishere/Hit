"""The two native engines: stable-diffusion.cpp (images) and llama.cpp (stories).

Both ship official Windows builds with a Vulkan backend, which is the route that
works on an RX 6650 XT: no ROCm or CUDA needed. They fall back to the CPU if the
graphics driver has no Vulkan support.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import Callable

import httpx

from . import config

ENGINES = {
    "sd": {"label": "Image engine (stable-diffusion.cpp)", "repo": "leejet/stable-diffusion.cpp",
           "tag": "master-1352-400a530", "exe": "sd-cli", "env": "TOWNTALES_SD_CLI"},
    "llama": {"label": "Story engine (llama.cpp)", "repo": "ggml-org/llama.cpp",
              "tag": "b13845", "exe": "llama-server", "env": "TOWNTALES_LLAMA_SERVER"},
}
ASSET = re.compile(r"bin-win-vulkan-x64\.zip$")


def find(name: str) -> Path | None:
    spec = ENGINES[name]
    override = os.environ.get(spec["env"])
    if override:
        return Path(override) if Path(override).is_file() else None
    exe = spec["exe"] + (".exe" if config.IS_WINDOWS else "")
    folder = config.ENGINES / name
    if folder.is_dir():
        for p in folder.rglob(exe):
            return p
    on_path = shutil.which(exe)
    return Path(on_path) if on_path else None


def require(name: str) -> Path:
    p = find(name)
    if not p:
        raise RuntimeError(f"{ENGINES[name]['label']} is not installed. Open Settings and choose Download models, or run Install.bat again.")
    return p


def install(name: str, progress: Callable[[str, int, int], None] | None = None) -> None:
    from .models import DownloadError, fetch
    if find(name):
        return
    spec = ENGINES[name]
    if not config.IS_WINDOWS:
        raise DownloadError(f"{spec['label']} has no automatic install on this system. Build {spec['repo']} "
                            f"and set {spec['env']} to the {spec['exe']} path.")
    api = f"https://api.github.com/repos/{spec['repo']}/releases"
    asset = None
    with httpx.Client(timeout=30, follow_redirects=True) as c:
        # The pinned release is the one this app was tested against; newest is the fallback.
        for url in (f"{api}/tags/{spec['tag']}", f"{api}?per_page=10"):
            r = c.get(url)
            if r.status_code == 404:
                continue
            if r.status_code >= 400:
                raise DownloadError(f"GitHub answered {r.status_code} for {spec['label']}. Wait a few minutes and try again.")
            releases = r.json() if isinstance(r.json(), list) else [r.json()]
            asset = next((x for rel in releases for x in rel["assets"] if ASSET.search(x["name"])), None)
            if asset:
                break
    if not asset:
        raise DownloadError(f"No Windows Vulkan build was found for {spec['label']}.")
    archive = config.ENGINES / asset["name"]
    digest = (asset.get("digest") or "").removeprefix("sha256:") or None
    fetch(asset["browser_download_url"], archive,
          (lambda d, t: progress(spec["label"], d, t or asset["size"])) if progress else None, expected_sha=digest)
    target = config.ENGINES / name
    shutil.rmtree(target, ignore_errors=True)
    with zipfile.ZipFile(archive) as z:
        z.extractall(target)
    archive.unlink()
    if not find(name):
        raise DownloadError(f"The {spec['label']} archive did not contain {spec['exe']}.")


def needed(stills: bool | None = None) -> list[str]:
    """The picture engine is only for the still-picture styles."""
    from .models import wants_stills
    return ["sd", "llama"] if (wants_stills() if stills is None else stills) else ["llama"]


def install_all(progress=None) -> None:
    for name in needed():
        install(name, progress)


@lru_cache(maxsize=1)
def gpu_devices() -> list[str]:
    """Names of the devices the engines can use, as they report them."""
    exe = find("sd") or find("llama")
    if not exe:
        return []
    try:
        r = subprocess.run([str(exe), "--list-devices"], capture_output=True, text=True, timeout=30,
                           encoding="utf-8", errors="replace", cwd=exe.parent, **config.popen_flags())
    except (OSError, subprocess.TimeoutExpired):
        return []
    return [l.strip() for l in r.stdout.splitlines() if l.strip() and not l.startswith("[") and not l.startswith("Available")]


def has_gpu() -> bool:
    return any(re.search(r"vulkan|cuda|rocm|metal|sycl", d, re.I) for d in gpu_devices())
