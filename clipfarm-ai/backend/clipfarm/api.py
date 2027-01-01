from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError

from . import __version__, asr, llm, tagger
from . import lexicon as lx
from .app import App
from .config import APP_ROOT, Settings, models_dir
from .engine import tier
from .learning import LABELS
from .media import NO_WINDOW, MediaError, Source
from .pipeline import score_manual, waveform

DIST = Path(os.environ.get("CLIPFARM_WEB") or APP_ROOT / "frontend" / "dist")
LOCAL = {"127.0.0.1", "localhost", "::1", "testserver"}
LIST = "id,recording_id,start,end,auto_start,auto_end,reaction,score,base_score,category,tags,title,quote,components,reasons,confidence,favorite,status,feedback,edited,export_path,exported_at,manual,created_at"


class PathIn(BaseModel):
    path: str
    title: str = ""


class UrlIn(BaseModel):
    url: str


class ChatIn(BaseModel):
    path: str


class ProcessIn(BaseModel):
    redo_transcript: bool = False


class RemoveIn(BaseModel):
    delete_files: bool = False
    confirm: str = ""


class ClipPatch(BaseModel):
    start: float | None = None
    end: float | None = None
    favorite: bool | None = None
    status: str | None = None
    title: str | None = None


class ClipIn(BaseModel):
    recording_id: int
    start: float
    end: float


class RateIn(BaseModel):
    label: str | None


class ExportIn(BaseModel):
    ids: list[int] = []
    favorites: bool = False
    mode: str | None = None


class RecPatch(BaseModel):
    title: str


class PickIn(BaseModel):
    kind: str


def create(app_state: App | None = None, background: bool = True) -> FastAPI:
    st = app_state or App()

    @asynccontextmanager
    async def life(_):
        if background:
            st.start()
        yield
        st.shutdown()

    api = FastAPI(title="ClipFarm AI", version=__version__, lifespan=life, docs_url=None, redoc_url=None)
    api.state.app = st
    db = st.db

    @api.middleware("http")
    async def only_this_pc(req: Request, nxt):
        # Other websites open in the same browser must not be able to drive this app.
        host = (urlparse("//" + req.headers.get("host", "")).hostname or "").lower()
        origin = req.headers.get("origin")
        if host not in LOCAL or (origin and (urlparse(origin).hostname or "") not in LOCAL):
            return JSONResponse({"detail": "ClipFarm only answers this PC."}, 403)
        r = await nxt(req)
        if req.url.path.startswith("/api") and "cache-control" not in r.headers:
            r.headers["cache-control"] = "no-store"
        return r

    @api.exception_handler(MediaError)
    async def media_error(_, e):
        return JSONResponse({"detail": str(e)}, 400)

    @api.exception_handler(KeyError)
    async def not_found(_, e):
        return JSONResponse({"detail": "That item no longer exists."}, 404)

    def rec(rid: int) -> dict:
        r = db.one("SELECT * FROM recordings WHERE id=?", rid)
        if not r:
            raise KeyError
        return r

    def clip(cid: int) -> dict:
        c = db.one(f"SELECT {LIST} FROM clips WHERE id=?", cid)
        if not c:
            raise KeyError
        return {**c, "tier": tier(c["score"])}

    # -- status ---------------------------------------------------------------------------------
    @api.get("/api/status")
    def status():
        s = st.settings.get()
        job = db.one("SELECT j.*, r.title FROM jobs j JOIN recordings r ON r.id=j.recording_id WHERE j.state IN ('running','waiting') ORDER BY j.id LIMIT 1")
        act = st.recorder.active
        a = None
        if act:
            a = {k: v for k, v in act.items() if k not in ("open_file", "open_since")}
            a["elapsed"] = time.time() - act["started_at"]
            a["markers"] = db.all("SELECT t,strength,label FROM markers WHERE recording_id=? ORDER BY t DESC LIMIT 8", act["id"])
        rp = s.recordings_path()
        import shutil
        p = rp
        while not p.exists() and p != p.parent:
            p = p.parent
        du = shutil.disk_usage(p)
        vod = st.vod and {k: v for k, v in st.vod.items() if k != "cancel"}
        return {"channel": {"name": s.channel, "monitoring": s.monitor_enabled, "auto_record": s.auto_record, **st.recorder.channel}, "recording": a,
                "job": job, "queued": db.one("SELECT COUNT(*) n FROM jobs WHERE state='queued'")["n"], "vod": vod,
                "disk": {"free": du.free, "total": du.total, "min_free": s.min_free_gb * 1e9, "path": str(rp)}, "system": st.system.read()}

    @api.get("/api/engines")
    def engines():
        s = st.settings.get()
        a = asr.resolve(s)
        return {"version": __version__, "speech": {**a, "model": Path(a["model"]).name if a.get("model") else None}, "speech_models": asr.list_models(),
                "language": llm.status(s), "language_models": llm.list_models(), "tagger": tagger.find_model() is not None,
                "can_browse": sys.platform == "win32", "models_dir": str(models_dir())}

    # -- channel and recording ---------------------------------------------------------------------
    @api.post("/api/channel/check")
    def check():
        return st.recorder.check()

    @api.post("/api/recorder/start")
    def rec_start():
        return {"id": st.recorder.start()}

    @api.post("/api/recorder/stop")
    def rec_stop():
        st.recorder.stop()
        return {"ok": True}

    # -- recordings -----------------------------------------------------------------------------------
    @api.get("/api/recordings")
    def recordings():
        rows = db.all("""SELECT r.*, (SELECT COUNT(*) FROM clips c WHERE c.recording_id=r.id AND c.score>=?) clips,
            (SELECT MAX(score) FROM clips c WHERE c.recording_id=r.id) best,
            (SELECT COUNT(*) FROM segments s WHERE s.recording_id=r.id) lines, (SELECT COUNT(*) FROM chat h WHERE h.recording_id=r.id) chat_messages
            FROM recordings r ORDER BY r.created_at DESC""", st.settings.get().hidden_below)
        for r in rows:
            r["job"] = db.one("SELECT * FROM jobs WHERE recording_id=? ORDER BY id DESC LIMIT 1", r["id"])
            r["files"] = [p["path"] for p in db.all("SELECT path FROM parts WHERE recording_id=? ORDER BY idx", r["id"])]
            r["missing"] = any(not os.path.exists(p) for p in r["files"])
            r["owned"] = r["source"] in ("live", "vod")
        return rows

    @api.post("/api/recordings/import")
    def import_(b: PathIn):
        return {"id": st.import_file(b.path, b.title)}

    @api.post("/api/recordings/vod")
    def vod(b: UrlIn):
        st.import_vod(b.url.strip())
        return {"ok": True}

    @api.get("/api/channel/videos")
    def channel_videos():
        from .kick import videos
        return videos(st.settings.get().channel)

    @api.delete("/api/recordings/vod")
    def vod_stop():
        if st.vod and "cancel" in st.vod:
            st.vod["cancel"].set()
        return {"ok": True}

    @api.patch("/api/recordings/{rid}")
    def rename(rid: int, b: RecPatch):
        rec(rid)
        if b.title.strip():
            db.update("recordings", rid, title=b.title.strip()[:200])
        return {"ok": True}

    @api.post("/api/recordings/{rid}/process")
    def process(rid: int, b: ProcessIn):
        if rec(rid)["status"] != "ready":
            raise MediaError("This recording is not ready to process yet.")
        return {"job": st.pipeline.enqueue(rid, b.redo_transcript)}

    @api.post("/api/recordings/{rid}/chat")
    def chat(rid: int, b: ChatIn):
        from .chat import parse_log
        r = rec(rid)
        p = Path(b.path.strip().strip('"'))
        if not p.is_file():
            raise MediaError("No chat file was found at that path.")
        if p.stat().st_size > 300e6:
            raise MediaError("This chat file is larger than 300 MB.")
        ms = parse_log(p.read_text("utf-8", errors="replace"))
        if not ms:
            raise MediaError("No chat messages were recognised. Use JSON, JSON Lines, CSV with a header, or lines like [0:12:05] name: message.")
        has_clock = db.one("SELECT 1 FROM parts WHERE recording_id=? AND wall_start IS NOT NULL", rid)
        if ms[0]["wall"] and not has_clock:   # no recording clock to match against, so align the first message with the start
            t0 = min(m["t"] for m in ms)
            for m in ms:
                m["t"] -= t0
            db.note(rid, "Chat times were lined up so the first message matches the start of the video.")
        (st.work_dir(rid) / "chat.jsonl").write_text("\n".join(json.dumps({"t": m["t"], "user": m["user"], "text": m["text"]}, ensure_ascii=False) for m in ms), "utf-8")
        if r["status"] == "ready":
            st.pipeline.enqueue(rid)
        return {"messages": len(ms)}

    @api.delete("/api/recordings/{rid}")
    def remove(rid: int, b: RemoveIn):
        r = rec(rid)
        if b.delete_files and b.confirm != r["title"]:
            raise MediaError("Type the recording's name exactly to delete its video files.")
        return {"deleted_files": st.remove(rid, b.delete_files)}

    @api.post("/api/jobs/{jid}/stop")
    def job_stop(jid: int):
        st.pipeline.stop_job(jid)
        return {"ok": True}

    # -- clips ---------------------------------------------------------------------------------------------
    @api.get("/api/clips")
    def clips(recording_id: int | None = None):
        q, a = "", []
        if recording_id:
            q, a = "WHERE recording_id=?", [recording_id]
        return [{**c, "tier": tier(c["score"])} for c in db.all(f"SELECT {LIST} FROM clips {q} ORDER BY score DESC", *a)]

    @api.get("/api/clips/{cid}")
    def clip_get(cid: int):
        c = clip(cid)
        r = rec(c["recording_id"])
        a, b = min(c["auto_start"], c["start"]) - st.PAD, max(c["auto_end"], c["end"]) + st.PAD
        a, b = max(0, a), min(r["duration"], b)
        return {**c, "window": {"start": a, "end": b}, "recording": {"id": r["id"], "title": r["title"], "duration": r["duration"]},
                "transcript": db.all("SELECT id,start,end,text,prob FROM segments WHERE recording_id=? AND end>? AND start<? ORDER BY start", r["id"], a, b),
                "chat": db.all("SELECT t,user,text FROM chat WHERE recording_id=? AND t BETWEEN ? AND ? ORDER BY t LIMIT 400", r["id"], c["start"], c["end"] + 10),
                "waveform": waveform(st, r["id"], a, b, 700)}

    @api.post("/api/clips")
    def clip_new(b: ClipIn):
        r = rec(b.recording_id)
        s, e = max(0, b.start), min(r["duration"], b.end)
        if not 3 <= e - s <= 120:
            raise MediaError("A clip must be between 3 and 120 seconds long.")
        c = score_manual(st, r["id"], s, e) or {"score": 0, "category": "unexpected", "tags": [], "title": "קליפ ידני", "quote": "", "components": {}, "average": 0,
                                                "base": 0, "adjustments": [], "reasons": ["Added by hand"], "features": {}, "confidence": 0, "reaction": (s + e) / 2}
        return clip(st.insert_clip(r["id"], Source.load(db, r["id"]), {**c, "start": s, "end": e}, manual=1))

    @api.patch("/api/clips/{cid}")
    def clip_patch(cid: int, b: ClipPatch):
        c = clip(cid)
        up: dict = {}
        if b.start is not None or b.end is not None:
            s = c["start"] if b.start is None else b.start
            e = c["end"] if b.end is None else b.end
            d = rec(c["recording_id"])["duration"]
            s, e = max(0.0, s), min(d, e)
            if not 3 <= e - s <= 120.01:
                raise MediaError("A clip must be between 3 and 120 seconds long.")
            up.update(start=round(s, 2), end=round(e, 2), edited=int(abs(s - c["auto_start"]) > .01 or abs(e - c["auto_end"]) > .01))
        if b.favorite is not None:
            up["favorite"] = int(b.favorite)
        if b.status is not None:
            if b.status not in ("new", "approved", "rejected"):
                raise HTTPException(422, "Unknown status")
            up["status"] = b.status
        if b.title is not None and b.title.strip():
            up["title"] = b.title.strip()[:200]
        db.update("clips", cid, **up)
        return clip(cid)

    @api.post("/api/clips/{cid}/rate")
    def rate(cid: int, b: RateIn):
        c = db.one("SELECT * FROM clips WHERE id=?", cid)
        if not c:
            raise KeyError
        if b.label is not None and b.label not in LABELS:
            raise HTTPException(422, "Unknown rating")
        db.update("clips", cid, feedback=b.label)
        st.prefs.rate(c, b.label)
        return {"clip": clip(cid), "learning": st.prefs.summary()}

    @api.get("/api/clips/{cid}/thumb")
    def thumb(cid: int):
        c = db.one("SELECT thumb FROM clips WHERE id=?", cid)
        if not c or not c["thumb"] or not os.path.exists(c["thumb"]):
            raise HTTPException(404, "No thumbnail")
        return FileResponse(c["thumb"], headers={"cache-control": "max-age=86400"})

    @api.post("/api/clips/{cid}/preview")
    def preview(cid: int):
        f, start = st.preview(cid)
        return {"url": f"/api/preview/{f.name}", "start": start}

    @api.get("/api/preview/{name}")
    def preview_file(name: str):
        f = st.dir / "cache" / Path(name).name
        if f.suffix != ".mp4" or not f.exists():
            raise HTTPException(404, "The preview expired")
        return FileResponse(f, media_type="video/mp4")

    @api.post("/api/export")
    def export(b: ExportIn):
        ids = b.ids or ([r["id"] for r in db.all("SELECT id FROM clips WHERE favorite=1 AND status!='rejected' ORDER BY score DESC")] if b.favorites else [])
        if b.mode not in (None, "copy", "precise"):
            raise HTTPException(422, "Unknown export mode")
        done, failed = [], []
        for i in ids:
            try:
                done.append({"id": i, **st.export(i, b.mode)})
            except (MediaError, KeyError, OSError, subprocess.TimeoutExpired) as e:
                failed.append({"id": i, "error": str(e) if not isinstance(e, KeyError) else "This clip no longer exists."})
        return {"exported": done, "failed": failed, "folder": str(st.settings.get().exports_path())}

    @api.post("/api/open/{what}")
    def open_folder(what: str):
        s = st.settings.get()
        p = {"exports": s.exports_path(), "recordings": s.recordings_path(), "models": models_dir()}.get(what)
        if p is None:
            raise HTTPException(404, "Unknown folder")
        p.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(p)  # noqa: S606
            return {"opened": True, "path": str(p)}
        import shutil
        o = shutil.which("xdg-open") if os.environ.get("DISPLAY") else None
        if o:
            subprocess.Popen([o, str(p)])
        return {"opened": bool(o), "path": str(p)}

    @api.post("/api/pick")
    def pick(b: PickIn):
        """Native Windows file or folder dialog."""
        if sys.platform != "win32":
            raise HTTPException(501, "The file dialog is only available on Windows. Paste the path instead.")
        flt = {"video": "Video|*.mp4;*.mkv;*.mov;*.webm;*.ts;*.flv;*.avi;*.m4v", "chat": "Chat log|*.json;*.jsonl;*.csv;*.txt"}.get(b.kind)
        head = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;Add-Type -AssemblyName System.Windows.Forms;$o=New-Object System.Windows.Forms.Form -Property @{TopMost=$true};"
        ps = head + (f"$d=New-Object System.Windows.Forms.OpenFileDialog;$d.Filter='{flt}';if($d.ShowDialog($o) -eq 'OK'){{$d.FileName}}" if flt else
                     "$d=New-Object System.Windows.Forms.FolderBrowserDialog;if($d.ShowDialog($o) -eq 'OK'){$d.SelectedPath}")
        r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", ps], capture_output=True, creationflags=NO_WINDOW, timeout=600)
        return {"path": r.stdout.decode("utf-8", "replace").strip()}

    # -- settings, dictionary, learning ------------------------------------------------------------------------
    def public(s: Settings) -> dict:
        d = s.model_dump()
        d["kick_client_secret"] = ""
        d["has_kick_secret"] = bool(s.kick_client_secret)
        d["recordings_path"], d["exports_path"] = str(s.recordings_path()), str(s.exports_path())
        return d

    @api.get("/api/settings")
    def settings_get():
        return public(st.settings.get())

    @api.put("/api/settings")
    def settings_put(b: dict):
        if not b.get("kick_client_secret"):   # the page never receives the secret, so an empty value means unchanged
            b.pop("kick_client_secret", None)
        if b.pop("clear_kick_keys", False):
            b.update(kick_client_id="", kick_client_secret="")
        for k in ("recordings_dir", "exports_dir", "watch_dir"):
            if b.get(k):
                p = Path(b[k])
                if not p.is_absolute():
                    raise MediaError("Folders need a full path, for example D:\\ClipFarm.")
                try:
                    p.mkdir(parents=True, exist_ok=True)
                except OSError as e:
                    raise MediaError(f"{p} cannot be used: {e.strerror or e}") from e
        try:
            s = st.settings.update(b)
        except ValidationError as e:
            x = e.errors()[0]
            raise MediaError(f"{'.'.join(map(str, x['loc']))}: {x['msg'].removeprefix('Value error, ')}") from e
        st.recorder.poke()
        return public(s)

    @api.get("/api/lexicon")
    def lex_get():
        return {"entries": lx.Lexicon.load(st.lexicon_path).entries, "groups": lx.GROUPS, "custom": st.lexicon_path.exists()}

    @api.put("/api/lexicon")
    def lex_put(b: dict):
        try:
            return {"entries": lx.save(st.lexicon_path, b.get("entries", []))}
        except (ValueError, AttributeError, TypeError) as e:
            raise MediaError(str(e)) from e

    @api.delete("/api/lexicon")
    def lex_reset():
        st.lexicon_path.unlink(missing_ok=True)
        return lex_get()

    @api.post("/api/lexicon/test")
    def lex_test(b: dict):
        t = lx.words(str(b.get("text", ""))[:2000])
        return {"hits": lx.Lexicon.load(st.lexicon_path).find(t)}

    @api.get("/api/learning")
    def learning():
        return st.prefs.summary()

    @api.delete("/api/learning")
    def learning_reset():
        st.prefs.reset()
        return st.prefs.summary()

    if DIST.is_dir():
        api.mount("/", StaticFiles(directory=DIST, html=True), name="web")
    return api
