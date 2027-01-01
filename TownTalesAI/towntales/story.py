"""Story writing and storyboarding.

The model writes; code enforces the format. Scenes are cut from the finished
narration in code, so what is spoken, subtitled and shown can never drift apart.
"""
from __future__ import annotations

import random
import re
from typing import Callable

from . import db
from .llm import LLM

WORDS_PER_SECOND = 2.35  # measured narration pace, pauses included
OPENING = "in this town"

CAMERAS = ["push_in", "pull_out", "pan_left", "pan_right", "tilt_up", "tilt_down", "orbit", "handheld"]
ATMOSPHERES = ["fog", "heavy_fog", "rain", "dust", "snow", "clear"]
SFX = ["none", "boom", "whoosh", "heartbeat", "door_creak", "knock", "footsteps", "bell", "whisper",
       "static", "wind_gust", "drip", "thunder", "scrape"]
MOODS = ["dread", "sorrow", "ritual", "static"]

SUBJECTS = ["the school bus", "the lighthouse", "the phone book", "the water tower", "the barber", "the church bell",
            "the missing posters", "the census", "porch lights", "the lake", "the night nurse", "mirrors", "the radio station",
            "birthdays", "the cemetery caretaker", "streetlights", "the ferry", "family photographs", "the corn fields",
            "the siren test", "the wedding chapel", "the mailman", "basements", "the last house on the road", "the town well",
            "shadows", "names", "the crossing guard", "the swimming pool", "lullabies", "the motel", "the weather report",
            "the elementary school play", "front doors", "the quarry", "the tooth fairy", "the night train", "snowmen",
            "the town clock", "grandmothers", "the drive-in theater", "dogs", "the toll booth", "hide and seek"]
RULES = ["something everyone does at the same minute every night", "a thing nobody will say out loud",
         "a harmless custom outsiders always get wrong", "a number that never changes", "a person everyone pretends to know",
         "a door that must stay open", "something that is replaced every year", "a sound everyone has agreed to ignore",
         "a favor the town asks each newcomer", "a list that is read aloud once a year", "someone who is always one day late",
         "a place children know about and adults deny", "a question you must answer with a lie",
         "something that is counted every morning", "an empty seat that is never offered"]
TWISTS = ["the narrator is the thing the town is protecting itself from", "the rule exists to keep something comfortable, not safe",
          "the listener has already broken the rule by hearing this", "the narrator has been dead or missing for the whole story",
          "the victims are the ones telling people to follow the rule", "what looked like cruelty was mercy",
          "the narrator was the replacement all along", "the danger left years ago and the town is doing it by choice",
          "the person being warned is the narrator's own child", "the record proves the narrator was never born here",
          "the thing they fear is imitating the one person the narrator trusts",
          "the narrator wrote the rule and has forgotten why"]

WRITER = """You write short psychological horror for vertical video, read aloud by one deep, calm narrator.
Your stories work because they are specific and restrained. Rules you never break:
- The first sentence begins with "In this town," and states one impossible or deeply wrong fact as if it were ordinary. It is under 14 words.
- Concrete details only: names, times, objects, numbers. Never say "eerie", "sinister", "unspeakable", "chilling", "little did I know" or "the horror".
- Dread comes from ordinary people behaving calmly about something wrong. No gore, no demons, no jump scares, no dream endings.
- Short spoken sentences, mostly 5 to 14 words. Plain words a listener gets in one pass. No dialogue tags longer than "she said".
- Everything in the story is a clue. The last line changes the meaning of the first line. It is under 14 words, never explained, and never a question or a moral."""


def _obj(**props) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


STR = {"type": "string"}


def clean(text: str) -> str:
    text = (text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
            .replace("—", ", ").replace("–", ", ").replace("…", "..."))
    text = re.sub(r"[*_#\[\]<>{}|`~]", "", text)
    text = re.sub(r"\s+,", ",", text)
    return re.sub(r"\s+", " ", text).strip()


def word_count(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9'’-]+", text))


def problems(text: str, target_seconds: int) -> list[str]:
    want = target_seconds * WORDS_PER_SECOND
    n, out = word_count(text), []
    if not text.lower().startswith(OPENING):
        out.append('The story must start with the words "In this town,".')
    if n < want * 0.84:
        out.append(f"It is {n} words and must be about {round(want)}. Add concrete events, not adjectives.")
    if n > want * 1.16:
        out.append(f"It is {n} words and must be about {round(want)}. Cut whole sentences.")
    first = re.split(r"(?<=[.!?])\s", text)[0]
    if word_count(first) > 20:
        out.append("The first sentence is too long to work as a hook. Keep it under 14 words.")
    return out


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])(?<!\bMr\.)(?<!\bMrs\.)(?<!\bDr\.)(?<!\bSt\.)[\"')]*\s+(?=[\"'(]?[A-Z0-9])", text.strip())
    return [p.strip() for p in parts if p.strip()]


def split_scenes(text: str, target_words: int = 14) -> list[str]:
    """Group sentences into shots of roughly 4 to 8 seconds. Hook and final line stand alone."""
    sentences = split_sentences(text)
    pieces: list[str] = []
    for s in sentences:  # break up sentences too long for one shot, at a comma near the middle
        if word_count(s) > 26:
            cuts = [m.end() for m in re.finditer(r"[,;:]\s", s)]
            if cuts:
                c = min(cuts, key=lambda i: abs(i - len(s) / 2))
                if word_count(s[:c]) >= 6 and word_count(s[c:]) >= 6:
                    pieces += [s[:c].strip(), s[c:].strip()]
                    continue
        pieces.append(s)
    if len(pieces) <= 2:
        return pieces
    hook, body, last = pieces[0], pieces[1:-1], pieces[-1]
    scenes, cur = [], ""
    for p in body:
        if cur and word_count(cur) + word_count(p) > target_words + 5:
            scenes.append(cur)
            cur = p
        else:
            cur = f"{cur} {p}".strip()
        if word_count(cur) >= target_words:
            scenes.append(cur)
            cur = ""
    if cur:
        if scenes and word_count(cur) < 6:
            scenes[-1] += " " + cur
        else:
            scenes.append(cur)
    return [hook, *scenes, last]


def write_story(llm: LLM, topic: str, target_seconds: int, seed: int,
                report: Callable[[float, str], None]) -> dict:
    """Returns {title, premise, text}."""
    rng = random.Random(seed)
    words = round(target_seconds * WORDS_PER_SECOND)
    used = "\n".join(f"- {i['title']}: {i['premise']}" for i in db.recent_ideas(15))
    seeds = "\n".join(f"{n}. {rng.choice(SUBJECTS)}; {rng.choice(RULES)}; {t}"
                      for n, t in enumerate(rng.sample(TWISTS, 3), 1))
    about = f"\nEvery concept must be about: {topic.strip()}\n" if topic.strip() else ""
    report(0.05, "Inventing three ideas")
    plan = llm.ask(WRITER, f"""Invent three different concepts for an "In this town" story. Use these ingredients as starting points, one line per concept, and bend them freely:
{seeds}
{about}
For each: a title of 2 to 5 words, the rule or fact that is wrong with the town, the true explanation that the last line reveals, and that last line itself. The explanation must be something the listener could have worked out from the clues but will not.
{('Do not repeat or resemble these earlier stories:' + chr(10) + used) if used else ''}
Then pick the number of the concept whose ending is the most surprising and still makes sense.""",
                   _obj(concepts={"type": "array", "minItems": 3, "maxItems": 3,
                                  "items": _obj(title=STR, wrong_fact=STR, explanation=STR, last_line=STR)},
                        best={"type": "integer", "minimum": 1, "maximum": 3}), seed, 0.95, 900)
    c = plan["concepts"][plan["best"] - 1]

    ask = f"""Write the full narration for this story.
Title: {c['title']}
What is wrong with the town: {c['wrong_fact']}
The truth, revealed only by the last line: {c['explanation']}
Last line, which you may sharpen: {c['last_line']}

Length: {words} words, give or take 8. That is about {max(9, words // 9)} short sentences.
Shape: the hook; what everyone in town does about it; one person by name it happened to; what the narrator did or noticed; a detail that does not fit; the last line.
First person, past or present tense, one narrator. Write only the spoken words, as one paragraph."""
    best, best_bad, text = None, 99, ""
    for attempt in range(4):
        base = 0.25 + attempt * 0.15
        report(base, "Writing the narration" if not attempt else f"Rewriting, pass {attempt + 1}")
        prompt = ask if not text else (f"{ask}\n\nYour last draft was:\n{text}\n\nFix this and keep everything that works:\n- "
                                       + "\n- ".join(problems(text, target_seconds)))
        text = clean(llm.ask(WRITER, prompt, _obj(narration=STR), seed + attempt + 1, 0.8, 900,
                             lambda n, b=base: report(b + 0.14 * min(1, n / (words * 5.5)), "Writing the narration"))["narration"])
        bad = problems(text, target_seconds)
        if len(bad) < best_bad:
            best, best_bad = text, len(bad)
        if not bad:
            break
    if not best.lower().startswith(OPENING):
        raise RuntimeError('The story model did not open with "In this town". Generate again, or write the story yourself.')
    if word_count(best) > 62 * WORDS_PER_SECOND:
        raise RuntimeError("The story model kept writing stories longer than 60 seconds. Generate again, or pick a shorter length.")
    return {"title": clean(c["title"]).strip('"'), "premise": clean(c["wrong_fact"]), "text": best}


DIRECTOR = """You are the cinematographer of a psychological horror short. You describe single still frames for an image model.
Each description is one or two plain sentences naming who or what is in frame, what they are doing, where, and the light. Describe only what a camera can see.
Never mention text, signs with words, captions, sound, feelings or camera gear. No gore. Vary the shots: wide, medium, close on an object, over the shoulder, from above."""


def storyboard(llm: LLM, title: str, text: str, seed: int, report: Callable[[float, str], None]) -> dict:
    """Character and setting bible plus one shot per scene."""
    parts = split_scenes(text)
    report(0.0, "Casting the story")
    bible = llm.ask(DIRECTOR, f"""Story "{title}":
{text}

Define the look that every frame will share.
- people: the 1 or 2 people who appear most. The narrator counts if they can be shown. Give each a one-word id (their name, or "Narrator"), and a fixed look: age, build, hair, face, and exact clothes with colors. Keep it under 35 words.
- setting: the town and its main location, with the era, buildings, season and weather, under 35 words.
- palette: three or four colors and the light, under 15 words.
- mood: the music that fits.""",
                    _obj(people={"type": "array", "minItems": 1, "maxItems": 2, "items": _obj(id=STR, look=STR)},
                         setting=STR, palette=STR, mood={"enum": MOODS}), seed, 0.6, 600)
    ids = [clean(p["id"]) for p in bible["people"]]
    listing = "\n".join(f"{i}. {p}" for i, p in enumerate(parts, 1))
    report(0.35, "Planning the shots")
    shot = _obj(visual=STR, people={"type": "array", "maxItems": 2, "items": {"enum": ids}},
                camera={"enum": CAMERAS}, atmosphere={"enum": ATMOSPHERES}, sfx={"enum": SFX})
    shots = llm.ask(DIRECTOR, f"""Story "{title}", cut into {len(parts)} scenes:
{listing}

People: {'; '.join(f'{i}: {p["look"]}' for i, p in zip(ids, bible['people']))}
Setting: {bible['setting']}

Give exactly {len(parts)} shots, one per scene, in order. For each:
- visual: the frame, showing what that scene's words are about. Refer to people by id.
- people: ids of the people visible in the frame, empty if none.
- camera, atmosphere, and one sound effect that matches the words, or none. Use most of the camera moves at least once and never the same one twice in a row.
Shot 1 must stop someone scrolling: one clear, wrong image. The last shot must show the twist.""",
                    _obj(shots={"type": "array", "minItems": len(parts), "maxItems": len(parts), "items": shot}),
                    seed + 50, 0.7, 260 * len(parts),
                    lambda n: report(0.35 + 0.65 * min(1, n / (330 * len(parts))), "Planning the shots"))["shots"]
    return {
        "bible": {"people": [{"id": i, "look": clean(p["look"])} for i, p in zip(ids, bible["people"])],
                  "setting": clean(bible["setting"]), "palette": clean(bible["palette"]), "mood": bible["mood"]},
        "scenes": [{"id": db.new_id(), "text": p, "visual": clean(s["visual"]), "people": list(dict.fromkeys(s["people"])),
                    "camera": s["camera"], "atmosphere": s["atmosphere"], "sfx": s["sfx"],
                    "seed": seed + 100 + n} for n, (p, s) in enumerate(zip(parts, shots))],
    }
