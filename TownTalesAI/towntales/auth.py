"""Who may talk to the server.

Two ports, both bound to 127.0.0.1. The local port belongs to the person at the
PC. The remote port is what Tailscale forwards to; nothing on it works without a
device token from QR pairing. No header is trusted to tell them apart.
"""
from __future__ import annotations

import hashlib
import secrets
import time
from collections import deque
from urllib.parse import urlsplit

from fastapi import HTTPException, Request

from . import config, db

COOKIE = "towntales_device"
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTVWXYZ23456789"  # nothing that reads as something else
CODE_SECONDS = 600
_failures: deque[float] = deque(maxlen=50)


def _hash(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def is_local(request: Request) -> bool:
    return (request.scope.get("server") or ("", 0))[1] == config.LOCAL_PORT


def check_origin(request: Request) -> None:
    """Blocks other websites from driving the app, and DNS rebinding on the local port."""
    host = (request.headers.get("host") or "").lower()
    if is_local(request) and host.rsplit(":", 1)[0] not in ("localhost", "127.0.0.1"):
        raise HTTPException(403, "Open TownTales AI at http://localhost on this PC.")
    if request.method in ("GET", "HEAD"):
        return
    origin = request.headers.get("origin")
    forwarded = request.headers.get("x-forwarded-host", "").lower()
    if origin and urlsplit(origin).netloc.lower() not in (host, forwarded or host):
        raise HTTPException(403, "This request came from another website.")
    if request.headers.get("sec-fetch-site") in ("cross-site", "same-site"):
        raise HTTPException(403, "This request came from another website.")


def device_for(request: Request) -> dict | None:
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    with db.connect() as c:
        r = c.execute("SELECT * FROM devices WHERE token_hash=?", (_hash(token),)).fetchone()
        if r and time.time() - (r["last_seen"] or 0) > 60:
            c.execute("UPDATE devices SET last_seen=? WHERE id=?", (time.time(), r["id"]))
    return dict(r) if r else None


def require_user(request: Request) -> dict:
    """FastAPI dependency for every private route."""
    check_origin(request)
    if is_local(request):
        return {"id": "local", "name": "This PC", "local": True}
    d = device_for(request)
    if not d:
        raise HTTPException(401, "This device is not paired.")
    return {"id": d["id"], "name": d["name"], "local": False}


def require_local(request: Request) -> dict:
    check_origin(request)
    if not is_local(request):
        raise HTTPException(403, "This can only be done on the PC itself.")
    return {"id": "local", "name": "This PC", "local": True}


def start_pairing() -> dict:
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    expires = time.time() + CODE_SECONDS
    with db.connect() as c:
        c.execute("DELETE FROM pairing")  # only the newest code works
        c.execute("INSERT INTO pairing VALUES(?,?)", (_hash(code), expires))
    return {"code": code, "expires": expires}


def claim(code: str, name: str) -> str:
    """Swap a one-time code for a device token."""
    now = time.time()
    if sum(1 for t in _failures if now - t < 60) >= 8:
        raise HTTPException(429, "Too many wrong codes. Wait a minute, then try again.")
    clean = "".join(ch for ch in code.upper() if ch in CODE_ALPHABET)
    with db.connect() as c:
        c.execute("DELETE FROM pairing WHERE expires<?", (now,))
        used = c.execute("DELETE FROM pairing WHERE code_hash=?", (_hash(clean),)).rowcount
        if not used:
            _failures.append(now)
        else:
            token = secrets.token_urlsafe(32)
            c.execute("INSERT INTO devices VALUES(?,?,?,?,?)", (db.new_id(), (name.strip() or "Phone")[:60], _hash(token), now, now))
    if not used:
        raise HTTPException(400, "That code is wrong, already used or older than 10 minutes. Show a new one on the PC.")
    return token


def devices() -> list[dict]:
    with db.connect() as c:
        return [{k: r[k] for k in ("id", "name", "created", "last_seen")} for r in c.execute("SELECT * FROM devices ORDER BY created DESC")]


def revoke(device_id: str) -> None:
    with db.connect() as c:
        c.execute("DELETE FROM devices WHERE id=?", (device_id,))
        c.execute("DELETE FROM push_subs WHERE device_id=?", (device_id,))
