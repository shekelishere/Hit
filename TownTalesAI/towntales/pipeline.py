"""Turns a project document into a finished video, redoing only what changed.

Every artefact is stored with a hash of its inputs. Editing one line re-narrates
one scene; regenerating one picture redraws one picture; a job that was cut off
by a restart picks up at the first missing piece.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import time
from pathlib import Path
from typing import Callable

import numpy as np

from . import config, db, depth, images, render, script, sound, stage, story, subtitles, tts
from .llm import LLM

LEAD_IN, GAP, GAP_BEFORE_LAST, TAIL = 0.12, 0.26, 0.8, 4.0  # the music gets the last seconds to itself
STAGE_GAP, TURN_GAP, CUT = 0.2, 0.75, 2.9   # the stage talks quicker, breathes at the turn, and cuts inside long shots
MIN_SECONDS, MAX_SECONDS = 30.0, 60.0
RENDER_KEYS = ("subtitles", "subtitle_color", "subtitle_size", "subtitle_position", "fog", "grain", "motion", "encoder", "video_quality")
MIX_KEYS = ("music_mood", "music_volume", "sfx_volume", "music_file")
OPTION_KEYS = ("voice", "voice_speed", "voice_pitch", "target_seconds", "image_quality", "image_style", "tone", *RENDER_KEYS, *MIX_KEYS)


def digest(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]


def new_doc(topic: str = "", text: str = "", title: str = "", options: dict | None = None) -> dict:
    opts = {**{k: v for k, v in db.get_settings().items() if k in OPTION_KEYS}, **(options or {})}
    return {"title": title, "premise": "", "topic": topic, "draft_text": text, "bible": None, "scenes": [],
            "seed": random.randrange(1, 2**30), "options": opts}


def folder(pid: str) -> Path:
    p = config.PROJECTS / pid
    p.mkdir(parents=True, exist_ok=True)
    return p


# --- what each artefact depends on ---
def size_of(doc: dict) -> tuple[int, int]:
    return config.IMAGE_SIZES[doc["options"]["image_quality"]]


def style_of(doc: dict) -> str:
    return doc["options"].get("image_style", "film")  # projects made before styles existed are film


def is_stage(doc: dict) -> bool:
    return style_of(doc) == "stage"


def longest(doc: dict) -> float:
    """Sixty seconds, unless a longer length was asked for."""
    t = doc["options"]["target_seconds"]
    return MAX_SECONDS if t <= 60 else t * 1.2


def person(doc: dict, pid: str) -> dict | None:
    return next((p for p in doc["bible"]["people"] if p["id"] == pid), None)


def voice_of(doc: dict, scene: dict) -> tuple[str, float, float]:
    """Voice, speed and pitch for a line. On the stage every character has their own."""
    o = doc["options"]
    voice, speed, pitch = o["voice"], o["voice_speed"], o["voice_pitch"]
    if voice == "auto":
        speed, pitch = speed * 1.03, pitch + 2  # one narrator for every kind of story
    who = (scene.get("shot") or {}).get("speaker", script.NARRATOR)
    p = person(doc, who) if who != script.NARRATOR and is_stage(doc) else None
    if p:
        _, pace, tone = tts.CAST[p.get("kind", "man")]
        lean = (int(digest(p["id"])[:4], 16) % 5 - 2) * 0.35  # two men in one story should not sound the same
        voice, speed, pitch = f"cast_{p.get('kind', 'man')}", pace, tone + lean
    return voice, round(speed, 3), round(pitch, 2)


def shot_hash(doc: dict, scene: dict) -> str:
    who = {a["id"] for a in scene["shot"]["cast"]}
    return digest("stage", 1, scene["shot"], scene["camera"], [p["avatar"] for p in doc["bible"]["people"] if p["id"] in who], doc["seed"])


def place_hash(doc: dict) -> str:
    return digest("place", images.place_prompt(doc["bible"], style_of(doc)), size_of(doc), doc["seed"], doc["bible"].get("seed", 0))


def person_hash(doc: dict, person: dict) -> str:
    return digest("person", images.person_prompt(person, doc["bible"], style_of(doc)), size_of(doc), doc["seed"], person.get("seed", 0))


def image_hash(doc: dict, scene: dict) -> str:
    if is_stage(doc) != bool(scene.get("shot")):
        return "other style"
    if is_stage(doc):
        return shot_hash(doc, scene)
    people = [person_hash(doc, p) for p in doc["bible"]["people"] if p["id"] in scene["people"]]
    return digest("image", images.scene_prompt(scene, doc["bible"], style_of(doc)), size_of(doc), scene["seed"], people,
                  place_hash(doc) if scene.get("shows_town", True) else "")


def voice_hash(doc: dict, scene: dict, fit: float = 1.0) -> str:
    return digest("voice", scene["text"], *voice_of(doc, scene), round(fit, 3))


def video_hash(doc: dict) -> str:
    o = doc["options"]
    if is_stage(doc) != bool(doc["scenes"][0].get("shot")):
        return "other style"
    if is_stage(doc):
        keys = ("subtitles", "subtitle_color", "subtitle_size", "subtitle_position", "encoder", "video_quality", *MIX_KEYS)
        return digest("film", [[s["id"], s["sfx"], voice_hash(doc, s), shot_hash(doc, s)] for s in doc["scenes"]], {k: o.get(k) for k in keys},
                      doc["bible"]["mood"], doc["bible"].get("turn"), [p.get("color") for p in doc["bible"]["people"]], doc["seed"])
    return digest("video", [[s["id"], s["camera"], s["atmosphere"], s["sfx"], voice_hash(doc, s), image_hash(doc, s)] for s in doc["scenes"]],
                  {k: o.get(k) for k in (*RENDER_KEYS, *MIX_KEYS)}, doc["bible"]["mood"], doc["seed"])


def fresh(assets: dict, pid: str, key: str, hash_: str) -> bool:
    a = assets.get(key)
    return bool(a and a["hash"] == hash_ and (folder(pid) / a["file"]).exists())


class Pipeline:
    # Share of the progress bar for each stage, close to measured time.
    WEIGHTS = {"story": 0.10, "voice": 0.06, "images": 0.56, "depth": 0.03, "sound": 0.03, "video": 0.22}
    STAGE_WEIGHTS = {"story": 0.34, "voice": 0.12, "images": 0.04, "sound": 0.05, "video": 0.45}

    def __init__(self, job: dict, update: Callable[..., None], cancelled: Callable[[], bool]):
        self.job, self.update, self.cancelled = job, update, cancelled
        self.pid = job["project_id"]
        self.doc = db.get_project(self.pid)
        if not self.doc:
            raise RuntimeError("This project was deleted.")
        self.dir = folder(self.pid)
        self.stages: list[str] = []
        if is_stage(self.doc):
            self.WEIGHTS = self.STAGE_WEIGHTS
        self.last = 0.0

    def report(self, stage: str, part: float, message: str) -> None:
        if self.cancelled():
            raise InterruptedError
        total = sum(self.WEIGHTS[s] for s in self.stages)
        before = sum(self.WEIGHTS[s] for s in self.stages[:self.stages.index(stage)])
        value = (before + self.WEIGHTS[stage] * min(1, max(0, part))) / total
        now = time.monotonic()
        if now - self.last > 0.25 or part >= 1 or part == 0:
            self.last = now
            self.update(stage=stage, progress=round(value, 4), message=message)

    def run(self) -> None:
        p = self.job["params"]
        target = p.get("target", "video")
        if target == "scene":
            self.stages = ["images"]
            if is_stage(self.doc):
                self.sketch(only=p["scene_id"])
            else:
                self.draw(only=p["scene_id"])
            return
        staged = is_stage(self.doc)
        other_kind = bool(self.doc["scenes"]) and staged != bool(self.doc["scenes"][0].get("shot"))
        if other_kind and not self.doc.get("draft_text") and not p.get("rewrite"):  # the style was switched: keep the words, plan the pictures again
            self.doc["draft_text"] = script.as_text([{"who": (s.get("shot") or {}).get("speaker", script.NARRATOR) if staged else script.NARRATOR, "text": s["text"]} for s in self.doc["scenes"]])
        need_story = not self.doc["scenes"] or p.get("rewrite") or self.doc.get("draft_text")
        self.stages = (["story"] if need_story else []) + ({"story": [], "images": ["voice", "images"]}.get(
            target, ["voice", "sound", "video"] if staged else ["voice", "images", "depth", "sound", "video"]))
        if need_story:
            self.write(fresh_story=bool(p.get("rewrite")))
        if target == "story":
            return
        plan = self.narrate()
        if staged:
            if target == "images":
                self.sketch()
                return
            self.sound(plan)
            self.film(plan)
            return
        self.draw()
        if target == "images":
            return
        self.measure_depth()
        self.sound(plan)
        self.render(plan)

    # --- stages ---
    def write(self, fresh_story: bool) -> None:
        doc, model = self.doc, db.get_settings()["story_model"]
        self.report("story", 0, "Waking the story writer")
        seed = random.randrange(1, 2**30) if fresh_story else doc["seed"]
        if is_stage(doc):
            self.write_script(model, seed, "" if fresh_story else doc.get("draft_text") or "")
            return
        own = story.clean(doc.get("draft_text") or "") if not fresh_story else ""
        with LLM(model, self.cancelled) as llm:
            if own:
                text, title, premise = own, doc["title"] or "Untitled story", doc["premise"]
            else:
                s = story.write_story(llm, doc["topic"], doc["options"]["target_seconds"], seed,
                                      lambda f, m: self.report("story", 0.6 * f, m))
                text, title, premise = s["text"], s["title"], s["premise"]
            board = story.storyboard(llm, title, text, seed, style_of(doc), lambda f, m: self.report("story", 0.6 + 0.4 * f, m))
        if not own:
            db.remember_idea(title, premise)
        doc.update(title=title, premise=premise, draft_text="", seed=seed, **board)
        self.doc = db.save_project(self.pid, doc)
        self.report("story", 1, "Story ready")

    def write_script(self, model: str, seed: int, own: str) -> None:
        doc, tone, target = self.doc, self.doc["options"].get("tone", "heart"), self.doc["options"]["target_seconds"]
        with LLM(model, self.cancelled) as llm:
            tell = lambda f, m: self.report("story", 0.45 * f, m)  # noqa: E731
            if own.strip():
                lines = script.parse(own)
                s = {"title": doc["title"] or "Untitled story", "premise": doc["premise"], "lines": lines, "turn": round(len(lines) * (0.45 if tone == "heart" else 0.9))}
            else:
                s = (script.write_tale if tone == "heart" else script.write_creepy)(llm, doc["topic"], target, seed, tell)
            board = script.board(llm, s["title"], s["lines"], s["turn"], tone, seed, lambda f, m: self.report("story", 0.45 + 0.55 * f, m))
        if not own.strip():
            db.remember_idea(s["title"], s["premise"])
        doc.update(title=s["title"], premise=s["premise"], draft_text="", seed=seed, **board)
        self.doc = db.save_project(self.pid, doc)
        self.report("story", 1, "Story ready")

    def narrate(self) -> dict:
        """Speaks every scene, nudging the pace once if the total misses 30 to 60 seconds."""
        scenes, staged, most = self.doc["scenes"], is_stage(self.doc), longest(self.doc)
        turn = next((i for i, s in enumerate(scenes) if s["id"] == (self.doc["bible"] or {}).get("turn")), -1) if staged else -1

        # The music goes quiet and then swells on one line, a little past halfway from the turn to the last line.
        start = turn if turn > 0 else len(scenes) // 2
        lift = min(len(scenes) - 1, start + max(1, round(0.6 * (len(scenes) - 1 - start))))

        def gap_after(i: int) -> float:
            if i == len(scenes) - 1:
                return TAIL
            if i == len(scenes) - 2:
                return GAP_BEFORE_LAST
            if i + 1 == lift:
                return TURN_GAP
            return GAP if not staged else TURN_GAP if i + 1 == turn else STAGE_GAP
        basis = digest([voice_hash(self.doc, s) for s in scenes])
        before = (db.get_assets(self.pid).get("plan") or {"meta": {}})["meta"]
        fit = before["fit"] if before.get("basis") == basis else 1.0
        for attempt in range(3):
            clips = []
            for i, s in enumerate(scenes):
                self.report("voice", i / len(scenes), f"Narrating scene {i + 1} of {len(scenes)}")
                key, h = f"voice:{s['id']}", voice_hash(self.doc, s, fit)
                file = f"voice_{s['id']}.wav"
                assets = db.get_assets(self.pid)
                if fresh(assets, self.pid, key, h):
                    audio, _ = sound.read_wav(self.dir / file)
                    words = assets[key]["meta"]["words"]
                else:
                    audio, words = tts.synthesize(s["text"], (v := voice_of(self.doc, s))[0], v[1] * fit, v[2])
                    sound.write_wav(self.dir / file, audio, tts.RATE)
                    db.set_asset(self.pid, key, file, h, {"words": words, "seconds": len(audio) / tts.RATE})
                clips.append((audio, words))
            spoken = sum(len(a) for a, _ in clips) / tts.RATE
            pauses = LEAD_IN + sum(gap_after(i) for i in range(len(scenes)))
            total = spoken + pauses
            if total > most and fit < 1.2:
                fit = min(1.2, fit * spoken / max(5, most - 0.7 - pauses))
            elif total < MIN_SECONDS and fit > 0.85:
                fit = max(0.85, fit * spoken / (MIN_SECONDS + 0.5 - pauses))
            else:
                break
        # A story still just short of the minimum gets longer pauses, up to half a second each.
        breath = min(0.5, max(0.0, MIN_SECONDS + 0.1 - total) / len(clips))
        t, plan = LEAD_IN, {"scenes": [], "words": [], "fit": fit, "basis": basis}
        for i, (audio, words) in enumerate(clips):
            length = len(audio) / tts.RATE
            gap = gap_after(i) + breath
            start = 0.0 if i == 0 else plan["scenes"][-1]["end"]
            # The next picture arrives during the pause, just ahead of its first word.
            end = t + length + (gap if i == len(clips) - 1 else max(0.05, gap - 0.12))
            plan["scenes"].append({"id": scenes[i]["id"], "start": round(start, 3), "end": round(end, 3), "voice": round(t, 3)})
            plan["words"] += [{"w": w["w"], "s": round(w["s"] + t, 3), "e": round(w["e"] + t, 3),
                               **({"who": scenes[i]["shot"]["speaker"]} if staged else {})} for w in words]
            t += length + gap
        plan["seconds"] = round(round(t * config.FPS) / config.FPS, 4)
        plan["scenes"][-1]["end"] = plan["seconds"]
        plan["lift"] = plan["scenes"][lift]["voice"] - 0.2
        plan["spoken"] = round(plan["scenes"][-1]["voice"] + len(clips[-1][0]) / tts.RATE, 3)
        self.clips = [a for a, _ in clips]
        (self.dir / "captions.srt").write_text(subtitles.srt(plan["words"]), encoding="utf-8")
        db.set_asset(self.pid, "plan", "captions.srt", digest(plan), plan)
        self.report("voice", 1, f"Narration is {plan['seconds']:.0f} seconds")
        return plan

    # --- the animated stage ---
    def film_script(self, plan: dict | None = None) -> dict:
        """What the stage needs to play the story. Without a plan, every scene simply lasts three seconds."""
        doc, o = self.doc, self.doc["options"]
        plan = plan or {"scenes": [{"id": s["id"], "start": i * 3.0, "end": i * 3 + 3.0} for i, s in enumerate(doc["scenes"])], "words": [], "seconds": len(doc["scenes"]) * 3.0}
        shots = []
        for s, p in zip(doc["scenes"], plan["scenes"]):
            base = {**s["shot"], "id": s["id"], "text": s["text"], "camera": s["camera"], "t0": p["start"], "t1": p["end"]}
            length, hold = p["end"] - p["start"], any(a["action"] in ("lie", "sleep") for a in s["shot"]["cast"])
            if length > CUT and not hold and s["camera"] not in ("orbit", "pull_out"):  # a second angle on the same moment
                inside = [w["s"] for w in plan["words"] if p["start"] + 1.1 < w["s"] < p["end"] - 1.1]
                middle = min(inside, key=lambda x: abs(x - p["start"] - length * 0.52), default=p["start"] + length / 2)
                other = {"wide": "medium", "medium": "close", "close": "medium", "push_in": "medium", "over_shoulder": "close", "low": "close", "high": "medium", "detail": "medium", "behind": "close"}[s["camera"]]
                if not s["shot"]["cast"]:
                    other = "detail" if s["shot"]["feature"] != "none" and s["camera"] != "detail" else "low"
                shots += [{**base, "start": p["start"], "end": middle - 0.03}, {**base, "start": middle - 0.03, "end": p["end"], "camera": other, "label": ""}]
            else:
                shots.append({**base, "start": p["start"], "end": p["end"]})
        return {"people": [{"id": p["id"], "look": p["avatar"], "color": p.get("color")} for p in doc["bible"]["people"]], "shots": shots, "words": plan["words"], "seconds": plan["seconds"],
                "seed": doc["seed"] % 100000, "subtitles": {"on": o["subtitles"], "size": o["subtitle_size"], "y": o["subtitle_position"], "color": o["subtitle_color"]}}

    def _stills(self, play: dict, only: str | None = None) -> dict:
        """One picture per scene for the apps, taken where its action has landed."""
        assets, out = db.get_assets(self.pid), {}
        for s in self.doc["scenes"]:
            if only in (None, s["id"]) and not fresh(assets, self.pid, f"image:{s['id']}", shot_hash(self.doc, s)):
                shot = next(x for x in play["shots"] if x["id"] == s["id"])
                out[s["id"]] = (shot["start"] + min(0.9, (shot["end"] - shot["start"]) * 0.7), self.dir / f"image_{s['id']}.jpg")
        return out

    def _store_stills(self, stills: dict) -> None:
        for s in self.doc["scenes"]:
            if s["id"] in stills:
                db.set_asset(self.pid, f"image:{s['id']}", f"image_{s['id']}.jpg", shot_hash(self.doc, s), {"width": 540, "height": 960})

    def sketch(self, only: str | None = None) -> None:
        play = self.film_script()
        stills = self._stills(play, only)
        if stills:
            stage.run(play, stills, lambda f, m: self.report("images", f, m), self.cancelled, size=(540, 960))
            self._store_stills(stills)
        self.report("images", 1, "Scenes ready")

    def film(self, plan: dict) -> None:
        o, play = self.doc["options"], self.film_script(plan)
        h, stills = video_hash(self.doc), self._stills(play)
        if stills:
            stage.run(play, stills, lambda f, m: self.report("video", f * 0.04, m), self.cancelled, size=(540, 960))
            self._store_stills(stills)
        poster = self.dir / "poster.jpg"
        stage.run(play, {"poster": (min(1.0, plan["seconds"] / 2), poster)}, lambda f, m: self.report("video", 0.04 + f * 0.94, m), self.cancelled,
                  self.dir / "mix.wav", self.dir / "video.mp4", o["encoder"], o["video_quality"])
        self._finish(h)

    def _finish(self, h: str) -> None:
        info = render.probe(self.dir / "video.mp4")
        if (info["width"], info["height"]) != (config.WIDTH, config.HEIGHT) or not info["has_audio"]:
            raise RuntimeError(f"The finished video failed its check: {info}")
        db.set_asset(self.pid, "video", "video.mp4", h, {**info, "bytes": (self.dir / "video.mp4").stat().st_size})
        self.report("video", 1, "Video ready")

    def _stage_cues(self, plan: dict) -> tuple[list, float | None]:
        """Sounds that follow what is seen, and the moment the music turns."""
        cues, turn, last_place = [], None, None
        ids = [s["id"] for s in self.doc["scenes"]]
        serious = ids.index(self.doc["bible"]["turn"]) if self.doc["bible"].get("turn") in ids else 0
        for i, (s, p) in enumerate(zip(self.doc["scenes"], plan["scenes"])):
            shot, t = s["shot"], p["start"]
            acts = {a["action"] for a in shot["cast"]}
            if s["id"] == self.doc["bible"].get("turn"):
                turn = t - 0.35
            if s["sfx"] != "none" and not (i < serious and s["sfx"] in ("heartbeat", "boom", "riser")):  # nothing heavy under the jokes
                cues.append((t + 0.15, s["sfx"]))
            if "run_hug" in acts or "hug" in acts:
                cues.append((t + (0.45 if "run_hug" in acts else 0.05), "chime"))
            elif acts & {"jump", "fall"} and s["sfx"] == "none":
                cues.append((t + 0.1, "boing"))
            if shot.get("label") or shot["effect"] in ("surprise", "question"):
                cues.append((t + 0.02, "pop"))
            if i and (shot["place"] != last_place or acts & {"run", "cartwheel", "run_hug"}):
                cues.append((t + 0.04, "whoosh"))
            last_place = shot["place"]
        return cues, turn

    def draw(self, only: str | None = None) -> None:
        doc, size = self.doc, size_of(self.doc)
        scenes = [s for s in doc["scenes"] if only in (None, s["id"])]
        if not scenes:
            raise RuntimeError("That scene no longer exists.")
        used = {p for s in scenes for p in s["people"]}
        todo = []
        if any(s.get("shows_town", True) for s in scenes):
            todo.append(("place", "place.png", place_hash(doc), images.place_prompt(doc["bible"], style_of(doc)), [], doc["seed"] + doc["bible"].get("seed", 0), "Building the town"))
        refs = {}
        for i, p in enumerate(doc["bible"]["people"]):
            file = f"person_{i}.png"
            refs[p["id"]] = file
            if p["id"] in used:
                todo.append((f"person:{i}", file, person_hash(doc, p), images.person_prompt(p, doc["bible"], style_of(doc)), [],
                             doc["seed"] + 11 + i + p.get("seed", 0), f"Casting {p['id']}"))
        for s in scenes:
            n = doc["scenes"].index(s) + 1
            files = [refs[p["id"]] for p in doc["bible"]["people"] if p["id"] in s["people"]] + (["place.png"] if s.get("shows_town", True) else [])
            todo.append((f"image:{s['id']}", f"image_{s['id']}.png", image_hash(doc, s), images.scene_prompt(s, doc["bible"], style_of(doc)),
                         files, s["seed"], f"Scene {n} of {len(doc['scenes'])}"))
        assets = db.get_assets(self.pid)
        todo = [x for x in todo if not fresh(assets, self.pid, x[0], x[2])]
        for i, (key, file, h, prompt, files, seed, label) in enumerate(todo):
            paths = [images.town_view(self.dir / f, seed, self.dir / "town_view.png") if f == "place.png" else self.dir / f for f in files]
            images.generate(prompt, size, seed, paths, self.dir / file,
                            lambda f, m, i=i, l=label: self.report("images", (i + f) / len(todo), f"{l}: {m.lower()}"), self.cancelled)
            db.set_asset(self.pid, key, file, h, {"width": size[0], "height": size[1]})
        self.report("images", 1, "Pictures ready")

    def measure_depth(self) -> None:
        scenes = self.doc["scenes"]
        for i, s in enumerate(scenes):
            self.report("depth", i / len(scenes), f"Reading depth, scene {i + 1} of {len(scenes)}")
            assets = db.get_assets(self.pid)
            h = assets[f"image:{s['id']}"]["hash"]
            if not fresh(assets, self.pid, f"depth:{s['id']}", h):
                depth.estimate(self.dir / f"image_{s['id']}.png", self.dir / f"depth_{s['id']}.png")
                db.set_asset(self.pid, f"depth:{s['id']}", f"depth_{s['id']}.png", h)
        self.report("depth", 1, "Depth ready")

    def sound(self, plan: dict) -> None:
        self.report("sound", 0, "Scoring and mixing")
        doc, o = self.doc, self.doc["options"]
        twist = plan["scenes"][-1]["start"] if len(plan["scenes"]) > 1 else plan["seconds"] * 0.8
        cues, turn = self._stage_cues(plan) if is_stage(doc) else ([(0.0, "boom")], None)
        for i, (s, p) in [] if is_stage(doc) else enumerate(zip(doc["scenes"], plan["scenes"])):
            if s["sfx"] != "none" and not (i == 0 and s["sfx"] == "boom"):
                cues.append((p["start"] + (0.35 if i == 0 else 0.1), s["sfx"]))
            elif i and s["sfx"] == "none" and i % 2:
                cues.append((p["start"] + render.FADE / 2, "whoosh"))
        mood = "storybook" if o["music_mood"] == "auto" else o["music_mood"]
        if len(plan["scenes"]) > 1 and mood not in ("storybook", "playful"):
            cues += [(twist - 0.35, "riser"), (twist + 0.1, "boom")]
        music = None
        if o.get("music_file"):
            music = config.MUSIC / Path(o["music_file"]).name
            if not music.exists():
                raise RuntimeError(f"The music file {music.name} is missing from {config.MUSIC}.")
        sound.mix([(p["voice"], c) for p, c in zip(plan["scenes"], self.clips)], cues, plan["seconds"], twist, mood, music,
                  o["music_volume"], o["sfx_volume"], doc["seed"], self.dir / "mix.wav", turn, plan["lift"], plan["spoken"])
        self.report("sound", 1, "Sound mixed")

    def render(self, plan: dict) -> None:
        o = self.doc["options"]
        h = video_hash(self.doc)
        shots = [render.Shot(s, self.dir / f"image_{s['id']}.png", self.dir / f"depth_{s['id']}.png", p["start"], p["end"], i)
                 for i, (s, p) in enumerate(zip(self.doc["scenes"], plan["scenes"]))]
        caps = subtitles.Captions(plan["words"], o["subtitle_color"], int(o["subtitle_size"]), float(o["subtitle_position"])) if o["subtitles"] else None
        r = render.Renderer(shots, caps, plan["seconds"], o["fog"], o["grain"], o["motion"])
        r.run(self.dir / "mix.wav", self.dir / "video.mp4", o["encoder"], o["video_quality"],
              lambda f, m: self.report("video", f * 0.98, m), self.cancelled, max(2, (os.cpu_count() or 4)))
        depth.imwrite(self.dir / "poster.jpg", r.frame(min(r.total - 1, 24)), (1, 88))
        self._finish(h)


def public_view(doc: dict) -> dict:
    """The project as the apps see it, with what exists and what is out of date."""
    pid, assets = doc["id"], db.get_assets(doc["id"])
    root = config.PROJECTS / pid
    out = {**doc, "job": None}
    if doc["scenes"] and doc["bible"]:
        vid, plan = assets.get("video"), assets.get("plan")
        times = {p["id"]: p for p in plan["meta"]["scenes"]} if plan else {}
        out["scenes"] = []
        for s in doc["scenes"]:
            a = assets.get(f"image:{s['id']}")
            out["scenes"].append({**s, "image": a and a["updated"], "image_stale": bool(a and a["hash"] != image_hash(doc, s)),
                                  "start": times.get(s["id"], {}).get("start"), "end": times.get(s["id"], {}).get("end")})
        if vid and (root / "video.mp4").exists():
            out["video"] = {**vid["meta"], "version": vid["updated"], "stale": vid["hash"] != video_hash(doc)}
        out["seconds"] = plan["meta"]["seconds"] if plan else None
    out.setdefault("video", None)
    out["words"] = sum(story.word_count(s["text"]) for s in doc["scenes"])
    out["estimate"] = round(out["words"] / story.WORDS_PER_SECOND) if out["words"] else None
    return out
