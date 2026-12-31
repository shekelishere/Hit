"""Chat logs: import, live reading, and reaction analysis on the video timeline."""
from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime

import numpy as np

LAUGH = re.compile(r"ח{3,}|(?:ha){2,}|ל+ו+ל+|\bl+o+l+\b|\blma+o+\b|\bkek+w*\b|\bomegalul\b|😂|🤣|💀|😭|מתתי|מתת{2,}י?|אני בוכה|נקרעתי", re.I)
CLIP = re.compile(r"קליפ|גזור|תגזרו|\bclip\b|clip it|clipped", re.I)
SHOCK = re.compile(r"אחי מה|\bwtf\b|\bomg\b|מהה+|לאא+|\?{3,}|😱|😳", re.I)


def _time(v) -> tuple[float, bool] | None:
    """(seconds, is_wall_clock) from numbers, 1:02:03 or ISO dates."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        x = float(v)
    else:
        s = str(v).strip()
        m = re.fullmatch(r"\[?(?:(\d+):)?(\d{1,2}):(\d{2}(?:\.\d+)?)\]?", s)
        if m:
            return int(m[1] or 0) * 3600 + int(m[2]) * 60 + float(m[3]), False
        try:
            x = float(s)
        except ValueError:
            try:
                return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp(), True
            except ValueError:
                return None
    if x > 1e11:
        x /= 1000
    return x, x > 1e9


def parse_log(data: str) -> list[dict]:
    """Accepts JSON arrays, JSON Lines, CSV with a header, or text lines such as "[0:01:05] name: message"."""
    data = data.lstrip("\ufeff").strip()
    rows: list = []
    if data[:1] in "[{" and not re.match(r"\[\d", data):
        try:
            j = json.loads(data)
            rows = j if isinstance(j, list) else next((j[k] for k in ("messages", "comments", "data") if isinstance(j.get(k), list)), [j])
        except json.JSONDecodeError:
            for line in data.splitlines():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    else:
        first = data.splitlines()[0].lower() if data else ""
        if "," in first and any(k in first for k in ("time", "offset", "timestamp", "created")):
            rows = [{(k or "").strip().lower(): v for k, v in r.items()} for r in csv.DictReader(io.StringIO(data))]
        else:
            for line in data.splitlines():
                m = re.match(r"\s*\[?([\d:.]+|\d{4}-[^\]\s]+)\]?\s*(?:<?([^:>]{1,40})[:>])?\s*(.+)", line)
                if m:
                    rows.append({"time": m[1], "user": m[2] or "", "text": m[3]})
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        t = next((x for k in ("time", "t", "offset", "content_offset_seconds", "time_in_seconds", "timestamp", "created_at", "sent_at")
                  if (x := _time(r.get(k)))), None)
        text = next((r[k] for k in ("text", "message", "content", "body", "msg") if isinstance(r.get(k), str)), None)
        user = r.get("user") or r.get("username") or r.get("sender") or r.get("author") or ""
        if isinstance(user, dict):
            user = user.get("username") or user.get("name") or ""
        if t and text and text.strip():
            out.append({"t": t[0], "wall": t[1], "user": str(user)[:60], "text": re.sub(r"\[emote:\d+:([^\]]*)\]", r"\1", text).strip()[:500]})
    return out


class ChatSignal:
    def __init__(self, msgs: list[dict], seconds: float):
        self.msgs = sorted(msgs, key=lambda m: m["t"])
        self.available = len(self.msgs) >= 20
        n = max(1, int(seconds) + 1)
        self.rate = np.zeros(n)
        self.react = np.zeros(n)
        for m in self.msgs:
            i = int(m["t"])
            if 0 <= i < n:
                self.rate[i] += 1
                m["k"] = k = [x for x, r in (("laugh", LAUGH), ("clip", CLIP), ("shock", SHOCK)) if r.search(m["text"])]
                self.react[i] += len(k) > 0
        self.first = self.msgs[0]["t"] if self.msgs else 0
        self.last = self.msgs[-1]["t"] if self.msgs else 0

    def around(self, reaction: float) -> dict | None:
        """Chat answers a few seconds late, so compare 1-16 s after the moment with the preceding two minutes."""
        if not self.available or not self.first - 60 <= reaction <= self.last + 60:
            return None
        a, b = int(reaction + 1), int(reaction + 16)
        now = self.rate[a:b]
        old = self.rate[max(0, a - 135): max(1, a - 5)]
        if not len(now) or not len(old):
            return None
        base = old.mean()
        # Poisson-style surprise, so 6 messages in a dead chat is not treated like 60.
        z = (now.sum() - base * len(now)) / np.sqrt(max(base * len(now), 1.0) + 1)
        near = [m for m in self.msgs if a <= m["t"] < b]
        laugh = sum("laugh" in m.get("k", []) for m in near)
        clip = sum("clip" in m.get("k", []) for m in near)
        shock = sum("shock" in m.get("k", []) for m in near)
        score = np.clip(z / 8, 0, 1) * 55 + np.clip((laugh + shock) / 8, 0, 1) * 30 + np.clip(clip / 3, 0, 1) * 25
        return {"score": float(min(100, score)), "z": round(float(z), 1), "messages": len(near), "laughs": laugh, "clip_calls": clip,
                "times": round(float((now.mean() + 0.02) / (base + 0.02)), 1)}

    def spikes(self) -> list[tuple[float, float]]:
        """Moments when chat erupted, shifted back to when the cause probably happened."""
        if not self.available:
            return []
        out: list[tuple[float, float]] = []
        for t in range(0, len(self.rate) - 10, 2):
            r = self.around(max(0, t - 1))
            if r and r["z"] >= 5 and (r["laughs"] + r["clip_calls"] >= 3 or r["z"] >= 9):
                at = max(0.0, t + float(np.argmax(self.rate[t:t + 15])) - 5)
                if out and at - out[-1][0] < 20:
                    if r["score"] > out[-1][1]:
                        out[-1] = (out[-1][0], r["score"])
                else:
                    out.append((at, r["score"]))
        return out
