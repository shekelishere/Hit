"""Word-by-word highlighted captions and the .srt export."""
from __future__ import annotations

import re
import threading

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import config

FONT = config.FONTS / "Anton-Regular.ttf"


def group_words(words: list[dict], max_words: int = 4, max_chars: int = 18) -> list[dict]:
    """Short caption cards that break where the sentence breathes."""
    groups, cur = [], []
    for i, w in enumerate(words):
        cur.append(w)
        text = " ".join(x["w"] for x in cur)
        nxt = words[i + 1] if i + 1 < len(words) else None
        if (nxt is None or re.search(r"[.!?,;:][\"')]*$", w["w"]) or len(cur) >= max_words
                or len(text) + 1 + len(nxt["w"]) > max_chars or nxt["s"] - w["e"] > 0.45):
            groups.append(cur)
            cur = []
    out = []
    for i, g in enumerate(groups):
        end = g[-1]["e"] + 0.35
        if i + 1 < len(groups):
            end = min(end, groups[i + 1][0]["s"])
        out.append({"s": g[0]["s"], "e": end, "words": g})
    return out


def display(word: str) -> str:
    return re.sub(r'^["\'(]+|["\')]+$', "", word.replace('."', ".").replace(',"', ",")).rstrip(",;:").upper()


def srt(words: list[dict]) -> str:
    def ts(t):
        ms = round(t * 1000)
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    return "\n".join(f"{i}\n{ts(g['s'])} --> {ts(g['e'])}\n{' '.join(w['w'] for w in g['words'])}\n"
                     for i, g in enumerate(group_words(words, 7, 42), 1))


class Captions:
    def __init__(self, words: list[dict], color: str, size: int, position: float):
        self.groups = group_words(words)
        rgb = tuple(int(color.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
        self.color, self.size, self.position = rgb, size, position
        self.cache: dict[tuple[int, int], tuple[np.ndarray, np.ndarray]] = {}
        self.lock = threading.Lock()

    def _card(self, gi: int, active: int):
        key = (gi, active)
        with self.lock:
            if key in self.cache:
                return self.cache[key]
        words = [display(w["w"]) for w in self.groups[gi]["words"]]
        size, limit = self.size, config.WIDTH - 150
        probe = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        while True:
            font = ImageFont.truetype(str(FONT), size)
            gap = size * 0.26
            widths = [probe.textlength(w, font=font) for w in words]
            lines, line, x = [], [], 0.0
            for i, w in enumerate(widths):
                if line and x + gap + w > limit:
                    lines.append((line, x))
                    line, x = [], 0.0
                line.append(i)
                x += w + (gap if len(line) > 1 else 0)
            lines.append((line, x))
            if max(x for _, x in lines) <= limit or size < 40:
                break
            size -= 6
        lh, pad = int(size * 1.3), int(size * 0.5)
        W, H = config.WIDTH, lh * len(lines) + pad * 2
        text = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        glow = Image.new("L", (W, H), 0)
        d, g = ImageDraw.Draw(text), ImageDraw.Draw(glow)
        stroke = max(4, size // 13)
        for li, (idx, total) in enumerate(lines):
            x, y = (W - total) / 2, pad + li * lh + lh / 2
            for i in idx:
                fill = self.color if i == active else (255, 255, 255)
                g.text((x, y + 4), words[i], font=font, fill=210, anchor="lm", stroke_width=stroke + 4, stroke_fill=210)
                d.text((x, y), words[i], font=font, fill=(*fill, 255), anchor="lm", stroke_width=stroke, stroke_fill=(6, 6, 8, 255))
                x += widths[i] + gap
        t = np.asarray(text).astype(np.float32)
        shadow = cv2.GaussianBlur(np.asarray(glow).astype(np.float32) / 255, (0, 0), size / 9) * 0.75
        a = t[..., 3] / 255
        alpha = a + shadow * (1 - a)
        bgr = t[..., 2::-1] * a[..., None]  # shadow is black, so only the text adds light
        card = (bgr, 1 - alpha[..., None])
        with self.lock:
            self.cache[key] = card
            if len(self.cache) > 48:
                self.cache.pop(next(iter(self.cache)))
        return card

    def draw(self, frame: np.ndarray, t: float) -> None:
        for gi, g in enumerate(self.groups):
            if g["s"] - 0.04 <= t < g["e"]:
                active = max((i for i, w in enumerate(g["words"]) if t >= w["s"] - 0.04), default=0)
                add, keep = self._card(gi, active)
                age = (t - g["s"] + 0.04) / 0.12
                if age < 1:  # quick pop as a new card lands
                    k = 0.86 + 0.14 * (1 - (1 - age) ** 2)
                    h, w = add.shape[:2]
                    m = np.float32([[k, 0, w * (1 - k) / 2], [0, k, h * (1 - k) / 2]])
                    add = cv2.warpAffine(add, m, (w, h))
                    keep = cv2.warpAffine(keep, m, (w, h), borderValue=1.0)[..., None]
                y = int(config.HEIGHT * self.position - add.shape[0] / 2)
                y = max(0, min(config.HEIGHT - add.shape[0], y))
                roi = frame[y:y + add.shape[0]]
                roi[:] = np.clip(roi * keep + add, 0, 255).astype(np.uint8)
                return
