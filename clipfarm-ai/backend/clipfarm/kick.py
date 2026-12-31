"""Channel status and stream access.

Status comes from Kick's official API when you add your own free developer keys. Media is opened with Streamlink as an
ordinary viewer. Streamlink can launch a hidden browser to get past Kick's bot check; ClipFarm turns that off, so when Kick
declines automated access the app says so instead of working around it.
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from datetime import datetime

import httpx

from .config import Settings
from .media import popen_kw

SL = [sys.executable, "-m", "streamlink", "--no-config", "--webbrowser", "no"]
_token: dict = {}
_lock = threading.Lock()


class KickError(RuntimeError):
    pass


def channel_url(s: Settings) -> str:
    return f"https://kick.com/{s.channel}"


def media_url(s: Settings) -> str:
    return s.stream_url or channel_url(s)


def _app_token(s: Settings) -> str:
    with _lock:
        key = (s.kick_client_id, s.kick_client_secret)
        if _token.get("key") == key and _token["exp"] > time.time() + 60:
            return _token["value"]
        r = httpx.post("https://id.kick.com/oauth/token", timeout=20, data={
            "grant_type": "client_credentials", "client_id": s.kick_client_id, "client_secret": s.kick_client_secret})
        if r.status_code in (400, 401, 403):
            raise KickError("Kick did not accept the developer keys. Check the client ID and secret in Settings.")
        r.raise_for_status()
        j = r.json()
        _token.update(key=key, value=j["access_token"], exp=time.time() + float(j.get("expires_in", 3600)))
        return _token["value"]


def official_status(s: Settings) -> dict:
    r = httpx.get("https://api.kick.com/public/v1/channels", params={"slug": s.channel}, timeout=20,
                  headers={"Authorization": f"Bearer {_app_token(s)}", "Accept": "application/json"})
    if r.status_code == 401:
        _token.clear()
    r.raise_for_status()
    data = r.json().get("data") or []
    if not data:
        raise KickError(f"Kick has no channel named {s.channel}.")
    return parse_channel(data[0])


def parse_channel(c: dict) -> dict:
    st = c.get("stream") or {}
    started = None
    try:
        t = datetime.fromisoformat(str(st.get("start_time")).replace("Z", "+00:00"))
        started = t.timestamp() if t.year > 2000 else None
    except ValueError:
        pass
    return {"live": bool(st.get("is_live")), "title": c.get("stream_title") or "", "category": (c.get("category") or {}).get("name") or "",
            "viewers": st.get("viewer_count"), "started_at": started, "source": "official"}


def explain(err: str) -> tuple[str, str]:
    """(state, message) for a Streamlink failure."""
    e = err.lower()
    if "no playable streams" in e:
        return "offline", ""
    if "403" in e or "forbidden" in e or "challenge" in e:
        return "blocked", ("Kick declined automated access to this stream. ClipFarm does not work around that check. You can record with OBS into the "
                           "watch folder, import a video file, or paste a stream address you are allowed to use in Settings.")
    if "404" in e or "not found" in e:
        return "error", "Kick could not find this channel or video. Check the name in Settings."
    if any(k in e for k in ("resolve", "connection", "timed out", "unreachable", "proxy", "max retries")):
        return "error", "Could not reach the stream. Check the internet connection."
    return "error", err.strip()[:300]


def probe_stream(url: str) -> dict:
    try:
        p = subprocess.run([*SL, "--json", url], capture_output=True, timeout=60, stdin=subprocess.DEVNULL, **popen_kw())
        j = json.loads(p.stdout.decode("utf-8", "replace") or "{}")
    except subprocess.TimeoutExpired:
        return {"state": "error", "message": "The stream check took too long. Trying again shortly."}
    except json.JSONDecodeError:
        return {"state": "error", "message": "Streamlink gave an unreadable answer."}
    if j.get("streams"):
        m = j.get("metadata") or {}
        return {"state": "live", "message": "", "title": m.get("title") or "", "category": m.get("category") or "", "qualities": list(j["streams"])}
    st, msg = explain(j.get("error") or "No answer from the stream.")
    return {"state": st, "message": msg}


def status(s: Settings) -> dict:
    """state: live, offline, blocked or error."""
    if s.kick_client_id and s.kick_client_secret and not s.stream_url:
        try:
            o = official_status(s)
            return {"state": "live" if o["live"] else "offline", "message": "", **o}
        except KickError as e:
            return {"state": "error", "message": str(e), "source": "official"}
        except (httpx.HTTPError, ValueError, KeyError) as e:
            return {"state": "error", "message": f"Kick's official API did not answer ({type(e).__name__}).", "source": "official"}
    return {**probe_stream(media_url(s)), "source": "stream"}


def record_cmd(url: str, quality: str) -> list[str]:
    q = quality if quality in ("best", "worst") else f"{quality},best"
    return [*SL, "--loglevel", "warning", "--stream-segment-attempts", "8", "--stream-timeout", "45", "--stdout", url, q]
