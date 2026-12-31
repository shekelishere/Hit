"""Paths and user settings. Everything lives under one data directory on this PC."""
from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator

APP_ROOT = Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    env = os.environ.get("CLIPFARM_DATA")
    p = Path(env) if env else APP_ROOT / "data"
    p.mkdir(parents=True, exist_ok=True)
    return p


def models_dir() -> Path:
    p = Path(os.environ.get("CLIPFARM_MODELS") or APP_ROOT / "models")
    p.mkdir(parents=True, exist_ok=True)
    return p


def tools_dir() -> Path:
    return Path(os.environ.get("CLIPFARM_TOOLS") or APP_ROOT / "tools")


# Shown to Whisper before each window so it spells slang and swearing as spoken instead of guessing a polite word.
SLANG = "כוס אמק, בן זונה, יא זין, לך תזדיין, סתום ת'פה, פאק, חרא, מזדיין."


class Weights(BaseModel):
    emotion: float = Field(25, ge=0, le=100)
    profanity: float = Field(20, ge=0, le=100)
    humor: float = Field(20, ge=0, le=100)
    unexpected: float = Field(15, ge=0, le=100)
    chat: float = Field(10, ge=0, le=100)
    visible: float = Field(5, ge=0, le=100)
    gameplay: float = Field(5, ge=0, le=100)


class Region(BaseModel):
    """Facecam rectangle as fractions of the frame."""
    x: float = Field(0, ge=0, le=1)
    y: float = Field(0, ge=0, le=1)
    w: float = Field(0.25, gt=0, le=1)
    h: float = Field(0.3, gt=0, le=1)


class Settings(BaseModel):
    # channel
    channel: str = "kimi093"
    monitor_enabled: bool = False
    auto_record: bool = False
    poll_seconds: int = Field(60, ge=20, le=900)
    kick_client_id: str = ""
    kick_client_secret: str = ""
    stream_url: str = ""
    quality: str = "best"

    # storage
    recordings_dir: str = ""
    exports_dir: str = ""
    watch_dir: str = ""
    min_free_gb: float = Field(15, ge=1, le=5000)
    segment_seconds: int = Field(300, ge=10, le=3600)

    # speech recognition
    asr_engine: Literal["auto", "whisper.cpp", "python", "off"] = "auto"
    whisper_model: str = ""
    language: Literal["he", "en", "auto"] = "he"
    asr_scope: Literal["auto", "full", "smart"] = "auto"
    asr_threads: int = Field(4, ge=1, le=64)
    asr_prompt: str = SLANG
    audio_track: int = Field(0, ge=0, le=15)

    # local language model
    llm_mode: Literal["off", "builtin", "server"] = "off"
    llm_model: str = ""
    llm_url: str = "http://127.0.0.1:11434/v1"
    llm_server_model: str = ""
    llm_max_clips: int = Field(40, ge=1, le=500)

    # optional signals
    audio_tagger: bool = True
    facecam_enabled: bool = False
    facecam_auto: bool = True
    facecam_region: Region = Region()
    chat_live: bool = False
    kick_chatroom_id: str = ""

    # clips
    pre_seconds: float = Field(20, ge=0, le=100)
    post_seconds: float = Field(15, ge=0, le=100)
    min_clip: float = Field(10, ge=3, le=120)
    max_clip: float = Field(120, ge=10, le=120)
    hidden_below: float = Field(55, ge=0, le=100)
    weights: Weights = Weights()
    export_mode: Literal["copy", "precise"] = "copy"

    # performance
    auto_process: bool = True
    pause_while_recording: bool = True
    min_free_ram_gb: float = Field(2.5, ge=0.2, le=64)

    @field_validator("channel")
    @classmethod
    def _slug(cls, v: str) -> str:
        v = v.strip().rstrip("/").split("/")[-1].lower()
        if not v or not all(c.isalnum() or c in "-_" for c in v):
            raise ValueError("Use the channel name as it appears in the Kick address, for example kimi093.")
        return v

    @field_validator("llm_url")
    @classmethod
    def _loopback(cls, v: str) -> str:
        from urllib.parse import urlparse
        host = urlparse(v).hostname
        if host not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("The language model address must be on this PC (127.0.0.1 or localhost).")
        return v.rstrip("/")

    @field_validator("stream_url")
    @classmethod
    def _url(cls, v: str) -> str:
        v = v.strip()
        if v and not v.lower().startswith(("http://", "https://")):
            raise ValueError("The stream address must start with http:// or https://.")
        return v

    @field_validator("quality")
    @classmethod
    def _quality(cls, v: str) -> str:
        v = v.strip()
        if not v or v.startswith("-") or not all(c.isalnum() or c in ",_-" for c in v):
            raise ValueError("Quality must look like best or 1080p60.")
        return v

    def recordings_path(self) -> Path:
        return Path(self.recordings_dir) if self.recordings_dir else data_dir() / "recordings"

    def exports_path(self) -> Path:
        return Path(self.exports_dir) if self.exports_dir else data_dir() / "exports"


class SettingsStore:
    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "settings.json"
        self._lock = threading.RLock()
        self._s = self._load()

    def _load(self) -> Settings:
        if self.path.exists():
            try:
                return Settings(**json.loads(self.path.read_text("utf-8")))
            except Exception as e:  # keep the unreadable file for the user, start from defaults
                bad = self.path.with_suffix(".invalid.json")
                self.path.replace(bad)
                print(f"settings.json could not be read ({e}); kept as {bad}", file=sys.stderr)
        return Settings()

    def get(self) -> Settings:
        with self._lock:
            return self._s.model_copy(deep=True)

    def update(self, patch: dict) -> Settings:
        with self._lock:
            merged = self._s.model_dump()
            for k, v in patch.items():
                if k not in merged:
                    continue
                if isinstance(merged[k], dict) and isinstance(v, dict):
                    merged[k] = {**merged[k], **v}
                else:
                    merged[k] = v
            new = Settings(**merged)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(new.model_dump_json(indent=2), "utf-8")
            os.replace(tmp, self.path)
            self._s = new
            return new.model_copy(deep=True)
