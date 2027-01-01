"""End-to-end check of an installed copy: python smoke.py APP_FOLDER WORK_FOLDER

Speaks Hebrew with a synthetic voice, builds a video, starts the app the way a user does, imports the video,
and expects a transcript with the swearing in it, a clip, a preview and an exported MP4.
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np

app, work = Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(app / "backend"))
from clipfarm.media import SR, probe, tool, write_wav  # noqa: E402

BASE = "http://127.0.0.1:8787/api"
VOICE = "https://huggingface.co/willwade/mms-tts-multilingual-models-onnx/resolve/main/heb/"


def call(path, body=None, method=None):
    r = urllib.request.Request(BASE + path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"}, method=method)
    with urllib.request.urlopen(r, timeout=300) as f:
        return json.load(f)


def speech():
    import sherpa_onnx as so
    for n in ("model.onnx", "tokens.txt"):
        if not (work / n).exists():
            urllib.request.urlretrieve(VOICE + n, work / n)
    t = so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(vits=so.OfflineTtsVitsModelConfig(model=str(work / "model.onnx"), tokens=str(work / "tokens.txt")), num_threads=4)))
    x = np.random.default_rng(0).normal(0, .002, 50 * SR).astype(np.float32)
    for at, gain, text in ((2, .1, "שלום לכולם היום אנחנו משחקים במשחק חדש"), (9, .1, "אני השחקן הכי טוב בעולם"), (16, .1, "בואו נראה מה קורה כאן"),
                           (25, .9, "איך הוא הרג אותי כוס אמא שלך בן זונה"), (30, .9, "אני מוחק את המשחק הזה")):
        a = t.generate(text)
        y = np.interp(np.arange(0, len(a.samples), a.sample_rate / SR), np.arange(len(a.samples)), a.samples).astype(np.float32)
        x[at * SR: at * SR + len(y)] += y / np.abs(y).max() * gain
    return x


def check_shortcut():
    """The installer's desktop shortcut must lead to this copy, even under a Hebrew folder name."""
    lib = str(app / "windows" / "lib.ps1").replace("'", "''")
    ps = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; . '" + lib + "'; Import-ShellLink; "
          "[ClipFarm.Link]::Target((Join-Path ([Environment]::GetFolderPath('Desktop')) 'ClipFarm AI.lnk'))")
    got = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], capture_output=True).stdout.decode("utf-8", "replace").strip()
    print("shortcut ->", got)
    assert got and Path(got).resolve() == (app / "Start ClipFarm.bat").resolve(), "the desktop shortcut is wrong"


def main():
    if os.name == "nt":
        check_shortcut()
    work.mkdir(parents=True, exist_ok=True)
    write_wav(work / "a.wav", speech())
    video = work / "סטרים בדיקה.mkv"
    subprocess.run([tool("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=50", "-i", str(work / "a.wav"), "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(video)], check=True)
    start = ["cmd", "/c", str(app / "Start ClipFarm.bat"), "--no-browser"] if os.name == "nt" else [sys.executable, "-m", "clipfarm", "--no-browser"]
    p = subprocess.Popen(start, stdin=subprocess.DEVNULL, env={**os.environ, "PYTHONPATH": str(app / "backend")})
    try:
        for _ in range(60):
            try:
                from clipfarm import vulkan
                print("engines", call("/engines")["speech"], "vulkan devices", vulkan.devices())
                break
            except OSError:
                time.sleep(1)
        call("/settings", {"min_free_ram_gb": 0.5}, "PUT")
        rid, t = call("/recordings/import", {"path": str(video), "title": ""})["id"], time.time()
        while time.time() - t < 900:
            r = next(x for x in call("/recordings") if x["id"] == rid)
            if r["stages"].get("clips") or r["error"]:
                break
            time.sleep(2)
        print("processed in", round(time.time() - t), "s; notes:", [n["text"] for n in r["notes"]], "error:", r["error"])
        clips = call("/clips")
        for c in clips:
            print(c["score"], c["category"], c["start"], c["end"], c["title"])
        d = call(f"/clips/{clips[0]['id']}")
        text = " ".join(x["text"] for x in d["transcript"])
        print(text)
        assert "זונה" in text and "מוחק" in text, "swearing missing from the transcript"
        v = call(f"/clips/{d['id']}/preview", {})
        with urllib.request.urlopen("http://127.0.0.1:8787" + v["url"], timeout=60) as f:
            assert len(f.read()) > 10000
        for mode in ("copy", "precise"):
            e = call("/export", {"ids": [d["id"]], "mode": mode})
            assert not e["failed"], e
            f = Path(call(f"/clips/{d['id']}")["export_path"])
            i = probe(str(f))
            print(mode, f.name, round(i["duration"], 1), "s")
            assert abs(i["duration"] - (d["end"] - d["start"])) < 12 and i["audio"]
        print("performance", r["stages"]["perf"])
        print("system", call("/status")["system"])
        print("SMOKE TEST PASSED")
    finally:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            p.terminate()


main()
