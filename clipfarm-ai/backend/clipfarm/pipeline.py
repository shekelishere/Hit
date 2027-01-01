"""Post-stream processing. One recording at a time, one model in memory at a time, resumable after any interruption."""
from __future__ import annotations

import hashlib
import json
import threading
import time
from pathlib import Path

import numpy as np
import psutil

from . import asr, audio, voices
from .chat import ChatSignal, parse_log
from .engine import Engine, manual_features, mark_heat
from .lexicon import Lexicon
from .llm import LLM
from .llm import status as llm_status
from .media import MediaError, Source, pcm_chunks, read_pcm, write_wav

KEEP = "(favorite=1 OR status!='new' OR feedback IS NOT NULL OR edited=1 OR manual=1 OR export_path IS NOT NULL)"


class Pipeline:
    def __init__(self, app):
        self.app, self.db = app, app.db
        self.cancel = threading.Event()
        self.wake = threading.Event()
        self.quit = False
        self.current: int | None = None
        # Work that was running when the program closed goes back in the queue. Finished stages are on disk.
        self.db.run("UPDATE jobs SET state='queued', message='Resuming' WHERE state IN ('running','waiting')")

    def start(self) -> None:
        self.thread = threading.Thread(target=self._loop, daemon=True, name="pipeline")
        self.thread.start()

    def enqueue(self, rid: int, redo_transcript: bool = False) -> int:
        j = self.db.one("SELECT id FROM jobs WHERE recording_id=? AND state IN ('queued','running','waiting')", rid)
        if j:
            return j["id"]
        if redo_transcript:
            for f in self.app.work_dir(rid).glob("asr_*.json"):
                f.unlink()
        now = time.time()
        jid = self.db.insert("jobs", recording_id=rid, state="queued", created_at=now, updated_at=now)
        self.wake.set()
        return jid

    def stop_job(self, jid: int) -> None:
        if self.current == jid:
            self.cancel.set()
        else:
            self.db.run("UPDATE jobs SET state='cancelled', updated_at=? WHERE id=? AND state='queued'", time.time(), jid)

    def shutdown(self) -> None:
        self.quit = True
        self.cancel.set()
        self.wake.set()
        if getattr(self, "thread", None):
            self.thread.join(15)

    # -- queue ------------------------------------------------------------------------------
    def _loop(self) -> None:
        while not self.quit:
            j = self.db.one("SELECT * FROM jobs WHERE state='queued' ORDER BY id LIMIT 1")
            if not j:
                self.wake.wait(5)
                self.wake.clear()
                continue
            self.current = j["id"]
            self.cancel.clear()
            try:
                self._set(state="running", error=None)
                run = Run(self, j["recording_id"])
                try:
                    run.go()
                finally:
                    run.meter.done.set()
                self._set(state="done", stage="done", progress=1, message="")
            except asr.Cancelled:
                self._set(state="queued" if self.quit else "cancelled", message="Resuming" if self.quit else "Stopped. Finished steps are kept.")
            except Exception as e:
                import traceback
                traceback.print_exc()
                self._set(state="failed", error=str(e)[:500] or type(e).__name__)
            finally:
                self.current = None

    def _set(self, **kw) -> None:
        self.db.update("jobs", self.current, updated_at=time.time(), **kw)


class Meter:
    """What processing costs on this PC: seconds per stage, memory of ClipFarm and its engines, graphics card load."""

    def __init__(self, system):
        self.system, self.stage, self.data, self.t0 = system, "", {}, time.time()
        self.done = threading.Event()
        threading.Thread(target=self._watch, daemon=True, name="meter").start()

    def enter(self, stage: str) -> None:
        now = time.time()
        if stage != self.stage:
            if self.stage:
                self.data[self.stage]["seconds"] += now - self.since
            self.data.setdefault(stage, {"seconds": 0.0, "ram": 0, "gpu": [], "vram": 0})
            self.stage, self.since = stage, now

    def _watch(self) -> None:
        me = psutil.Process()
        while not self.done.wait(2):
            ram = 0
            try:
                for p in [me, *me.children(recursive=True)]:
                    try:
                        ram += p.memory_info().rss
                    except psutil.Error:
                        pass
            except psutil.Error:
                pass
            d, g = self.data.get(self.stage), self.system.gpu
            if d:
                d["ram"] = max(d["ram"], ram)
                if g and g.get("percent") is not None:
                    d["gpu"].append(g["percent"])
                    d["vram"] = max(d["vram"], g.get("used") or 0)

    def result(self, duration: float) -> dict:
        self.done.set()
        if self.stage:
            self.data[self.stage]["seconds"] += time.time() - self.since
        total = time.time() - self.t0
        g = [x for d in self.data.values() for x in d["gpu"]]
        return {"seconds": round(total, 1), "speed": round(duration / max(total, 0.1), 2), "ram": max([d["ram"] for d in self.data.values()] or [0]),
                "gpu": round(sum(g) / len(g)) if g else None, "vram": max([d["vram"] for d in self.data.values()] or [0]) or None,
                "stages": {k: {"seconds": round(d["seconds"], 1), "ram": d["ram"], "gpu": round(sum(d["gpu"]) / len(d["gpu"])) if d["gpu"] else None, "vram": d["vram"] or None}
                           for k, d in self.data.items()}}


class Run:
    def __init__(self, pipe: Pipeline, rid: int):
        self.pipe, self.db, self.app, self.rid = pipe, pipe.db, pipe.app, rid
        self.s = self.app.settings.get()
        self.work = self.app.work_dir(rid)
        self.src = Source.load(self.db, rid)
        self.rec = self.db.one("SELECT * FROM recordings WHERE id=?", rid)
        self.meter = Meter(self.app.system)
        self.fresh = False      # did this run analyse or transcribe anything new?

    def step(self, stage: str, frac: float = 0, msg: str = "") -> None:
        if self.pipe.cancel.is_set():
            raise asr.Cancelled()
        self.meter.enter(stage)
        self.pipe._set(state="running", stage=stage, progress=round(min(1, frac), 4), message=msg)

    def breathe(self, stage: str, need_ram: bool = False) -> None:
        """Hold heavy work while a stream is being recorded or memory is short."""
        while not self.pipe.cancel.is_set():
            why = ""
            if self.s.pause_while_recording and self.app.recorder.active and self.app.recorder.active["id"] != self.rid:
                why = "Waiting for the live recording to finish."
            elif need_ram and psutil.virtual_memory().available / 1e9 < self.s.min_free_ram_gb:
                why = f"Waiting for memory: {psutil.virtual_memory().available / 1e9:.1f} GB free, {self.s.min_free_ram_gb:g} GB needed. Close other AI apps to continue."
            if not why:
                return
            self.pipe._set(state="waiting", stage=stage, message=why)
            self.pipe.cancel.wait(4)
            self.s = self.app.settings.get()
        raise asr.Cancelled()

    def stage_done(self, **kw) -> None:
        st = self.db.one("SELECT stages FROM recordings WHERE id=?", self.rid)["stages"]
        self.db.update("recordings", self.rid, stages={**st, **kw})

    def go(self) -> None:
        gone = self.src.missing()
        if gone:
            raise MediaError(f"The video file is missing: {gone[0]}. Put it back or reconnect the drive, then process again.")
        if not (self.rec["info"].get("audio") or [1]):
            raise MediaError("This video has no audio track, so there is nothing to analyse.")
        self.breathe("audio")
        a = self.audio()
        chat = self.chat()
        lex = Lexicon.load(self.app.lexicon_path)
        segs, has_text = self.transcript(a, chat, lex)
        self.voices(a, segs)
        self.step("moments", 0)
        eng = Engine(a, segs, chat, self.s, lex, offline_asr=not has_text)
        cands = eng.candidates()
        self.tag(cands)
        self.face(cands)
        self.language(eng, cands, segs)
        self.step("clips", 0)
        self.save(eng, eng.finish(cands))
        perf = self.meter.result(self.src.duration)
        # A repeat that reuses the saved transcript says nothing about how fast this PC is.
        self.stage_done(clips=time.time(), text=has_text, **({"perf": perf} if self.fresh else {}))

    # -- stages -------------------------------------------------------------------------------------
    def audio(self) -> audio.Analysis:
        tr = self.s.audio_track
        n = len((self.rec["info"].get("audio") or []))
        if n and tr >= n:
            self.db.note(self.rid, f"Audio track {tr + 1} does not exist in this file, so track 1 was used.")
            tr = 0
        self.track = tr
        feats, done = [], 0.0
        for i, p in enumerate(self.src.parts):
            f = self.work / f"audio_{tr}_{i:05d}.npz"
            x = None
            if f.exists():
                try:
                    x = audio.load(f)
                except Exception:
                    f.unlink()
            if x is None:
                self.fresh = True
                x = audio.extract(self._watched(pcm_chunks(p.path, tr)), lambda t, d=done: self.step("audio", (d + t) / self.src.duration))
                audio.save(f, x)
                x = audio.load(f)
            feats.append(x)
            done += p.duration
            self.step("audio", done / self.src.duration)
        self.stage_done(audio=True)
        return audio.Analysis(audio.join(feats, [p.duration for p in self.src.parts]))

    def _watched(self, it):
        for x in it:
            if self.pipe.cancel.is_set():
                raise asr.Cancelled()
            yield x

    def chat(self) -> ChatSignal | None:
        log = self.work / "chat.jsonl"
        if log.exists():
            rows, lost = [], 0
            for m in parse_log(log.read_text("utf-8", errors="replace")):
                t = self.src.wall_to_time(m["t"]) if m["wall"] else m["t"]
                if t is None or not 0 <= t <= self.src.duration + 5:
                    lost += 1
                    continue
                rows.append((self.rid, float(t), m["user"], m["text"]))
            self.db.run("DELETE FROM chat WHERE recording_id=?", self.rid)
            self.db.many("INSERT INTO chat(recording_id,t,user,text) VALUES(?,?,?,?)", rows)
            if lost and lost > len(rows):
                self.db.note(self.rid, f"{lost} chat messages fall outside the video's time range and were ignored.")
        ms = self.db.all("SELECT t,user,text FROM chat WHERE recording_id=? ORDER BY t", self.rid)
        return ChatSignal(ms, self.src.duration) if ms else None

    def smart(self, gpu: bool) -> bool:
        return self.s.asr_scope == "smart" or (self.s.asr_scope == "auto" and not gpu and self.src.duration > 1200)

    def ranges(self, a: audio.Analysis, chat, lex, gpu: bool) -> tuple[list[tuple[float, float]], bool]:
        """Stretches to transcribe, at most ten minutes each, cut at quiet points."""
        smart = self.smart(gpu)
        if smart:
            e = Engine(a, [], chat, self.s, lex, offline_asr=True)
            rs = [(max(0, s - 50), min(a.seconds, x + 25)) for s, x, _ in e.moments()]
        else:
            rs = a.speech_ranges()
        out: list[list[float]] = []
        for s, x in sorted(rs):
            if out and s - out[-1][1] < 10:
                out[-1][1] = max(out[-1][1], x)
            else:
                out.append([s, x])
        final = []
        for s, x in out:
            while x - s > 600:
                c = a.quiet_point(s + 570, s + 540, s + 600)
                final.append((s, c))
                s = c
            if x - s > 0.5:
                final.append((s, x))
        return final, smart

    def transcript(self, a: audio.Analysis, chat, lex) -> tuple[list[dict], bool]:
        r = asr.resolve(self.s)
        if not r["ready"]:
            old = self.db.all("SELECT start,end,text,prob,words FROM segments WHERE recording_id=? ORDER BY start", self.rid)
            if not old:
                self.db.note(self.rid, "No transcript: " + r["reason"])
            return old, bool(old)
        self.step("transcript", 0, f"{Path(r['model']).stem} on the {'graphics card' if r['gpu'] else 'processor'}")
        if self.smart(r["gpu"]):
            self.voices(a, [])
            self.step("transcript", 0)
        rs, smart = self.ranges(a, chat, lex, r["gpu"])
        key = hashlib.sha1(f"{Path(r['model']).name}|{self.s.language}|{self.s.asr_prompt}|{self.track}".encode()).hexdigest()[:8]
        total = sum(b - s for s, b in rs) or 1
        done, segs, t0 = 0.0, [], time.time()
        worked = 0.0
        for s, e in rs:
            f = self.work / f"asr_{key}_{int(s * 100)}_{int(e * 100)}.json"
            if f.exists():
                got = json.loads(f.read_text("utf-8"))
            else:
                self.breathe("transcript", need_ram=True)
                self.fresh = True
                wav = self.work / "asr_input.wav"
                write_wav(wav, read_pcm(self.src, s, e - s, self.work, self.track))

                def prog(p, d=done, n=e - s):
                    v = worked + p * n
                    left = (total - d - p * n) * (time.time() - t0) / v if v > 20 else 0
                    self.pipe._set(state="running", stage="transcript", progress=round((d + p * n) / total, 4),
                                   message=(f"About {max(1, round(left / 60))} min left" if left else "") + (" · around loud moments only" if smart else ""))
                try:
                    got = asr.transcribe(wav, self.s, self.pipe.cancel, prog)
                finally:
                    wav.unlink(missing_ok=True)
                worked += e - s
                tmp = f.with_suffix(".tmp")
                tmp.write_text(json.dumps(got, ensure_ascii=False), "utf-8")
                tmp.replace(f)
            for x in got:
                if x["start"] >= e - s + 0.5:
                    continue
                segs.append({**x, "start": x["start"] + s, "end": min(x["end"], e - s) + s,
                             "words": [{**w, "s": w["s"] + s, "e": w["e"] + s} for w in x["words"]]})
            done += e - s
            self.step("transcript", done / total)
        segs.sort(key=lambda x: x["start"])
        self.db.run("DELETE FROM segments WHERE recording_id=?", self.rid)
        self.db.many("INSERT INTO segments(recording_id,start,end,text,prob,words) VALUES(?,?,?,?,?,?)",
                     [(self.rid, x["start"], x["end"], x["text"], x["prob"], json.dumps(x["words"], ensure_ascii=False)) for x in segs])
        self.stage_done(transcript="partial" if smart else "full", model=Path(r["model"]).name)
        return segs, True

    def voices(self, a: audio.Analysis, segs: list[dict]) -> None:
        """Tell the streamer from everybody else, so a loud microphone is not mistaken for shouting."""
        if not voices.find_model():
            return
        units = voices.units_from_words(segs) if segs else voices.units_from_sound(a)
        key = hashlib.sha1(f"2|{self.track}|{[(round(x, 1), round(y, 1)) for x, y in units]}".encode()).hexdigest()
        f = self.work / "voices.npz"
        if f.exists():
            with np.load(f) as z:
                if str(z["key"]) == key and len(z["who"]) == a.n:
                    a.set_voices(z["who"])
                    return
        self.breathe("voices")
        self.step("voices", 0)
        f.unlink(missing_ok=True)
        try:
            info = voices.label(a, units, lambda s, d: read_pcm(self.src, s, d, self.work, self.track), lambda p: self.step("voices", p))
        except asr.Cancelled:
            raise
        except Exception as e:
            self.db.note(self.rid, f"Voices could not be told apart: {e}")
            return
        if info:
            np.savez_compressed(f, who=a.who, key=key)
            self.stage_done(voices=info["people"])

    def shortlist(self, cands: list[dict], n: int) -> list[dict]:
        return sorted(cands, key=lambda f: -(f["heat0"] + f["karma"] + f["argument"] * .5 + f["excuse_after"] * .3))[:n]

    def tag(self, cands: list[dict]) -> None:
        if not self.s.audio_tagger or not cands:
            return
        from .tagger import Tagger, find_model
        if not find_model():
            return
        try:
            t = Tagger()
        except Exception as e:
            self.db.note(self.rid, f"The sound tagger could not start: {e}")
            return
        todo = self.shortlist(cands, 250)
        for i, f in enumerate(todo):
            self.step("sounds", i / len(todo))
            f["tagger"] = t.tag(read_pcm(self.src, max(0, f["start"] - .5), min(14, f["end"] - f["start"] + 2), self.work, self.track))

    def face(self, cands: list[dict]) -> None:
        if not self.s.facecam_enabled or not cands or not self.rec["info"].get("video"):
            return
        from .facecam import FaceReader
        try:
            fr = FaceReader()
        except Exception as e:
            self.db.note(self.rid, f"Facecam reading is unavailable: {e}")
            return
        self.step("facecam", 0, "Looking for the facecam")
        region = fr.locate(self.src, self.work) if self.s.facecam_auto else self.s.facecam_region
        if not region:
            self.db.note(self.rid, "No facecam was found. Set its position by hand in Settings if the stream has one.")
            return
        todo = self.shortlist(cands, 80)
        for i, f in enumerate(todo):
            self.step("facecam", i / len(todo))
            try:
                f["visible"] = fr.read(self.src, max(0, f["anchor"] - 12), min(self.src.duration, f["anchor"] + 11), f["anchor"], region, self.work)
            except (MediaError, OSError) as e:
                self.db.note(self.rid, f"Facecam reading skipped a moment: {e}")

    def language(self, eng: Engine, cands: list[dict], segs: list[dict]) -> None:
        if self.s.llm_mode == "off" or not cands or not segs:
            return
        st = llm_status(self.s)
        if not st["ready"]:
            self.db.note(self.rid, "Language model skipped: " + st["reason"])
            return
        self.breathe("context", need_ram=self.s.llm_mode == "builtin")
        self.step("context", 0, "Loading the language model")
        ranked = sorted(cands, key=lambda f: -eng.score(f)["score"])[: self.s.llm_max_clips]
        bad = 0
        try:
            with LLM(self.s) as m:
                for i, f in enumerate(ranked):
                    self.step("context", i / len(ranked))
                    try:
                        f["llm"] = m.judge(segs, f)
                        bad = bad + 1 if f["llm"] is None else 0
                    except Exception:
                        bad += 1
                    if bad >= 4:
                        self.db.note(self.rid, "The language model kept giving unusable answers, so the rest was scored without it.")
                        break
        except asr.Cancelled:
            raise
        except Exception as e:
            self.db.note(self.rid, f"Language model skipped: {e}")

    def save(self, eng: Engine, clips: list[dict]) -> None:
        kept = self.db.all(f"SELECT * FROM clips WHERE recording_id=? AND {KEEP}", self.rid)
        old = self.db.all(f"SELECT id,thumb FROM clips WHERE recording_id=? AND NOT {KEEP}", self.rid)
        for o in old:
            if o["thumb"]:
                Path(o["thumb"]).unlink(missing_ok=True)
        self.db.run(f"DELETE FROM clips WHERE recording_id=? AND NOT {KEEP}", self.rid)
        new = 0
        todo = [c for c in clips if c["score"] >= 25]
        for i, c in enumerate(todo):
            self.step("clips", i / len(todo))
            same = next((k for k in kept if min(k["end"], c["end"]) - max(k["start"], c["start"]) > 0.4 * min(k["end"] - k["start"], c["end"] - c["start"])), None)
            if same:  # refresh the score but leave the user's cut and choices alone
                self.app.write_score(same["id"], c)
                continue
            self.app.insert_clip(self.rid, self.src, c)
            new += 1
        self.app.prefs.apply()


def score_manual(app, rid: int, start: float, end: float) -> dict:
    """Score a range picked by hand with the same engine, from the analysis already on disk."""
    s = app.settings.get()
    src = Source.load(app.db, rid)
    work = app.work_dir(rid)
    files = []
    for i in range(len(src.parts)):
        f = next((p for p in (work / f"audio_{s.audio_track}_{i:05d}.npz", work / f"audio_0_{i:05d}.npz") if p.exists()), None)
        if not f:
            return {}
        files.append(f)
    a = audio.Analysis(audio.join([audio.load(f) for f in files], [p.duration for p in src.parts]))
    if (work / "voices.npz").exists():
        with np.load(work / "voices.npz") as z:
            if len(z["who"]) == a.n:
                a.set_voices(z["who"])
    segs = app.db.all("SELECT start,end,text,prob,words FROM segments WHERE recording_id=? ORDER BY start", rid)
    ms = app.db.all("SELECT t,user,text FROM chat WHERE recording_id=? ORDER BY t", rid)
    eng = Engine(a, segs, ChatSignal(ms, src.duration) if ms else None, s, Lexicon.load(app.lexicon_path), offline_asr=not segs)
    f = manual_features(eng, start, end)
    mark_heat([f])
    r = eng.score(f)
    return {**r, "reaction": f["anchor"], "features": f, "quote": f["quote"], "title": eng.title(f, r["category"])}


def waveform(app, rid: int, start: float, end: float, points: int) -> list[float]:
    """Loudness envelope for the editor, read from the analysis files."""
    src = Source.load(app.db, rid)
    s = app.settings.get()
    work = app.work_dir(rid)
    seg = []
    for i, p in enumerate(src.parts):
        if p.end <= start or p.offset >= end:
            continue
        f = next((q for q in (work / f"audio_{s.audio_track}_{i:05d}.npz", work / f"audio_0_{i:05d}.npz") if q.exists()), None)
        if not f:
            return []
        with np.load(f) as z:
            pk = z["peak"].astype(np.float32)
        a, b = max(0, int((start - p.offset) * audio.FPS)), int(min(p.duration, end - p.offset) * audio.FPS)
        v = pk[a:b]
        seg.append(np.pad(v, (0, max(0, b - a - len(v)))))
    if not seg:
        return []
    x = np.concatenate(seg)
    if not len(x):
        return []
    e = np.linspace(0, len(x), points + 1).astype(int)
    return [round(float(x[a:max(a + 1, b)].max()), 3) if a < len(x) else 0 for a, b in zip(e, e[1:])]


def prune(folder: Path, limit: float = 4e9) -> None:
    """Keep the preview cache small. Previews are temporary copies, never originals."""
    fs = sorted(folder.glob("*.mp4"), key=lambda p: p.stat().st_mtime)
    size = sum(f.stat().st_size for f in fs)
    for f in fs[:-3]:
        if size <= limit:
            break
        size -= f.stat().st_size
        f.unlink(missing_ok=True)


