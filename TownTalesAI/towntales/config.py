"""Paths, ports and user-editable defaults."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("TOWNTALES_DATA", ROOT / "data")).resolve()
MODELS = Path(os.environ.get("TOWNTALES_MODELS", DATA / "models")).resolve()
ENGINES = Path(os.environ.get("TOWNTALES_ENGINES", DATA / "engines")).resolve()
PROJECTS = DATA / "projects"
MUSIC = DATA / "music"
EXPORTS = DATA / "exports"
LOGS = DATA / "logs"
DB_PATH = DATA / "towntales.db"
FRONTEND = ROOT / "frontend" / "dist"
FONTS = ROOT / "towntales" / "assets" / "fonts"

# The local port trusts the person sitting at the PC. The remote port is the
# only one Tailscale forwards to, and every request on it needs a paired device.
LOCAL_PORT = int(os.environ.get("TOWNTALES_PORT", "8787"))
REMOTE_PORT = int(os.environ.get("TOWNTALES_REMOTE_PORT", str(LOCAL_PORT + 1)))

WIDTH, HEIGHT, FPS = 1080, 1920, 30
IS_WINDOWS = sys.platform == "win32"

DEFAULT_SETTINGS = {
    "voice": "auto",
    "voice_speed": 1.0,
    "voice_pitch": 0.0,
    "target_seconds": 60,
    "tone": "heart",
    "image_quality": "standard",
    "image_style": "stage",
    "story_model": "qwen3-4b",
    "music_mood": "auto",
    "music_volume": 0.6,
    "sfx_volume": 0.7,
    "subtitles": True,
    "subtitle_color": "#FFFFFF",
    "subtitle_size": 84,
    "subtitle_position": 0.57,
    "fog": 0.6,
    "grain": 0.5,
    "motion": 1.0,
    "encoder": "auto",
    "video_quality": "high",
    "review_story": False,
}

# Image sizes are multiples of 16 as the model requires, close to 9:16.
IMAGE_SIZES = {
    "draft": (432, 768),
    "standard": (576, 1024),
    "high": (720, 1280),
}


def ensure_dirs() -> None:
    for p in (DATA, MODELS, ENGINES, PROJECTS, MUSIC, EXPORTS, LOGS):
        p.mkdir(parents=True, exist_ok=True)


def popen_flags() -> dict:
    """Keep helper programs from flashing console windows on Windows."""
    if IS_WINDOWS:
        return {"creationflags": 0x08000000}
    return {}
