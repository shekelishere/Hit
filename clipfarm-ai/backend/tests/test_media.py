import subprocess

import numpy as np
from conftest import make_video, voice

from clipfarm.media import tool
from clipfarm.media import Part, Source, cut, keyframe_before, pcm_chunks, probe


def md5(path, a, n):
    """Hashes of n decoded frames starting near time a."""
    r = subprocess.run([tool("ffmpeg"), "-v", "error", "-ss", str(a), "-i", str(path), "-map", "0:v", "-frames:v", str(n), "-f", "framemd5", "-"], capture_output=True, text=True)
    return [l.split(",")[-1].strip() for l in r.stdout.splitlines() if not l.startswith("#")]


def test_lossless_cut_is_bit_exact(tmp_path):
    v = make_video(tmp_path / "a.mp4", voice(30))
    src = Source([Part(str(v), probe(v)["duration"])])
    r = cut(src, 9.3, 20, tmp_path / "o.mp4", tmp_path)
    assert abs(r["start"] - 8) < .05                       # two-second keyframes
    assert abs(r["duration"] - (20 - 8)) < .3
    assert md5(tmp_path / "o.mp4", 0, 20) == md5(v, 8, 20)  # same decoded pictures as the original
    i = probe(tmp_path / "o.mp4")
    assert i["video"]["codec"] == "h264" and i["video"]["width"] == 320 and i["audio"][0]["codec"] == "aac"


def test_precise_cut(tmp_path):
    v = make_video(tmp_path / "a.mkv", voice(20))
    r = cut(Source([Part(str(v), 20)]), 5.5, 12, tmp_path / "o.mp4", tmp_path, "precise")
    assert abs(r["duration"] - 6.5) < .1 and r["start"] == 5.5


def test_cut_across_recorded_segments(tmp_path):
    v = make_video(tmp_path / "a.mp4", voice(40))
    subprocess.run([tool("ffmpeg"), "-v", "error", "-i", str(v), "-c", "copy", "-f", "segment", "-segment_time", "10", "-reset_timestamps", "1", str(tmp_path / "s%02d.ts")], check=True)
    ps = [Part(str(p), probe(p)["duration"]) for p in sorted(tmp_path.glob("s*.ts"))]
    src = Source(ps)
    assert len(ps) == 4 and abs(src.duration - 40) < .5
    r = cut(src, 15, 33, tmp_path / "o.mp4", tmp_path)
    assert abs(r["duration"] - (33 - r["start"])) < .4
    assert not list(tmp_path.glob("*.ffconcat"))
    err = subprocess.run([tool("ffmpeg"), "-v", "error", "-i", str(tmp_path / "o.mp4"), "-f", "null", "-"], capture_output=True, text=True).stderr
    assert "Invalid" not in err and "corrupt" not in err.lower()


def test_multi_track_audio_kept(tmp_path):
    v = make_video(tmp_path / "a.mp4", voice(12))
    m = tmp_path / "m.mkv"
    subprocess.run([tool("ffmpeg"), "-v", "error", "-i", str(v), "-f", "lavfi", "-i", "sine=300:duration=12", "-map", "0", "-map", "1", "-c:v", "copy", "-c:a", "aac", str(m)], check=True)
    cut(Source([Part(str(m), 12)]), 2, 8, tmp_path / "o.mp4", tmp_path)
    assert len(probe(tmp_path / "o.mp4")["audio"]) == 2
    a, b = (np.concatenate(list(pcm_chunks(str(m), t))) for t in (0, 1))
    assert not np.allclose(a[:10000], b[:10000])


def test_keyframe_lookup(tmp_path):
    v = make_video(tmp_path / "a.mp4", voice(12))
    assert keyframe_before(str(v), 0) == 0 and abs(keyframe_before(str(v), 5.9) - 4) < .05
