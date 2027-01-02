import json
import time

import pytest
from fastapi.testclient import TestClient

from towntales import auth, config, db, engines, models, push, server, tailscale
from tests.test_units import TALE, doc


def client(port):
    return TestClient(server.app, base_url=f"http://localhost:{port}" if port == config.LOCAL_PORT else f"https://pc.tail1234.ts.net:{port}")


@pytest.fixture
def pc():
    auth._failures.clear()
    with client(config.LOCAL_PORT) as c:
        yield c


@pytest.fixture
def phone(pc):
    return client(config.REMOTE_PORT)


@pytest.fixture
def installed(monkeypatch):
    monkeypatch.setattr(models, "missing", lambda s, stills=None: [])
    monkeypatch.setattr(engines, "find", lambda n: "x")


def pair(pc, phone, name="Pixel"):
    code = pc.post("/api/pair/start").json()["code"]
    r = phone.post("/api/pair/claim", json={"code": code, "name": name})
    assert r.status_code == 200, r.text
    return code


def test_remote_port_is_closed_until_paired(pc, phone):
    private = [r.path for r in server.app.routes if getattr(r, "methods", None) and "GET" in r.methods and r.path.startswith("/api/")
               and r.path not in ("/api/session", "/api/{rest:path}")]
    assert len(private) > 10
    for path in private:
        assert phone.get(path.replace("{pid}", "a" * 12).replace("{sid}", "b" * 12)).status_code == 401, path
    assert phone.get("/api/session").json()["paired"] is False
    pair(pc, phone)
    assert phone.get("/api/projects").status_code == 200


def test_spoofed_headers_do_not_make_a_phone_local(pc, phone):
    r = phone.get("/api/projects", headers={"Host": f"localhost:{config.LOCAL_PORT}", "X-Forwarded-For": "127.0.0.1", "Tailscale-User-Login": "me"})
    assert r.status_code == 401


def test_cookie_is_hardened(pc, phone):
    code = pc.post("/api/pair/start").json()["code"]
    c = phone.post("/api/pair/claim", json={"code": code, "name": "x"}, headers={"X-Forwarded-Proto": "https"}).headers["set-cookie"].lower()
    assert "httponly" in c and "secure" in c and "samesite=strict" in c


def test_codes_work_once_expire_and_are_rate_limited(pc, phone):
    code = pair(pc, phone)
    assert client(config.REMOTE_PORT).post("/api/pair/claim", json={"code": code, "name": "b"}).status_code == 400
    code = pc.post("/api/pair/start").json()["code"]
    with db.connect() as c:
        c.execute("UPDATE pairing SET expires=?", (time.time() - 1,))
    assert phone.post("/api/pair/claim", json={"code": code, "name": "b"}).status_code == 400
    codes = [phone.post("/api/pair/claim", json={"code": "WRNGCDE2", "name": "b"}).status_code for _ in range(10)]
    assert codes[-1] == 429


def test_phone_cannot_pair_others_or_use_pc_only_actions(pc, phone):
    pair(pc, phone)
    assert phone.post("/api/pair/start").status_code == 403
    assert phone.post("/api/tailscale/enable").status_code == 403


def test_revoked_phone_is_locked_out(pc, phone):
    pair(pc, phone)
    pc.delete(f"/api/devices/{pc.get('/api/devices').json()['devices'][0]['id']}")
    assert phone.get("/api/projects").status_code == 401


def test_other_websites_cannot_drive_the_local_port(pc):
    assert pc.post("/api/pair/start", headers={"Origin": "https://evil.example"}).status_code == 403
    assert pc.get("/api/projects", headers={"Host": "evil.example:8787"}).status_code == 403
    assert pc.post("/api/pair/start", headers={"Origin": f"http://localhost:{config.LOCAL_PORT}"}).status_code == 200


def test_create_needs_models(pc):
    r = pc.post("/api/projects", json={})
    assert r.status_code == 409 and "Download models" in r.json()["detail"]


def test_create_validates_own_story(pc, installed):
    assert pc.post("/api/projects", json={"text": "Once upon a time " * 20}).status_code == 422
    assert pc.post("/api/projects", json={"text": "In this town nothing."}).status_code == 422
    r = pc.post("/api/projects", json={"text": TALE, "title": "Nine"}).json()
    assert r["job"]["status"] == "queued" and r["title"] == "Nine"


def test_batch_queues_every_idea(pc, installed):
    assert len(pc.post("/api/batch", json={"topics": ["a", " ", "b"]}).json()["ids"]) == 2
    assert len(pc.post("/api/batch", json={"count": 4}).json()["ids"]) == 4
    assert sum(j["status"] == "queued" for j in pc.get("/api/jobs").json()) == 6


def test_editing_scenes_and_conflicts(pc, installed):
    pid = db.create_project(doc())
    p = pc.get(f"/api/projects/{pid}").json()
    scenes = [{k: v for k, v in s.items() if k not in ("image", "image_stale", "start", "end")} for s in p["scenes"]]
    scenes[1]["text"] = "He stayed."
    scenes.append({**scenes[1], "id": "c" * 12, "seed": 0})
    r = pc.patch(f"/api/projects/{pid}", json={"rev": p["rev"], "scenes": scenes})
    assert r.status_code == 200 and r.json()["scenes"][1]["text"] == "He stayed." and r.json()["scenes"][2]["seed"] > 0
    assert pc.patch(f"/api/projects/{pid}", json={"rev": p["rev"], "title": "x"}).status_code == 409
    rev = r.json()["rev"]
    assert pc.patch(f"/api/projects/{pid}", json={"rev": rev, "scenes": [{**scenes[0], "text": "Hello."}]}).status_code == 422
    pc.post(f"/api/projects/{pid}/generate", json={})
    assert pc.patch(f"/api/projects/{pid}", json={"rev": rev, "title": "x"}).status_code == 409


def test_the_app_can_send_back_what_it_received(pc):
    """The web app posts scenes with their read-only fields still on them."""
    pid = db.create_project(doc())
    p = pc.get(f"/api/projects/{pid}").json()
    assert pc.patch(f"/api/projects/{pid}", json={k: p[k] for k in ("rev", "title", "bible", "scenes", "options")} | {"title": "T"}).status_code == 200


def test_cancel_and_retry(pc, installed):
    jid = pc.post("/api/projects", json={}).json()["job"]["id"]
    assert pc.post(f"/api/jobs/{jid}/cancel").json()["status"] == "cancelled"
    assert pc.post(f"/api/jobs/{jid}/retry").json()["status"] == "queued"


def test_video_supports_ranges_and_download(pc):
    pid = db.create_project({**doc(), "title": "The Nine O'Clock Knock"})
    d = config.PROJECTS / pid
    d.mkdir(parents=True)
    (d / "video.mp4").write_bytes(bytes(range(256)) * 8)
    r = pc.get(f"/api/projects/{pid}/video.mp4", headers={"Range": "bytes=10-19"})
    assert r.status_code == 206 and r.content == bytes(range(10, 20))
    assert "The%20Nine%20OClock%20Knock.mp4" in pc.get(f"/api/projects/{pid}/video.mp4?download=true").headers["content-disposition"]


def test_paths_cannot_escape(pc):
    assert pc.get("/..%2f..%2frequirements.txt").status_code == 404
    assert pc.get("/api/projects/..%2f..%2f/video.mp4").status_code == 404


def test_push_rejects_arbitrary_urls(pc):
    sub = {"endpoint": "https://192.168.1.1/x", "keys": {"p256dh": "a", "auth": "b"}}
    assert pc.post("/api/push/subscribe", json=sub).status_code == 422


def test_push_is_encrypted_for_the_phone(pc, monkeypatch):
    """A stand-in push service receives the message; the phone's keys decrypt it."""
    import base64
    import http.server
    import os
    import threading

    import http_ece
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            got["body"], got["auth"] = self.rfile.read(int(self.headers["Content-Length"])), self.headers["Authorization"]
            self.send_response(201)
            self.end_headers()

        def log_message(self, *_):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("TOWNTALES_EXTRA_PUSH_HOSTS", "127.0.0.1")
    key, secret = ec.generate_private_key(ec.SECP256R1()), os.urandom(16)
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()  # noqa: E731
    pub = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    pc.post("/api/push/subscribe", json={"endpoint": f"http://127.0.0.1:{srv.server_port}/p", "keys": {"p256dh": b64(pub), "auth": b64(secret)}}).raise_for_status()
    assert push.send("Ready", "Watch it", "/project/1") == 1
    assert json.loads(http_ece.decrypt(got["body"], private_key=key, auth_secret=secret, version="aes128gcm"))["title"] == "Ready"
    assert got["auth"].startswith("vapid ")
    srv.shutdown()


@pytest.mark.parametrize("replies,state", [
    ({"status": {"BackendState": "NeedsLogin"}}, "stopped"),
    ({"status": {"BackendState": "Running", "Self": {"DNSName": "pc.t.ts.net."}, "CertDomains": None}}, "no_https"),
    ({"status": {"BackendState": "Running", "Self": {"DNSName": "pc.t.ts.net."}, "CertDomains": ["pc.t.ts.net"]}, "serve": {}}, "off"),
    ({"status": {"BackendState": "Running", "Self": {"DNSName": "pc.t.ts.net."}, "CertDomains": ["pc.t.ts.net"]},
      "serve": {"Web": {"pc.t.ts.net:443": {"Handlers": {"/": {"Proxy": f"http://127.0.0.1:{config.REMOTE_PORT}"}}}}}}, "on")])
def test_tailscale_states(monkeypatch, replies, state):
    import subprocess
    monkeypatch.setattr(tailscale, "_cmd", lambda: ["tailscale"])
    monkeypatch.setattr(tailscale, "_run", lambda *a, **k: subprocess.CompletedProcess(a, 0, json.dumps(replies.get(a[0], {})), ""))
    assert tailscale.status()["state"] == state
