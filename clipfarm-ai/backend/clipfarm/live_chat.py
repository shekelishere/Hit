"""Optional live chat reader. Kick's documented chat feed is webhook-only, which needs a public server, so this listens to the same
public feed the website uses. That feed is undocumented and may change; it is off by default and only reads messages."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

URL = "wss://ws-us2.pusher.com/app/32cbd69e4b950bf97679?protocol=7&client=js&version=8.4.0&flash=false"


def parse_event(raw: str) -> dict | None:
    try:
        j = json.loads(raw)
        if "ChatMessage" not in j.get("event", ""):
            return None
        d = j["data"] if isinstance(j["data"], dict) else json.loads(j["data"])
        d = d.get("message", d) if isinstance(d.get("message"), dict) else d
        text = d.get("content") or d.get("message")
        if not isinstance(text, str) or not text.strip():
            return None
        return {"created_at": d.get("created_at") or time.time(), "user": (d.get("sender") or {}).get("username", ""), "text": text}
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


class LiveChat:
    def __init__(self, room: str, out: Path, url: str = URL):
        self.room, self.out, self.url = room, out, url
        self.count, self.state = 0, "connecting"
        self._stop = threading.Event()
        self.t = threading.Thread(target=self._run, daemon=True, name="live-chat")
        self.t.start()

    def _run(self) -> None:
        from websockets.sync.client import connect
        wait = 2
        while not self._stop.is_set():
            try:
                with connect(self.url, open_timeout=15) as ws, open(self.out, "a", encoding="utf-8") as f:
                    ws.send(json.dumps({"event": "pusher:subscribe", "data": {"auth": "", "channel": f"chatrooms.{self.room}.v2"}}))
                    self.state, wait = "connected", 2
                    quiet = 0
                    while not self._stop.is_set():
                        try:
                            raw = ws.recv(timeout=5)
                        except TimeoutError:
                            quiet += 5
                            if quiet >= 110:
                                ws.send('{"event":"pusher:ping","data":{}}')
                                quiet = 0
                            continue
                        quiet = 0
                        if '"pusher:ping"' in raw:
                            ws.send('{"event":"pusher:pong","data":{}}')
                        m = parse_event(raw)
                        if m:
                            f.write(json.dumps(m, ensure_ascii=False) + "\n")
                            f.flush()
                            self.count += 1
            except Exception as e:  # network errors of many kinds; chat must never stop a recording
                self.state = f"reconnecting ({type(e).__name__})"
                self._stop.wait(wait)
                wait = min(60, wait * 2)
        self.state = "stopped"

    def stop(self) -> None:
        self._stop.set()
        self.t.join(8)
