"""Whole pipeline on a generated video. Speech recognition is replaced by a fixed transcript here; test_asr.py runs the real engine."""
import json
import time
from pathlib import Path

import pytest
from conftest import make_video
from fastapi.testclient import TestClient

from clipfarm import asr, media
from clipfarm.api import create

LINES = [(2, 6, "היום אנחנו משחקים קצת ביחד"), (30, 34, "אני הולך לבדוק את הבית הגדול"), (54, 58.5, "תראו איך אני הורג אותו עכשיו"),
         (61, 64.4, "כוס אמק איך הוא הרג אותי אני מוחק את המשחק"), (70, 74, "טוב בואו נמשיך הלאה")]


@pytest.fixture
def heard(monkeypatch):
    calls = []
    monkeypatch.setattr(asr, "resolve", lambda s: {"ready": True, "engine": "whisper.cpp", "gpu": True, "model": "test-model.bin"})

    def fake(wav, s, cancel=None, progress=None):
        calls.append(wav)
        return [{"start": a, "end": b, "text": t, "prob": .9, "words": []} for a, b, t in LINES]
    monkeypatch.setattr(asr, "transcribe", fake)
    return calls


def client(app):
    return TestClient(create(app, background=False))


def wait(app, rid, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        j = app.db.one("SELECT * FROM jobs WHERE recording_id=? ORDER BY id DESC", rid)
        if j and j["state"] in ("done", "failed", "cancelled"):
            return j
        time.sleep(.1)
    raise AssertionError(f"timeout: {j}")


def test_full_flow(app, tmp_path, scene, heard):
    v = make_video(tmp_path / "stream.mp4", scene)
    before = v.read_bytes()
    app.pipeline.start()
    c = client(app)
    rid = c.post("/api/recordings/import", json={"path": f'"{v}"'}).json()["id"]
    j = wait(app, rid)
    assert j["state"] == "done", j["error"]
    clips = c.get("/api/clips").json()
    best = clips[0]
    assert best["score"] > 70 and best["start"] < 55 < 66 < best["end"]
    assert c.get(f"/api/clips/{best['id']}/thumb").headers["content-type"] == "image/jpeg"
    d = c.get(f"/api/clips/{best['id']}").json()
    assert len(d["waveform"]) == 700 and max(d["waveform"]) > .5 and any("כוס אמק" in x["text"] for x in d["transcript"])

    # preview supports seeking
    p = c.post(f"/api/clips/{best['id']}/preview").json()
    r = c.get(p["url"], headers={"range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100 and p["start"] <= d["window"]["start"] + .01

    # adjust, favourite, export
    r = c.patch(f"/api/clips/{best['id']}", json={"start": 50, "end": 72, "favorite": True}).json()
    assert r["edited"] == 1 and r["start"] == 50
    assert c.patch(f"/api/clips/{best['id']}", json={"start": 0, "end": 200}).status_code == 200    # clamped to the video, 90 s
    c.patch(f"/api/clips/{best['id']}", json={"start": 50, "end": 72})
    e = c.post("/api/export", json={"favorites": True}).json()
    assert len(e["exported"]) == 1 and not e["failed"]
    out = Path(e["exported"][0]["path"])
    info = media.probe(out)
    assert out.suffix == ".mp4" and info["video"]["width"] == 320 and abs(info["duration"] - 22) < 2.3
    assert v.read_bytes() == before                                         # the original is never touched

    # reprocessing keeps the user's edits and reuses the transcript
    n = len(heard)
    c.post(f"/api/recordings/{rid}/process", json={})
    assert wait(app, rid)["state"] == "done"
    again = c.get(f"/api/clips/{best['id']}").json()
    assert len(heard) == n and again["start"] == 50 and again["favorite"] == 1 and again["export_path"]
    assert sum(1 for x in c.get("/api/clips").json() if x["start"] < 72 and x["end"] > 50) == 1

    # manual clip
    m = c.post("/api/clips", json={"recording_id": rid, "start": 5, "end": 25}).json()
    assert m["manual"] == 1 and m["score"] < 55
    assert c.post("/api/clips", json={"recording_id": rid, "start": 5, "end": 6}).status_code == 400

    # removing an imported video never deletes the file
    assert c.request("DELETE", f"/api/recordings/{rid}", json={"delete_files": True, "confirm": "stream"}).json()["deleted_files"] == 0
    assert v.exists() and out.exists()


def test_chat_import_adds_signal(app, tmp_path, scene, heard):
    v = make_video(tmp_path / "s.mp4", scene)
    app.settings.update({"auto_process": False})
    app.pipeline.start()
    c = client(app)
    rid = c.post("/api/recordings/import", json={"path": str(v)}).json()["id"]
    log = tmp_path / "chat.jsonl"
    log.write_text("\n".join([json.dumps({"time": t, "user": "u", "text": "היי"}) for t in range(0, 88, 3)]
                             + [json.dumps({"time": 66 + i / 5, "user": "u", "text": "חחחחחח"}) for i in range(50)]), "utf-8")
    assert c.post(f"/api/recordings/{rid}/chat", json={"path": str(log)}).json()["messages"] == 80
    assert wait(app, rid)["state"] == "done"
    b = c.get("/api/clips").json()[0]
    assert b["components"]["signals"]["chat"]["value"] > 50


def test_interrupted_job_resumes(app, tmp_path, scene, heard):
    v = make_video(tmp_path / "s.mp4", scene)
    rid = app.import_file(str(v))
    app.db.run("UPDATE jobs SET state='running'")
    from clipfarm.pipeline import Pipeline
    app.pipeline = Pipeline(app)        # what happens on the next start after a crash
    assert app.db.one("SELECT state FROM jobs")["state"] == "queued"
    app.pipeline.start()
    assert wait(app, rid)["state"] == "done"


def test_missing_model_is_reported_not_faked(app, tmp_path, scene):
    v = make_video(tmp_path / "s.mp4", scene)
    rid = app.import_file(str(v))
    app.pipeline.start()
    assert wait(app, rid)["state"] == "done"
    r = app.db.one("SELECT * FROM recordings WHERE id=?", rid)
    assert any("No Whisper model" in n["text"] for n in r["notes"])
    cs = app.db.all("SELECT * FROM clips")
    assert cs and max(x["score"] for x in cs) <= 69


def test_failure_messages(app, tmp_path):
    c = client(app)
    assert "No file" in c.post("/api/recordings/import", json={"path": str(tmp_path / "x.mp4")}).json()["detail"]
    (tmp_path / "bad.mp4").write_bytes(b"nope")
    assert c.post("/api/recordings/import", json={"path": str(tmp_path / "bad.mp4")}).status_code == 400
    assert c.get("/api/clips/999").status_code == 404
    assert c.put("/api/settings", json={"channel": "https://kick.com/Kimi093"}).json()["channel"] == "kimi093"
    assert c.put("/api/settings", json={"llm_url": "https://example.com/v1"}).status_code == 400


def test_secret_is_never_returned(app):
    c = client(app)
    r = c.put("/api/settings", json={"kick_client_id": "id", "kick_client_secret": "s3cret"})
    assert "s3cret" not in r.text and r.json()["has_kick_secret"]
    c.put("/api/settings", json={"kick_client_secret": "", "poll_seconds": 30})
    assert app.settings.get().kick_client_secret == "s3cret"
    c.put("/api/settings", json={"clear_kick_keys": True})
    assert app.settings.get().kick_client_secret == ""


def test_other_websites_are_refused(app):
    c = client(app)
    assert c.post("/api/recorder/stop", headers={"origin": "https://evil.example"}).status_code == 403
    assert c.get("/api/status", headers={"host": "evil.example"}).status_code == 403


def test_learning(app):
    from clipfarm.learning import Preferences
    p = Preferences(app.db)
    app.db.insert("recordings", title="r", source="import", created_at=0)
    rage = {"scream_final": .9, "curse_weight": 9}
    joke = {"laugh_final": .9}
    ids = [app.db.insert("clips", recording_id=1, start=0, end=20, reaction=5, score=60, base_score=60, category="rage", features=f, created_at=0) for f in [rage, joke] * 6]
    for k, i in enumerate(ids[:10]):
        p.rate(app.db.one("SELECT * FROM clips WHERE id=?", i), "perfect" if k % 2 == 0 else "boring")
    a, b = (app.db.one("SELECT score FROM clips WHERE id=?", i)["score"] for i in ids[-2:])
    assert a > 62 and b < 58 and abs(a - 60) <= 15
    assert "laughter" in p.summary()["dislikes"]
    p.reset()
    assert app.db.one("SELECT score FROM clips WHERE id=?", ids[-1])["score"] == 60 and p.summary()["ratings"] == 0
