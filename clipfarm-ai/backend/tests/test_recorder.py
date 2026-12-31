"""Records a real local HLS live stream through Streamlink and FFmpeg, including a dropout."""
import http.server
import subprocess
import threading
import time
from functools import partial
from pathlib import Path

import pytest
from conftest import make_video, voice

from clipfarm.media import tool
from clipfarm import kick
from clipfarm.live_chat import parse_event
from clipfarm.media import Source
from clipfarm.recorder import Recorder


class Quiet(http.server.SimpleHTTPRequestHandler):
    down = False

    def log_message(self, *a):
        pass

    def do_GET(self):
        if Quiet.down:
            self.send_error(503)
        else:
            super().do_GET()


@pytest.fixture
def live(tmp_path):
    d = tmp_path / "hls"
    d.mkdir()
    v = make_video(tmp_path / "in.mp4", voice(70, seed=3))
    p = subprocess.Popen([tool("ffmpeg"), "-v", "error", "-re", "-i", str(v), "-c", "copy", "-f", "hls", "-hls_time", "2", "-hls_list_size", "6",
                          "-hls_flags", "delete_segments+omit_endlist", str(d / "s.m3u8")])
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=str(d)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    Quiet.down = False
    for _ in range(100):
        if (d / "s.m3u8").exists():
            break
        time.sleep(.1)
    yield f"http://127.0.0.1:{srv.server_port}/s.m3u8"
    p.kill()
    srv.shutdown()


def until(f, t=40):
    end = time.time() + t
    while time.time() < end:
        if f():
            return True
        time.sleep(.3)
    return False


def test_record_with_dropout(app, live):
    app.settings.update({"stream_url": live, "segment_seconds": 10, "auto_process": False})
    assert kick.status(app.settings.get())["state"] == "live"
    rid = app.recorder.start()
    assert until(lambda: (app.recorder.active or {}).get("state") == "recording")
    time.sleep(9)
    # the network drops: kill the downloader and refuse connections for a while
    Quiet.down = True
    app.recorder._procs[0].kill()
    assert until(lambda: app.recorder.active["state"] == "reconnecting")
    time.sleep(3)
    Quiet.down = False
    assert until(lambda: app.recorder.active["state"] == "recording")
    time.sleep(7)
    app.recorder.stop()
    assert until(lambda: app.recorder.active is None)
    r = app.db.one("SELECT * FROM recordings WHERE id=?", rid)
    ps = app.db.all("SELECT * FROM parts WHERE recording_id=? ORDER BY idx", rid)
    assert r["status"] == "ready" and len(ps) >= 2 and {Path(p["path"]).name[:4] for p in ps} >= {"r000"} and len({Path(p["path"]).name[:4] for p in ps}) >= 2
    assert r["duration"] > 12 and r["info"]["video"]["codec"] == "h264"       # stream copy, not re-encoded
    assert Source.load(app.db, rid).wall_to_time(ps[-1]["wall_start"] + 1) == pytest.approx(r["duration"] - ps[-1]["duration"] + 1, abs=.1)
    assert all((app.work_dir(rid) / f"audio_0_{i:05d}.npz").exists() for i in range(len(ps)))     # live analysis already done


def test_crash_recovery(app, tmp_path):
    folder = tmp_path / "data" / "recordings" / "x"
    folder.mkdir(parents=True)
    v = make_video(tmp_path / "in.mp4", voice(20))
    subprocess.run([tool("ffmpeg"), "-v", "error", "-i", str(v), "-c", "copy", "-f", "segment", "-segment_time", "8", "-reset_timestamps", "1", str(folder / "r000_%05d.ts")], check=True)
    last = sorted(folder.glob("*.ts"))[-1]
    last.write_bytes(last.read_bytes()[: last.stat().st_size // 2])            # cut off mid-write
    rid = app.db.insert("recordings", title="x", source="live", created_at=0, status="recording", info={"folder": str(folder)})
    app.settings.update({"auto_process": False})
    Recorder(app).recover()
    r = app.db.one("SELECT * FROM recordings WHERE id=?", rid)
    assert r["status"] == "ready" and r["duration"] > 14 and "Recovered" in r["notes"][0]["text"]


def test_low_disk_refuses(app):
    from clipfarm.media import MediaError
    app.settings.update({"min_free_gb": 5000})
    with pytest.raises(MediaError, match="free"):
        app.recorder.start()


def test_browser_challenge_solver_is_off():
    c = kick.record_cmd("https://kick.com/x", "best")
    assert c[c.index("--webbrowser") + 1] == "no"
    st, msg = kick.explain("error: Error while querying Kick API: 403 Client Error: Forbidden for url")
    assert st == "blocked" and "does not work around" in msg
    assert kick.explain("No playable streams found on this URL")[0] == "offline"


def test_official_channel_payload():
    r = kick.parse_channel({"slug": "x", "stream_title": "t", "category": {"name": "Fortnite"}, "stream": {"is_live": True, "start_time": "2026-01-01T10:00:00Z", "viewer_count": 5}})
    assert r["live"] and r["started_at"] and r["category"] == "Fortnite"
    assert kick.parse_channel({"stream": {"is_live": False, "start_time": "0001-01-01T00:00:00Z"}})["started_at"] is None


def test_chat_event():
    m = parse_event('{"event":"App\\\\Events\\\\ChatMessageEvent","data":"{\\"content\\":\\"חחח\\",\\"created_at\\":\\"2026-01-01T10:00:00+00:00\\",\\"sender\\":{\\"username\\":\\"a\\"}}"}')
    assert m == {"created_at": "2026-01-01T10:00:00+00:00", "user": "a", "text": "חחח"}
    assert parse_event('{"event":"pusher:pong","data":{}}') is None
