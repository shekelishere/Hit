"""Web Push. Messages are encrypted on this PC and go to the phone maker's push service."""
from __future__ import annotations

import base64
import json
import logging
import os
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from . import db

# A subscription is a URL this PC will call, so only real push services are accepted.
SERVICES = ("fcm.googleapis.com", "android.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com",
            "push.apple.com", "notify.windows.com", "jmt17.google.com")


def _allowed(endpoint: str) -> bool:
    u = urlsplit(endpoint)
    extra = tuple(h for h in os.environ.get("TOWNTALES_EXTRA_PUSH_HOSTS", "").split(",") if h)
    if extra and u.hostname in extra:
        return True
    return u.scheme == "https" and any(u.hostname == h or (u.hostname or "").endswith("." + h) for h in SERVICES)


def keys() -> dict:
    k = db.get_private("vapid")
    if not k:
        key = ec.generate_private_key(ec.SECP256R1())
        raw = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        secret = key.private_numbers().private_value.to_bytes(32, "big")
        b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()  # noqa: E731
        k = {"public": b64(raw), "private": b64(secret)}
        db.set_private("vapid", k)
    return k


def subscribe(device_id: str, sub: dict) -> None:
    endpoint = str(sub.get("endpoint", ""))
    if not _allowed(endpoint) or not {"p256dh", "auth"} <= set(sub.get("keys") or {}):
        raise ValueError("This browser's push service is not supported.")
    import time
    with db.connect() as c:
        c.execute("INSERT OR REPLACE INTO push_subs VALUES(?,?,?,?)", (endpoint, device_id, json.dumps(sub), time.time()))


def unsubscribe(endpoint: str) -> None:
    with db.connect() as c:
        c.execute("DELETE FROM push_subs WHERE endpoint=?", (endpoint,))


def send(title: str, body: str, url: str, device_id: str | None = None) -> int:
    """Returns how many devices accepted the message."""
    from pywebpush import WebPushException, webpush
    with db.connect() as c:
        rows = c.execute("SELECT * FROM push_subs" + (" WHERE device_id=?" if device_id else ""), (device_id,) if device_id else ()).fetchall()
    sent = 0
    for r in rows:
        try:
            webpush(json.loads(r["sub"]), json.dumps({"title": title, "body": body, "url": url}), ttl=86400, timeout=15,
                    vapid_private_key=keys()["private"], vapid_claims={"sub": "mailto:towntales@localhost.invalid"})
            sent += 1
        except WebPushException as e:
            if e.response is not None and e.response.status_code in (404, 410):
                unsubscribe(r["endpoint"])  # the phone dropped this subscription
            else:
                logging.warning("push failed: %s", e)
        except Exception as e:  # no internet must never disturb a job
            logging.warning("push failed: %s", e)
    return sent
