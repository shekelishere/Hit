"""python -m clipfarm [--port 8787] [--no-browser] | python -m clipfarm doctor"""
from __future__ import annotations

import argparse
import socket
import sys
import threading
import time
import webbrowser


def main() -> None:
    p = argparse.ArgumentParser(prog="clipfarm")
    p.add_argument("command", nargs="?", choices=["run", "doctor"], default="run")
    p.add_argument("--port", type=int, default=8787)
    p.add_argument("--no-browser", action="store_true")
    a = p.parse_args()
    if a.command == "doctor":
        from .doctor import report
        sys.exit(report())
    url = f"http://127.0.0.1:{a.port}"
    with socket.socket() as s:
        s.settimeout(1)
        if s.connect_ex(("127.0.0.1", a.port)) == 0:
            import httpx
            try:
                ours = "speech_models" in httpx.get(url + "/api/engines", timeout=5, trust_env=False).json()
            except Exception:
                ours = False
            if ours:
                print("ClipFarm is already running. Opening it in the browser.")
                if not a.no_browser:
                    webbrowser.open(url)
                return
            sys.exit(f"Port {a.port} is used by another program. Start ClipFarm with --port and a different number.")
    import uvicorn

    from .api import create
    from .system import lower_priority
    lower_priority()
    if not a.no_browser:
        threading.Thread(target=lambda: (time.sleep(1.5), webbrowser.open(url)), daemon=True).start()
    print(f"ClipFarm AI is running at {url}\nClose this window or press Ctrl+C to stop. A running recording is saved first.")
    uvicorn.run(create(), host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
