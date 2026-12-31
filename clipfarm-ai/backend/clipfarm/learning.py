"""Learns which moments you like from your ratings. A small ridge regression kept on this PC."""
from __future__ import annotations

import time

import numpy as np

LABELS = {"perfect": 1.0, "funny": 0.8, "usable": 0.35, "boring": -0.7, "false_positive": -1.0, "duplicate": None}
NAMES = {
    "scream_final": "screaming", "laugh_final": "laughter", "swear": "swearing", "karma": "instant karma", "argument": "arguments",
    "fail": "fails", "hype": "impressive plays", "excuse_after": "excuses", "contrast": "calm-to-loud switches", "silence": "silence before an outburst",
    "rage_words": "quitting threats", "interruption": "interruptions", "sarcasm": "sarcasm", "chat": "chat reactions", "buildup": "long build-up", "gun": "gunfire"}
MAX_SHIFT = 15.0


def vector(f: dict) -> np.ndarray:
    v = dict(f)
    v["swear"] = min(1.0, (f.get("curse_weight") or 0) / 10)
    v["chat"] = ((f.get("chat") or {}).get("score") or 0) / 100
    return np.array([float(np.clip(v.get(k) or 0, 0, 1)) for k in NAMES])


class Preferences:
    def __init__(self, db):
        self.db = db
        self.refresh()

    def refresh(self) -> None:
        rows = [r for r in self.db.all("SELECT * FROM feedback ORDER BY id") if LABELS.get(r["label"]) is not None]
        self.n = len(rows)
        self.w = np.zeros(len(NAMES))
        self.mean = np.zeros(len(NAMES))
        self.bias = 0.0
        if self.n < 3:
            return
        X = np.stack([vector(r["features"]) for r in rows])
        y = np.array([LABELS[r["label"]] for r in rows])
        self.mean = X.mean(0)
        # Pull the overall level toward zero, so a few harsh ratings do not lower every clip.
        self.bias = float(y.sum() / (self.n + 10))
        Z = X - self.mean
        self.w = np.linalg.solve(Z.T @ Z + 1.5 * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))

    def shift(self, f: dict) -> float:
        """Points to add to the base score, limited to ±15 and small until there are enough ratings."""
        if self.n < 3:
            return 0.0
        trust = self.n / (self.n + 8)
        return round(float(MAX_SHIFT * trust * np.tanh((vector(f) - self.mean) @ self.w + 0.3 * self.bias)), 1)

    def rate(self, clip: dict, label: str | None) -> None:
        self.db.run("DELETE FROM feedback WHERE clip_id=?", clip["id"])
        if label:
            self.db.insert("feedback", clip_id=clip["id"], label=label, features=clip["features"], created_at=time.time())
        self.refresh()
        self.apply()

    def apply(self) -> None:
        rows = self.db.all("SELECT id,base_score,features FROM clips")
        self.db.many("UPDATE clips SET score=? WHERE id=?", [(float(np.clip(r["base_score"] + self.shift(r["features"]), 0, 100)), r["id"]) for r in rows])

    def reset(self) -> None:
        self.db.run("DELETE FROM feedback")
        self.db.run("UPDATE clips SET feedback=NULL")
        self.refresh()
        self.apply()

    def summary(self) -> dict:
        names = list(NAMES.values())
        order = np.argsort(-np.abs(self.w))
        counts = {r["label"]: r["n"] for r in self.db.all("SELECT label, COUNT(*) n FROM feedback GROUP BY label")}
        return {"ratings": self.n, "active": self.n >= 3, "counts": counts, "max_shift": MAX_SHIFT,
                "likes": [names[i] for i in order if self.w[i] > 0.08][:4], "dislikes": [names[i] for i in order if self.w[i] < -0.08][:4]}
