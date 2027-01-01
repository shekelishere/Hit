"""Shared state and the operations behind the API."""
from __future__ import annotations

import threading
import time
from pathlib import Path

from . import kick
from .config import SettingsStore, data_dir
from .db import DB
from .learning import Preferences
from .live import LiveMonitor
from .media import MediaError, Source, cut, popen_kw, probe, thumbnail
from .pipeline import Pipeline, prune
from .recorder import Recorder, clean_name, free_gb
from .system import System

VIDEO = {".mp4", ".mkv", ".mov", ".webm", ".ts", ".flv", ".avi", ".m4v"}


class App:
    def __init__(self) -> None:
        d = data_dir()
        self.dir = d
        self.db = DB(d / "clipfarm.db")
        self.settings = SettingsStore()
        self.lexicon_path = d / "lexicon.json"
        self.bad_files: set[str] = set()
        self.prefs = Preferences(self.db)
        self.system = System()
        self.live = LiveMonitor(self)
        self.recorder = Recorder(self)
        self.pipeline = Pipeline(self)
        self.previews: dict[str, threading.Lock] = {}
        self.plock = threading.Lock()
        self.vod: dict | None = None
        self.watch_seen: dict[str, tuple[int, float]] = {}
        self.stop = threading.Event()

    def start(self) -> None:
        self.pipeline.start()
        threading.Thread(target=self.recorder.run_monitor, daemon=True, name="monitor").start()
        threading.Thread(target=self._watch_folder, daemon=True, name="watch-folder").start()

    def shutdown(self) -> None:
        self.stop.set()
        self.recorder.shutdown()
        self.pipeline.shutdown()
        self.system.close()

    def work_dir(self, rid: int) -> Path:
        p = self.dir / "work" / str(rid)
        p.mkdir(parents=True, exist_ok=True)
        return p

    # -- recordings ------------------------------------------------------------------------------
    def import_file(self, path: str, title: str = "", source: str = "import") -> int:
        p = Path(path.strip().strip('"')).expanduser()
        if not p.is_file():
            raise MediaError("No file was found at that path. Check the spelling, or use Browse.")
        p = p.resolve()
        if p.suffix.lower() not in VIDEO:
            raise MediaError(f"{p.suffix or 'This file'} is not a supported video type. Use MP4, MKV, MOV, WebM, TS or FLV.")
        dup = self.db.one("SELECT r.id,r.title FROM parts p JOIN recordings r ON r.id=p.recording_id WHERE p.path=?", str(p))
        if dup:
            raise MediaError(f"This file is already in the library as “{dup['title']}”.")
        info = probe(p)
        if info["duration"] < 3:
            raise MediaError("This file is shorter than three seconds or is damaged.")
        if not info["audio"]:
            raise MediaError("This video has no audio track, so there is nothing to analyse.")
        rid = self.db.insert("recordings", title=title or p.stem, source=source, channel=self.settings.get().channel, created_at=time.time(),
                             started_at=p.stat().st_mtime - info["duration"], status="ready", duration=info["duration"], info=info)
        # No wall-clock start: a copied file's date says nothing about when it was streamed.
        self.db.insert("parts", recording_id=rid, idx=0, path=str(p), duration=info["duration"], wall_start=None)
        if self.settings.get().auto_process:
            self.pipeline.enqueue(rid)
        return rid

    def on_recorded(self, rid: int) -> None:
        r = self.db.one("SELECT status FROM recordings WHERE id=?", rid)
        if r and r["status"] == "ready" and self.settings.get().auto_process:
            self.pipeline.enqueue(rid)

    def _watch_folder(self) -> None:
        """Import videos dropped in the watch folder once they stop growing."""
        while not self.stop.wait(10):
            s = self.settings.get()
            if not s.watch_dir or not Path(s.watch_dir).is_dir():
                continue
            for f in Path(s.watch_dir).iterdir():
                if f.suffix.lower() not in VIDEO or not f.is_file():
                    continue
                k, n = str(f.resolve()), f.stat().st_size
                old = self.watch_seen.get(k)
                if old and old[0] == -1:
                    continue
                if not old or old[0] != n:
                    self.watch_seen[k] = (n, time.time())
                elif time.time() - old[1] > 45:
                    self.watch_seen[k] = (-1, 0)
                    try:
                        self.import_file(k, source="watch")
                    except MediaError:
                        pass

    def import_vod(self, url: str) -> None:
        """Download a public VOD through Streamlink into the recordings folder, then import it."""
        import re
        if not re.match(r"https?://(www\.)?kick\.com/[\w-]+/videos/[\w-]+", url):
            raise MediaError("Paste a Kick video address such as https://kick.com/kimi093/videos/…")
        if self.vod and self.vod["state"] == "running":
            raise MediaError("Another video is already downloading.")
        s = self.settings.get()
        if free_gb(s.recordings_path()) < s.min_free_gb:
            raise MediaError(f"Less than {s.min_free_gb:.0f} GB is free, so the download was not started.")
        self.vod = {"state": "running", "url": url, "bytes": 0, "message": "Connecting"}
        threading.Thread(target=self._vod, args=(url, s), daemon=True, name="vod").start()

    def _vod(self, url: str, s) -> None:
        import subprocess
        v = self.vod
        v["cancel"] = threading.Event()
        out = s.recordings_path() / f"vod_{time.strftime('%Y-%m-%d_%H-%M-%S')}.ts"
        try:
            found = kick.find_video(url)
            media = found["media"]
            pr = kick.probe_stream(media)
            if pr["state"] != "live":
                raise MediaError(pr["message"] or "Kick returned no playable video at this address.")
            out.parent.mkdir(parents=True, exist_ok=True)
            with open(out, "wb") as f:
                p = subprocess.Popen([*kick.record_cmd(media, s.quality), "--stream-segment-threads", "4"], stdout=f, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, **popen_kw())
                errs: list[bytes] = []
                threading.Thread(target=lambda: errs.extend(p.stderr), daemon=True).start()
                v["message"] = "Downloading"
                while p.poll() is None:
                    time.sleep(1)
                    v["bytes"] = out.stat().st_size
                    if v["cancel"].is_set() or self.stop.is_set() or free_gb(out.parent) < s.min_free_gb:
                        p.terminate()
                        p.wait()
                        raise MediaError("Download stopped." if v["cancel"].is_set() else "Download stopped: the disk is almost full.")
            if p.returncode or out.stat().st_size == 0:
                raise MediaError(kick.explain(b" ".join(errs[-3:]).decode("utf-8", "replace"))[1] or "The download failed.")
            v.update(state="done", recording=self.import_file(str(out), found["title"] or out.stem, "vod"), message="")
        except Exception as e:
            if out.exists() and out.stat().st_size == 0:
                out.unlink()
            elif out.exists():
                e = MediaError(f"{e} The part already downloaded is kept at {out}.")
            v.update(state="failed", message=str(e))

    def owned_files(self, rid: int) -> list[Path]:
        """Files ClipFarm itself recorded or downloaded. Imported originals are never listed here."""
        r = self.db.one("SELECT source FROM recordings WHERE id=?", rid)
        if not r or r["source"] not in ("live", "vod"):
            return []
        return [Path(p["path"]) for p in self.db.all("SELECT path FROM parts WHERE recording_id=?", rid)]

    def remove(self, rid: int, delete_files: bool) -> int:
        import shutil
        r = self.db.one("SELECT * FROM recordings WHERE id=?", rid)
        if not r:
            raise KeyError
        if self.recorder.active and self.recorder.active["id"] == rid:
            raise MediaError("Stop the recording before removing it.")
        if self.db.one("SELECT id FROM jobs WHERE recording_id=? AND state IN ('running','waiting')", rid):
            raise MediaError("Stop processing before removing this recording.")
        files = self.owned_files(rid) if delete_files else []
        n = 0
        for f in files:
            if f.exists():
                f.unlink()
                n += 1
        for d in {f.parent for f in files}:
            if d != self.settings.get().recordings_path() and d.is_dir() and not any(d.iterdir()):
                d.rmdir()
        self.db.run("UPDATE feedback SET clip_id=NULL WHERE clip_id IN (SELECT id FROM clips WHERE recording_id=?)", rid)
        self.db.run("DELETE FROM recordings WHERE id=?", rid)
        shutil.rmtree(self.dir / "work" / str(rid), ignore_errors=True)
        return n

    # -- clips --------------------------------------------------------------------------------------------
    def insert_clip(self, rid: int, src: Source, c: dict, **extra) -> int:
        cid = self.db.insert("clips", recording_id=rid, start=c["start"], end=c["end"], auto_start=c["start"], auto_end=c["end"], reaction=c["reaction"],
                             score=c["score"], base_score=c["score"], category=c["category"], tags=c["tags"], title=c["title"], quote=c["quote"],
                             components=self.breakdown(c), reasons=c["reasons"], features=c["features"], confidence=c["confidence"], created_at=time.time(), **extra)
        th = self.work_dir(rid) / f"thumb_{cid}.jpg"
        if thumbnail(src, c["reaction"] + 0.6, th):
            self.db.update("clips", cid, thumb=str(th))
        return cid

    @staticmethod
    def breakdown(c: dict) -> dict:
        return {"signals": c["components"], "average": c["average"], "base": c["base"], "adjustments": c["adjustments"]}

    def write_score(self, cid: int, c: dict) -> None:
        self.db.update("clips", cid, score=c["score"], base_score=c["score"], category=c["category"], tags=c["tags"], components=self.breakdown(c),
                       reasons=c["reasons"], features=c["features"], confidence=c["confidence"], reaction=c["reaction"])

    PAD = 30.0

    def preview(self, cid: int) -> tuple[Path, float]:
        """A temporary browser-playable copy of the clip plus 30 s on each side for trimming. Returns (file, its start time)."""
        import json
        c = self.db.one("SELECT * FROM clips WHERE id=?", cid)
        if not c:
            raise KeyError
        src = Source.load(self.db, c["recording_id"])
        # Fixed around the automatic cut, so dragging the handles does not trigger a new render.
        a0, b0 = min(c["auto_start"], c["start"]), max(c["auto_end"], c["end"])
        a, b = max(0, a0 - self.PAD), min(src.duration, b0 + self.PAD)
        folder = self.dir / "cache"
        folder.mkdir(exist_ok=True)
        out = folder / f"{c['recording_id']}_{int(a * 100)}_{int(b * 100)}.mp4"
        meta = out.with_suffix(".json")
        with self.plock:
            lock = self.previews.setdefault(out.name, threading.Lock())
        with lock:
            if not out.exists() or not meta.exists():
                r = cut(src, a, b, out, folder, "copy", preview=True)
                meta.write_text(json.dumps({"start": r["start"]}))
                prune(folder)
            return out, json.loads(meta.read_text())["start"]

    def export(self, cid: int, mode: str | None = None) -> dict:
        c = self.db.one("SELECT c.*, r.title rtitle, r.started_at FROM clips c JOIN recordings r ON r.id=c.recording_id WHERE c.id=?", cid)
        if not c:
            raise KeyError
        s = self.settings.get()
        out = s.exports_path()
        out.mkdir(parents=True, exist_ok=True)
        if free_gb(out) < 1:
            raise MediaError("Less than 1 GB is free on the export drive.")
        src = Source.load(self.db, c["recording_id"])
        if src.missing():
            raise MediaError(f"The original video is missing: {src.missing()[0]}")
        hh = f"{int(c['start']) // 3600:02d}-{int(c['start']) % 3600 // 60:02d}-{int(c['start']) % 60:02d}"
        stem = f"{round(c['score']):03d}_{c['category']}_{hh}_{clean_name(c['title'] or '')}".strip("_ ")
        f = out / f"{stem}.mp4"
        k = 2
        while f.exists() and str(f) != c["export_path"]:
            f = out / f"{stem} ({k}).mp4"
            k += 1
        r = cut(src, c["start"], c["end"], f, self.dir / "cache" if (self.dir / "cache").exists() else self.dir, mode or s.export_mode)
        self.db.update("clips", cid, export_path=str(f), exported_at=time.time())
        return {**r, "lead_in": round(c["start"] - r["start"], 2)}
