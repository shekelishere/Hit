import hashlib
import time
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
    d = pipeline.new_doc("x", options={"image_style": "film"})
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


def test_story_lands_on_its_twist():
    last = "He was never guarding them from the lake."
    body = [f"Line {n} says something else entirely." for n in range(8)]
    assert story.land([*body, last, "The door clicked shut."], last).endswith(last)
    assert story.land(body, last).endswith(last)
    assert story.land([body[0], last, *body[1:]], last).count(last) == 1


def test_examples_meet_their_own_rules_and_cannot_be_copied():
    for e in story.EXEMPLARS:
        assert len(e["beats"]) == 6 and e["truth"] and e["trick"]
        assert len(e["story"].split(".")[0].split()) <= 14
        assert any("copies" in p for p in story.problems(e["story"], 45))
    assert not story.copied(TALE)


class FakeWriter:
    """Answers like the model does, including its habit of writing on after the last line."""

    def __init__(self):
        self.prompts = []

    def ask(self, system, user, schema, *a, **k):
        self.prompts.append(user)
        want = schema["properties"]
        if "number" in want:
            return {"number": 2}
        if "beats" in want:
            return {"subject": "s", "hook": "In this town, the ferry leaves with nobody on board.", "beats": ["b"] * 5, "last_line": "The ferryman rowed past my house.", "title": "Low Water"}
        return {"narration": ["In this town, the ferry leaves with nobody on board."] + [f"On day {n} Anna carried two lamps to the dock." for n in range(7)] + ["The ferryman rowed past my house.", "Then it was quiet."]}


@pytest.mark.parametrize("topic", ["", "the ferry never stops"])
def test_write_story_varies_the_twist(topic):
    from towntales import db
    db.init()
    seen = set()
    for seed in range(4):
        s = story.write_story(FakeWriter(), topic, 32, seed, lambda p, m: None)
        assert s["text"].endswith("rowed past my house.")
        truth = next(e["truth"] for e in story.EXEMPLARS if e["truth"] in s["premise"])
        assert truth not in seen
        seen.add(truth)
        db.remember_idea(s["title"], s["premise"])


def test_town_picture_only_guides_shots_that_show_the_town(tmp_path):
    from PIL import Image
    from towntales import images, pipeline
    d = pipeline.new_doc(options={"image_style": "roblox"})
    d["bible"] = {"people": [], "setting": "a street", "palette": "blue", "mood": "dread"}
    out, inn = ({"visual": "A door.", "people": [], "seed": 1, "shows_town": t} for t in (True, False))
    assert "reference image 1" in images.scene_prompt(out, d["bible"]) and "reference image" not in images.scene_prompt(inn, d["bible"])
    before = [pipeline.image_hash(d, s) for s in (out, inn)]
    d["bible"]["seed"] = 5  # a new town picture
    after = [pipeline.image_hash(d, s) for s in (out, inn)]
    assert before[0] != after[0] and before[1] == after[1]
    Image.linear_gradient("L").resize((432, 768)).save(tmp_path / "place.png")
    views = {images.town_view(tmp_path / "place.png", n, tmp_path / f"{n}.png").read_bytes() for n in range(6)}
    assert len(views) == 6 and Image.open(tmp_path / "0.png").size == (432, 768)


def test_picture_style_changes_the_prompt_and_makes_pictures_stale():
    from towntales import images, pipeline
    d = pipeline.new_doc(options={"image_style": "roblox"})
    d["bible"] = {"people": [{"id": "Hale", "look": "old man"}], "setting": "a street", "palette": "blue", "mood": "dread"}
    scene = {"visual": "Hale waits.", "people": ["Hale"], "seed": 1, "shows_town": True}
    assert "Roblox" in images.scene_prompt(scene, d["bible"], "roblox")
    before = pipeline.image_hash(d, scene)
    d["options"]["image_style"] = "film"
    assert pipeline.image_hash(d, scene) != before and "35mm" in images.scene_prompt(scene, d["bible"], "film")


def test_people_named_in_a_shot_are_always_in_it():
    assert story.in_frame({"people": [], "visual": "The narrator climbs toward Dale."}, ["Narrator", "Dale"]) == ["Narrator", "Dale"]
    assert story.in_frame({"people": ["Dale"], "visual": "A hand on a rail."}, ["Narrator", "Dale"]) == ["Dale"]


def test_worker_loads_its_libraries_while_watching_and_ends_with_the_server():
    """Loading numpy and friends used to deadlock on Windows while the worker watched its parent."""
    import subprocess
    import sys
    child = "import os,sys,time;from towntales import worker;worker._exit_with_parent(int(sys.argv[1]));import towntales.pipeline;print('loaded',os.getpid(),flush=True);time.sleep(60)"
    parent = ("import os,subprocess,sys;p=subprocess.Popen([sys.executable,'-c',sys.argv[1],str(os.getpid())],stdout=subprocess.PIPE,text=True);"
              "print(p.stdout.readline(),flush=True);os._exit(0)")
    started = time.time()
    r = subprocess.run([sys.executable, "-c", parent, child], capture_output=True, text=True, timeout=50)  # pipes close only when the child is gone too
    assert "loaded" in r.stdout and time.time() - started < 45


def test_weather_does_not_change_between_shots():
    assert story.steady_weather(["heavy_fog", "rain", "snow", "rain", "dust", "heavy_fog"]) == ["fog", "rain", "rain", "rain", "dust", "heavy_fog"]


@pytest.mark.parametrize("spoken,low,high", [(25.4, 30, 32), (40, 44, 48), (52, 54, 60)])
def test_short_stories_are_stretched_to_thirty_seconds(monkeypatch, spoken, low, high):
    from towntales import tts
    monkeypatch.setattr(tts, "synthesize", lambda text, *a: (np.zeros(int(spoken / 6 * tts.RATE), np.float32), [{"w": "x", "s": 0.0, "e": 0.3}]))
    db.init()
    doc = pipeline.new_doc(options={"image_style": "film"})
    doc["scenes"] = [{"id": f"{n:012x}", "text": f"Line {n}."} for n in range(6)]
    pid = db.create_project(doc) if hasattr(db, "create_project") else db.new_project(doc)
    job = {"project_id": pid, "params": {}}
    p = pipeline.Pipeline(job, lambda **k: None, lambda: False)
    p.stages = ["voice"]
    plan = p.narrate()
    assert low <= plan["seconds"] <= high
    ends = [s["end"] for s in plan["scenes"]]
    assert ends == sorted(ends) and ends[-1] == plan["seconds"]


# --- the animated stage ---
def staged(lines=(("Narrator", "In this town, stars land in the garden."), ("Ollie", "Mine is hot!"), ("Narrator", "I never told Nora.")), **shot):
    from towntales import script
    who = {"kind": "boy", "skin": "peach", "hair": "spiky", "hair_color": "brown", "top": "red", "pattern": "plain", "bottom": "trousers", "bottom_color": "navy", "extra": []}
    d = pipeline.new_doc(options={"image_style": "stage"})
    d["bible"] = {"people": [{"id": n, "kind": "boy", "avatar": script.avatar(who), "color": "#ffd95a", "seed": 0} for n in ("Me", "Ollie", "Nora")], "mood": "playful", "seed": 0, "turn": f"{2:012x}"}
    base = {"place": "street", "time": "day", "weather": "none", "crowd": False, "party": False, "cast": [{"id": "Ollie", "action": "idle", "emotion": "happy", "hold": "none"}],
            "feature": "none", "feature_text": "", "hold_text": "", "effect": "none", "label": ""}
    d["scenes"] = [{"id": f"{n:012x}", "text": t, "visual": "", "people": ["Ollie"], "shows_town": False, "camera": "wide", "atmosphere": "clear", "sfx": "none", "seed": n,
                    "shot": {**base, "speaker": w, **shot}} for n, (w, t) in enumerate(lines)]
    return d


def test_a_typed_script_keeps_its_speakers():
    from towntales import script
    got = script.parse("In this town, doors knock back.\nOllie: Who is it?\nNarrator: Nobody ever asks twice. They just run.")
    assert [x["who"] for x in got] == ["Narrator", "Ollie", "Narrator"] and got[2]["text"].endswith("run.")
    assert script.parse(script.as_text(got)) == got


def test_direction_puts_speakers_on_screen_and_keeps_cutting():
    from towntales import script
    lines = [{"who": "Narrator", "text": "In this town, dogs can talk."}, {"who": "Nora", "text": "Mine sings."}, {"who": "Narrator", "text": "Ollie fell in the lake."}]
    shot = {"place": "kitchen", "time": "day", "cast": [], "feature": "none", "camera": "close", "effect": "fireworks", "crowd": True, "sfx": "none", "label": "", "writing": ""}
    out = script.direct(lines, [dict(shot) for _ in lines], {"people": [{"id": n} for n in ("Me", "Nora", "Ollie")], "season": "snow", "time": "day"}, 2)
    assert out[1]["cast"][0]["id"] == "Nora" and out[1]["cast"][0]["action"] == "talk" and out[2]["cast"][0]["id"] == "Ollie"
    cams = [s["camera"] for s in out]
    assert cams[0] == "wide" and all(a != b for a, b in zip(cams, cams[1:]))
    assert {s["weather"] for s in out} == {"snow"} and all(s["effect"] != "fireworks" for s in out if s["place"] not in script.OUTDOORS)


def test_characters_get_their_own_voices_and_long_scenes_get_a_second_angle():
    d = staged()
    assert pipeline.voice_of(d, d["scenes"][0])[0] == "auto" and pipeline.voice_of(d, d["scenes"][1])[0] == "cast_boy"
    p = pipeline.Pipeline({"project_id": db.create_project(d), "params": {}}, lambda **k: None, lambda: False)
    plan = {"scenes": [{"id": s["id"], "start": i * 5.0, "end": i * 5 + 5.0, "voice": i * 5.0} for i, s in enumerate(d["scenes"])], "words": [{"w": "a", "s": 2.4, "e": 2.6, "who": "Narrator"}], "seconds": 15.0}
    shots = p.film_script(plan)["shots"]
    assert len(shots) == 6 and shots[0]["end"] == shots[1]["start"] and shots[0]["camera"] != shots[1]["camera"] and shots[1]["t0"] == 0.0


def test_only_the_edited_stage_scene_goes_stale():
    d = staged()
    before = [pipeline.image_hash(d, s) for s in d["scenes"]]
    d["scenes"][1]["shot"] = {**d["scenes"][1]["shot"], "place": "lake"}
    after = [pipeline.image_hash(d, s) for s in d["scenes"]]
    assert [a == b for a, b in zip(before, after)] == [True, False, True]


def test_stage_lists_match_the_renderer():
    """Every choice the writer can make has to exist in the 3D stage."""
    import re
    from towntales import script
    src = lambda f: (config.ROOT / "frontend" / "src" / "stage" / f).read_text(encoding="utf-8")  # noqa: E731
    avatar, props, sets, film = src("avatar.ts"), src("props.ts"), src("sets.ts"), src("stage.ts")
    for names, code in ((script.PLACES, sets), (script.PROPS[1:], props), (script.FEATURES, props), (script.ACTIONS[1:], avatar), (script.EMOTIONS, avatar), (script.EXTRAS, avatar), (script.HAIR[:-1], avatar), (script.CAMERAS, film), (script.EFFECTS, film)):
        assert [n for n in names if not re.search(rf"\b{n}\b", code)] == []


def test_every_effect_makes_a_sound():
    from towntales import script, sound
    for name in script.SOUNDS[1:]:
        assert np.abs(sound.sfx(name, np.random.default_rng(1))[0]).max() > 0.1, name


def test_playful_score_stops_at_the_turn():
    from towntales import sound
    y = np.abs(sound.playful(20, 9, 17, 3)).max(1)
    sr = sound.SR
    assert y[:9 * sr].max() > 0.2 and y[int(9.1 * sr):int(9.3 * sr)].max() < 0.35 * y[:9 * sr].max() and y[14 * sr:16 * sr].max() > 0.05


def test_built_in_ideas_are_complete():
    from towntales.tales import IDEAS, TALES
    assert len({i["title"] for i in IDEAS}) == len(IDEAS) >= 18 and all(i["hook"].startswith("In this town,") and len(i) == 9 for i in IDEAS)
    assert all(t["lines"][0].startswith("Narrator: In this town,") and len(t["beats"]) == 6 for t in TALES)


def test_direction_follows_the_words():
    from towntales import script
    who = {"people": [{"id": "Me", "kind": "boy"}, {"id": "Mayor", "kind": "man"}], "season": "none", "time": "day"}
    shot = lambda place, feature="none", label="", *cast: {"see": "", "place": place, "time": "day", "cast": [{"id": c, "action": "clap", "emotion": "happy", "hold": "none"} for c in cast], "feature": feature, "camera": "medium", "effect": "none", "sfx": "none", "label": label, "writing": ""}  # noqa: E731
    lines = [{"who": w, "text": t} for w, t in (("Narrator", "In this town, names grow flowers."), ("Mayor", "I shout mine all day!"), ("Narrator", "Now he cannot find his door."), ("Narrator", "Weeds grow in the park."),
                                                ("Narrator", "The old ship went down."), ("Narrator", "Three years later, I came back."))]
    out = script.direct(lines, [shot("street", "none", "Name Day", "Me"), shot("street", "none", "", "Mayor"), shot("living_room", "well", "", "Me"), shot("living_room"), shot("black", "rock"), shot("street", "none", "3 years later", "Me")], who, 5)
    assert [a["id"] for a in out[2]["cast"]] == ["Mayor"] and out[2]["feature"] == "door"  # no well indoors
    assert out[0]["feature"] == "flower_patch" and out[3]["place"] == "park" and out[4]["place"] == "beach" and out[4]["feature"] == "rock"
    assert out[0]["label"] == "" and out[5]["label"] == "3 years later"
    assert out[1]["cast"][0]["action"] != out[2]["cast"][0]["action"]


def test_people_dress_for_their_role_and_look_different():
    from towntales import script
    p = {x["id"]: x["avatar"] for x in script.dress(["Me", "Mayor", "Fisherman", "Mum"], {"Me": "boy", "Mayor": "man", "Fisherman": "old_man", "Mum": "woman"}, 4)}
    assert "badge" in p["Mayor"]["extra"] and "sailor_hat" in p["Fisherman"]["extra"] and p["Me"]["skin"] == p["Mum"]["skin"]
    assert len({a["top"] for a in p.values()}) == 4


def test_only_things_in_the_picture_are_on_stage():
    from towntales import script
    who = {"people": [{"id": "Me", "kind": "boy"}, {"id": "Ollie", "kind": "boy"}, {"id": "Grandpa", "kind": "old_man"}], "season": "none", "time": "day"}
    shot = lambda see, place, feature, *cast: {"see": see, "place": place, "time": "day", "cast": [{"id": c, "action": "wave", "emotion": "happy", "hold": "flower"} for c in cast], "feature": feature, "camera": "medium", "effect": "none", "sfx": "none", "label": "", "writing": ""}  # noqa: E731
    lines = [{"who": w, "text": t} for w, t in (("Narrator", "In this town, your shadow tells the truth."), ("Ollie", "I chased mine up a tree!"), ("Narrator", "Grandpa is asleep."))]
    out = script.direct(lines, [shot("A boy and his shadow.", "school_hall", "none", "Me"), shot("Ollie runs.", "school_hall", "none", "Ollie"), shot("He rests in the garden.", "park", "fridge", "Me")], who, 2)
    assert out[1]["place"] == "park" and out[1]["feature"] == "tree" and out[1]["cast"][0]["action"] == "run" and out[1]["cast"][0]["hold"] == "none"
    assert [a["id"] for a in out[2]["cast"]] == ["Grandpa"] and out[2]["cast"][0]["action"] == "sleep" and out[2]["feature"] != "fridge"


def test_a_hung_stage_page_is_opened_again(tmp_path, monkeypatch):
    """One page is frozen and the other killed in the middle of a film. The film must still be whole."""
    import os
    import signal
    import subprocess
    import wave
    from towntales import render, stage
    if not stage.browser() or not hasattr(signal, "SIGSTOP"):
        pytest.skip("needs a browser on Linux")
    with wave.open(str(tmp_path / "a.wav"), "wb") as w:
        w.setparams((1, 2, 48000, 0, "NONE", ""))
        w.writeframes(bytes(2 * 48000 * 4))
    shot = {"id": "a", "text": "", "speaker": "Narrator", "place": "street", "time": "day", "weather": "none", "cast": [], "feature": "none", "camera": "wide", "effect": "none", "start": 0, "end": 4}
    script = {"people": [], "shots": [shot], "words": [], "seconds": 4, "seed": 1, "subtitles": {"on": False, "size": 80, "y": 0.5, "color": "#ffffff"}}
    pages, real = [], stage._launch
    monkeypatch.setattr(stage, "_launch", lambda *a: pages.append(real(*a)) or pages[-1])
    monkeypatch.setattr(stage, "QUIET", 8)
    hit = []

    def report(f, m):
        if m.startswith("Frame") and not hit:
            hit.append(m)
            kids = subprocess.run(["pgrep", "-f", stage_profile(pages[1])], capture_output=True, text=True).stdout.split()
            for pid in kids:
                os.kill(int(pid), signal.SIGSTOP)
            pages[0].kill()
    stage_profile = lambda p: next(a for a in p.args if a.startswith("--user-data-dir=")).split("=")[1]  # noqa: E731
    out = tmp_path / "film.mp4"
    stage.run(script, {}, report, lambda: False, tmp_path / "a.wav", out, encoder="cpu", quality="draft", size=(270, 480))
    assert len(pages) >= 3
    seen = subprocess.run([render.ffmpeg(), "-i", str(out), "-map", "0:v", "-f", "null", "-"], capture_output=True, text=True).stderr
    assert "frame=  120" in seen


def test_a_thing_fills_the_picture_only_when_the_line_is_about_it():
    from towntales import script
    who = {"people": [{"id": "Me", "kind": "boy"}, {"id": "Grandad", "kind": "old_man"}], "season": "none", "time": "day"}
    shot = lambda feature, who_: {"see": f"Grandad by the {feature}.", "place": "living_room", "time": "day", "cast": [{"id": who_, "action": "idle", "emotion": "calm", "hold": "none"}], "feature": feature, "camera": "detail", "effect": "none", "sfx": "none", "label": "", "writing": ""}  # noqa: E731
    lines = [{"who": "Narrator", "text": t} for t in ("In this town, shadows tell the truth.", "Grandad's shadow is always small.", "Nobody sat in the armchair.")]
    out = script.direct(lines, [shot("table", "Grandad"), shot("table", "Grandad"), shot("armchair", "Me")], who, 2)
    assert out[0]["camera"] == "wide" and out[1]["camera"] == "close"


def test_default_score_is_light_then_silent_then_swells():
    from towntales import sound
    sr = sound.SR
    y = sound.storybook(36, 14.5, 23.2, 31, 5)
    level = lambda a, b: np.sqrt((y[int(a * sr):int(b * sr)] ** 2).mean())  # noqa: E731
    bass = sound._filt(y, "low", 150, 4)
    assert level(21.8, 22.9) < 0.05 * level(1, 14) and level(23.3, 29) > 2 * level(1, 14) < level(31.2, 34.5)
    assert np.sqrt((bass[sr:14 * sr] ** 2).mean()) < 0.1 * level(1, 14)


def test_every_kind_of_story_has_the_same_narrator():
    from towntales import pipeline
    for tone in ("heart", "creepy"):
        assert pipeline.voice_of({"options": {"voice": "auto", "voice_speed": 1.0, "voice_pitch": 0.0, "tone": tone, "image_style": "stage"}, "bible": {"people": []}}, {})[0] == "auto"
