"""HTTP API, live events and the web app."""
from __future__ import annotations

import asyncio
import io
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

import segno
import uvicorn
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from . import __version__, auth, config, db, engines, images, models, pipeline, push, script, sound, stage, story, tailscale, tts

User = Annotated[dict, Depends(auth.require_user)]
Local = Annotated[dict, Depends(auth.require_local)]


# --- worker supervision and live events ---
class Hub:
    """Watches the job table and fans changes out to every open app."""

    def __init__(self):
        self.listeners: set[asyncio.Queue] = set()
        self.worker: subprocess.Popen | None = None

    def start_worker(self) -> None:
        self.worker = subprocess.Popen([sys.executable, "-m", "towntales.worker", "--parent", str(os.getpid())], cwd=config.ROOT,
                                       stdin=subprocess.DEVNULL, **config.popen_flags())

    def send(self, event: dict) -> None:
        for q in list(self.listeners):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:  # a sleeping phone; it reloads everything when it returns
                self.listeners.discard(q)

    async def watch(self) -> None:
        since = time.time()
        while True:
            await asyncio.sleep(0.35)
            try:
                if os.environ.get("TOWNTALES_NO_WORKER") != "1" and (self.worker is None or self.worker.poll() is not None):
                    if self.worker is not None:
                        logging.error("worker stopped with code %s, restarting", self.worker.returncode)
                        await asyncio.sleep(1.5)
                    self.start_worker()
                for job in await asyncio.to_thread(db.jobs_since, since):
                    since = max(since, job["updated"])
                    self.send({"type": "job", "job": job})
                    if job["status"] in ("done", "failed") and not job["notified"]:
                        await asyncio.to_thread(self.notify, job)
            except Exception:
                logging.exception("event loop")

    def notify(self, job: dict) -> None:
        with db.connect() as c:  # does not touch "updated", so it cannot loop
            c.execute("UPDATE jobs SET notified=1 WHERE id=?", (job["id"],))
        if job["type"] == "models":
            title, body, url = "Downloads", "All models are ready." if job["status"] == "done" else job["error"], "/settings"
        else:
            p = db.get_project(job["project_id"])
            if not p or job["params"].get("target") == "scene":
                return
            done = {"video": "Your video is ready to watch.", "story": "The story is ready to review.", "images": "The pictures are ready."}
            title = p["title"] or "TownTales AI"
            body = done.get(job["params"].get("target", "video"), "Done.") if job["status"] == "done" else f"Stopped: {job['error']}"
            url = f"/project/{p['id']}"
        asyncio.run_coroutine_threadsafe(asyncio.to_thread(push.send, title, body, url), self.loop)


hub = Hub()


@asynccontextmanager
async def lifespan(_: FastAPI):
    hub.loop = asyncio.get_running_loop()
    task = asyncio.create_task(hub.watch())
    yield
    task.cancel()
    # The worker watches this process and ends itself and its engines when it is gone.


app = FastAPI(title="TownTales AI", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def headers(request: Request, call_next):
    r = await call_next(request)
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' blob: data:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
                                            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
    return r


# --- pairing ---
class Claim(BaseModel):
    code: str = Field(max_length=40)
    name: str = Field("Phone", max_length=80)


@app.get("/api/session")
def session(request: Request):
    auth.check_origin(request)
    local = auth.is_local(request)
    d = None if local else auth.device_for(request)
    return {"paired": local or bool(d), "local": local, "device": d and d["name"], "version": __version__}


@app.post("/api/pair/start")
def pair_start(_: Local):
    st = tailscale.status()
    p = auth.start_pairing()
    url = f"{st['url']}/pair#{p['code']}" if st["state"] == "on" else None
    svg = None
    if url:
        buf = io.BytesIO()
        segno.make(url, error="m").save(buf, kind="svg", scale=8, border=3, dark="#000", light="#fff", xmldecl=False, svgns=True)
        svg = buf.getvalue().decode()
    return {**p, "url": url, "address": st["url"], "qr": svg, "tailscale": st}


@app.post("/api/pair/claim")
def pair_claim(body: Claim, request: Request, response: Response):
    auth.check_origin(request)
    token = auth.claim(body.code, body.name)
    secure = request.headers.get("x-forwarded-proto") == "https" or request.url.scheme == "https"
    response.set_cookie(auth.COOKIE, token, max_age=400 * 86400, httponly=True, secure=secure, samesite="strict", path="/")
    hub.send({"type": "devices"})
    return {"paired": True}


@app.post("/api/unpair")
def unpair(user: User, response: Response):
    if not user["local"]:
        auth.revoke(user["id"])
    response.delete_cookie(auth.COOKIE, path="/")
    return {"ok": True}


@app.get("/api/devices")
def devices(user: User):
    return {"devices": auth.devices(), "current": user["id"]}


@app.delete("/api/devices/{did}")
def device_delete(did: str, _: Local):
    auth.revoke(did)
    return {"ok": True}


# --- projects ---
Seconds = Annotated[int, Field(ge=30, le=120)]


class Options(BaseModel):
    model_config = {"extra": "forbid"}
    voice: Literal[tuple(tts.VOICES)] | None = None
    voice_speed: float | None = Field(None, ge=0.7, le=1.3)
    voice_pitch: float | None = Field(None, ge=-4, le=2)
    target_seconds: Seconds | None = None
    image_quality: Literal["draft", "standard", "high"] | None = None
    image_style: Literal[("stage", *images.STYLES)] | None = None
    tone: Literal[tuple(script.TONES)] | None = None
    music_mood: Literal["auto", "playful", "dread", "sorrow", "ritual", "static"] | None = None
    music_file: str | None = Field(None, max_length=200)
    music_volume: float | None = Field(None, ge=0, le=1)
    sfx_volume: float | None = Field(None, ge=0, le=1)
    subtitles: bool | None = None
    subtitle_color: str | None = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    subtitle_size: int | None = Field(None, ge=56, le=140)
    subtitle_position: float | None = Field(None, ge=0.2, le=0.85)
    fog: float | None = Field(None, ge=0, le=1)
    grain: float | None = Field(None, ge=0, le=1)
    motion: float | None = Field(None, ge=0, le=1.5)
    encoder: Literal["auto", "amf", "x264"] | None = None
    video_quality: Literal["draft", "high", "max"] | None = None

    def given(self) -> dict:
        return {k: getattr(self, k) for k in self.model_fields_set if getattr(self, k) is not None or k == "music_file"}


class Settings(Options):
    story_model: Literal[tuple(models.STORY_MODELS)] | None = None
    review_story: bool | None = None


class Create(BaseModel):
    topic: str = Field("", max_length=400)
    text: str = Field("", max_length=3000)
    title: str = Field("", max_length=120)
    options: Options = Options()
    review: bool | None = None


class Batch(BaseModel):
    topics: list[Annotated[str, Field(max_length=400)]] = Field(default=[], max_length=50)
    count: int = Field(1, ge=1, le=50)
    options: Options = Options()


Hex = Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")]


class Avatar(BaseModel):
    model_config = {"extra": "forbid"}
    skin: Hex
    hair: Literal[tuple(script.HAIR)]
    hair_color: Hex
    top: Hex
    pattern: Literal[tuple(script.PATTERNS)]
    pattern_color: Hex
    bottom: Literal[tuple(script.BOTTOMS)]
    bottom_color: Hex
    extra: list[Literal[(*script.EXTRAS, "lashes")]] = Field(max_length=6)
    build: Literal[("child", "teen", "adult", "tall", "round", "old")]


class Act(BaseModel):
    model_config = {"extra": "forbid"}
    id: str = Field(max_length=60)
    action: Literal[tuple(script.ACTIONS)]
    emotion: Literal[tuple(script.EMOTIONS)]
    hold: Literal[tuple(script.PROPS)] = "none"


class Shot(BaseModel):
    """What the animated stage shows for one scene."""
    model_config = {"extra": "forbid"}
    speaker: str = Field(max_length=60)
    place: Literal[tuple(script.PLACES)]
    time: Literal[tuple(script.TIMES)]
    weather: Literal[tuple(script.WEATHER)]
    crowd: bool = False
    party: bool = False
    cast: list[Act] = Field(max_length=3)
    feature: Literal[tuple(script.FEATURES)]
    feature_text: str = Field("", max_length=40)
    hold_text: str = Field("", max_length=40)
    effect: Literal[tuple(script.EFFECTS)]
    label: str = Field("", max_length=24)


class Person(BaseModel):
    id: str = Field(max_length=60, min_length=1)
    look: str = Field("", max_length=500)
    seed: int = 0
    kind: Literal[tuple(script.KINDS)] | None = None
    avatar: Avatar | None = None
    color: str | None = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")


class Bible(BaseModel):
    people: list[Person] = Field(max_length=8)
    setting: str = Field("", max_length=600)
    palette: str = Field("", max_length=300)
    mood: Literal[tuple(script.MOODS)]
    turn: str | None = Field(None, max_length=12)
    seed: int = 0


class Scene(BaseModel):
    id: str = Field(pattern=r"^[a-f0-9]{12}$")
    text: str = Field(max_length=500)
    visual: str = Field(max_length=800)
    people: list[Annotated[str, Field(max_length=60)]] = Field(max_length=3)
    shows_town: bool = True
    camera: Literal[tuple(dict.fromkeys((*story.CAMERAS, *script.CAMERAS)))]
    atmosphere: Literal[tuple(story.ATMOSPHERES)]
    sfx: Literal[tuple(dict.fromkeys((*story.SFX, *script.SOUNDS)))]
    seed: int = 0
    shot: Shot | None = None


class Edit(BaseModel):
    rev: int
    title: str | None = Field(None, max_length=120, min_length=1)
    bible: Bible | None = None
    scenes: list[Scene] | None = Field(None, min_length=1, max_length=60)
    options: Options | None = None


class Generate(BaseModel):
    target: Literal["story", "images", "video"] = "video"
    rewrite: bool = False
    text: str = Field("", max_length=3000)


def project_or_404(pid: str) -> dict:
    p = db.get_project(pid) if re.fullmatch(r"[a-f0-9]{12}", pid) else None
    if not p:
        raise HTTPException(404, "This project does not exist any more.")
    return p


def view(pid: str) -> dict:
    return {**pipeline.public_view(project_or_404(pid)), "job": db.active_job(pid)}


def need_models(style: str | None = None) -> None:
    now = db.get_settings()
    stills = (style or now["image_style"]) != "stage"
    gone = [f.label for f in models.missing(now["story_model"], stills)] + [n for n in engines.needed(stills) if not engines.find(n)]
    if gone and stills and now["image_style"] == "stage":
        raise HTTPException(409, "Still pictures need the picture model, about 5 GB. In Settings, set Picture style to a still style, then choose Download models.")
    if gone:
        raise HTTPException(409, "Some downloads are missing. Open Settings and choose Download models first.")


def check_text(text: str, seconds: int = 60) -> None:
    if not text.strip():
        return
    clean = story.clean(text)
    if not clean.lower().startswith(story.OPENING):
        raise HTTPException(422, 'Every story opens with "In this town". Start your text with those words.')
    n = story.word_count(clean)
    if n < 45:
        raise HTTPException(422, f"Your story is {n} words. It takes at least 45 to fill 30 seconds.")
    most = max(165, round(seconds * 2.75))
    if n > most:
        raise HTTPException(422, f"Your story is {n} words. Keep it under {most} so it fits in {seconds} seconds, or pick a longer length.")


def check_disk() -> None:
    if shutil.disk_usage(config.DATA).free < 1_500_000_000:
        raise HTTPException(507, "The PC has less than 1.5 GB of free disk space. Delete some files, then try again.")


@app.get("/api/projects")
def projects(_: User):
    active = {j["project_id"]: j for j in db.list_jobs(200) if j["status"] in db.ACTIVE}
    out = []
    for p in db.list_projects():
        v = pipeline.public_view(p)
        out.append({k: v.get(k) for k in ("id", "title", "topic", "premise", "created", "updated", "video", "seconds", "words")}
                   | {"scene_count": len(v["scenes"]), "cover": next((s["id"] for s in v["scenes"] if s.get("image")), None),
                      "job": active.get(p["id"])})
    return out


@app.post("/api/projects")
def project_create(body: Create, _: User):
    picked = {**db.get_settings(), **body.options.given()}
    need_models(picked["image_style"])
    check_disk()
    check_text(body.text, picked["target_seconds"])
    pid = db.create_project(pipeline.new_doc(body.topic, body.text, body.title, body.options.given()))
    review = db.get_settings()["review_story"] if body.review is None else body.review
    db.create_job("generate", pid, {"target": "story" if review else "video"})
    return view(pid)


@app.post("/api/batch")
def batch(body: Batch, _: User):
    need_models(body.options.image_style)
    check_disk()
    topics = [t for t in (t.strip() for t in body.topics) if t] or [""] * body.count
    ids = []
    for t in topics:
        pid = db.create_project(pipeline.new_doc(t, options=body.options.given()))
        db.create_job("generate", pid, {"target": "video"})
        ids.append(pid)
    return {"ids": ids}


@app.get("/api/projects/{pid}")
def project_get(pid: str, _: User):
    return view(pid)


def not_busy(pid: str) -> None:
    if db.active_job(pid):
        raise HTTPException(409, "This project is being generated. Stop the job or wait for it to finish.")


@app.patch("/api/projects/{pid}")
def project_edit(pid: str, body: Edit, _: User):
    doc = project_or_404(pid)
    not_busy(pid)
    if body.title is not None:
        doc["title"] = story.clean(body.title)
    if body.bible is not None:
        names = [p.id for p in body.bible.people]
        if len(set(names)) != len(names):
            raise HTTPException(422, "Two people have the same name. Give each a different one.")
        if any(p.avatar is None and not p.look.strip() for p in body.bible.people):
            raise HTTPException(422, "Everyone in the cast needs a description.")
        doc["bible"] = body.bible.model_dump()
    if body.scenes is not None:
        if not doc["bible"]:
            raise HTTPException(409, "Generate the story first.")
        known = {p["id"] for p in doc["bible"]["people"]}
        scenes = []
        for n, s in enumerate(body.scenes, 1):
            d = s.model_dump()
            d["text"], d["visual"] = story.clean(s.text), story.clean(s.visual)
            if not story.word_count(d["text"]):
                raise HTTPException(422, f"Scene {n} has nothing to narrate. Write a line or delete the scene.")
            if d["shot"]:
                d["shot"]["cast"] = [a for a in d["shot"]["cast"] if a["id"] in known]
                d["people"] = [a["id"] for a in d["shot"]["cast"]]
                if d["shot"]["speaker"] not in known:
                    d["shot"]["speaker"] = script.NARRATOR
                if d["camera"] not in script.CAMERAS:
                    d["camera"] = "medium"
            elif not d["visual"]:
                raise HTTPException(422, f"Scene {n} has no picture description.")
            if not d["seed"]:  # added in the app; the seed stays the same on every later save
                d["seed"] = doc["seed"] + 500 + int(d["id"][:6], 16) % 9000
            d["people"] = [p for p in d["people"] if p in known]
            scenes.append(d)
        if len({s["id"] for s in scenes}) != len(scenes):
            raise HTTPException(422, "Two scenes share the same id.")
        if not scenes[0]["text"].lower().startswith(story.OPENING):
            raise HTTPException(422, 'The first scene has to open with "In this town".')
        doc["scenes"] = scenes
    if body.options is not None:
        doc["options"] = {**doc["options"], **body.options.given()}
    try:
        db.save_project(pid, doc, body.rev)
    except db.Conflict:
        raise HTTPException(409, "This project was changed on another device. The latest version has been loaded.")
    hub.send({"type": "project", "id": pid})
    return view(pid)


@app.delete("/api/projects/{pid}")
def project_delete(pid: str, _: User):
    project_or_404(pid)
    not_busy(pid)
    db.delete_project(pid)
    shutil.rmtree(config.PROJECTS / pid, ignore_errors=True)
    hub.send({"type": "project", "id": pid, "deleted": True})
    return {"ok": True}


@app.post("/api/projects/{pid}/generate")
def project_generate(pid: str, body: Generate, _: User):
    doc = project_or_404(pid)
    not_busy(pid)
    need_models(pipeline.style_of(doc))
    check_disk()
    check_text(body.text, doc["options"]["target_seconds"])
    if body.text.strip():  # cut new scenes from the person's own words
        db.save_project(pid, {**doc, "draft_text": body.text})
    db.create_job("generate", pid, {"target": body.target, "rewrite": body.rewrite})
    return view(pid)


@app.post("/api/projects/{pid}/scenes/{sid}/redraw")
def scene_redraw(pid: str, sid: str, _: User):
    doc = project_or_404(pid)
    not_busy(pid)
    need_models(pipeline.style_of(doc))
    s = next((s for s in doc["scenes"] if s["id"] == sid), None)
    if not s:
        raise HTTPException(404, "That scene no longer exists.")
    if f"image:{sid}" in db.get_assets(pid):
        s["seed"] += 1009
    db.save_project(pid, doc)
    db.create_job("generate", pid, {"target": "scene", "scene_id": sid})
    return view(pid)


# --- files ---
def asset_file(pid: str, name: str) -> Path:
    project_or_404(pid)
    f = config.PROJECTS / pid / name
    if not f.exists():
        raise HTTPException(404, "That file has not been generated yet.")
    return f


def nice_name(pid: str, ext: str) -> str:
    title = re.sub(r"[^A-Za-z0-9 ]+", "", project_or_404(pid)["title"]).strip() or "In this town"
    return f"{title}.{ext}"


@app.get("/api/projects/{pid}/video.mp4")
def video(pid: str, _: User, download: bool = False):
    f = asset_file(pid, "video.mp4")
    kw = {"filename": nice_name(pid, "mp4")} if download else {}
    return FileResponse(f, media_type="video/mp4", headers={"Cache-Control": "private, no-cache"}, **kw)


@app.get("/api/projects/{pid}/poster.jpg")
def poster(pid: str, _: User):
    return FileResponse(asset_file(pid, "poster.jpg"), headers={"Cache-Control": "private, max-age=86400"})


@app.get("/api/projects/{pid}/captions.srt")
def captions(pid: str, _: User):
    return FileResponse(asset_file(pid, "captions.srt"), media_type="application/x-subrip", filename=nice_name(pid, "srt"))


@app.get("/api/projects/{pid}/scenes/{sid}.jpg")
def scene_image(pid: str, sid: str, _: User):
    """A light preview; the app adds ?v= so each redraw gets its own cache entry."""
    import cv2

    from .depth import imread, imwrite
    if not re.fullmatch(r"[a-f0-9]{12}", sid):
        raise HTTPException(404)
    drawn = config.PROJECTS / pid / f"image_{sid}.jpg"
    if drawn.exists() and project_or_404(pid)["options"].get("image_style") == "stage":  # from the animated stage, already small
        return FileResponse(drawn, headers={"Cache-Control": "private, max-age=86400"})
    src = asset_file(pid, f"image_{sid}.png")
    small = src.with_name(f"preview_{sid}.jpg")
    if not small.exists() or small.stat().st_mtime < src.stat().st_mtime:
        imwrite(small, imread(src), (cv2.IMWRITE_JPEG_QUALITY, 86))
    return FileResponse(small, headers={"Cache-Control": "private, max-age=86400"})


@app.post("/api/projects/{pid}/reveal")
def reveal(pid: str, _: Local):
    """Copies the video to the exports folder under its title and opens that folder."""
    src = asset_file(pid, "video.mp4")
    config.EXPORTS.mkdir(exist_ok=True)
    dest = config.EXPORTS / nice_name(pid, "mp4")
    shutil.copy2(src, dest)
    if config.IS_WINDOWS:
        subprocess.Popen(["explorer", f"/select,{dest}"])
    return {"path": str(dest)}


# --- jobs ---
@app.get("/api/jobs")
def jobs(_: User):
    titles = {p["id"]: p["title"] or p["topic"] for p in db.list_projects()}
    return [{**j, "title": titles.get(j["project_id"])} for j in db.list_jobs()]


@app.post("/api/jobs/{jid}/cancel")
def job_cancel(jid: str, _: User):
    j = db.get_job(jid)
    if not j:
        raise HTTPException(404, "That job is gone.")
    if j["status"] == "queued":
        db.update_job(jid, status="cancelled", cancel=1, finished=time.time(), message="Stopped")
    elif j["status"] == "running":
        db.update_job(jid, cancel=1, message="Stopping")
    return db.get_job(jid)


@app.post("/api/jobs/{jid}/retry")
def job_retry(jid: str, _: User):
    j = db.get_job(jid)
    if not j or j["status"] not in ("failed", "cancelled"):
        raise HTTPException(409, "Only a stopped job can be tried again.")
    if j["project_id"]:
        project_or_404(j["project_id"])
        not_busy(j["project_id"])
    db.update_job(jid, status="queued", cancel=0, attempts=0, notified=0, error=None, progress=0, message="", finished=None)
    return db.get_job(jid)


@app.delete("/api/jobs/finished")
def jobs_clear(_: User):
    with db.connect() as c:
        c.execute("DELETE FROM jobs WHERE status NOT IN ('queued','running')")
    return {"ok": True}


@app.get("/api/events")
async def events(request: Request, user: User):
    q: asyncio.Queue = asyncio.Queue(maxsize=400)
    hub.listeners.add(q)

    async def stream():
        try:
            yield "retry: 1500\n\nevent: hello\ndata: {}\n\n"
            checked = time.monotonic()
            while q in hub.listeners:
                if not user["local"] and time.monotonic() - checked > 20:  # a revoked phone goes quiet
                    checked = time.monotonic()
                    if not await asyncio.to_thread(auth.device_for, request):
                        return
                try:
                    yield f"data: {json.dumps(await asyncio.wait_for(q.get(), 10))}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            hub.listeners.discard(q)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


# --- settings and system ---
@app.get("/api/settings")
def settings_get(_: User):
    return {"values": db.get_settings(),
            "voices": [{"id": k, "label": v["label"]} for k, v in tts.VOICES.items() if not k.startswith("cast_")],
            "music_files": sorted(p.name for p in config.MUSIC.iterdir() if p.suffix.lower() in sound.AUDIO_EXT),
            "story_models": [{"id": k, "label": v["label"], "ready": models.BY_KEY[v["file"]].present()} for k, v in models.STORY_MODELS.items()],
            "choices": {"cameras": story.CAMERAS, "atmospheres": story.ATMOSPHERES, "sfx": story.SFX, "moods": script.MOODS,
            "stage": {"places": script.PLACES, "times": script.TIMES, "weather": script.WEATHER, "actions": script.ACTIONS, "emotions": script.EMOTIONS, "props": script.PROPS, "features": script.FEATURES,
                      "cameras": script.CAMERAS, "effects": script.EFFECTS, "sounds": script.SOUNDS, "kinds": script.KINDS, "hair": script.HAIR, "patterns": script.PATTERNS, "bottoms": script.BOTTOMS,
                      "extras": script.EXTRAS, "colors": script.COLORS, "hair_colors": script.HAIR_COLORS, "skins": script.SKINS}}}


@app.patch("/api/settings")
def settings_patch(body: Settings, _: User):
    given = body.given()
    if "story_model" in given and not models.BY_KEY[models.STORY_MODELS[given["story_model"]]["file"]].present():
        raise HTTPException(409, "Download this story writer first.")
    db.update_settings(given)
    return settings_get(_)


@app.get("/api/system")
def system(_: User):
    st = db.get_settings()["story_model"]
    todo = models.missing(st)
    return {"free": models.free_bytes(), "needed": models.bytes_needed(todo),
            "models": [{"label": f.label, "ready": f.present(), "size": f.size, "license": f.license} for f in models.wanted(st) if not f.key.startswith("voice_")],
            "engines": [{"label": engines.ENGINES[n]["label"], "ready": bool(engines.find(n))} for n in engines.needed()]
            + [{"label": "Animation stage (Microsoft Edge)", "ready": bool(stage.browser())}],
            "devices": engines.gpu_devices(), "gpu": engines.has_gpu(),
            "ready": not todo and all(engines.find(n) for n in engines.needed()),
            "tailscale": tailscale.status(), "version": __version__, "data": str(config.DATA)}


class Download(BaseModel):
    story_model: Literal[tuple(models.STORY_MODELS)] | None = None


@app.post("/api/system/download")
def system_download(body: Download, _: User):
    st = body.story_model or db.get_settings()["story_model"]
    if any(j["type"] == "models" and j["status"] in db.ACTIVE for j in db.list_jobs(200)):
        raise HTTPException(409, "A download is already in the queue.")
    try:
        models.check_disk(models.missing(st))
    except models.DownloadError as e:
        raise HTTPException(507, str(e))
    return db.create_job("models", None, {"story_model": st})


@app.post("/api/tailscale/{action}")
def tailscale_action(action: Literal["enable", "disable"], _: Local):
    return tailscale.enable() if action == "enable" else tailscale.disable()


# --- push ---
@app.get("/api/push/key")
def push_key(_: User):
    return {"key": push.keys()["public"]}


@app.post("/api/push/subscribe")
def push_subscribe(body: dict[str, Any], user: User):
    try:
        push.subscribe(user["id"], body)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return {"ok": True}


@app.post("/api/push/unsubscribe")
def push_unsubscribe(body: dict[str, Any], _: User):
    push.unsubscribe(str(body.get("endpoint", "")))
    return {"ok": True}


@app.post("/api/push/test")
def push_test(user: User):
    return {"sent": push.send("TownTales AI", "Notifications work on this device.", "/", user["id"])}


@app.get("/api/{rest:path}")
def api_404(rest: str):
    raise HTTPException(404, "Unknown address.")


@app.exception_handler(500)
async def crash(_: Request, e: Exception):
    logging.exception("request failed", exc_info=e)
    return JSONResponse({"detail": "Something broke on the PC. The details are in data/logs/server.log."}, 500)


# --- web app ---
@app.get("/{path:path}")
def web(path: str, request: Request):
    auth.check_origin(request)
    root = config.FRONTEND.resolve()
    f = (root / path).resolve()
    if path and f.is_file() and f.is_relative_to(root):
        long = path.startswith("assets/")
        types = {".webmanifest": "application/manifest+json", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".woff2": "font/woff2"}
        return FileResponse(f, media_type=types.get(f.suffix), headers={"Cache-Control": "public, max-age=31536000, immutable" if long else "no-cache"})
    if "." in path.rsplit("/", 1)[-1]:
        raise HTTPException(404)
    if not (root / "index.html").exists():
        raise HTTPException(500, "The web app has not been built. Run npm run build in the frontend folder.")
    return FileResponse(root / "index.html", headers={"Cache-Control": "no-cache"})


def _port_taken() -> bool:
    import socket
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", config.LOCAL_PORT)) == 0


def main() -> int:
    import socket
    import webbrowser
    config.ensure_dirs()
    url = f"http://localhost:{config.LOCAL_PORT}"
    quiet = "--no-browser" in sys.argv
    if _port_taken():
        print(f"TownTales AI is already running at {url}")
        if not quiet:
            webbrowser.open(url)
        return 0
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(config.LOGS / "server.log", encoding="utf-8")])
    db.init()
    socks = []
    for port in (config.LOCAL_PORT, config.REMOTE_PORT):
        s = socket.socket()
        if not config.IS_WINDOWS:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", port))
        socks.append(s)
    ts = tailscale.status()
    print(f"\n  TownTales AI is running\n  On this PC:  {url}")
    print(f"  On phones:   {ts['url'] if ts['state'] == 'on' else 'not set up yet, see Settings, Phone access'}")
    print("  Keep this window open. Close it to stop.\n")
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False, timeout_graceful_shutdown=3, proxy_headers=False))
    if not quiet:
        import threading
        threading.Timer(1.5, webbrowser.open, (url,)).start()
    server.run(sockets=socks)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
