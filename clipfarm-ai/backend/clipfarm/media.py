"""FFmpeg helpers. A recording is one or more files ("parts") on a single timeline."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import numpy as np

from .config import tools_dir

SR = 16000
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
LOW_PRIORITY = 0x00004000 if sys.platform == "win32" else 0  # BELOW_NORMAL_PRIORITY_CLASS


class MediaError(RuntimeError):
    pass


def tool(name: str) -> str:
    exe = name + (".exe" if sys.platform == "win32" else "")
    root = tools_dir()
    if root.exists():
        for p in root.rglob(exe):
            return str(p)
    found = shutil.which(name)
    if not found:
        raise MediaError(f"{name} was not found. Run Install.bat again to download it.")
    return found


def popen_kw(low: bool = True) -> dict:
    if sys.platform == "win32":
        return {"creationflags": NO_WINDOW | (LOW_PRIORITY if low else 0)}
    return {"preexec_fn": (lambda: os.nice(10))} if low else {}


def run(args: list[str], timeout: float | None = None, low: bool = True) -> subprocess.CompletedProcess:
    p = subprocess.run(args, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL, **popen_kw(low))
    if p.returncode != 0:
        tail = p.stderr.decode("utf-8", "replace").strip().splitlines()[-3:]
        raise MediaError(" ".join(tail) or f"{Path(args[0]).name} failed with code {p.returncode}")
    return p


def probe(path: str | Path) -> dict:
    p = run([tool("ffprobe"), "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)], timeout=120)
    j = json.loads(p.stdout or b"{}")
    streams = j.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    dur = float(j.get("format", {}).get("duration") or 0)
    if not dur:
        dur = max([float(s.get("duration") or 0) for s in streams] or [0])
    fps = 0.0
    if v:
        n, _, d = (v.get("avg_frame_rate") or "0/1").partition("/")
        fps = float(n) / float(d or 1) if float(d or 1) else 0.0
    return {
        "duration": dur,
        "size": int(j.get("format", {}).get("size") or 0),
        "video": v and {"codec": v.get("codec_name"), "width": v.get("width"), "height": v.get("height"),
                        "fps": round(fps, 3), "pix_fmt": v.get("pix_fmt")},
        "audio": [{"codec": a.get("codec_name"), "channels": a.get("channels"),
                   "rate": int(a.get("sample_rate") or 0), "title": a.get("tags", {}).get("title", "")} for a in audio],
    }


@dataclass
class Part:
    path: str
    duration: float
    offset: float = 0.0
    wall_start: float | None = None

    @property
    def end(self) -> float:
        return self.offset + self.duration


class Source:
    """Read any time range of a recording regardless of how many files it spans."""

    def __init__(self, parts: list[Part]):
        if not parts:
            raise MediaError("This recording has no media files.")
        t = 0.0
        for p in parts:
            p.offset = t
            t += p.duration
        self.parts = parts
        self.duration = t

    @classmethod
    def load(cls, db, recording_id: int) -> "Source":
        rows = db.all("SELECT path,duration,wall_start FROM parts WHERE recording_id=? ORDER BY idx", recording_id)
        return cls([Part(r["path"], r["duration"], wall_start=r["wall_start"]) for r in rows])

    def missing(self) -> list[str]:
        return [p.path for p in self.parts if not os.path.exists(p.path)]

    def part_at(self, t: float) -> Part:
        for p in self.parts:
            if t < p.end:
                return p
        return self.parts[-1]

    def wall_to_time(self, wall: float) -> float | None:
        for p in reversed(self.parts):
            if p.wall_start is not None and p.wall_start <= wall <= p.wall_start + p.duration:
                return p.offset + wall - p.wall_start
        for p in self.parts:   # tiny gaps between files
            if p.wall_start is not None and p.wall_start - 2 <= wall <= p.wall_start + p.duration + 2:
                return min(max(p.offset + wall - p.wall_start, p.offset), p.end)
        return None

    def input_args(self, start: float, end: float, tmp: Path) -> tuple[list[str], float]:
        """ffmpeg input arguments covering [start,end], and the seek offset within that input."""
        hit = [p for p in self.parts if p.end > start and p.offset < end] or [self.part_at(start)]
        if len(hit) == 1:
            return ["-i", hit[0].path], max(0.0, start - hit[0].offset)
        fd, name = tempfile.mkstemp(suffix=".ffconcat", dir=str(tmp))
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("ffconcat version 1.0\n")
            for p in hit:
                q = str(Path(p.path).resolve()).replace("\\", "/").replace("'", "'\\''")
                f.write(f"file '{q}'\nduration {p.duration:.6f}\n")
        return ["-f", "concat", "-safe", "0", "-i", name], max(0.0, start - hit[0].offset)

    def cleanup(self, args: list[str]) -> None:
        for a in args:
            if a.endswith(".ffconcat"):
                Path(a).unlink(missing_ok=True)


def pcm_chunks(path: str, track: int = 0, seconds: float = 60) -> Iterator[np.ndarray]:
    """Decode one audio track to 16 kHz mono float32, a chunk at a time, so memory use stays flat."""
    n = int(seconds * SR) * 4
    cmd = [tool("ffmpeg"), "-v", "error", "-nostdin", "-i", path, "-map", f"0:a:{track}", "-vn",
           "-af", "aresample=async=1:first_pts=0", "-ac", "1", "-ar", str(SR), "-f", "f32le", "pipe:1"]
    with tempfile.TemporaryFile() as err:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err, stdin=subprocess.DEVNULL, **popen_kw())
        got = False
        try:
            while True:
                b = p.stdout.read(n)
                if not b:
                    break
                got = True
                yield np.frombuffer(b[: len(b) // 4 * 4], dtype=np.float32)
        finally:
            p.stdout.close()
            if p.poll() is None:
                try:
                    p.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait()
        if not got:
            err.seek(0)
            raise MediaError(err.read().decode("utf-8", "replace").strip()[-300:] or "No audio could be read from this file.")


def read_pcm(src: Source, start: float, dur: float, tmp: Path, track: int = 0) -> np.ndarray:
    args, ss = src.input_args(start, start + dur, tmp)
    try:
        p = run([tool("ffmpeg"), "-v", "error", "-nostdin", "-ss", f"{ss:.3f}", *args, "-t", f"{dur:.3f}",
                 "-map", f"0:a:{track}", "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "pipe:1"], timeout=900)
    finally:
        src.cleanup(args)
    return np.frombuffer(p.stdout[: len(p.stdout) // 4 * 4], dtype=np.float32)


def write_wav(path: Path, x: np.ndarray) -> None:
    import wave
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def keyframe_before(path: str, t: float) -> float:
    """Timestamp (from the start of the file) of the last keyframe at or before t."""
    if t <= 0:
        return 0.0
    p = run([tool("ffprobe"), "-v", "error", "-show_entries", "format=start_time", "-of", "csv=p=0", path], timeout=60)
    try:
        base = float(p.stdout.decode().strip() or 0)
    except ValueError:
        base = 0.0
    for back in (12, 60, 300):
        lo = max(0.0, t - back)
        p = run([tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-skip_frame", "nokey",
                 "-show_entries", "frame=pts_time", "-of", "csv=p=0",
                 "-read_intervals", f"{base + lo:.3f}%{base + t + 0.05:.3f}", path], timeout=120)
        ks = []
        for line in p.stdout.decode().splitlines():
            try:
                k = float(line.strip().strip(",")) - base
            except ValueError:
                continue
            if k <= t + 0.02:
                ks.append(k)
        if ks:
            return max(0.0, max(ks))
        if lo == 0:
            break
    return 0.0


def cut(src: Source, start: float, end: float, out: Path, tmp: Path, mode: str = "copy", preview: bool = False) -> dict:
    """Write [start,end] as a clean MP4. "copy" never re-encodes video: it begins on the keyframe at or
    before start, so it can carry a little extra lead-in. "precise" re-encodes at high quality."""
    out.parent.mkdir(parents=True, exist_ok=True)
    info = probe(src.part_at(start).path)
    vcodec = (info["video"] or {}).get("codec")
    copy_ok = vcodec in ("h264", "hevc", "av1", "mpeg4", None)
    if preview:
        copy_ok = vcodec == "h264" and (info["video"] or {}).get("pix_fmt") in ("yuv420p", "yuvj420p")
    if mode == "copy" and copy_ok and vcodec:
        first = src.part_at(start)
        start = first.offset + keyframe_before(first.path, start - first.offset)
    args, ss = src.input_args(start, end, tmp)
    acodecs = {a["codec"] for a in info["audio"]}
    if acodecs <= {"aac", "mp3", "ac3", "eac3", "alac"}:
        a = ["-c:a", "copy"] + (["-bsf:a", "aac_adtstoasc"] if acodecs == {"aac"} and _is_ts(src, start) else [])
    else:
        a = ["-c:a", "aac", "-b:a", "320k"]
    if mode == "copy" and copy_ok:
        v = ["-c:v", "copy"]
        if vcodec == "hevc":
            v += ["-tag:v", "hvc1"]
        # Seeking lands exactly on the keyframe found above; the small nudge avoids falling to the previous one.
        seek = ss + 0.01 if ss > 0 else 0
    else:
        seek = ss
        if preview:
            v = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-vf", "scale=-2:'min(720,ih)'", "-pix_fmt", "yuv420p"]
        else:
            v = ["-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", (info["video"] or {}).get("pix_fmt") or "yuv420p"]
        a = ["-c:a", "aac", "-b:a", "128k" if preview else "320k"]
    maps = ["-map", "0:v:0?", "-map", "0:a:0?" if preview else "0:a?"]
    part = out.with_name(out.stem + ".part.mp4")
    try:
        run([tool("ffmpeg"), "-y", "-v", "error", "-nostdin", "-ss", f"{seek:.3f}", *args, "-t", f"{end - start:.3f}",
             *maps, *v, *a, "-dn", "-sn", "-map_metadata", "-1", "-map_chapters", "-1",
             "-avoid_negative_ts", "make_zero", "-movflags", "+faststart", str(part)], timeout=3600)
        os.replace(part, out)
    finally:
        part.unlink(missing_ok=True)
        src.cleanup(args)
    return {"path": str(out), "start": start, "end": end, "duration": probe(out)["duration"]}


def _is_ts(src: Source, t: float) -> bool:
    return src.part_at(t).path.lower().endswith((".ts", ".m2ts", ".mts"))


def thumbnail(src: Source, t: float, out: Path) -> bool:
    p = src.part_at(t)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        run([tool("ffmpeg"), "-y", "-v", "error", "-nostdin", "-ss", f"{max(0, min(t - p.offset, p.duration - 0.2)):.3f}",
             "-i", p.path, "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "4", str(out)], timeout=60)
    except (MediaError, subprocess.TimeoutExpired):
        return False
    return out.exists()
