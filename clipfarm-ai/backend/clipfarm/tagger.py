"""Optional neural sound tagger (CED-tiny, AudioSet labels) run on candidate moments only, on the CPU."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from .config import models_dir
from .media import SR

GROUPS = {
    "scream": ("Screaming", "Shout", "Yell", "Bellow", "Children shouting", "Battle cry"),
    "laughter": ("Laughter", "Giggle", "Snicker", "Belly laugh", "Chuckle, chortle", "Baby laughter"),
    "speech": ("Speech", "Male speech, man speaking", "Female speech, woman speaking", "Conversation", "Narration, monologue"),
    "music": ("Music", "Musical instrument", "Singing", "Background music", "Theme music", "Video game music"),
    "gunshot": ("Gunshot, gunfire", "Machine gun", "Fusillade", "Artillery fire", "Explosion", "Cap gun"),
    "impact": ("Slam", "Bang", "Thump, thud", "Smash, crash", "Knock", "Breaking"),
    "typing": ("Typing", "Computer keyboard"),
}


def find_model() -> tuple[Path, Path] | None:
    for labels in models_dir().rglob("class_labels_indices.csv"):
        ms = sorted(labels.parent.glob("*.onnx"), key=lambda p: ("int8" not in p.name, p.stat().st_size))
        if ms:
            return ms[0], labels
    return None


class Tagger:
    def __init__(self) -> None:
        import sherpa_onnx as so
        found = find_model()
        if not found:
            raise FileNotFoundError("No sound tagging model is installed.")
        model, labels = found
        self.t = so.AudioTagging(so.AudioTaggingConfig(
            model=so.AudioTaggingModelConfig(ced=str(model), num_threads=2, provider="cpu"), labels=str(labels), top_k=30))

    def tag(self, x: np.ndarray) -> dict[str, float]:
        best = {k: 0.0 for k in GROUPS}
        for i in range(0, max(1, len(x) - SR), 2 * SR):
            w = x[i:i + 4 * SR]
            if len(w) < SR // 2:
                continue
            st = self.t.create_stream()
            st.accept_waveform(SR, w)
            for e in self.t.compute(st):
                for g, names in GROUPS.items():
                    if e.name in names:
                        best[g] = max(best[g], float(e.prob))
        return {k: round(v, 3) for k, v in best.items()}
