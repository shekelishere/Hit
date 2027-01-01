import hashlib
import http.server
import threading

import numpy as np
import pytest

from towntales import config, db, models, pipeline, sound, story, subtitles

TALE = ("In this town, nobody answers the door after nine. My mother taught me that before she taught me to read. "
        "Every night at 9:04 somebody knocks three times. It is never loud. Mr. Hale opened his in March, and the next morning "
        "his house was for sale. Nobody asked where he went. Last week I forgot my keys and got home late, so I knocked. "
        "The lights went out in every window on the street. I have been knocking ever since.")


def test_scene_split_keeps_every_word_and_isolates_hook_and_twist():
    scenes = story.split_scenes(TALE)
    assert " ".join(scenes) == TALE
    assert scenes[0] == "In this town, nobody answers the door after nine."
    assert scenes[-1] == "I have been knocking ever since."
    assert 5 <= len(scenes) <= 10
    assert all(story.word_count(s) <= 27 for s in scenes)


def test_titles_do_not_end_sentences():
    assert story.split_sentences("Mr. Hale left. Mrs. Dunn saw.") == ["Mr. Hale left.", "Mrs. Dunn saw."]


def test_story_rules():
    assert story.problems(TALE, 38) == []
    assert any("must start" in p for p in story.problems("Once upon a time.", 30))
    assert any("Cut" in p for p in story.problems(TALE * 3, 30))


def test_clean_strips_markup():
    assert story.clean("In this town\u2014**always** \u201cquiet\u201d\u2026") == 'In this town, always "quiet"...'


def words(text, step=0.3):
    return [{"w": w, "s": i * step, "e": i * step + 0.25} for i, w in enumerate(text.split())]


def test_caption_groups_cover_all_words_in_order_without_overlap():
    w = words(TALE)
    g = subtitles.group_words(w)
    assert [x for c in g for x in c["words"]] == w
    assert all(a["e"] <= b["s"] for a, b in zip(g, g[1:]))
    assert all(len(c["words"]) <= 4 for c in g)


def test_caption_highlight_follows_the_voice():
    cap = subtitles.Captions(words("nobody answers"), "#FF0000", 90, 0.6)
    def red_centre(t):
        f = np.full((config.HEIGHT, config.WIDTH, 3), 90, np.uint8)
        cap.draw(f, t)
        mask = (f[..., 2] > 200) & (f[..., 1] < 60)
        return np.argwhere(mask)[:, 1].mean()
    assert red_centre(0.2) < config.WIDTH / 2 < red_centre(0.4)


def test_srt_format():
    assert subtitles.srt(words("In this town,")).startswith("1\n00:00:00,000 --> 00:00:01,200\nIn this town,")


@pytest.mark.parametrize("name", [s for s in story.SFX if s != "none"] + ["riser"])
def test_every_effect_makes_sound(name):
    x, _ = sound.sfx(name, np.random.default_rng(1))
    assert np.isfinite(x).all() and 0.1 < np.abs(x).max() <= 1.001 and len(x) > sound.SR * 0.2


@pytest.mark.parametrize("mood", story.MOODS)
def test_score_rests_before_the_twist(mood):
    x = sound.score(mood, 20, 15, 4)
    rms = lambda a, b: np.sqrt((x[int(a * sound.SR):int(b * sound.SR)] ** 2).mean())  # noqa: E731
    assert len(x) == 20 * sound.SR and np.abs(x).max() <= 0.81
    assert rms(14.85, 14.95) < 0.4 * rms(12, 14)


def doc():
    d = pipeline.new_doc("x")
    d["bible"] = {"people": [{"id": "Hale", "look": "old man"}], "setting": "a street", "palette": "blue", "mood": "dread"}
    d["scenes"] = [{"id": "a" * 12, "text": "In this town.", "visual": "Hale waits", "people": ["Hale"], "camera": "push_in", "atmosphere": "fog", "sfx": "none", "seed": 1},
                   {"id": "b" * 12, "text": "He left.", "visual": "a door", "people": [], "camera": "orbit", "atmosphere": "fog", "sfx": "none", "seed": 2}]
    return d


def test_only_affected_pictures_go_stale():
    d = doc()
    a, b = (pipeline.image_hash(d, s) for s in d["scenes"])
    d["bible"]["people"][0]["look"] = "young man"
    assert pipeline.image_hash(d, d["scenes"][0]) != a and pipeline.image_hash(d, d["scenes"][1]) == b
    v = pipeline.video_hash(d)
    d["options"]["subtitle_color"] = "#000000"
    assert pipeline.video_hash(d) != v and pipeline.image_hash(d, d["scenes"][1]) == b


def test_interrupted_jobs_resume_and_give_up_after_three_crashes():
    j = db.create_job("generate", None, {})
    for _ in range(2):
        assert db.claim_next_job()["id"] == j["id"]
        db.requeue_interrupted()
        assert db.get_job(j["id"])["status"] == "queued"
    db.claim_next_job()
    db.requeue_interrupted()
    assert db.get_job(j["id"])["status"] == "failed"


def test_disk_check_refuses_before_downloading(monkeypatch):
    monkeypatch.setattr(models, "free_bytes", lambda: 6_000_000_000)
    with pytest.raises(models.DownloadError, match="Not enough disk space"):
        models.check_disk(models.missing("qwen3.5-9b"))


def test_download_resumes_and_verifies(tmp_path):
    data = np.random.default_rng(0).bytes(3_000_000)
    ranges = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            r = self.headers.get("Range")
            ranges.append(r)
            start = int(r[6:-1]) if r else 0
            self.send_response(206 if r else 200)
            self.send_header("Content-Length", str(len(data) - start))
            self.end_headers()
            self.wfile.write(data[start:])

        def log_message(self, *_):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    dest = tmp_path / "m.bin"
    (tmp_path / "m.bin.part").write_bytes(data[:1_000_000])
    models.fetch(f"http://127.0.0.1:{srv.server_port}/m", dest, expected_sha=hashlib.sha256(data).hexdigest())
    assert dest.read_bytes() == data and ranges == ["bytes=1000000-"]
    srv.shutdown()
