import numpy as np
from conftest import SR, gunfire, laugh, music, voice

from clipfarm import audio


def run(x):
    return audio.Analysis(audio.extract(x[i:i + 480000] for i in range(0, len(x), 480000)))


def kinds(a, s=0, e=1e9):
    return {v["type"] for v in a.events if v["end"] > s and v["start"] < e}


def test_shout_is_found_and_calm_is_not(scene):
    a = run(scene)
    assert "scream" in kinds(a, 60, 66)
    assert not {"scream", "raised_voice", "laughter"} & kinds(a, 0, 59)
    assert not {"scream"} & kinds(a, 68)


def test_baseline_follows_the_streamer():
    # A loud talker at a constant level is not shouting.
    a = run(np.concatenate([voice(60, level=.05, seed=1), voice(260, level=.16, seed=2)]))
    assert not [e for e in a.events if e["type"] == "scream" and e["start"] > 200]


def test_gunfire_and_music_are_not_screams():
    x = np.concatenate([voice(40, seed=1), gunfire(6), voice(15, seed=2), music(15, .3), voice(15, seed=3)])
    a = run(x)
    assert "scream" not in kinds(a)
    assert a.mean(a.gun, 41, 45) > .5 and a.mean(a.gun, 5, 35) < .1
    assert a.mean(a.music, 66, 74) > .5 and a.mean(a.music, 5, 35) < .2


def test_laughter():
    x = np.concatenate([voice(40, seed=1), laugh(4), voice(20, seed=2)])
    assert "laughter" in kinds(run(x), 40, 44)


def test_chunking_does_not_change_features(scene):
    a = audio.extract([scene])
    b = audio.extract(scene[i:i + 7001] for i in range(0, len(scene), 7001))
    assert len(a["db"]) == len(b["db"]) and np.allclose(a["db"], b["db"], atol=1e-3) and np.allclose(a["f0"], b["f0"])


def test_silence_and_tiny_input():
    a = run(np.zeros(SR * 20, np.float32))
    assert a.events == []
