import json

import httpx
import pytest

from clipfarm import kick

PAGES = {
    "https://kick.com/api/v2/channels/kimi093": {"id": 120489259},
    "https://web.kick.com/api/v1/channels/120489259/videos/abc-1": {"data": {"recording_url": "https://stream.kick.com/x/master.m3u8", "title": "ואלורנט"}},
    "https://kick.com/api/v2/channels/kimi093/videos": [
        {"session_title": "ואלורנט", "duration": 4890000, "start_time": "2026-12-28 17:43:37", "is_live": False, "categories": [{"name": "VALORANT"}], "video": {"uuid": "abc-1", "status": "public"}},
        {"session_title": "hidden", "duration": 1, "is_live": False, "video": {"uuid": "abc-2", "is_private": True}}, {"is_live": True, "video": {"uuid": "abc-3"}}]}


@pytest.fixture
def web(monkeypatch):
    def get(url, **_):
        return httpx.Response(200, text=json.dumps(PAGES[url])) if url in PAGES else httpx.Response(403)
    monkeypatch.setattr(kick.httpx, "get", get)


def test_past_streams(web):
    v, = kick.videos("kimi093")
    assert v["url"] == "https://kick.com/kimi093/videos/abc-1" and v["duration"] == 4890 and v["category"] == "VALORANT" and v["start"] == "2026-12-28T17:43:37Z"


def test_find_video(web):
    assert kick.find_video("https://kick.com/kimi093/videos/abc-1") == {"media": "https://stream.kick.com/x/master.m3u8", "title": "ואלורנט"}


def test_refusal_is_reported_not_bypassed(web):
    with pytest.raises(kick.KickError, match="does not work around"):
        kick.find_video("https://kick.com/kimi093/videos/blocked")
    with pytest.raises(kick.KickError, match="Paste a Kick video"):
        kick.find_video("https://example.com/x")
