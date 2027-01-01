"""Editable Hebrew/English phrase dictionary with spelling-tolerant matching."""
from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from rapidfuzz import fuzz, process

GROUPS = ["profanity", "rage", "fail", "argument", "laugh", "trash_talk", "prediction", "excuse", "surprise",
          "interruption", "hype", "sarcasm", "chat_ref", "retry"]
DEFAULT = Path(__file__).with_name("default_lexicon.json")
FINALS = str.maketrans("ךםןףץ", "כמנפצ")
NIQQUD = re.compile(r"[\u0591-\u05C7]")
WORD = re.compile(r"[\u05D0-\u05EA]+(?:['׳\"״][\u05D0-\u05EA]*)*|[a-zA-Z]+(?:'[a-zA-Z]+)?|\d+")
PREFIXES = "הובלשכמ"
HEB = re.compile(r"[\u05D0-\u05EA]")


def words(text: str) -> list[str]:
    return WORD.findall(NIQQUD.sub("", unicodedata.normalize("NFKC", text)))


@lru_cache(maxsize=200_000)
def norm(token: str) -> str:
    """Canonical spelling: no vowel points or quotes, no final letters, stretched letters collapsed."""
    t = NIQQUD.sub("", unicodedata.normalize("NFKC", token)).lower()
    t = re.sub(r"['׳\"״`’]", "", t)
    if HEB.search(t):
        t = t.translate(FINALS)
        if re.fullmatch(r"ח{2,}", t):
            return "חחח"
        return re.sub(r"(.)\1+", r"\1", t)
    if re.fullmatch(r"(?:a?ha){2,}h?", t):
        return "haha"
    return re.sub(r"(.)\1{2,}", r"\1", t)


def stretched(token: str) -> bool:
    """True for elongated words such as עושהההה, which signal emphasis."""
    return bool(re.search(r"([^\W\d_])\1{2,}", token)) and not re.fullmatch(r"ח+", token)


class Lexicon:
    def __init__(self, entries: list[dict]):
        self.entries = entries
        self.exact: dict[str, list[tuple[int, str]]] = defaultdict(list)
        self.fuzzy: dict[int, list[str]] = defaultdict(list)
        self.deny: dict[int, set[str]] = {}
        self.parts: dict[str, list[str]] = {}
        self.max_tokens = 1
        for i, e in enumerate(entries):
            self.deny[i] = {norm(w) for w in e.get("deny", [])}
            for form in [e["phrase"], *e.get("variants", [])]:
                toks = [norm(w) for w in words(form)]
                key = "".join(toks)
                if not key or (len(toks) == 1 and key in self.deny[i]):
                    continue
                self.max_tokens = max(self.max_tokens, min(len(toks) + 1, 8))
                if (i, form) not in self.exact[key]:
                    self.exact[key].append((i, form))
                self.parts.setdefault(key, toks)
                if len(key) >= 7:
                    self.fuzzy[len(key)].append(key)
        self._fz = {n: sorted({k for d in (-1, 0, 1) for k in self.fuzzy.get(n + d, [])}) for n in range(6, 40)}

    @classmethod
    def load(cls, path: Path) -> "Lexicon":
        src = path if path.exists() else DEFAULT
        return cls(json.loads(src.read_text("utf-8"))["entries"])

    @lru_cache(maxsize=100_000)
    def _fuzzy(self, s: str) -> tuple[str, float] | None:
        pool = self._fz.get(len(s))
        if not pool:
            return None
        cut = 90 if len(s) < 9 else 86
        m = process.extractOne(s, pool, scorer=fuzz.ratio, score_cutoff=cut)
        return (m[0], m[1] / 100) if m else None

    def find(self, tokens: list[str]) -> list[dict]:
        """Longest-match scan. Each hit has token positions, group, severity 1-5 and match confidence."""
        ns = [norm(t) for t in tokens]
        hits: list[dict] = []
        i = 0
        while i < len(ns):
            best = None
            for size in range(min(self.max_tokens, len(ns) - i), 0, -1):
                s = "".join(ns[i:i + size])
                found, conf = self.exact.get(s), 1.0
                if not found and size == 1 and len(s) >= 4 and s[0] in PREFIXES:
                    found, conf = self.exact.get(s[1:]), 0.95
                    if found and len(s) == 4:  # three-letter stems collide with ordinary words
                        found = [f for f in found if self.entries[f[0]]["group"] == "profanity"]
                if not found and (size == 1 or len(s) >= 7):    # "את המשק" is not "אתה משקר"
                    f = self._fuzzy(s)
                    other = self.parts.get(f[0], []) if f else []
                    # Same number of words: each word must resemble its partner. "אדם יכול להיות" is not "לא יכול להיות".
                    if f and not (size > 1 and len(other) == size and min(fuzz.ratio(x, y) for x, y in zip(ns[i:i + size], other)) < 60):
                        found, conf = self.exact[f[0]], f[1] * 0.9
                if not found:
                    continue
                if size > 1 and len(s) < 5:
                    continue  # "ו או" is not "וואו"
                raw = " ".join(tokens[i:i + size])
                ok = [(k, form) for k, form in found if (size > 1 or s not in self.deny[k]) and raw not in self.entries[k].get("deny_exact", [])]
                nxt = ns[i + size] if i + size < len(ns) else ""
                ok = [(k, f) for k, f in ok if nxt not in {norm(w) for w in self.entries[k].get("deny_next", [])}]
                if ok:
                    best = (size, ok, conf)
                    break
            if not best:
                i += 1
                continue
            size, ok, conf = best
            for k, form in ok[:1]:
                e = self.entries[k]
                amb = bool(e.get("ambiguous")) or norm(form) in {norm(a) for a in e.get("ambiguous_forms", [])}
                hits.append({"i": i, "n": size, "phrase": form, "text": " ".join(tokens[i:i + size]),
                             "group": e["group"], "also": e.get("also"), "severity": e.get("severity", 2),
                             "conf": round(conf, 3), "ambiguous": amb,
                             "stretched": any(stretched(t) for t in tokens[i:i + size])})
            i += size
        # An ambiguous word only counts at full weight next to other strong language.
        for h in hits:
            if h["ambiguous"] and not any(o is not h and o["group"] in ("profanity", "rage") and not o["ambiguous"]
                                          and abs(o["i"] - h["i"]) <= 8 for o in hits):
                h["severity"] = 0.5
        return hits


def validate(entries: list) -> list[dict]:
    out = []
    for e in entries:
        phrase = str(e.get("phrase", "")).strip()
        if not words(phrase):
            raise ValueError("Every dictionary entry needs a word or phrase.")
        if e.get("group") not in GROUPS:
            raise ValueError(f"“{phrase}” needs a group from the list.")
        clean = {"phrase": phrase, "group": e["group"], "severity": min(5, max(1, int(e.get("severity", 2)))),
                 "variants": [str(v).strip() for v in e.get("variants", []) if words(str(v))]}
        for k in ("deny", "deny_exact", "deny_next", "ambiguous_forms"):
            if e.get(k):
                clean[k] = [str(v).strip() for v in e[k] if str(v).strip()]
        if e.get("ambiguous"):
            clean["ambiguous"] = True
        if e.get("also") in GROUPS:
            clean["also"] = e["also"]
        out.append(clean)
    return out


def save(path: Path, entries: list) -> list[dict]:
    clean = validate(entries)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"version": 1, "entries": clean}, ensure_ascii=False, indent=1), "utf-8")
    tmp.replace(path)
    return clean
