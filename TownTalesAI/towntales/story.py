"""Story writing and storyboarding.

The model writes; code enforces the format. Scenes are cut from the finished
narration in code, so what is spoken, subtitled and shown can never drift apart.
"""
from __future__ import annotations

import random
import re
from typing import Callable

from . import db
from .exemplars import EXEMPLARS
from .llm import LLM

WORDS_PER_SECOND = 2.35  # measured narration pace, pauses included
OPENING = "in this town"

CAMERAS = ["push_in", "pull_out", "pan_left", "pan_right", "tilt_up", "tilt_down", "orbit", "handheld"]
ATMOSPHERES = ["fog", "heavy_fog", "rain", "dust", "snow", "clear"]
SFX = ["none", "boom", "whoosh", "heartbeat", "door_creak", "knock", "footsteps", "bell", "whisper",
       "static", "wind_gust", "drip", "thunder", "scrape"]
MOODS = ["dread", "sorrow", "ritual", "static"]

SUBJECTS = ["the lighthouse", "the phone book", "the water tower", "the barber", "the church bell", "the census",
            "the night nurse", "mirrors", "the radio station", "the cemetery caretaker", "streetlights", "the ferry",
            "the corn fields", "the wedding chapel", "the mailman", "the last house on the road", "the town well",
            "shadows", "first names", "the crossing guard", "the swimming pool", "lullabies", "the weather report",
            "the school play", "house numbers", "the quarry", "the tooth fairy", "the night train", "snowmen",
            "the town clock", "grandmothers", "the drive-in theater", "the toll booth", "hide and seek", "the lost and found",
            "the piano teacher", "porch swings", "the ice cream truck", "the elevator", "the babysitter", "scarecrows",
            "the blood drive", "the spelling bee", "the laundromat", "the ticket window", "choir practice"]
WRITER = """You write short psychological horror for vertical video, read aloud by one deep, calm narrator.

Your rules:
- Sentence one begins "In this town," and states a fact that is plainly strange, in calm words, under 12 words. A listener must think: wait, why?
- Every sentence is a concrete event or object: a name, a time, a number, a thing someone did. Each one follows from the last.
- People behave calmly and kindly about something wrong. No gore, demons, blood, screams, shadows, figures, dreams or madness. Never say eerie, sinister, chilling, strange, horror or nightmare.
- Short spoken sentences, mostly 4 to 14 words, in plain words.
- Clues are ordinary details that only mean something afterwards.
- The last line is one short, plain sentence under 12 words. It gives the one fact that changes what the whole story meant. It never explains, never asks, never says "I was the ghost" in any form."""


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
    if n > min(want * 1.25, 59 * WORDS_PER_SECOND):
        out.append(f"It is {n} words and must be about {round(want)}. Cut whole sentences.")
    if len(lifted := copied(text)) > 2:
        out.append(f'It copies the example: "{lifted[0]}". Use new events, objects and names.')
    first = re.split(r"(?<=[.!?])\s", text)[0]
    if word_count(first) > 20:
        out.append("The first sentence is too long to work as a hook. Keep it under 14 words.")
    return out


def _runs(text: str, n: int = 6) -> set[tuple]:
    w = re.findall(r"[a-z0-9']+", text.lower())
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def copied(text: str) -> list[str]:
    """Runs of six words lifted from the examples, not counting the fixed opening."""
    body = re.sub(r"^in this town,?\s*", "", text, flags=re.I)
    mine = _runs(body)
    return [" ".join(r) for e in EXEMPLARS for r in mine & _runs(e["story"])]


def land(lines: list[str], last: str) -> str:
    """Ends the story on its twist: the model likes to keep talking after it."""
    bag = lambda t: set(re.findall(r"[a-z0-9']+", t.lower()))  # noqa: E731
    same = [i for i, x in enumerate(lines) if len(bag(x) & bag(last)) >= 0.7 * max(len(bag(x)), len(bag(last)), 1)]
    if not same:
        return " ".join([*lines, last])
    return " ".join(lines[:same[-1] + 1] if same[-1] >= len(lines) * 0.6 else lines)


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
    """Returns {title, premise, text, draft}."""
    rng = random.Random(seed)
    words = round(target_seconds * WORDS_PER_SECOND)
    ideas = db.recent_ideas(15)
    used = "\n".join(f"- {i['title']}: {i['premise']}" for i in ideas)
    recent = " ".join(i["premise"] for i in ideas[:6])
    picks = rng.sample([e for e in EXEMPLARS if e["truth"] not in recent], 4)  # a batch should not repeat a twist
    if topic.strip():  # the idea is fixed, so find the outline that fits it
        report(0.03, "Choosing a twist")
        menu = "\n".join(f"{n}. {e['trick']}" for n, e in enumerate(picks, 1))
        fit = llm.ask(WRITER, f"Story idea: In this town, {topic.strip()}\n\nWhich of these twists would suit that idea best?\n{menu}",
                      _obj(number={"type": "integer", "minimum": 1, "maximum": 4}), seed, 0.3, 30)["number"]
        picks = [picks[fit - 1]]
        subject = f"The story is about this idea: {topic.strip()}"
    else:
        subject = f"Choose one of these subjects, whichever fits the beats best: {', '.join(rng.sample(SUBJECTS, 6))}."
    model = picks[0]
    outline = lambda e: "\n".join(f"{n}. {b}" for n, b in enumerate(e["beats"], 1))  # noqa: E731
    # Shown with other twists, so there is a standard to meet and nothing to copy from.
    study = "\n\n".join(f"EXAMPLE {n}\nTwist: {e['trick']}\nWhat is really going on: {e['truth']}\nOutline:\n{outline(e)}\nFinished story:\n{e['story']}"
                        for n, e in enumerate(rng.sample([e for e in EXEMPLARS if e is not model], 2), 1))
    brief = f"Twist: {model['trick']}\nWhat is really going on, which the narrator never says: {model['truth']}\nOutline:\n{outline(model)}"
    report(0.06, "Working out the twist")
    c = llm.ask(WRITER, f"""{study}


YOUR STORY
{brief}

Plan this story. {subject}
Nothing from the examples may reappear: no shared customs, objects, names, jobs, dates or numbers.
{('It must not resemble these earlier stories:' + chr(10) + used) if used else ''}
- subject: what the new story is about, in a few words.
- hook: the first sentence, starting "In this town,", stating beat 1 as one odd fact.
- beats: points 1 to 5 of the outline, each turned into one sentence under 22 words that says exactly what happens here, with a name, a time or an object. Every detail must fit what is really going on.
- last_line: the exact final sentence, under 12 words, doing what LAST LINE asks.
- title: 2 to 5 words that give nothing away.""",
                _obj(subject=STR, hook=STR, beats={"type": "array", "minItems": 5, "maxItems": 5, "items": STR},
                     last_line={"type": "string", "maxLength": 75}, title=STR), seed, 0.7, 1200,
                on_text=lambda n: report(0.06 + 0.29 * min(1, n / 1800), "Working out the twist"))

    count = max(9, round(words / 9.4))
    lines = {"type": "array", "minItems": count - 1, "maxItems": count + 1, "items": {"type": "string", "maxLength": 84}}
    events = "\n".join(f"{i}. {e}" for i, e in enumerate(c["beats"], 1))
    ask = f"""{study}


YOUR STORY
Twist: {model['trick']}
First sentence: {c['hook']}
Beats, in order:
{events}
Final sentence, which must come last: {c['last_line']}
What is really going on, which the narrator never says: {model['truth']}

Write it in the same voice and rhythm as the examples, sharing no objects, names or events with them.
Write {count} sentences, {words} words in all, so 8 or 9 words each. Some are only three or four words long.
One narrator, first person, telling it plainly as if it were normal. Each sentence must follow from the one before. Write only the spoken words, one sentence per item, and nothing after the final sentence."""
    best, best_bad, text = None, 99, ""
    for attempt in range(4):
        base = 0.35 + attempt * 0.16
        report(base, "Writing the narration" if not attempt else f"Rewriting, pass {attempt + 1}")
        prompt = ask if not text else (f"{ask}\n\nYour last draft was:\n{text}\n\nFix this and keep everything that works:\n- "
                                       + "\n- ".join(problems(text, target_seconds)))
        spoken = llm.ask(WRITER, prompt, _obj(narration=lines), seed + attempt + 1, 0.8, 900,
                             lambda n, b=base: report(b + 0.15 * min(1, n / (words * 5.5)), "Writing the narration"))["narration"]
        text = land([clean(x) for x in spoken], clean(c["last_line"]))
        bad = problems(text, target_seconds)
        if len(bad) < best_bad:
            best, best_bad = text, len(bad)
        if not bad:
            break

    if not best.lower().startswith(OPENING):
        raise RuntimeError('The story model did not open with "In this town". Generate again, or write the story yourself.')
    if word_count(best) > 62 * WORDS_PER_SECOND:
        raise RuntimeError("The story model kept writing stories longer than 60 seconds. Generate again, or pick a shorter length.")
    return {"title": clean(c["title"]).strip('"'), "premise": clean(f"{c['hook']} {model['truth']}"), "text": best, "draft": c}


DIRECTOR = """You are the cinematographer of a psychological horror short. You describe single still frames for an image model.
Each description is one or two plain sentences naming who or what is in frame, what they are doing, where, and the light. Describe only what a camera can see.
Never mention text, signs with words, captions, sound, feelings or camera gear. No gore. Vary the shots: wide, medium, close on an object, over the shoulder, from above."""


def in_frame(shot: dict, ids: list[str]) -> list[str]:
    """Anyone the description names is in the picture, whether or not the model listed them."""
    return [i for i in ids if i in shot["people"] or re.search(rf"\b{re.escape(i)}\b", shot["visual"], re.I)]


def steady_weather(air: list[str]) -> list[str]:
    """One kind of weather per story, and an opening shot clear enough to stop a scroll."""
    falling = [a for a in air if a in ("rain", "snow")]
    keep = max(("rain", "snow"), key=falling.count)
    out = [keep if a in ("rain", "snow") else a for a in air]
    return ["fog" if out[0] == "heavy_fog" else out[0], *out[1:]]


LOOKS = {
    "roblox": ("Everyone is a blocky Roblox avatar. Give: rough age, hair piece shape and color, printed face expression, shirt, trousers, "
               "and one accessory such as a hat or a lantern, all with plain solid colors. Make the people easy to tell apart at a glance"),
    "film": "Give: age, build, hair, face, and exact clothes with colors",
}


def storyboard(llm: LLM, title: str, text: str, seed: int, style: str, report: Callable[[float, str], None]) -> dict:
    """Character and setting bible plus one shot per scene."""
    parts = split_scenes(text)
    report(0.0, "Casting the story")
    bible = llm.ask(DIRECTOR, f"""Story "{title}":
{text}

Define the look that every frame will share.
- people: the narrator, with the id "Narrator", and the one other person who matters most, if there is one, with a one-word id (their name or their job). Each has a fixed look. {LOOKS[style]}. Keep it under 35 words.
- setting: the town and its main location, with the era, buildings, season and weather, under 35 words.
- palette: three or four colors and the light, under 15 words.
- mood: the music that fits.""",
                    _obj(people={"type": "array", "minItems": 1, "maxItems": 2, "items": _obj(id=STR, look=STR)},
                         setting=STR, palette=STR, mood={"enum": MOODS}), seed, 0.6, 600)
    ids = [clean(p["id"]) for p in bible["people"]]
    listing = "\n".join(f"{i}. {p}" for i, p in enumerate(parts, 1))
    report(0.35, "Planning the shots")
    shot = _obj(people={"type": "array", "maxItems": 2, "items": {"enum": ids}}, visual=STR, shows_town={"type": "boolean"},
                camera={"enum": CAMERAS}, atmosphere={"enum": ATMOSPHERES}, sfx={"enum": SFX})
    shots = llm.ask(DIRECTOR, f"""Story "{title}", cut into {len(parts)} scenes:
{listing}

People: {'; '.join(f'{i}: {p["look"]}' for i, p in zip(ids, bible['people']))}
Setting: {bible['setting']}

Give exactly {len(parts)} shots, one per scene, in order. For each:
- people: first decide who this scene's words are about, and list the ids of everyone who can be seen, even partly. "I" is the narrator. Empty only if nobody is in frame.
- visual: the frame, showing exactly what the words say. Call people by their id every time, never "a man" or "a figure".
- shows_town: true only if streets, houses or the landscape fill a good part of the frame. False for interiors, close-ups and objects.
- camera, atmosphere, and one sound effect that matches the words, or none. Use most of the camera moves at least once and never the same one twice in a row.
Shot 1 must stop someone scrolling: one clear, wrong image. The last shot must show the twist.""",
                    _obj(shots={"type": "array", "minItems": len(parts), "maxItems": len(parts), "items": shot}),
                    seed + 50, 0.7, 260 * len(parts),
                    lambda n: report(0.35 + 0.65 * min(1, n / (330 * len(parts))), "Planning the shots"))["shots"]
    for s, air in zip(shots, steady_weather([s["atmosphere"] for s in shots])):
        s["atmosphere"] = air
    return {
        "bible": {"people": [{"id": i, "look": clean(p["look"])} for i, p in zip(ids, bible["people"])],
                  "setting": clean(bible["setting"]), "palette": clean(bible["palette"]), "mood": bible["mood"]},
        "scenes": [{"id": db.new_id(), "text": p, "visual": clean(s["visual"]), "people": in_frame(s, ids), "shows_town": s["shows_town"],
                    "camera": s["camera"], "atmosphere": s["atmosphere"], "sfx": s["sfx"],
                    "seed": seed + 100 + n} for n, (p, s) in enumerate(zip(parts, shots))],
    }
