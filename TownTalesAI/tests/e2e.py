"""Makes one real video through the running app and inspects the file.

    python tests/e2e.py --out video.mp4 [--idea "..."] [--text "..."] [--quality draft]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from towntales import render  # noqa: E402

BASE = "http://localhost:8787/api"


def call(path: str, body: dict | None = None):
    r = urllib.request.Request(BASE + path, json.dumps(body).encode() if body is not None else None, {"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=120) as f:
        return json.load(f)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--idea", default="")
    ap.add_argument("--text", default="")
    ap.add_argument("--quality", default="draft")
    ap.add_argument("--seconds", type=int, default=32)
    ap.add_argument("--minutes", type=float, default=150)
    a = ap.parse_args()
    a.text = a.text.replace(" / ", "\n")  # one line for each scene, which a Windows command line cannot hold
    for _ in range(60):
        try:
            call("/session")
            break
        except OSError:
            time.sleep(1)
    p = call("/projects", {"topic": a.idea, "text": a.text, "review": False, "options": {"image_quality": a.quality, "target_seconds": a.seconds}})
    pid, t0, last, seen = p["id"], time.time(), "", []
    while True:
        job = next(j for j in call("/jobs") if j["project_id"] == pid)
        if job["stage"] not in seen and job["stage"]:
            seen.append(job["stage"])
        if job["message"] != last:
            last = job["message"]
            print(f"{time.time() - t0:7.0f}s {job['progress'] * 100:5.1f}%  {last}", flush=True)
        if job["status"] in ("done", "failed", "cancelled"):
            break
        if not job["message"] and time.time() - t0 > 90:
            print("STUCK: the job has not moved in 90 seconds")
            return 1
        if time.time() - t0 > a.minutes * 60:
            print("TIMEOUT")
            return 1
        time.sleep(1)
    if job["status"] != "done":
        print("FAILED:", job["error"])
        return 1
    with urllib.request.urlopen(f"{BASE}/projects/{pid}/video.mp4") as r:
        Path(a.out).write_bytes(r.read())
    p, info = call(f"/projects/{pid}"), render.probe(Path(a.out))
    loud = subprocess.run([render.ffmpeg(), "-hide_banner", "-i", a.out, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True, errors="replace").stderr
    lufs = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", loud)[-1])
    print(json.dumps({"title": p["title"], "info": info, "lufs": lufs, "stages": seen, "took": round(time.time() - t0)}, indent=1))
    print("\n".join(s["text"] for s in p["scenes"]))
    checks = {"size": (info["width"], info["height"]) == (1080, 1920), "fps": info["fps"] == 30, "h264": info["codec"] == "h264", "audio": info["has_audio"],
              "length": 29.9 <= info["duration"] <= (60.5 if a.seconds <= 60 else a.seconds * 1.25), "loudness": -17 < lufs < -12, "opening": p["scenes"][0]["text"].lower().startswith("in this town"),
              "pictures": all(s["image"] and not s["image_stale"] for s in p["scenes"]), "fresh": not p["video"]["stale"],
              "stages": {"voice", "sound", "video"} <= set(seen), "voices": len({(s.get("shot") or {}).get("speaker") for s in p["scenes"]}) > 1 or ":" not in a.text}
    print(checks)
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
