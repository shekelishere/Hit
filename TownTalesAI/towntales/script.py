"""Scripts for the animated stage: who says what, who is who, and what happens in every shot.

The model chooses from fixed lists (places, moves, feelings, things). Code then
directs: it keeps people, weather and time consistent, puts speakers on screen,
and varies the camera. Everything can be changed by hand afterwards.
"""
from __future__ import annotations

import random
import re
from typing import Callable

from . import db, story
from .exemplars import EXEMPLARS
from .llm import LLM
from .tales import IDEAS, TALES

NARRATOR, ME = "Narrator", "Me"
PLACES = ["street", "town_square", "porch", "living_room", "bedroom", "kitchen", "bathroom", "hospital", "classroom", "school_hall", "shop", "diner", "office",
          "attic", "church", "stage", "graveyard", "forest", "park", "beach", "lake", "farm", "station", "fairground", "rooftop", "clouds", "black"]
OUTDOORS = {"street", "town_square", "porch", "graveyard", "forest", "park", "beach", "lake", "farm", "station", "fairground", "rooftop", "clouds"}
TIMES = ["day", "sunset", "night"]
WEATHER = ["none", "snow", "rain", "leaves", "fog"]
ACTIONS = ["idle", "talk", "walk", "run", "wave", "point", "cheer", "dance", "jump", "cartwheel", "hug", "run_hug", "hold_up", "carry", "offer", "cry", "kneel", "sit", "lie",
           "look_up", "look_down", "shock", "shrug", "no", "nod", "think", "write", "knock", "push", "sneak", "float", "fall", "sleep", "shiver", "laugh", "bow", "clap", "open_arms", "pet"]
EMOTIONS = ["happy", "laugh", "calm", "neutral", "sad", "cry", "shock", "worried", "angry", "love", "sleepy", "smug", "wink", "tender", "scared", "blank"]
PROPS = ["none", "letter", "photo", "phone", "book", "flower", "flowers", "cup", "candle", "lantern", "key", "gift", "cake", "balloon", "umbrella", "teddy", "pizza", "ice_cream", "apple",
         "bread", "broom", "suitcase", "bag", "sign", "calendar", "bell", "camera", "watch", "clock", "radio", "coin", "medicine", "map", "microphone", "hammer", "fish", "egg", "crown", "heart"]
FEATURES = ["none", "fridge", "tv", "piano", "record_player", "mirror", "bathtub", "door", "grave", "tree", "christmas_tree", "car", "ice_cream_truck", "bus", "phone_booth", "telephone", "well",
            "statue", "table", "birthday_table", "empty_chair", "armchair", "bed", "crib", "dog", "cat", "snowman", "scarecrow", "boat", "rocket", "mailbox", "candles", "boxes", "gifts", "bench",
            "flower_patch", "rock", "vines", "ladder", "lamp_post", "star", "moon"]
CAMERAS = ["wide", "medium", "close", "over_shoulder", "low", "high", "detail", "behind", "push_in", "pull_out", "orbit"]
EFFECTS = ["none", "glow", "hearts", "confetti", "sparkles", "music", "fireworks", "zzz", "question", "surprise", "anger", "bubbles", "steam", "cold", "dust", "flash", "memory", "ghost", "dark", "rewind"]
SOUNDS = ["none", "pop", "ding", "boing", "chime", "whoosh", "applause", "phone_ring", "bark", "meow", "splash", "tick", "magic", "heartbeat", "door_creak", "knock", "footsteps", "bell", "wind_gust", "thunder", "boom", "whisper", "static"]
MOODS = ["playful", "dread", "sorrow", "ritual", "static"]
TONES = {"heart": "Funny, then moving", "creepy": "Creepy"}

KINDS = ["boy", "girl", "man", "woman", "old_man", "old_woman", "creature"]
HAIR = ["spiky", "short", "side", "long", "bob", "ponytail", "pigtails", "bun", "curly", "balding", "none"]
PATTERNS = ["plain", "stripes", "band", "star", "heart", "buttons", "vest"]
BOTTOMS = ["trousers", "shorts", "skirt", "dress"]
EXTRAS = ["glasses", "sunglasses", "mustache", "beard", "cap", "chef_hat", "sailor_hat", "police_hat", "beanie", "santa_hat", "party_hat", "crown", "bow", "headphones", "scarf", "apron", "tie",
          "suspenders", "backpack", "stethoscope", "badge", "freckles", "big_nose", "blush", "wings", "halo"]
COLORS = {"red": "#e0453f", "orange": "#f08a32", "yellow": "#f2bd35", "green": "#2f9e57", "teal": "#2f9c98", "blue": "#3f7fd0", "navy": "#2b3f7c", "purple": "#7b5fc0",
          "pink": "#ef7fa6", "white": "#fbf6ec", "brown": "#8a5a3a", "grey": "#7d8596", "black": "#2c2c38"}
HAIR_COLORS = {"black": "#2b2024", "brown": "#5b3424", "blond": "#f0b93a", "ginger": "#d9662e", "grey": "#9a9dab", "white": "#eceaf0"}
SKINS = {"fair": "#ffd2ae", "peach": "#f3b98b", "tan": "#d99a66", "brown": "#a86b43", "dark": "#7d4d33", "fuzzy": "#7aa86a"}
BUILDS = {"boy": "child", "girl": "child", "man": "adult", "woman": "adult", "old_man": "old", "old_woman": "old", "creature": "round"}
CAPTIONS = ["#ffd95a", "#ff9ed0", "#8ff0b4", "#ffab6b", "#8fd4ff", "#c9a8ff"]
STR = {"type": "string"}

WRITER = """You write very short spoken stories for an animated video with blocky toy-like characters. Children and adults both watch.

Your rules:
- The first line begins "In this town," and states one impossible rule of the town in plain words, under 12 words.
- Every line is short and spoken: 3 to 11 words. Plain words only. One thing happens in each line, and it can be seen.
- The start is fast and funny. The jokes are about silly things the rule does to other people.
- Then it becomes personal: one person the narrator loves, one thing the narrator wants.
- Nobody explains feelings. Show what people do and say.
- The last line is one short, plain sentence that makes everything before it mean something new. Nothing comes after it."""

DIRECTOR = """You are directing a fast, warm animated short with blocky toy-like characters on a small set of stages.
For every line you choose what is on screen. Show what the line says, literally, with the right place, people, move and feeling. People react to what happens."""


def _obj(**props) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def _list(item: dict, lo: int, hi: int) -> dict:
    return {"type": "array", "minItems": lo, "maxItems": hi, "items": item}


def parse(text: str) -> list[dict]:
    """Reads a script typed by hand: one line each, "Name: words" for anyone who speaks. Plain prose works too."""
    text = text.replace("\r", "").strip()
    out = []
    rows = [r.strip() for r in text.split("\n") if r.strip()]
    for row in rows:
        m = re.match(r"^([A-Z][\w'. ]{0,22}):\s+(.+)$", row)
        who, words = (m[1].strip(), m[2]) if m else (NARRATOR, row)
        for piece in beats(story.clean(words)):
            out.append({"who": who, "text": piece})
    return out


def beats(text: str) -> list[str]:
    """Cuts prose into lines of one short sentence, or two very short ones."""
    out: list[str] = []
    for s in story.split_sentences(text):
        if story.word_count(s) > 17:
            cuts = [m.end() for m in re.finditer(r"[,;:]\s", s)]
            if cuts:
                c = min(cuts, key=lambda i: abs(i - len(s) / 2))
                if story.word_count(s[:c]) >= 4 and story.word_count(s[c:]) >= 4:
                    out += [s[:c].strip(), s[c:].strip()]
                    continue
        if out and story.word_count(out[-1]) + story.word_count(s) <= 7 and not out[-1].lower().startswith(story.OPENING):
            out[-1] += " " + s
        else:
            out.append(s)
    return out


def words_of(lines: list[dict]) -> int:
    return sum(story.word_count(x["text"]) for x in lines)


def problems(lines: list[dict], target: int) -> list[str]:
    want, n, out = target * story.WORDS_PER_SECOND, words_of(lines), []
    if not lines[0]["text"].lower().startswith(story.OPENING) or lines[0]["who"] != NARRATOR:
        out.append('The first line must be the Narrator and begin with "In this town,".')
    if n < want * 0.72:
        out.append(f"It is {n} words and must be about {round(want)}. Add lines where something happens.")
    if n > want * 1.25:
        out.append(f"It is {n} words and must be about {round(want)}. Cut whole lines.")
    own = " ".join(x["text"] for x in lines[1:])
    theirs = set().union(*(story._runs(" ".join(y.split(": ", 1)[1] for y in t["lines"]), 5) for t in TALES))
    lifted = story._runs(own, 5) & theirs
    if len(lifted) > 1:
        out.append(f'It copies an example: "{" ".join(next(iter(lifted)))}". Use new events and words.')
    if all(x["who"] == NARRATOR for x in lines):
        out.append("Nobody speaks. Give the people in the story short lines of their own.")
    return out


def write_tale(llm: LLM, topic: str, target: int, seed: int, report: Callable[[float, str], None]) -> dict:
    """Funny, then moving. Returns {title, premise, lines, turn}."""
    rng = random.Random(seed)
    ideas = db.recent_ideas(200)
    told = {i["title"] for i in ideas}
    recent = " ".join(i["premise"] for i in ideas[:5])
    picks = rng.sample([t for t in TALES if t["truth"] not in recent] or TALES, 3)
    ready = [x for x in IDEAS if x["title"] not in told]
    if topic.strip():
        report(0.03, "Choosing a twist")
        menu = "\n".join(f"{n}. {t['trick']}" for n, t in enumerate(picks, 1))
        k = llm.ask(WRITER, f"The rule: In this town, {topic.strip()}\n\nWhich twist suits that rule best?\n{menu}",
                    _obj(number={"type": "integer", "minimum": 1, "maximum": len(picks)}), seed, 0.3, 30)["number"]
        model, subject = picks[k - 1], f"The town's rule is: In this town, {topic.strip()}"
    else:
        model = picks[0]
        things = rng.sample(["doors", "birthdays", "umbrellas", "names", "stars", "songs", "mirrors", "letters", "kites", "trees", "buttons", "the moon", "stairs", "soup", "trains", "lost teeth",
                             "gloves", "echoes", "kisses", "secrets", "pockets", "cats", "bells", "sneezes", "wishes", "bread", "paint", "the sea", "statues", "chairs", "hats", "yawns"], 6)
        subject = f"Invent a new impossible town rule about one of these: {', '.join(things)}. It must be simple, physical, and easy to picture."
    others = rng.sample([t for t in TALES if t is not model], 2)
    show = lambda t, n: f"EXAMPLE {n}\nTwist: {t['trick']}\nOutline:\n" + "\n".join(f"{i}. {b}" for i, b in enumerate(t["beats"], 1)) + "\nScript:\n" + "\n".join(t["lines"])  # noqa: E731
    study = "\n\n".join(show(t, n) for n, t in enumerate(others, 1))
    used = "\n".join(f"- {i['title']}: {i['premise'][:90]}" for i in ideas[:10])
    outline = "\n".join(f"{i}. {b}" for i, b in enumerate(model["beats"], 1))
    report(0.06, "Working out the twist")
    plan = None if topic.strip() or not ready else rng.choice(ready)
    truth = plan["turn"] if plan else model["truth"]
    plan = plan or llm.ask(WRITER, f"""{study}


YOUR STORY
{subject}
Twist: {model['trick']}
What is really going on: {model['truth']}
Outline:
{outline}
{('Do not repeat these earlier stories:' + chr(10) + used) if used else ''}

Plan it. Work out the ending first, then check that a child could follow every step from the rule to the last line, and that the rule itself causes the ending. Share no rule, object, name or event with the examples.
- hook: the first line, starting "In this town,", stating the rule.
- joke_one, joke_two: two silly things the rule does to two named people. Short, visual, different from each other.
- loved_one: one word for the person the narrator cares about, such as Mum, Grandad, Nora.
- want: what the narrator wants from the rule, in one sentence.
- clue: an ordinary detail shown early that only makes sense at the end.
- turn: what the narrator finds out, in one sentence. It must follow from the rule and the clue.
- last_line: the exact final sentence, under 13 words, doing what LAST LINE asks.
- title: 2 to 5 words that give nothing away.""",
                   _obj(hook=STR, joke_one=STR, joke_two=STR, loved_one={"type": "string", "maxLength": 14}, want=STR, clue=STR, turn=STR, last_line={"type": "string", "maxLength": 85}, title=STR),
                   seed, 0.8, 900, on_text=lambda n: report(0.06 + 0.24 * min(1, n / 2500), "Working out the twist"), think=True)
    if topic.strip():  # the rule is the person's own, word for word
        plan["hook"] = f"In this town, {re.sub(r'^in this town,?\s*', '', topic.strip(), flags=re.I).rstrip('.')}."
    words, count = round(target * story.WORDS_PER_SECOND), max(11, round(target * story.WORDS_PER_SECOND / 7.1))
    line = _obj(who={"type": "string", "maxLength": 14}, text={"type": "string", "maxLength": 78})
    funny = max(4, round(count * 0.33))
    ask = f"""{study}


YOUR STORY
First line: {plan['hook']}
Joke one: {plan['joke_one']}
Joke two: {plan['joke_two']}
The person the narrator loves: {plan['loved_one']}
What the narrator wants: {plan['want']}
Clue: {plan['clue']}
What is found out: {plan['turn']}
Final line: {plan['last_line']}

Write the script in the same rhythm as the examples, sharing no events, objects or wording with them.
- Every joke shows the rule really happening to that person.
- "opening": {funny} to {funny + 2} lines. The rule, then the two jokes. The people in the jokes say something silly themselves.
- "heart": {count - funny - 1} to {count - funny + 2} lines. The narrator's own story, step by step, up to the final line.
- who is "Narrator" for the voice over the pictures, "Me" when the narrator speaks inside the scene, or a one-word name. At least four lines are spoken by other people or Me. Each of those is under 9 words.
- No more than five different speakers. About {words} words in all.
- Each line must make sense after the one before it. Tell every step needed to understand the ending: first the want, then the clue, then what is found out. Write only spoken words."""
    best, worst, bad = None, 99, []
    for attempt in range(3):
        base = 0.3 + attempt * 0.2
        report(base, "Writing the script" if not attempt else f"Rewriting, pass {attempt + 1}")
        fix = f"\n\nYour last draft was:\n{as_text(best['lines'])}\n\nFix this and keep what works:\n- " + "\n- ".join(bad) if best else ""
        d = llm.ask(WRITER, ask + fix, _obj(opening=_list(line, funny, funny + 2), heart=_list(line, count - funny - 2, count - funny + 3)), seed + attempt + 1, 0.75, 2200,
                    lambda n, b=base: report(b + 0.2 * min(1, n / (words * 9)), "Writing the script"))
        tidy_up = lambda xs: [{"who": name(x["who"]), "text": story.clean(x["text"]).strip('"')} for x in xs if story.word_count(x["text"])]  # noqa: E731
        opening, heart = tidy_up(d["opening"]), tidy_up(d["heart"])
        last = story.clean(plan["last_line"])
        kept = story.land([x["text"] for x in heart], last)
        while len(heart) > 3 and heart[-1]["text"] not in kept:
            heart.pop()
        if heart[-1]["text"] not in kept or not kept.endswith(heart[-1]["text"]):
            heart.append({"who": NARRATOR, "text": last})
        lines = opening + heart
        if story.word_count(lines[0]["text"]) < 4 or not lines[0]["text"].lower().startswith(story.OPENING):
            lines[0] = {"who": NARRATOR, "text": story.clean(plan["hook"])}
        if topic.strip() and story.word_count(plan["hook"]) < 16:
            lines[0]["text"] = story.clean(plan["hook"])
        lines[0]["who"] = NARRATOR
        bad = problems(lines, target)
        if best is None or len(bad) < worst:
            best, worst = {"lines": lines, "turn": len(opening)}, len(bad)
        if not bad:
            break
    if not best["lines"][0]["text"].lower().startswith(story.OPENING):
        raise RuntimeError('The story model did not open with "In this town". Generate again, or write the story yourself.')
    return {"title": story.clean(plan["title"]).strip('".'), "premise": story.clean(f"{plan['hook']} {truth}"), **best}


def write_creepy(llm: LLM, topic: str, target: int, seed: int, report: Callable[[float, str], None]) -> dict:
    s = story.write_story(llm, topic, min(target, 56), seed, report)
    lines = [{"who": NARRATOR, "text": b} for b in beats(s["text"])]
    return {"title": s["title"], "premise": s["premise"], "lines": lines, "turn": max(1, len(lines) - 1)}


def name(who: str) -> str:
    w = re.sub(r"[^A-Za-z' ]", "", who).strip()
    w = w.split()[-1] if w else NARRATOR
    if w.lower() in ("narrator", "voice", "voiceover"):
        return NARRATOR
    return ME if w.lower() in ("me", "i", "myself") else w[:1].upper() + w[1:14]


def as_text(lines: list[dict]) -> str:
    return "\n".join(f"{x['who']}: {x['text']}" if x["who"] != NARRATOR else x["text"] for x in lines)


# --- casting ---
def avatar(c: dict) -> dict:
    """Turns casting choices into the exact look the stage draws."""
    extra = list(dict.fromkeys(e for e in c.get("extra", []) if e in EXTRAS))[:3]
    kind = c["kind"]
    if kind in ("girl", "woman", "old_woman"):
        extra.append("lashes")
    if kind in ("boy", "girl") and "blush" not in extra:
        extra.append("blush")
    return {"skin": SKINS[c["skin"]], "hair": c["hair"], "hair_color": HAIR_COLORS[c["hair_color"]], "top": COLORS[c["top"]], "pattern": c["pattern"],
            "pattern_color": COLORS["white"] if c["top"] not in ("white", "yellow") else COLORS["red"], "bottom": c["bottom"], "bottom_color": COLORS[c["bottom_color"]],
            "extra": extra, "build": BUILDS[kind]}


KIN = {"mum": "woman", "mom": "woman", "mother": "woman", "dad": "man", "father": "man", "grandad": "old_man", "granddad": "old_man", "grandpa": "old_man", "grandma": "old_woman",
       "granny": "old_woman", "gran": "old_woman", "nan": "old_woman", "nana": "old_woman", "sister": "girl", "brother": "boy", "aunt": "woman", "uncle": "man", "girl": "girl", "boy": "boy",
       "kid": "boy", "child": "girl", "son": "boy", "daughter": "girl", "wife": "woman", "husband": "man", "mayor": "man", "teacher": "woman", "baker": "man", "fisherman": "old_man",
       "sailor": "old_man", "captain": "old_man", "ferryman": "old_man", "postman": "man", "doctor": "woman", "nurse": "woman", "policeman": "man", "clerk": "man", "stranger": "man"}
DRESS = {  # what makes a job readable at a glance
    "mayor": ["mustache", "tie", "badge"], "teacher": ["glasses"], "baker": ["chef_hat", "apron"], "chef": ["chef_hat", "apron"], "cook": ["chef_hat", "apron"], "fisherman": ["sailor_hat", "beard"],
    "sailor": ["sailor_hat", "beard"], "captain": ["sailor_hat", "beard"], "ferryman": ["beard", "scarf"], "postman": ["cap", "backpack"], "doctor": ["stethoscope", "glasses"], "nurse": ["stethoscope"],
    "policeman": ["police_hat", "badge"], "clerk": ["glasses", "tie"], "farmer": ["suspenders", "beard"], "singer": ["headphones"], "king": ["crown", "beard"], "queen": ["crown"]}
WARDROBE = {  # hair, hair colors, patterns, bottoms, small extras that suit each kind
    "boy": (["spiky", "side", "short", "curly"], ["brown", "black", "blond", "ginger"], ["stripes", "star", "band", "plain"], ["trousers", "shorts"], ["freckles", "glasses", "cap", "backpack", "headphones"]),
    "girl": (["pigtails", "ponytail", "bob", "curly", "long"], ["brown", "black", "blond", "ginger"], ["heart", "stripes", "star", "plain"], ["skirt", "trousers", "shorts"], ["bow", "freckles", "glasses", "scarf"]),
    "man": (["short", "side", "curly"], ["brown", "black", "ginger"], ["buttons", "vest", "plain", "band"], ["trousers"], ["mustache", "beard", "glasses", "suspenders"]),
    "woman": (["long", "bob", "bun", "ponytail", "curly"], ["brown", "black", "blond", "ginger"], ["plain", "band", "buttons", "heart"], ["skirt", "trousers", "dress"], ["scarf", "glasses", "apron"]),
    "old_man": (["balding", "side", "balding"], ["white", "grey"], ["vest", "buttons", "stripes"], ["trousers"], ["glasses", "beard", "mustache", "suspenders"]),
    "old_woman": (["bun", "curly", "bob"], ["white", "grey"], ["buttons", "heart", "plain"], ["dress", "skirt"], ["glasses", "scarf", "apron"]),
    "creature": (["none", "spiky"], ["black"], ["plain", "stripes"], ["shorts"], ["big_nose", "scarf"])}


def dress(ids: list[str], kinds: dict[str, str], seed: int) -> list[dict]:
    """Gives everyone a look of their own: one top color and hair shape each, job clothes where a name is a job, one skin tone per family."""
    rng = random.Random(seed)
    tops = rng.sample([c for c in COLORS if c not in ("black", "grey", "brown")], len(COLORS) - 3) + ["brown", "grey"]
    family, hairs, people = rng.choice(["fair", "peach", "peach", "tan", "brown", "dark"]), set(), []
    for i, pid in enumerate(ids):
        kind = kinds[pid]
        hair, hair_colors, patterns, bottoms, bits = WARDROBE[kind]
        job = DRESS.get(pid.lower())
        free = [h for h in hair if h not in hairs] or hair
        look = {"kind": kind, "skin": "fuzzy" if kind == "creature" else family if pid == ME or pid.lower() in KIN and job is None else rng.choice(["fair", "peach", "tan", "brown", "dark"]),
                "hair": "balding" if pid == "Mayor" and kind == "man" else rng.choice(free), "hair_color": "grey" if pid == "Mayor" else rng.choice(hair_colors), "top": tops[i % len(tops)],
                "pattern": rng.choice(patterns), "bottom": rng.choice(bottoms), "extra": job or (rng.sample(bits, 1) if rng.random() < 0.6 else [])}
        look["bottom_color"] = rng.choice([c for c in ("navy", "brown", "grey", "blue", "purple") if c != look["top"]])
        hairs.add(look["hair"])
        people.append({"id": pid, "kind": kind, "avatar": avatar(look), "color": CAPTIONS[i % len(CAPTIONS)], "look": ""})
    return people


def cast(llm: LLM, title: str, lines: list[dict], seed: int) -> dict:
    speakers = list(dict.fromkeys(x["who"] for x in lines if x["who"] not in (NARRATOR, ME)))[:5]
    text = as_text(lines)
    c = llm.ask(DIRECTOR, f"""Script "{title}":
{text}

Cast it.
- others: up to three more people who are talked about and must be seen but never speak, as the one word the script calls them. Not the narrator, not animals or things. Often empty.
- season: the one kind of weather for the whole film. none unless the story needs it.
- time: the time of day most of it happens.""",
                _obj(others=_list({"type": "string", "maxLength": 14}, 0, 3), season={"enum": WEATHER}, time={"enum": TIMES}), seed, 0.3, 120)
    ids = [ME, *speakers]
    for o in c["others"]:
        n = name(o)
        if n not in ids and n != NARRATOR and _said(re.escape(n), text) and len(ids) < 7:
            ids.append(n)
    for w in re.findall(r"\b(mum|mom|dad|grandad|granddad|grandpa|grandma|granny|gran|nan|nana)\b", text, re.I):
        if w.capitalize() not in ids and len(ids) < 8:
            ids.append(w.capitalize())
    unsure = [p for p in ids if p.lower() not in KIN]
    got = llm.ask(DIRECTOR, f"""Script "{title}":
{text}

"{ME}" is the narrator, as seen on screen during the story. What is each of these people: {', '.join(unsure)}? Use creature only for somebody who is not human.""",
                  _obj(**{p: {"enum": KINDS[:-1] if p == ME else KINDS} for p in unsure}), seed + 3, 0.2, 40 + 14 * len(unsure))
    kinds = {p: KIN.get(p.lower()) or got[p] for p in ids}
    for n, p in enumerate(ids):  # small models like monsters more than the script does
        if kinds[p] == "creature" and (p == ME or not _said("monster|creature|alien|ghost|troll|dragon|robot|goblin", text)):
            kinds[p] = ("boy", "girl")[(seed + n) % 2]
    called = re.search(r"\b(?:you|I was|I am|I'm)\b[^.!?\n]{0,24}\b(boy|girl|lad|son|daughter)\b", text, re.I)
    if called or _said("when I was (?:small|little|young)|my (?:sister|brother) and I|school", text) and kinds[ME].startswith("old"):
        kinds[ME] = {"girl": "girl", "daughter": "girl"}.get(called[1].lower() if called else "", "boy")
    elif kinds[ME] in ("man", "woman") and any(p.lower() in KIN for p in ids) and not _said("my (?:wife|husband|son|daughter|kids?|children|boss|job)", text):
        kinds[ME] = ("boy", "girl")[seed % 2]  # a story about Mum or Grandad is told by a child
    season = c["season"] if c["season"] == "none" or _said({"snow": "snow|winter|christmas|ice|frozen", "rain": "rain|rains|storm|wet|umbrella", "leaves": "autumn|leaves|fall", "fog": "fog|mist"}[c["season"]], text) else "none"
    return {"people": dress(ids, kinds, seed), "season": season, "time": c["time"]}


# --- staging ---
def _said(word: str, text: str) -> bool:
    return bool(re.search(rf"\b(?:{word})\b", text, re.I))


SHOWN = {  # words that should be seen when they are said: word -> (list it belongs to, item)
    "fridge": "fridge", "television|tv": "tv", "piano": "piano", "record": "record_player", "mirror": "mirror", "bath|bathtub": "bathtub", "grave|tombstone": "grave", "truck": "ice_cream_truck",
    "bus": "bus", "car": "car", "telephone": "telephone", "phone booth": "phone_booth", "well": "", "statue": "statue", "dog|puppy": "dog", "cat|kitten": "cat", "snowman|snowmen": "snowman",
    "scarecrow": "scarecrow", "boat": "boat", "rocket": "rocket", "mailbox": "mailbox", "crib": "crib", "empty chair": "empty_chair", "flowers|blossoms": "flower_patch", "vines|jungle": "vines", "rock|rocks": "rock", "ladder": "ladder", "star|stars": "star", "moon": "moon", "tree|trees": "tree", "suitcases|boxes": "boxes",
    "lamp|lamps|streetlight": "lamp_post", "bench": "bench", "bed": "bed", "door|doors": "door", "table": "table", "armchair": "armchair", "christmas tree": "christmas_tree"}
HELD = {"letter|note|label": "letter", "photo|picture": "photo", "phone": "phone", "book": "book", "flowers": "flowers", "flower": "flower", "candle": "candle", "lantern": "lantern", "key": "key", "soup|tea|cup": "cup", "gift|present": "gift",
        "cake": "cake", "balloon": "balloon", "umbrella": "umbrella", "teddy": "teddy", "pizza|pizzas": "pizza", "ice cream": "ice_cream", "apple": "apple", "bread|crumbs": "bread", "suitcase": "suitcase", "map": "map",
        "watch": "watch", "radio": "radio", "coin|coins": "coin", "fish|goldfish": "fish", "crown": "crown", "calendar": "calendar", "camera": "camera", "broom": "broom", "bag": "bag", "teddy bear|toy": "teddy", "medicine": "medicine", "egg|eggs": "egg"}


ROOMY = {"rock", "moon", "lamp_post", "boat", "bus", "car", "tree", "well", "ice_cream_truck", "snowman", "scarecrow", "grave", "phone_booth"}  # never indoors
STILL = {"talk", "sit", "lie", "sleep", "kneel", "hug", "idle"}
WHERE = {"at sea|ship|boat|boats|shore|beach|ocean": ["beach", "lake"], "graveyard|cemetery|gravestone": ["graveyard", "church"], "hospital": ["hospital"], "classroom": ["classroom", "school_hall"],
         "attic": ["attic"], "stairs|staircase": ["living_room", "attic"], "black rock|rocks": ["beach", "lake"], "lake|pond|river": ["lake", "beach"], "garden": ["park", "porch", "farm"], "kitchen": ["kitchen"], "roof|rooftop": ["rooftop"], "train|platform": ["station"], "forest|woods": ["forest"], "park": ["park"], "school": ["classroom", "school_hall"],
         "church": ["church", "graveyard"], "shop|store": ["shop"], "my house|at home": ["living_room", "kitchen", "bedroom", "porch", "attic"], "village|streets?": ["street", "town_square", "porch"]}
RARE = {"clouds": "clouds?|sky|heaven|dream|dreams|fly|flew", "station": "station|train|platform|ticket|suitcase", "hospital": "ill|sick|hospital|doctor|nurse|bed|baby", "graveyard": "grave|buried|died|dead|funeral",
        "stage": "stage|sing|song|concert|show|dance|piano"}  # places that need a reason
NEAR = {"living_room": ["bedroom", "porch", "kitchen"], "kitchen": ["living_room", "porch", "bedroom"], "bedroom": ["porch", "living_room", "attic"], "street": ["porch", "park", "town_square"],
        "town_square": ["street", "park", "porch"], "park": ["street", "porch", "lake"], "classroom": ["school_hall", "street", "park"], "beach": ["lake", "street", "porch"]}
TIME_JUMP = r"\d|later|ago|next|years?|months?|weeks?|days?|morning|night|summer|winter|spring|autumn|christmas|birthday|meanwhile"
MOVES = {"happy": ["wave", "jump", "clap", "nod", "point"], "laugh": ["laugh", "clap", "jump", "point"], "love": ["open_arms", "wave", "nod"], "tender": ["look_up", "nod", "look_down"], "calm": ["nod", "look_up", "think"],
         "sad": ["look_down", "kneel", "cry", "sit"], "cry": ["cry", "kneel", "look_down"], "shock": ["shock", "point", "no"], "scared": ["shiver", "shock", "look_up"], "worried": ["think", "look_up", "shrug"],
         "angry": ["no", "point", "shrug"], "smug": ["bow", "shrug", "nod"], "wink": ["point", "nod", "wave"], "sleepy": ["sit", "nod", "look_down"], "neutral": ["nod", "look_up", "shrug", "think"]}


GARDEN = {"tree", "vines", "flower_patch", "well", "rock", "scarecrow", "snowman", "moon"}  # naming one of these indoors moves the scene outside
ALSO = {"table": "table|dinner|lunch|breakfast|soup|eat", "birthday_table": "birthday|cake|party", "bed": "bed|asleep|sleep|ill|sick", "door": "door|knock", "fridge": "fridge|food", "gifts": "gifts?|presents?|christmas", "bench": "bench",
        "candles": "candles?", "crib": "crib|baby", "armchair": "armchair|sofa|chair", "empty_chair": "chair|gone|empty|left|alone", "grave": "grave|tombstone|buried|funeral", "boxes": "boxes|box|attic", "christmas_tree": "christmas",
        "ice_cream_truck": "ice cream|truck", "phone_booth": "phone|call|called", "telephone": "phone|call|called", "flower_patch": "flowers?|garden|blossoms?", "star": "stars?", "moon": "moon"}
DOES = [("asleep|sleeps?|sleeping|slept", "sleep"), ("hugs?|hugged|hugging", "hug"), ("cries|cried|crying|tears", "cry"), ("laughs?|laughed|laughing", "laugh"), ("dances?|danced|dancing", "dance"), ("chased?|chasing|runs?|ran|running", "run"),
        ("tripped|fell|falls|falling", "fall"), ("jumps?|jumped", "jump"), ("knocks?|knocked", "knock"), ("waves|waved|waving", "wave"), ("writes?|wrote|writing", "write"), ("whispers?|whispered", "talk"), ("sits?|sat|sitting", "sit"),
        ("walks?|walked|walking", "walk"), ("carries|carried", "carry"), ("shouts?|shouted|yelled", "cheer"), ("pushed|pushes", "push"), ("waits?|waited|waiting", "look_up")]
CHEER = ["street", "park", "kitchen", "town_square", "classroom", "shop", "porch", "diner"]


def direct(lines: list[dict], shots: list[dict], who: dict, turn: int) -> list[dict]:
    """Corrects what a small model gets wrong, so every shot shows its line and the cuts keep moving."""
    before: dict[str, str] = {}
    kinds, stay, known = {p["id"]: p.get("kind", "") for p in who["people"]}, 0, []
    ids = [p["id"] for p in who["people"]]
    last_cam, out = "", []
    for i, (ln, s) in enumerate(zip(lines, shots)):
        text, speaker = ln["text"], ln["who"]
        seen_text = f"{text} {s.get('see', '')}"
        people = []
        for a in s["cast"]:
            if a["id"] in ids and a["id"] not in [x["id"] for x in people]:
                people.append({"id": a["id"], "action": a["action"], "emotion": a["emotion"], "hold": a.get("hold", "none")})
        named = [p for p in ids if p != ME and _said(re.escape(p), text)]
        if speaker == NARRATOR and named and not _said("I|we|me|us", text):  # a line about somebody shows that person
            people = [a for a in people if a["id"] in named]
        want = ([speaker] if speaker != NARRATOR else []) + named
        if speaker == NARRATOR and not named and not people and i and re.search(r"\b(I|me|my)\b", text):
            want.append(ME)
        he, she = _said("he|his|him", text), _said("she|her|hers", text)
        if speaker == NARRATOR and not named and (he or she) and not _said("I|me|my|we|our", text) and not any(a["id"] != ME for a in people):
            sure = [p for p in reversed(known) if kinds[p] in (("boy", "man", "old_man") if he else ("girl", "woman", "old_woman"))]
            if sure:  # "he" is whoever was last talked about, not the narrator
                people, want = [], [sure[0]]
        if i >= turn and speaker == NARRATOR and not named and _said("I|me|my", text) and not any(a["id"] == ME for a in people):
            people = [a for a in people if a["id"] in known[-3:]][:1]  # the narrator's own story shows the narrator
            want.insert(0, ME)
        for w in want:
            if w not in [x["id"] for x in people]:
                people.append({"id": w, "action": "talk" if w == speaker else "idle", "emotion": "neutral" if i >= turn else "happy", "hold": "none"})
        people.sort(key=lambda a: a["id"] not in want)
        people = people[:3]
        for a in people:
            if a["id"] == speaker and a["action"] in ("idle", "look_down", "look_up"):
                a["action"] = "talk"
            if a["action"] in ("hug", "run_hug") and len(people) < 2 and s["feature"] == "none":
                a["action"] = "open_arms"
            if a["emotion"] in ("neutral", "blank") and i < turn:
                a["emotion"] = "happy"
            if i >= turn and a["action"] in ("clap", "cheer", "dance", "cartwheel") and a["emotion"] in ("sad", "cry", "worried", "scared", "tender"):
                a["action"] = "idle"
            if i >= turn and a["emotion"] in ("smug", "wink"):
                a["emotion"] = "tender"
            if before.get(a["id"]) == a["action"] and a["action"] not in STILL:  # the same move twice in a row looks stuck
                a["action"] = next(m for m in MOVES.get(a["emotion"], MOVES["neutral"]) if m != a["action"] and m != "talk")
        before = {a["id"]: a["action"] for a in people}
        known += [a["id"] for a in people if a["id"] != ME] + named
        what = f"{text} {s['see']}" if s.get("see") else None  # shots edited by hand have no description to check against
        if what is not None:
            words_for = lambda f: "|".join([ALSO.get(f, ""), f.replace("_", " "), *(k for k, v in SHOWN.items() if v == f)]).strip("|")  # noqa: E731
            if s["feature"] != "none" and not _said(words_for(s["feature"]), what):
                s["feature"] = "none"
            for a in people:
                if a["hold"] != "none" and not _said("|".join([a["hold"].replace("_", " "), *(k for k, v in HELD.items() if v == a["hold"])]), what):
                    a["hold"] = "none"
            doer = next((a for a in people if a["id"] in named), None) or next((a for a in people if a["id"] == (speaker if speaker != NARRATOR else ME)), None)
            move = next((m for pat, m in DOES if _said(pat, text)), None)
            if doer and move and not _said("not|never|no|nobody|cannot|can't", text):
                doer["action"] = move
                for a in people:
                    if move == "laugh" and a["emotion"] not in ("happy", "laugh"):
                        a["emotion"] = "laugh"
        told = next((where for words_ in (text, s.get("see", "")) for pat, where in WHERE.items() if _said(pat, words_)), None)
        if told and s["place"] not in told:  # words that fix the place, the spoken ones first
            s["place"] = told[0]
        if not told and s["place"] not in OUTDOORS and any(_said(k, text) for k, v in SHOWN.items() if v in GARDEN):
            s["place"], told = "park", ["park"]
        faces = [a["id"] for a in people]
        if 0 < i < turn and not told and out[-1]["place"] == s["place"] and not set(faces) & {a["id"] for a in out[-1]["cast"]}:
            s["place"] = next(p for p in CHEER[i % 8:] + CHEER if p not in {x["place"] for x in out[-3:]})  # every joke has its own place
        if s["place"] == "black" or s["place"] in RARE and not told and not _said(RARE[s["place"]], seen_text) and not (out and out[-1]["place"] == s["place"]):
            s["place"] = out[-1]["place"] if out else "street"
        stay = stay + 1 if out and out[-1]["place"] == s["place"] else 1
        if stay > 3 and i < len(lines) - 3 and not told and speaker == NARRATOR and s["place"] not in RARE:  # four shots in one room feels stuck
            s["place"], stay = NEAR.get(s["place"], ["porch", "park", "street"])[i % 3], 1
        missing = _said("no|never|without", text) and _said("flowers?|trees?|vines", text)  # "no flowers ever grow" shows none
        if missing and s["feature"] in ("flower_patch", "vines", "tree") or s["feature"] in ROOMY and s["place"] not in OUTDOORS:
            s["feature"] = "none"
        seen = s["feature"] != "none" or any(a["hold"] != "none" for a in people)
        if not seen and not missing:
            for pat, item in SHOWN.items():
                if item and (_said(pat, text) or _said(pat, s.get("see", ""))) and (item not in ROOMY or s["place"] in OUTDOORS):
                    s["feature"] = item
                    break
            else:
                for pat, item in HELD.items():
                    if (_said(pat, text) or _said(pat, s.get("see", ""))) and people:
                        people[0]["hold"] = item
                        if people[0]["action"] in ("idle", "talk"):
                            people[0]["action"] = "offer" if i % 2 else "hold_up"
                        break
        cam = s["camera"]
        words = "|".join([ALSO.get(s["feature"], ""), s["feature"].replace("_", " "), *(k for k, v in SHOWN.items() if v == s["feature"])]).strip("|")
        hugging = any(a["action"].endswith("hug") for a in people)
        held = any(a["hold"] != "none" for a in people)
        if cam == "detail" and not held and not _said(words, text):
            cam = "close"  # a thing fills the picture only when it is what the line is about
        if i == 0:
            cam = "wide"
        elif cam == "over_shoulder" and len(people) != 2 or cam == "detail" and s["feature"] == "none" and not held or cam == "behind" and s["place"] not in OUTDOORS:
            cam = "medium"
        elif not people and cam in ("close", "push_in"):
            cam = "detail" if s["feature"] != "none" and _said(words, text) else "wide"
        if cam == last_cam:
            cam = next(c for c in (("close", "medium", "push_in") if hugging or people else ("wide", "pull_out", "low")) if c != last_cam)
        if i == len(lines) - 1:
            cam = "pull_out"  # the last line gets room around it
        last_cam = cam
        out_here = s["place"] in OUTDOORS
        fx = s["effect"] if not (s["effect"] == "fireworks" and not out_here) else "sparkles"
        out.append({"speaker": speaker, "place": s["place"], "time": s["time"], "weather": who["season"], "crowd": i == 0 and out_here or bool(s.get("crowd")) and out_here or out_here and len(people) < 2 and _said("everyone|everybody|whole town|crowd|people|neighbou?rs", seen_text), "party": bool(s.get("party")), "cast": people,
                    "feature": s["feature"], "feature_text": "", "hold_text": "" if (s.get("writing") or "").strip().lower() in ("none", "empty", "n/a") else story.clean(s.get("writing") or "")[:36], "camera": cam, "effect": fx, "label": story.clean(s.get("label") or "")[:22] if i and re.search(TIME_JUMP, s.get("label") or "", re.I) and _said(TIME_JUMP, text) else "", "sfx": s["sfx"]})
    return out


def stage(llm: LLM, title: str, lines: list[dict], turn: int, who: dict, seed: int, report: Callable[[float, str], None]) -> list[dict]:
    ids = [p["id"] for p in who["people"]]
    shot = _obj(see={"type": "string", "maxLength": 110}, place={"enum": PLACES[:-1]}, cast=_list(_obj(id={"enum": ids}, action={"enum": ACTIONS}, emotion={"enum": EMOTIONS}, hold={"enum": PROPS}), 0, 3),
                feature={"enum": FEATURES}, camera={"enum": CAMERAS}, effect={"enum": EFFECTS}, sfx={"enum": SOUNDS},
                label={"type": "string", "maxLength": 20}, writing={"type": "string", "maxLength": 34})
    whole = "\n".join(f"{i}. {x['who']}: {x['text']}" for i, x in enumerate(lines, 1))
    shots: list[dict] = []
    size = 6
    for start in range(0, len(lines), size):
        part = lines[start:start + size]
        before = shots[-1] if shots else None
        note = f"\nLine {start} was staged in {before['place']}, with {', '.join(a['id'] for a in before['cast']) or 'nobody'}. Picture: {before['see']}" if before else ""
        k = len(shots)
        question = f"""Script "{title}":
{whole}

Cast: {', '.join(f"{p['id']} ({p['kind'].replace('_', ' ')})" for p in who['people'])}. "{ME}" is the narrator as seen on screen.
Most of it happens at {who['time']}.{note}

Here is how a good director staged three lines of another film, "In this town, lies make your nose bleed glitter":
"Mum: I love your drawing!" -> see "Mum holds up a messy drawing with a big smile while glitter pours out." place kitchen, Mum hold_up smug holding photo, Me shock, feature fridge, camera medium, effect confetti, sfx magic
"That night she told me she felt fine." -> see "Mum lies in a hospital bed and smiles. I kneel beside her." place hospital, Mum lie tender, Me kneel worried, feature none, camera close, effect none, sfx none
"The floor was covered in glitter." -> see "I stand alone by the empty bed, looking at the shining floor." place hospital, Me look_down cry, feature bed, camera high, effect sparkles, sfx chime

Stage lines {start + 1} to {start + len(part)}, one shot each, in order:
- see: the picture in one plain sentence. Show exactly what the line says: the named thing, the named place, the people doing it. Every shot shows something new.
- place: the place in that sentence. Stay there while the scene continues. Jokes each get their own place.
- cast: only the people in that sentence, each with what they do and feel. Whoever speaks must be there. Leave out anybody the line is not about. hold is what is in their hand.
- feature: the one big thing in that sentence, or none.
- camera: change it every line. close for feelings, wide for a new place, detail for an object, push_in for a big moment.
- effect and sfx: only when they help the line, otherwise none. memory for the past.
- label: a short title on screen only when time jumps, such as "3 years later". Usually empty.
- writing: the words on a letter, sign or calendar that is shown. Usually empty."""
        for attempt in range(2):
            got = llm.ask(DIRECTOR, question, _obj(shots=_list(shot, len(part), len(part))), seed + 50 + start + attempt * 7, 0.45 + 0.3 * attempt, 260 * len(part),
                          lambda n, k=k: report(0.25 + 0.75 * min(1, (k + min(len(part), n / 430)) / len(lines)), f"Staging line {min(len(lines), k + 1 + min(len(part) - 1, n // 430))} of {len(lines)}"))["shots"]
            seen = [x["see"].strip().lower() for x in shots + got]
            if len(set(seen)) == len(seen):
                break
            question += "\n\nYour last answer described the same picture twice. Every line needs its own picture."
        shots += got
    for ln, s in zip(lines, shots):
        said = f"{ln['text']} {s['see']}"
        s["time"] = "night" if _said("night|midnight|moon|moonlight|stars?", said) else "sunset" if _said("evening|sunset|dusk", said) else "day" if _said("morning|noon", said) else who["time"]
    return direct(lines, shots, who, turn)


def board(llm: LLM, title: str, lines: list[dict], turn: int, tone: str, seed: int, report: Callable[[float, str], None]) -> dict:
    """The cast and every shot, in the shape a project stores."""
    report(0.0, "Casting the story")
    who = cast(llm, title, lines, seed)
    report(0.25, "Staging the scenes")
    shots = stage(llm, title, lines, turn, who, seed, report)
    scenes = []
    for n, (ln, s) in enumerate(zip(lines, shots)):
        sid = db.new_id()
        scenes.append({"id": sid, "text": ln["text"], "visual": "", "people": [a["id"] for a in s["cast"]], "shows_town": False, "camera": s.pop("camera"), "atmosphere": "clear",
                       "sfx": s.pop("sfx"), "seed": seed + 100 + n, "shot": s})
    return {"bible": {"people": [{**p, "seed": 0} for p in who["people"]], "setting": "", "palette": "", "mood": "playful" if tone == "heart" else "dread", "seed": 0, "turn": scenes[min(turn, len(scenes) - 1)]["id"]},
            "scenes": scenes}
