"""Finds, scores, explains and trims entertaining moments.

Order of work: gather timed cues -> group them into moments -> describe each moment with features ->
score 0-100 with visible reasons -> choose boundaries that keep the setup and whole sentences.
"""
from __future__ import annotations

import re

import numpy as np
from rapidfuzz import fuzz

from .audio import Analysis
from .chat import ChatSignal
from .config import Settings
from .lexicon import Lexicon, norm, words as split_words

CATEGORIES = ["rage", "funny", "karma", "arguments", "fails", "unexpected", "gameplay"]
CUE = {  # how strongly each cue suggests that something is happening
    "scream": .85, "raised_voice": .4, "repeated_shouting": .5, "volume_jump": .3, "pitch_jump": .15, "voice_crack": .15,
    "laughter": .45, "desk_slam": .3, "keyboard_smash": .3, "mic_distortion": .3, "escalation": .3,
    "profanity": .6, "rage": .6, "fail": .35, "argument": .35, "laugh": .4, "surprise": .15, "interruption": .3, "hype": .35,
    "prediction": .08, "trash_talk": .12, "excuse": .15, "sarcasm": .05, "chat_ref": .03, "retry": .04, "chat": .6,
    "repeat": .35, "exclaim": .25}
TITLES = {
    "rage": "התפוצצות זעם", "funny": "רגע קורע מצחוק", "karma": "קארמה מיידית", "arguments": "ויכוח שיצא משליטה",
    "fails": "פייל כואב", "unexpected": "אף אחד לא ציפה לזה", "gameplay": "מהלך מטורף"}


def tier(score: float) -> str:
    return "S" if score >= 90 else "A" if score >= 80 else "B" if score >= 70 else "Review" if score >= 55 else "Hidden"


def timed_words(segs: list[dict]) -> list[dict]:
    """Flat list of words with times. Without word timings, spread each segment's words evenly."""
    out = []
    for si, s in enumerate(segs):
        toks = split_words(s["text"])
        ws = s.get("words") or []
        flat = [(t, w["s"], w["e"]) for w in ws for t in split_words(w["w"])]
        if len(flat) != len(toks):
            d = (s["end"] - s["start"]) / max(1, len(toks))
            flat = [(t, s["start"] + i * d, s["start"] + (i + 1) * d) for i, t in enumerate(toks)]
        prob = s.get("prob") if s.get("prob") is not None else 0.6
        out += [{"w": t, "s": a, "e": b, "seg": si, "p": prob} for t, a, b in flat]
    return out


class Engine:
    def __init__(self, a: Analysis, segs: list[dict], chat: ChatSignal | None, s: Settings, lex: Lexicon, offline_asr: bool = False):
        self.a, self.segs, self.chat, self.s = a, segs, chat, s
        self.has_text = not offline_asr
        self.words = timed_words(segs)
        self.starts = np.array([w["s"] for w in self.words])
        self.hits = []
        for h in lex.find([w["w"] for w in self.words]):
            w0, w1 = self.words[h["i"]], self.words[h["i"] + h["n"] - 1]
            if w1["s"] - w0["s"] > 6:   # one phrase cannot span a long pause
                continue
            trust = float(np.clip((w0["p"] - 0.25) / 0.45, 0.2, 1))
            self.hits.append({**h, "t": w0["s"], "end": w1["e"], "seg": w0["seg"], "trust": trust * h["conf"]})
        self.rate = self._speech_rate()
        self.repeats = self._repeats()
        # The recogniser writes "!" when a sentence sounds emphatic, which survives a badly mixed microphone.
        self.exclaims = [(x["start"], x["end"], x["text"].count("!")) for x in segs if "!" in x["text"] and (x.get("prob") or .6) > .5]

    def _speech_rate(self) -> float:
        r = [len(split_words(x["text"])) / max(0.5, x["end"] - x["start"]) for x in self.segs if x["end"] - x["start"] > 1]
        return float(np.median(r)) if r else 2.5

    def _repeats(self) -> list[dict]:
        """The same word or phrase again and again in one breath: “he sits here, he sits here, he sits here”."""
        ns, out, i = [norm(w["w"]) for w in self.words], [], 0
        while i < len(ns):
            best = (0, 1)
            for size in range(1, 6):
                k = 1
                while ns[i + k * size: i + (k + 1) * size] == ns[i:i + size]:
                    k += 1
                if k >= (4 if size == 1 else 3) and k * size > best[0] * best[1]:
                    best = (k, size)
            k, size = best
            if k and self.words[i]["p"] > .5:
                j = i + k * size - 1
                out.append({"t": self.words[i]["s"], "end": self.words[j]["e"], "count": k, "text": " ".join(w["w"] for w in self.words[i:i + size])})
            i += max(1, k * size)
        return [r for r in out if r["end"] - r["t"] < 4 * r["count"]]

    # -- candidates ------------------------------------------------------------------------
    def cues(self) -> list[tuple[float, float, float, str]]:
        out = []
        for e in self.a.events:
            w = CUE.get(e["type"])
            if w:
                out.append((e["start"], e["end"], w * (0.5 + 0.5 * e["strength"]) * (0.5 + 0.5 * e["confidence"]), e["type"]))
        for h in self.hits:
            out.append((h["t"], h["end"], CUE.get(h["group"], .1) * min(1, h["severity"] / 4) * h["trust"], h["group"]))
        out += [(r["t"], r["end"], CUE["repeat"] * min(1, r["count"] / 6), "repeat") for r in self.repeats]
        out += [(s, e, CUE["exclaim"] * min(1, n / 2), "exclaim") for s, e, n in self.exclaims]
        if self.chat:
            out += [(t, t + 3, CUE["chat"] * sc / 100, "chat") for t, sc in self.chat.spikes()]
        return out

    def moments(self) -> list[tuple[float, float, float]]:
        """(start, end, anchor) of every stretch where cues pile up."""
        cues = self.cues()
        if not cues:
            return []
        n = int(self.a.seconds * 2) + 2
        act = np.zeros(n)
        k = np.exp(-0.5 * (np.arange(-24, 25) / 8) ** 2)     # 4 s spread
        for s, e, w, _ in cues:
            c = int((s + min(e, s + 6)) / 2 * 2)
            lo, hi = max(0, c - 24), min(n, c + 25)
            act[lo:hi] += w * k[lo - c + 24: hi - c + 24]
        out = []
        left = act.copy()
        while True:
            p = int(left.argmax())
            if left[p] < 0.30:
                break
            lo = hi = p
            while lo > 0 and act[lo - 1] > 0.4 * act[p] and p - lo < 50:
                lo -= 1
            while hi < n - 1 and act[hi + 1] > 0.4 * act[p] and hi - p < 60:
                hi += 1
            left[max(0, lo - 10): hi + 11] = 0
            inside = [c for c in cues if c[1] > lo / 2 - 1 and c[0] < hi / 2 + 1]
            if not inside:
                continue
            best = max(inside, key=lambda c: c[2])
            strong = [c for c in inside if c[2] >= 0.5 * best[2]]
            s0 = max(min(c[0] for c in strong), best[0] - 25)
            e0 = min(max(c[1] for c in strong), best[1] + 30)
            out.append((max(0, s0), min(self.a.seconds, max(e0, s0 + 1)), best[0]))
        return sorted(out)

    # -- description -------------------------------------------------------------------------------
    def describe(self, s: float, e: float, anchor: float) -> dict:
        a = self.a
        ev = [x for x in a.events if x["end"] > s - 1 and x["start"] < e + 1]
        by = lambda k: [x for x in ev if x["type"] == k]
        # Loudness often peaks late in a sentence, so the whole sentence being spoken belongs to the reaction.
        said = min([x["start"] for x in self.segs if x["start"] < s < x["end"] and s - x["start"] < 8] or [s])
        lo = min(s - 1.5, said - 0.1)
        hs = [h for h in self.hits if lo <= h["t"] <= e + 3]
        grp = lambda g, src=hs: [h for h in src if g in (h["group"], h.get("also"))]
        setup = [h for h in self.hits if s - 60 <= h["t"] < lo]
        f: dict = {"start": s, "end": e, "anchor": anchor}
        f["scream"] = max([x["strength"] * (0.5 + x["confidence"] / 2) for x in by("scream")] or [0])
        f["raised"] = max([x["strength"] for x in by("raised_voice")] or [0])
        f["shouts"] = len(by("scream")) + len([x for x in by("raised_voice") if x["strength"] > .3])
        f["intensity"] = a.top(a.intensity, s, e + 0.5, 92)
        f["db_over"] = max([x.get("db_over", 0) for x in ev] or [0])
        f["semitones"] = max([x.get("semitones", 0) for x in ev] or [0])
        text_laugh = grp("laugh")
        f["laugh_audio"] = max([x["strength"] for x in by("laughter")] or [0])
        f["laugh_text"] = min(1.0, len(text_laugh) / 2)
        f["laughter"] = min(1.0, f["laugh_audio"] * (1.0 if text_laugh else 0.7) + 0.5 * f["laugh_text"])
        f["slam"] = max([x["strength"] for x in by("desk_slam") + by("keyboard_smash")] or [0])
        f["distortion"] = max([x["strength"] for x in by("mic_distortion")] or [0])
        f["crack"] = max([x["strength"] for x in by("voice_crack")] or [0])
        f["escalation"] = max([x["strength"] for x in by("escalation")] or [0])
        prof = grp("profanity")
        f["curses"] = len([h for h in prof if h["severity"] >= 1])
        f["curse_weight"] = float(sum(h["severity"] * h["trust"] for h in prof))
        f["max_curse"] = max([h["severity"] * h["trust"] for h in prof] or [0])
        f["density"] = f["curses"] / max(4.0, e - s) * 10
        f["rage_words"] = min(1.0, sum(h["severity"] * h["trust"] for h in grp("rage")) / 4)
        f["stretched"] = min(1.0, sum(h["stretched"] for h in hs) / 2)
        for g in ("fail", "argument", "excuse", "surprise", "interruption", "hype", "sarcasm", "chat_ref", "trash_talk", "retry"):
            f[g] = min(1.0, sum(h["severity"] * h["trust"] for h in grp(g)) / 4)
        rep = [r for r in self.repeats if r["end"] > lo and r["t"] < e + 2]
        f["repeat"] = min(1.0, max([r["count"] for r in rep] or [0]) / 6)
        f["repeat_text"] = max(rep, key=lambda r: r["count"])["text"] if rep else None
        f["exclaim"] = min(1.0, sum(n for x, y, n in self.exclaims if y > s - 1 and x < e + 1) / 3)
        # The few seconds before the reaction decide how sudden it was.
        r0 = min([x["start"] for x in ev if x["type"] in ("scream", "raised_voice", "volume_jump")] or [s])
        before = a.top(a.intensity, max(0, r0 - 14), max(0.5, r0 - 0.7), 85)
        f["calm_before"] = float(np.clip(1 - before * 2.2, 0, 1)) if r0 > 3 else 0.0
        f["contrast"] = float(np.clip((f["intensity"] - before) * 1.4, 0, 1)) * f["calm_before"]
        f["jump"] = max([x["strength"] for x in by("volume_jump")] or [0])
        sil = [x for x in a.events if x["type"] == "silence_before" and -1 <= r0 - x["end"] < 5]
        f["silence"] = max([x["strength"] for x in sil] or [0])
        # Setup -> payoff patterns.
        blow = f["scream"] > .35 or f["curses"] > 0 or f["rage_words"] > 0
        lead = [h for h in setup + [h for h in hs if h["t"] < anchor - 1] if h["group"] in ("prediction", "trash_talk")]
        falls = [h["t"] for h in grp("fail")] or ([anchor] if f["scream"] > .5 and (f["curses"] or f["rage_words"]) else [])
        pair = [(h, t) for h in lead for t in falls if 1 < t - h["t"] <= 45]
        f["karma"], f["karma_from"], f["karma_kind"], f["setup_quote"] = 0.0, None, None, None
        if pair and (blow or f["fail"]):
            h, t = max(pair, key=lambda p: (p[0]["severity"], -p[1]))
            f["karma"] = min(1.0, 0.45 + 0.15 * h["severity"] * h["trust"] + 0.2 * (f["fail"] > 0) - (t - h["t"]) / 150)
            f["karma_from"], f["karma_kind"], f["setup_quote"] = h["t"], h["group"], self.segs[h["seg"]]["text"]
        f["excuse_after"] = float(f["excuse"] > 0 and (f["fail"] > 0 or any(h["group"] == "fail" for h in setup) or blow))
        f["retries"] = min(1.0, len([h for h in setup + hs if h["group"] == "retry"]) / 3) * float(f["fail"] > 0 or blow)
        f["buildup"] = float(np.clip(a.mean(a.speechy, max(0, s - 20), s) * 2, 0, 1))
        ws = [w for w in self.words if s - 1 <= w["s"] <= e + 1]
        f["words"] = len(ws)
        f["talk_rate"] = float(np.clip(len(ws) / max(2.0, e - s + 2) / max(1.0, self.rate) - 1, 0, 1))
        f["text_conf"] = float(np.mean([w["p"] for w in ws])) if ws else None
        f["speaker"] = a.speaker(s, e)
        f["voices"] = a.voices
        f["music"], f["gun"] = a.mean(a.music, s, e), a.mean(a.gun, s, e)
        f["speech"] = a.mean(a.speechy, s, e)
        f["chat"] = self.chat.around(anchor) if self.chat else None
        f["visible"] = None
        f["llm"] = None
        f["tagger"] = None
        best = max([h for h in hs if h["group"] in ("profanity", "rage", "fail", "argument", "laugh", "hype", "excuse", "surprise") and h["severity"] >= 1],
                   key=lambda h: h["severity"] * h["trust"] + h["stretched"], default=None)
        near = [x for x in self.segs if x["end"] > s - 0.5 and x["start"] < e + 0.5]
        seg = self.segs[best["seg"]] if best else max(near, key=lambda x: a.top(a.intensity, x["start"], x["end"]), default=None)
        f["quote"] = seg["text"] if seg else ""
        seen = sorted((h for h in hs if h["group"] in ("profanity", "rage", "fail", "argument", "excuse", "hype") and h["severity"] >= 1),
                      key=lambda h: -h["severity"] * h["trust"])
        f["found"] = list(dict.fromkeys(h["text"] for h in seen))[:6]
        return f

    # -- scoring ----------------------------------------------------------------------------------------
    def score(self, f: dict, repeats: int = 0) -> dict:
        c = lambda x: float(np.clip(x, 0, 100))
        tg = f.get("tagger")
        scream, laugh = f["scream"], f["laughter"]
        notes: list[dict] = []
        if tg:
            if tg["laughter"] > 0.3:
                laugh = min(1.0, max(laugh, tg["laughter"]) + 0.15)
            elif f["laugh_audio"] and not f["laugh_text"] and tg["laughter"] < 0.1:
                laugh *= 0.3
            if tg["scream"] > 0.25:
                scream = min(1.0, scream + 0.2 * tg["scream"])
            elif scream and tg["speech"] < 0.15 and tg["scream"] < 0.05:
                scream *= 0.4
        rage = min(1.0, f["rage_words"])
        comp: dict[str, float | None] = {}
        comp["emotion"] = c(100 * max(
            max(0.62 * scream, 0.3 * f["raised"]) + 0.25 * f["intensity"] + 0.12 * f["raised"] + 0.10 * min(1, f["shouts"] / 4) + 0.08 * f["crack"] + 0.10 * max(f["slam"], f["distortion"])
            + 0.08 * f["escalation"] + 0.08 * f["stretched"] + 0.05 * f["talk_rate"] + 0.12 * rage
            + 0.10 * f.get("repeat", 0) + 0.10 * f.get("exclaim", 0),
            0.85 * laugh + 0.1 * f["intensity"]))
        heat = max(scream, f["intensity"], 0.6 * rage, 0.6 * f["raised"])
        # Several strong curses close together are worth a look even when nobody raises their voice.
        spree = float(np.clip((f["curse_weight"] - 6) / 6, 0, 1)) if f["curses"] >= 3 and f["density"] > 1 else 0.0
        comp["profanity"] = c(100 * (1 - np.exp(-f["curse_weight"] / 5.5)) * max(0.4 + 0.6 * min(1, heat * 1.4), 0.9 * spree)) if self.has_text else None
        llm = f.get("llm")
        humor = 60 * laugh + 50 * f["karma"] + 28 * f["excuse_after"] + 30 * f["argument"] + 14 * f["sarcasm"] + 18 * f["retries"] + 12 * f["fail"] \
            + 15 * float(f["chat_ref"] > 0 and (heat > .4 or laugh > .4)) + 10 * f["trash_talk"] + 14 * f["buildup"] + 12 * f["interruption"] + 12 * f["stretched"] \
            + 30 * spree + 16 * f.get("repeat", 0) + 8 * f.get("exclaim", 0)
        if llm:
            humor = 0.5 * humor + 0.5 * llm["funny"] * 10
        comp["humor"] = c(humor) if self.has_text or laugh > 0 else None
        unexp = 55 * f["contrast"] + 25 * f["jump"] + 35 * f["silence"] + 35 * f["interruption"] + 20 * f["surprise"] + 25 * f["karma"] + 10 * f["stretched"]
        if llm:
            unexp = 0.7 * unexp + 0.3 * llm["unexpected"] * 10
        comp["unexpected"] = c(unexp)
        comp["chat"] = f["chat"]["score"] if f["chat"] else None
        comp["visible"] = f["visible"]["score"] if f["visible"] else None
        comp["gameplay"] = c(50 * f["fail"] + 60 * f["hype"] + 25 * f["retries"] + 25 * f["gun"] + 20 * f["excuse_after"]) if self.has_text else None

        w = self.s.weights.model_dump()
        used = {k: w[k] for k, v in comp.items() if v is not None and w[k] > 0}
        tot = sum(used.values()) or 1
        raw = sum(comp[k] * used[k] for k in used) / tot
        # No real moment maxes out every signal at once. This fixed curve spreads the average over 0-100.
        base = 100 * (raw / 100) ** 0.6

        def add(pts: float, text: str) -> None:
            notes.append({"points": round(pts, 1), "text": text})

        if scream > .4 and f["curse_weight"] >= 2.5:
            add(8, "Screaming and swearing together")
        if f["curses"] >= 3 and f["density"] > 1.5:
            add(5, f"{f['curses']} curses in a few seconds")
        if f["karma"] > .3:
            add(8 * f["karma"], ("Trash talk" if f["karma_kind"] == "trash_talk" else "Confident prediction") + " followed right away by failure")
        if f["silence"] > .3 and heat > .5:
            add(5, "Silence, then a sudden outburst")
        if laugh > .6 and f["voices"] > 1:
            add(3, "Laughter with more than one voice present")
        if f["chat"] and f["chat"]["z"] > 4 and heat > .5:
            add(5, "Chat erupted at the same time")
        if f["rage_words"] > 0 and scream > .4:
            add(4, "Threatens to quit or break something while shouting")
        bonus = min(20.0, sum(n["points"] for n in notes))

        pen: list[dict] = []

        def sub(pts: float, text: str) -> None:
            pen.append({"points": -round(pts, 1), "text": text})

        if f["curses"] and spree < .3 and heat < .35 and laugh < .4 and not f["karma"] and f["argument"] < .5 and not f["fail"] and f["raised"] < .4 and f["contrast"] < .35:
            sub(12, "Ordinary, casual swearing")
        if repeats:
            sub(min(12, 4 * repeats), "Very similar to other moments nearby")
        if f["music"] > .5 or (tg and tg["music"] > .5 and tg["speech"] < .2):
            sub(8, "Mostly music")
        if f["gun"] > .5 and f["speech"] < .15 and not f["words"]:
            sub(15, "Gunfire without speech")
        if self.has_text and not f["words"] and laugh < .5:
            sub(10, "Loud, but no words were recognised")
        said = max(f["curses"], f["rage_words"], f["argument"], f["karma"], f["fail"], f["surprise"], f["excuse_after"], f["interruption"],
                   f["hype"], f["trash_talk"], f["stretched"], f.get("repeat", 0), f.get("exclaim", 0))
        if f["words"] and said < .5 and laugh < .5 and f["shouts"] < 4 and f["slam"] < .7 and not llm:
            sub(7, "Loud, but the words sound ordinary")
        if f["text_conf"] is not None and f["text_conf"] < .45 and f["curses"] + f["fail"] + f["argument"] > 0:
            sub(8, "Uncertain transcription")
        if f["buildup"] < .1 and f["silence"] == 0 and f["karma"] == 0:
            sub(4, "Little context before the reaction")
        if f["speaker"] is not None and f["speaker"] < .3:
            sub(6, "Probably a teammate or game voice, not the streamer")
        if llm and llm["funny"] <= 2 and llm["unexpected"] <= 2 and scream < .5:
            sub(6, "Language model found little of interest in the conversation")
        total = base + bonus + sum(p["points"] for p in pen)
        if not self.has_text:
            total = min(total, 69)
            pen.append({"points": 0, "text": "Found from sound alone, so held at Review until it is transcribed"})
        conf = [0.75]
        if f["text_conf"] is not None:
            conf.append(f["text_conf"])
        else:
            conf.append(.3)
        if f["speaker"] is not None:
            conf.append(max(f["speaker"], 1 - f["speaker"]) if f["speaker"] > .5 else f["speaker"])
        cat, tags = self.categorise(f, scream, laugh, heat)
        f["scream_final"], f["laugh_final"], f["heat"] = scream, laugh, heat
        return {"score": round(float(np.clip(total, 0, 100)), 1),
                "components": {k: None if v is None else {"value": round(v, 1), "weight": round(100 * used.get(k, 0) / tot, 1)} for k, v in comp.items()},
                "average": round(raw, 1), "base": round(base, 1), "adjustments": notes + pen, "confidence": round(float(np.mean(conf)), 2),
                "category": cat, "tags": tags, "reasons": self.reasons(f, scream, laugh)}

    def categorise(self, f: dict, scream: float, laugh: float, heat: float) -> tuple[str, list[str]]:
        # Shouting alone may just as well be excitement. It counts as rage once something hostile is said or hit.
        hostile = f["curses"] > 0 or f["rage_words"] > 0 or f["argument"] > 0 or f["slam"] > .5 or not self.has_text
        v = {
            "rage": (0.6 if hostile else 0.35) * scream + 0.12 * min(4, f["curse_weight"] / 3) * (0.4 + heat) + 0.5 * f["rage_words"] + 0.1 * (f["slam"] > 0),
            "funny": 0.95 * laugh + 0.25 * f["sarcasm"] + 0.3 * f["excuse_after"] + (0.3 if f["chat"] and f["chat"]["laughs"] >= 4 else 0),
            "karma": 1.15 * f["karma"],
            "arguments": 0.75 * f["argument"] + 0.15 * (f["voices"] > 1 and f["argument"] > 0) + 0.15 * min(1, f["shouts"] / 3) * (f["argument"] > 0),
            "fails": 0.6 * f["fail"] + 0.25 * f["excuse_after"] + 0.25 * f["retries"],
            "unexpected": 0.5 * f["contrast"] + 0.4 * scream * (not hostile) + 0.7 * f["interruption"] + 0.3 * f["surprise"] + 0.3 * f["silence"],
            "gameplay": 0.85 * f["hype"],
        }
        if f.get("llm") and f["llm"].get("category") in v:
            v[f["llm"]["category"]] += 0.2
        order = sorted(v, key=v.get, reverse=True)
        return order[0], [k for k in order if v[k] >= 0.35][:4] or [order[0]]

    def reasons(self, f: dict, scream: float, laugh: float) -> list[str]:
        r = []
        if scream > .3:
            r.append(f"Shouting {f['db_over']:.0f} dB louder than normal" + (f", pitch up {f['semitones']:.0f} semitones" if f["semitones"] >= 2 else ""))
        elif f["raised"] > .25:
            r.append(f"Raised voice, {f['db_over']:.0f} dB above normal")
        if f["shouts"] >= 3:
            r.append(f"{f['shouts']} shouts in a row")
        if f["contrast"] > .35:
            r.append("Calm talking right before the outburst")
        if f["silence"] > .3:
            r.append("Went silent just before it")
        if f["karma"] > .3:
            r.append(f"Setup: “{f['setup_quote']}”")
        if f["found"]:
            r.append("Heard: " + ", ".join(f"“{x}”" for x in f["found"][:4]))
        if laugh > .35:
            r.append("Laughter" + (" in the audio and transcript" if f["laugh_audio"] and f["laugh_text"] else " in the transcript" if f["laugh_text"] else " in the audio (possible)"))
        if f.get("repeat", 0) >= .5:
            r.append(f"Keeps repeating “{f['repeat_text']}”")
        if f["excuse_after"]:
            r.append("Makes an excuse after losing")
        if f["retries"] > .6:
            r.append("Repeated attempts")
        if f["interruption"]:
            r.append("Interrupted by something off-stream")
        if f["slam"]:
            r.append("Possible desk or keyboard hit")
        if f["distortion"]:
            r.append("Microphone distorted")
        if f["crack"]:
            r.append("Voice cracked (possible)")
        if f["chat"] and f["chat"]["z"] > 3:
            r.append(f"Chat ran {f['chat']['times']:.0f}× its usual speed, {f['chat']['laughs']} laughing messages")
        if f["visible"] and f["visible"]["tags"]:
            r.append("Facecam: " + ", ".join(f["visible"]["tags"]))
        if f.get("llm") and f["llm"].get("reason"):
            r.append("Language model guess: " + f["llm"]["reason"])
        if f["voices"] > 1 and f["speaker"] is not None and f["speaker"] < .6:
            r.append("Voice may not be the streamer's")
        return r or ["Several weak cues close together"]

    # -- boundaries --------------------------------------------------------------------------------------------
    def bounds(self, f: dict) -> tuple[float, float]:
        s = self.s
        T = self.a.seconds
        start = f["start"] - s.pre_seconds
        if f["karma_from"] is not None:
            start = min(start, f["karma_from"] - 3)
        if f.get("llm") and f["llm"].get("setup_time") is not None:
            start = min(start, max(f["llm"]["setup_time"] - 1, f["start"] - s.pre_seconds - 20))
        end = f["end"] + s.post_seconds
        start, end = max(0.0, start), min(T, end)
        # Start on the beginning of a sentence.
        inside = next((x for x in self.segs if x["start"] < start < x["end"]), None)
        if inside:
            start = inside["start"] - 0.25 if start - inside["start"] < 8 else self.a.quiet_point(start, start - 2, start + 2)
        elif not self.segs:
            start = self.a.quiet_point(start, start - 2, start + 2)
        # Finish the sentence, and keep going while the exchange continues without a pause.
        limit = min(T, end + 12)
        i = next((k for k, x in enumerate(self.segs) if x["start"] < end < x["end"]), None)
        if i is not None:
            end = self.segs[i]["end"]
            while i + 1 < len(self.segs) and self.segs[i + 1]["start"] - self.segs[i]["end"] < 0.35 and self.segs[i + 1]["end"] < limit \
                    and self.a.top(self.a.intensity, self.segs[i + 1]["start"], self.segs[i + 1]["end"]) > 0.3:
                i += 1
                end = self.segs[i]["end"]
            end = min(end + 0.35, limit, T)
        elif not self.segs:
            end = self.a.quiet_point(end, end - 1.5, min(T, end + 2))
        return self.fit(max(0.0, start), end, f)

    def whole_words(self, start: float, end: float) -> tuple[float, float]:
        """Move both cuts outwards to a pause between words, within a few seconds and the longest allowed length."""
        w0 = [w for w in self.words if start - 6 < w["e"] and w["s"] < start]
        if w0 and w0[-1]["e"] > start + 0.05:
            s = w0[-1]["s"]
            for a, b in zip(reversed(w0[:-1]), reversed(w0)):
                if b["s"] - a["e"] > 0.25 or b["seg"] != a["seg"]:
                    s = b["s"]
                    break
            if end - s <= self.s.max_clip:
                before = max((w["e"] for w in w0 if w["s"] < s), default=0.0)
                start = max(0.0, min(s, max(before, s - 0.15)))
        w1 = [w for w in self.words if w["e"] > end and w["s"] < end + 6]
        if w1 and w1[0]["s"] < end - 0.05:
            e = w1[0]["e"]
            for a, b in zip(w1, w1[1:]):
                if b["s"] - a["e"] > 0.25 or b["seg"] != a["seg"]:
                    e = a["e"]
                    break
            if e - start <= self.s.max_clip:
                after = min((w["s"] for w in w1 if w["e"] > e), default=self.a.seconds)
                end = min(self.a.seconds, max(e, min(after, e + 0.15)))
        return round(start, 2), round(end, 2)

    def fit(self, start: float, end: float, f: dict) -> tuple[float, float]:
        T, lo, hi = self.a.seconds, min(self.s.min_clip, self.s.max_clip), self.s.max_clip
        if end - start > hi:
            keep_end = min(end, max(f["end"] + 3, start + hi))
            start = max(start, keep_end - hi)
            end = min(end, start + hi)
        if end - start < lo:
            need = lo - (end - start)
            start = max(0.0, start - need)
            end = min(T, start + max(lo, end - start))
        return round(start, 2), round(min(end, T), 2)

    # -- everything together --------------------------------------------------------------------------------------
    def candidates(self) -> list[dict]:
        out = [self.describe(*m) for m in self.moments()]
        mark_heat(out)
        return out

    def finish(self, cands: list[dict]) -> list[dict]:
        """Score, trim, merge overlaps and remove duplicates."""
        clips = []
        for f in cands:
            rep = sum(1 for o in cands if o is not f and 12 < max(o["start"], f["start"]) - min(o["end"], f["end"]) < 240 and f["quote"] and o["quote"]
                      and len(f["quote"]) > 8 and fuzz.token_set_ratio(o["quote"], f["quote"]) > 88 and o["heat0"] >= f["heat0"]) if "heat0" in f else 0
            r = self.score(f, rep)
            a, b = self.bounds(f)
            clips.append({**r, "start": a, "end": b, "reaction": f["anchor"], "features": f, "quote": f["quote"], "title": self.title(f, r["category"])})
        clips.sort(key=lambda c: -c["score"])
        kept: list[dict] = []
        for c in clips:
            merged = False
            for k in kept:
                ov = min(c["end"], k["end"]) - max(c["start"], k["start"])
                if ov <= 0:
                    continue
                lo, hi = min(c["start"], k["start"]), max(c["end"], k["end"])
                core = max(c["features"]["end"], k["features"]["end"]) - min(c["features"]["start"], k["features"]["start"])
                close = max(c["features"]["start"], k["features"]["start"]) - min(c["features"]["end"], k["features"]["end"]) < 12
                if ov > 0.55 * min(c["end"] - c["start"], k["end"] - k["start"]) or (close and core < 60):
                    # Only grow the better clip when the weaker moment is worth keeping too.
                    if hi - lo <= self.s.max_clip and c["score"] >= max(45, k["score"] - 30):
                        k["start"], k["end"] = lo, hi
                        k["tags"] = list(dict.fromkeys(k["tags"] + c["tags"]))[:4]
                    merged = True
                    break
            if not merged:
                kept.append(c)
        # Neighbours may share footage: a clip without its setup or aftermath is worth less than a few repeated seconds.
        kept.sort(key=lambda c: c["start"])
        lead, tail = min(12.0, self.s.pre_seconds), min(10.0, self.s.post_seconds)
        for x, y in zip(kept, kept[1:]):
            if y["start"] < x["end"]:
                xe = max(x["features"]["end"] + tail, min(x["end"], y["features"]["start"] - 1))
                ys = min(y["features"]["start"] - lead, max(y["start"], x["features"]["end"] + 1))
                if xe - x["start"] >= self.s.min_clip:
                    x["end"] = min(x["end"], xe)
                if y["end"] - ys >= self.s.min_clip:
                    y["start"] = max(y["start"], ys)
        for c in kept:
            c["start"], c["end"] = self.whole_words(c["start"], c["end"])
        # The same moment replayed later (for example the streamer rewatching a clip) has the same words.
        final: list[dict] = []
        for c in sorted(kept, key=lambda c: -c["score"]):
            t = self.text(c["start"], c["end"])
            if len(t) > 60 and any(fuzz.ratio(t, o["_t"]) > 90 for o in final):
                continue
            c["_t"] = t
            final.append(c)
        for c in final:
            del c["_t"]
        return sorted(final, key=lambda c: -c["score"])

    def text(self, a: float, b: float) -> str:
        return " ".join(x["text"] for x in self.segs if x["end"] > a and x["start"] < b)

    def title(self, f: dict, cat: str) -> str:
        if f.get("llm") and f["llm"].get("title"):
            return f["llm"]["title"]
        q = re.sub(r"\s+", " ", f["quote"]).strip(" .,!?-")
        ws = q.split()
        if len(ws) > 9:   # keep the part around the strongest phrase
            k = 0
            if f["found"]:
                first = f["found"][0].split()[0]
                k = next((i for i, w in enumerate(ws) if w.startswith(first)), 0)
            k = max(0, min(k - 3, len(ws) - 9))
            q = " ".join(ws[k:k + 9])
        if cat == "karma" and f["setup_quote"]:
            sq = " ".join(f["setup_quote"].split()[:8]).strip(" .,!?")
            return f"אמרו “{sq}” ואז…"
        return f"{TITLES[cat]}: “{q}”" if q else TITLES[cat]


def mark_heat(cands: list[dict]) -> None:
    for f in cands:
        f["heat0"] = f["scream"] + f["curse_weight"] / 10 + f["laughter"]


def manual_features(eng: Engine, s: float, e: float) -> dict:
    """Describe a range chosen by hand, so it can be scored and learned from like any other clip."""
    cues = [c for c in eng.cues() if c[1] > s and c[0] < e]
    b = max(cues, key=lambda c: c[2], default=(s + (e - s) / 2, s + (e - s) / 2 + 1, 0, ""))
    return eng.describe(max(s, b[0]), min(e, max(b[1], b[0] + 1)), b[0])
