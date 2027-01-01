"""Talks to the Tailscale app on this PC. Uses Serve (your devices only), never Funnel (public)."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from . import config


def _cmd() -> list[str] | None:
    override = os.environ.get("TOWNTALES_TAILSCALE")
    if override:
        return override.split("|")
    exe = shutil.which("tailscale")
    if not exe and config.IS_WINDOWS:
        p = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tailscale" / "tailscale.exe"
        exe = str(p) if p.exists() else None
    return [exe] if exe else None


def _run(*args: str, timeout: int = 12) -> subprocess.CompletedProcess:
    return subprocess.run([*_cmd(), *args], capture_output=True, text=True, timeout=timeout, encoding="utf-8",
                          errors="replace", stdin=subprocess.DEVNULL, **config.popen_flags())


def status() -> dict:
    """state: missing | stopped | no_https | off | on, plus the address once there is one."""
    if not _cmd():
        return {"state": "missing", "url": None}
    try:
        s = json.loads(_run("status", "--json").stdout or "{}")
    except (subprocess.TimeoutExpired, json.JSONDecodeError, OSError):
        return {"state": "stopped", "url": None}
    if s.get("BackendState") != "Running":
        return {"state": "stopped", "url": None}
    name = (s.get("Self", {}).get("DNSName") or "").rstrip(".")
    url = f"https://{name}" if name else None
    if not s.get("CertDomains"):
        return {"state": "no_https", "url": url, "name": name}
    try:
        served = _run("serve", "status", "--json").stdout
    except (subprocess.TimeoutExpired, OSError):
        served = ""
    on = f"127.0.0.1:{config.REMOTE_PORT}" in served or f"localhost:{config.REMOTE_PORT}" in served
    return {"state": "on" if on else "off", "url": url, "name": name}


def enable() -> dict:
    """Publish the remote port to this tailnet over HTTPS. Persists across restarts."""
    st = status()
    if st["state"] in ("missing", "stopped"):
        return st
    try:
        r = _run("serve", "--bg", "--https=443", f"http://127.0.0.1:{config.REMOTE_PORT}", timeout=25)
        text = r.stdout + r.stderr
        code = r.returncode
    except subprocess.TimeoutExpired as e:  # waits for a click in the admin console when Serve is off
        text = "".join(x.decode(errors="replace") if isinstance(x, bytes) else (x or "") for x in (e.stdout, e.stderr))
        code = 1
    st = status()
    if st["state"] != "on":
        link = re.search(r"https://login\.tailscale\.com/\S+", text)
        st["approve_url"] = link[0] if link else None
        if code:
            st["detail"] = text.strip()[-300:]
    return st


def disable() -> dict:
    if _cmd():
        _run("serve", "--https=443", "off")
    return status()
