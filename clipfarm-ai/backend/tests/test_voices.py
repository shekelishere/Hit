import numpy as np

from clipfarm import voices
from clipfarm.audio import FPS, Analysis, extract
from clipfarm.lexicon import DEFAULT, Lexicon, words


def person(rng, base, n, spread=0.5):
    x = base + rng.normal(0, spread / np.sqrt(len(base)), (n, len(base)))
    return x / np.linalg.norm(x, axis=1, keepdims=True)


def unit(rng, d=128):
    v = rng.normal(0, 1, d)
    return v / np.linalg.norm(v)


def test_groups_follow_people():
    rng = np.random.default_rng(1)
    a, b = unit(rng), unit(rng)
    E = np.concatenate([person(rng, a, 40), person(rng, b, 20)])
    lab = voices.cluster(E, np.full(60, 2.0))
    assert len(set(lab[:40])) == 1 and len(set(lab[40:])) == 1 and lab[0] != lab[50]


def test_more_people_than_the_exact_limit(monkeypatch):
    monkeypatch.setattr(voices, "CORE", 30)
    rng = np.random.default_rng(2)
    a, b = unit(rng), unit(rng)
    lab = voices.cluster(np.concatenate([person(rng, a, 80), person(rng, b, 50)]), rng.uniform(1, 4, 130))
    assert len(set(lab[:80])) == 1 and len(set(lab[80:])) == 1 and lab[0] != lab[-1]


def test_streamers_shouts_stay_with_the_streamer_and_guests_do_not():
    rng = np.random.default_rng(3)
    me, guest = unit(rng), unit(rng)
    shout = 0.45 * me + 0.9 * unit(rng)
    shout /= np.linalg.norm(shout)
    E = np.concatenate([person(rng, me, 50, .2), person(rng, shout, 4, .2), person(rng, guest, 10, .2)])
    lab = np.array([0] * 50 + [1] * 4 + [2] * 10)
    level = np.array([-18.] * 50 + [-12.] * 4 + [-32.] * 10)
    out = voices.own_shouts(E, np.full(64, 2.0), level, lab)
    assert (out[50:54] == 0).all() and (out[54:] == 2).all()


def test_loud_microphone_is_not_shouting():
    """A streamer 14 dB louder than friends on voice chat talks normally. Only after telling them apart is that calm."""
    rng = np.random.default_rng(4)
    sr, out, who = 16000, [], []
    for i in range(60):
        mine = i % 3 == 0
        t = np.arange(sr * 3) / sr
        f0 = 130 if mine else 165
        tone = sum(np.sin(2 * np.pi * f0 * k * t) * np.exp(-((f0 * k - 600) / 500) ** 2) for k in range(1, 12)) / 3
        out.append(tone * (0.5 + 0.5 * np.sin(2 * np.pi * 4 * t)) ** 2 * (0.25 if mine else 0.03) + rng.normal(0, 1e-3, len(t)))
        who += [0 if mine else 1] * int(3 * FPS)
    x = np.concatenate(out).astype(np.float32)
    a = Analysis(extract([x]))
    loud = lambda: sum(e["type"] in ("scream", "raised_voice") for e in a.events)
    before = loud()
    a.set_voices(np.pad(np.array(who), (0, max(0, a.n - len(who))), constant_values=-1))
    assert before >= 5 and loud() == 0
    assert a.speaker(0.5, 2.5) > 0.9 and a.speaker(3.5, 5.5) < 0.1


def test_units_split_at_pauses():
    segs = [{"start": 0, "end": 4, "words": [{"w": "a", "s": 0, "e": 1}, {"w": "b", "s": 1.1, "e": 2}, {"w": "c", "s": 3, "e": 4}]}]
    assert voices.units_from_words(segs) == [(0, 2), (3, 4)]


def test_insults_and_near_misses():
    lex = Lexicon.load(DEFAULT)
    hit = lambda s: {(h["group"]) for h in lex.find(words(s)) if h["severity"] >= 1}
    assert "profanity" in hit("תגיד אתה מפגר או מה")
    assert "argument" in hit("איך אפשר להיות כזה גרוע בזה")
    assert not hit("אני לא רוצה את המשק")      # close to "אתה משקר" in letters only


def test_lookalike_words_are_left_alone():
    lex = Lexicon.load(DEFAULT)
    groups = lambda s: {h["group"] for h in lex.find(words(s)) if h["severity"] >= 1}
    assert "fail" in groups("אוי מתתי") and "fail" not in groups("מתי זה מתחיל")
    assert "argument" in groups("מה אתה רוצה") and not groups("מה שאתה רוצה") and not groups("אם אתה רוצה")
    assert "profanity" in groups("אמק סגי") and not groups("תמיד הוא פה")
