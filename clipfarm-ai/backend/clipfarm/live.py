"""Live mode: as each segment file closes, analyse its audio and mark loud reactions. The only model used is the
small voice model, which keeps a loud microphone from being marked as shouting."""
from __future__ import annotations

import queue
import threading

from . import audio, voices
from .media import Source, pcm_chunks, read_pcm


class LiveMonitor:
    def __init__(self, app):
        self.app = app
        self.q: queue.Queue = queue.Queue()
        self.prev: tuple[int, dict, float] | None = None
        threading.Thread(target=self._run, daemon=True, name="live-monitor").start()

    def push(self, rid: int, idx: int) -> None:
        self.q.put((rid, idx))

    def flush(self) -> None:
        """Wait until every finished segment has been analysed."""
        self.q.join()

    def _run(self) -> None:
        while True:
            rid, idx = self.q.get()
            try:
                self._one(rid, idx)
            except Exception as e:
                self.app.db.note(rid, f"Live audio check skipped part {idx + 1}: {e}")
            finally:
                self.q.task_done()

    def _one(self, rid: int, idx: int) -> None:
        db = self.app.db
        rows = db.all("SELECT * FROM parts WHERE recording_id=? AND idx<=? ORDER BY idx", rid, idx)
        if not rows or rows[-1]["idx"] != idx:
            return
        track = self.app.settings.get().audio_track
        out = self.app.work_dir(rid) / f"audio_{track}_{idx:05d}.npz"
        if out.exists():
            return
        f = audio.extract(pcm_chunks(rows[-1]["path"], track, 30))
        audio.save(out, f)
        # The previous segment supplies the baseline for this one.
        d = rows[-1]["duration"]
        if self.prev and self.prev[0] == rid:
            j, skip = audio.join([self.prev[1], f], [self.prev[2], d]), self.prev[2]
        else:
            j, skip = audio.join([f], [d]), 0.0
        self.prev = (rid, f, d)
        off = sum(r["duration"] for r in rows[:-1]) - skip
        a = audio.Analysis(j)
        if voices.find_model():
            try:
                src = Source.load(db, rid)
                voices.label(a, voices.units_from_sound(a), lambda s, n: read_pcm(src, off + s, n, self.app.work_dir(rid), track))
            except Exception as e:
                db.note(rid, f"Live check could not tell voices apart: {e}")
        last = -99.0
        for e in a.events:
            if e["start"] < skip or e["type"] not in ("scream", "repeated_shouting", "laughter") or e["strength"] * e["confidence"] < 0.3:
                continue
            if e["start"] - last < 15:
                continue
            last = e["start"]
            db.insert("markers", recording_id=rid, t=off + e["start"], strength=e["strength"],
                      label={"scream": "Shouting", "repeated_shouting": "Repeated shouting", "laughter": "Possible laughter"}[e["type"]])
