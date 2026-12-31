"""Records a live stream into short MPEG-TS files that stay playable even after a crash or power cut."""
from __future__ import annotations

import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from . import kick
from .live_chat import LiveChat
from .media import MediaError, popen_kw, probe, tool


def free_gb(path: Path) -> float:
    p = path
    while not p.exists() and p != p.parent:
        p = p.parent
    return shutil.disk_usage(p).free / 1e9


class Recorder:
    OFFLINE_LIMIT = 240     # seconds without the stream before the recording is considered finished

    def __init__(self, app):
        self.app = app
        self.db = app.db
        self.lock = threading.RLock()
        self.active: dict | None = None
        self.channel: dict = {"state": "unknown", "message": "", "checked_at": None}
        self._stop = threading.Event()
        self._quit = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        self._skip_auto = False      # after a manual stop, wait for the next stream before auto-recording again
        self._procs: list[subprocess.Popen] = []

    # -- watching the channel ----------------------------------------------------------------
    def run_monitor(self) -> None:
        self.recover()
        while not self._quit.is_set():
            s = self.app.settings.get()
            if s.monitor_enabled and not self.active:
                self.check()
                st = self.channel["state"]
                if st == "offline":
                    self._skip_auto = False
                if st == "live" and s.auto_record and not self._skip_auto:
                    try:
                        self.start(auto=True)
                    except MediaError as e:
                        self.channel["message"] = str(e)
            self._wake.wait(s.poll_seconds)
            self._wake.clear()

    def poke(self) -> None:
        self._wake.set()

    def check(self) -> dict:
        r = kick.status(self.app.settings.get())
        self.channel = {**r, "checked_at": time.time()}
        return self.channel

    # -- control ----------------------------------------------------------------------------------
    def start(self, auto: bool = False) -> int:
        with self.lock:
            if self.active:
                raise MediaError("A recording is already running.")
            s = self.app.settings.get()
            root = s.recordings_path()
            if free_gb(root) < s.min_free_gb:
                raise MediaError(f"Only {free_gb(root):.1f} GB is free. Recording needs at least {s.min_free_gb:.0f} GB (Settings, Storage).")
            now = time.time()
            folder = root / f"{s.channel}_{time.strftime('%Y-%m-%d_%H-%M-%S', time.localtime(now))}"
            folder.mkdir(parents=True, exist_ok=True)
            title = self.channel.get("title") or f"{s.channel} live"
            rid = self.db.insert("recordings", title=title, source="live", channel=s.channel, created_at=now, started_at=now, status="recording",
                                 info={"folder": str(folder)})
            self._stop.clear()
            self.active = {"id": rid, "folder": str(folder), "started_at": now, "state": "connecting", "message": "", "bytes": 0, "seconds": 0.0,
                           "reconnects": 0, "auto": auto, "chat": None}
            self._thread = threading.Thread(target=self._run, args=(rid, folder, s), daemon=True, name="recorder")
            self._thread.start()
            return rid

    def stop(self, wait: bool = True) -> None:
        self._skip_auto = True
        self._stop.set()
        self._kill_source()
        t = self._thread
        if wait and t and t is not threading.current_thread():
            t.join(30)

    def shutdown(self) -> None:
        self._quit.set()
        self._wake.set()
        if self.active:
            self.stop()

    def _kill_source(self) -> None:
        # Only the downloader is stopped. FFmpeg then sees the end of its input and closes the last file cleanly.
        if self._procs and self._procs[0].poll() is None:
            self._procs[0].terminate()

    # -- recording loop ---------------------------------------------------------------------------------
    def _run(self, rid: int, folder: Path, s) -> None:
        act = self.active
        work = self.app.work_dir(rid)
        chat = None
        run_no, lost_since, wait, end_note = 0, None, 3, ""
        try:
            if s.chat_live and s.kick_chatroom_id.isdigit():
                chat = LiveChat(s.kick_chatroom_id, work / "chat.jsonl")
            while not self._stop.is_set():
                got, err = self._session(rid, folder, s, run_no, act, chat)
                run_no += 1
                if self._stop.is_set():
                    break
                if act.get("disk_full"):
                    end_note = f"Recording stopped because less than {s.min_free_gb:.0f} GB was free."
                    break
                if got:
                    lost_since, wait = time.time(), 3
                    act["reconnects"] += 1
                elif lost_since is None:
                    lost_since = time.time()
                act.update(state="reconnecting", message=kick.explain(err)[1] if err else "")
                st = kick.status(s) if time.time() - lost_since > 20 else {"state": "unknown"}
                if st["state"] == "blocked" and not got and act["seconds"] == 0:
                    end_note = st["message"]
                    break
                if st["state"] == "offline" and time.time() - lost_since > min(60, self.OFFLINE_LIMIT):
                    break
                if time.time() - lost_since > self.OFFLINE_LIMIT and st["state"] != "live":
                    end_note = "The stream could not be reached for several minutes, so the recording was closed." if st["state"] != "offline" else ""
                    break
                self._stop.wait(wait)
                wait = min(30, wait * 2)
        except Exception as e:
            end_note = f"Recording stopped: {e}"
        finally:
            if chat:
                chat.stop()
            self._collect(rid, folder, closed=True)
            self._finalize(rid, end_note)
            with self.lock:
                self.active = None
            self.app.live.flush()
            self.app.on_recorded(rid)

    def _session(self, rid: int, folder: Path, s, run_no: int, act: dict, chat) -> tuple[bool, str]:
        """One uninterrupted connection. Returns (received any media, error text)."""
        elog = open(self.app.work_dir(rid) / "recorder.log", "ab")
        src = subprocess.Popen(kick.record_cmd(kick.media_url(s), s.quality), stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, **popen_kw(False))
        out = str(folder / f"r{run_no:03d}_%05d.ts").replace("\\", "/")
        ff = subprocess.Popen([tool("ffmpeg"), "-v", "error", "-nostdin", "-fflags", "+genpts+discardcorrupt", "-i", "pipe:0", "-map", "0:v:0?", "-map", "0:a?",
                               "-c", "copy", "-f", "segment", "-segment_time", str(s.segment_seconds), "-segment_format", "mpegts", "-reset_timestamps", "1", out],
                              stdin=src.stdout, stdout=subprocess.DEVNULL, stderr=elog, **popen_kw(False))
        src.stdout.close()
        self._procs = [src, ff]
        errs: list[str] = []
        t = threading.Thread(target=lambda: errs.extend(l.decode("utf-8", "replace").strip() for l in src.stderr), daemon=True)
        t.start()
        got = False
        last = 0.0
        while ff.poll() is None:
            time.sleep(0.5)
            if self._stop.is_set():
                self._kill_source()
                try:
                    ff.wait(15)
                except subprocess.TimeoutExpired:
                    ff.terminate()
                break
            if time.time() - last < 2:
                continue
            last = time.time()
            files = sorted(folder.glob("r*.ts"))
            act["bytes"] = sum(f.stat().st_size for f in files)
            if any(f.name.startswith(f"r{run_no:03d}_") and f.stat().st_size > 0 for f in files):
                if not got:
                    got = True
                    act.update(state="recording", message="")
                act["seconds"] = self._collect(rid, folder, closed=False) + max(0.0, time.time() - act.get("open_since", time.time()))
            if chat:
                act["chat"] = {"state": chat.state, "messages": chat.count}
            if free_gb(folder) < s.min_free_gb:
                act["disk_full"] = True
                self._kill_source()
        if src.poll() is None:
            src.terminate()
        src.wait()
        t.join(2)
        elog.close()
        self._collect(rid, folder, closed=True)
        return got, " ".join(errs[-3:])

    def _collect(self, rid: int, folder: Path, closed: bool) -> float:
        """Register finished segment files. The newest file is still being written unless the session ended."""
        files = sorted(folder.glob("r*.ts"))
        known = {r["path"]: r for r in self.db.all("SELECT path,duration FROM parts WHERE recording_id=?", rid)}
        total = sum(r["duration"] for r in known.values())
        bad = self.app.bad_files
        for i, f in enumerate(files):
            if str(f) in known or str(f) in bad:
                continue
            nxt = files[i + 1] if i + 1 < len(files) else None
            if nxt is None and not closed:
                if self.active:
                    if self.active.get("open_file") != f.name:
                        self.active.update(open_file=f.name, open_since=time.time())
                break
            try:
                p = probe(f)
                d = p["duration"]
            except (MediaError, subprocess.TimeoutExpired):
                d = 0
            if d <= 0.1:
                bad.add(str(f))
                if f.stat().st_size:
                    self.db.note(rid, f"{f.name} could not be read and was left out.")
                continue
            ended = f.stat().st_mtime
            self.db.insert("parts", recording_id=rid, idx=len(known), path=str(f), duration=d, wall_start=ended - d)
            known[str(f)] = {"duration": d}
            total += d
            self.app.live.push(rid, len(known) - 1)
        return total

    def _finalize(self, rid: int, note: str = "") -> None:
        parts = self.db.all("SELECT * FROM parts WHERE recording_id=? ORDER BY idx", rid)
        r = self.db.one("SELECT * FROM recordings WHERE id=?", rid)
        info = r["info"]
        if parts:
            try:
                info = {**info, **probe(parts[0]["path"])}
            except (MediaError, subprocess.TimeoutExpired):
                pass
        dur = sum(p["duration"] for p in parts)
        info.update(duration=dur, size=sum(Path(p["path"]).stat().st_size for p in parts if Path(p["path"]).exists()), parts=len(parts))
        self.db.update("recordings", rid, duration=dur, info=info, ended_at=time.time(), status="ready" if parts else "failed",
                       error=None if parts else note or "No video was received.")
        if note:
            self.db.note(rid, note)

    def recover(self) -> None:
        """After a crash or power cut, pick up whatever was written to disk."""
        for r in self.db.all("SELECT * FROM recordings WHERE status='recording'"):
            folder = Path(r["info"].get("folder", ""))
            if folder.is_dir():
                self._collect(r["id"], folder, closed=True)
            self._finalize(r["id"], "Recovered after ClipFarm closed unexpectedly.")
            self.app.on_recorded(r["id"])


def clean_name(s: str) -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f“”„…]', "", s)
    return re.sub(r"\s+", " ", s).strip(" .")[:70]
