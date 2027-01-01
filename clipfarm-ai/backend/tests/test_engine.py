import numpy as np
import pytest
from conftest import voice

from clipfarm import audio
from clipfarm.chat import ChatSignal, parse_log
from clipfarm.config import Settings
from clipfarm.engine import Engine, tier
from clipfarm.lexicon import DEFAULT, Lexicon


def seg(s, e, t, p=.9):
    return {"start": s, "end": e, "text": t, "prob": p, "words": []}


FILL = ["אז היום אנחנו משחקים קצת", "בוא נראה מה יש בצד השני", "אני הולך לכיוון הבית הגדול", "יש פה הרבה ציוד", "רגע אני בודק את המפה"]


def filler(a, b):
    return [seg(t, t + 4, FILL[int(t / 5) % 5]) for t in np.arange(a, b, 5.0)]


def engine(x, segs, chat=None, **kw):
    from pathlib import Path
    s = Settings(**kw)
    return Engine(audio.Analysis(audio.extract([x])), segs, chat, s, Lexicon.load(Path("none")))


def clips(e):
    return e.finish(e.candidates())


@pytest.fixture(scope="module")
def rage(scene):
    return clips(engine(scene, [*filler(0, 55), seg(55, 59, "תראו איך אני הורג אותו עכשיו"),
                                seg(61, 64.6, "כוס אמק איך הוא הרג אותי יא בן זונה אני מוחק את המשחק"), *filler(66, 88)]))


def test_meltdown_scores_high_and_is_explained(rage):
    c = rage[0]
    assert c["score"] >= 80 and c["category"] in ("rage", "karma")
    assert "rage" in c["tags"] and "karma" in c["tags"]
    assert c["start"] < 55 and c["end"] > 66                      # keeps the setup and the aftermath
    assert any("כוס אמק" in r for r in c["reasons"]) and any("dB" in r for r in c["reasons"])
    assert sum(1 for a in c["adjustments"] if a["points"] > 0) >= 2
    w = [v["weight"] for v in c["components"].values() if v]
    assert abs(sum(w) - 100) < .5 and c["components"]["chat"] is None      # missing signals hand their weight to the rest


def test_casual_swearing_is_hidden():
    e = engine(voice(80, seed=1), [*filler(0, 40), seg(40, 43, "שיט שכחתי את התיק"), *filler(45, 75)])
    assert all(c["score"] < 55 for c in clips(e))


def test_shouting_the_same_words_beats_saying_them(scene):
    line = "כוס אמק איך הוא הרג אותי"
    loud = clips(engine(scene, [*filler(0, 58), seg(61, 64.5, line)]))
    calm = clips(engine(voice(90, seed=1), [*filler(0, 58), seg(61, 64.5, line)]))
    assert loud[0]["score"] > max([c["score"] for c in calm] or [0]) + 20


def test_audio_only_is_capped(scene):
    from pathlib import Path
    e = Engine(audio.Analysis(audio.extract([scene])), [], None, Settings(), Lexicon.load(Path("none")), offline_asr=True)
    c = clips(e)
    assert c and c[0]["score"] <= 69


def test_boundaries_keep_sentences_and_limits(scene):
    segs = [*filler(0, 38), seg(39, 45, "רגע רגע אני רוצה להסביר לכם משהו חשוב"), *filler(46, 56), seg(61, 64.6, "כוס אמק בן זונה איך מתתי"),
            seg(78, 81.8, "אני לא מאמין שזה קרה לי עוד פעם")]
    for kw in ({}, {"max_clip": 30}, {"pre_seconds": 0, "post_seconds": 0}):
        e = engine(scene, segs, **kw)
        for c in clips(e):
            assert e.s.min_clip - .1 <= c["end"] - c["start"] <= e.s.max_clip + .1
            assert c["start"] <= c["reaction"] <= c["end"]
    e = engine(scene, segs)
    c = clips(e)[0]
    assert not any(s["start"] + .3 < c["start"] < s["end"] - .3 or s["start"] + .3 < c["end"] < s["end"] - .3 for s in segs)


def test_no_overlap_and_no_duplicates():
    v = [voice(40, seed=1)]
    segs = filler(0, 38)
    for i in range(4):
        v += [voice(3, f0=235, level=.42, seed=9), voice(27, seed=20 + i)]
        segs += [seg(40 + 30 * i, 43 + 30 * i, "כוס אמק איך הוא הרג אותי"), *filler(45 + 30 * i, 66 + 30 * i)]
    c = sorted(clips(engine(np.concatenate(v), segs)), key=lambda c: c["start"])
    assert c
    # Neighbours may repeat the seconds between them so both keep their context, but never mostly the same footage.
    for x, y in zip(c, c[1:]):
        assert x["end"] - y["start"] < 0.6 * min(x["end"] - x["start"], y["end"] - y["start"])


def test_chat_spike(scene):
    ms = [{"t": t, "user": "a", "text": "היי"} for t in np.arange(0, 88, 3.0)] + [{"t": 66 + i * .2, "user": "b", "text": "חחחחחח קליפ"} for i in range(40)]
    ch = ChatSignal(ms, 90)
    r = ch.around(61)
    assert r["z"] > 5 and r["laughs"] == 40 and ch.around(20)["score"] < 20
    c = clips(engine(scene, [*filler(0, 58), seg(61, 64.5, "כוס אמק איך הוא הרג אותי")], ch))[0]
    assert c["components"]["chat"]["value"] > 60 and any("Chat" in a["text"] for a in c["adjustments"])


@pytest.mark.parametrize("raw,wall", [
    ('[{"time": 5, "user": "a", "text": "LOL"}]', False), ('{"created_at":"2026-01-01T10:00:00Z","sender":{"username":"x"},"content":"קליפ"}', True),
    ("time,user,message\n0:00:05,a,חחחח", False), ("[0:01:05] dana: אני בוכה", False)])
def test_chat_formats(raw, wall):
    m = parse_log(raw)
    assert len(m) == 1 and m[0]["wall"] is wall and m[0]["text"]


def test_tiers():
    assert [tier(x) for x in (95, 85, 72, 60, 10)] == ["S", "A", "B", "Review", "Hidden"]


def test_raised_voice_after_a_brag_is_not_casual_swearing():
    from clipfarm.engine import Engine
    e = Engine.__new__(Engine)
    e.s, e.has_text = Settings(), True
    base = dict(scream=0, laughter=0, laugh_audio=0, laugh_text=0, intensity=.2, raised=.7, shouts=1, crack=0, slam=0, distortion=0, escalation=0, stretched=0, talk_rate=0,
                rage_words=0, curse_weight=5, curses=1, density=1, karma=.8, karma_kind="prediction", setup_quote="", excuse_after=0, argument=0, sarcasm=0, retries=0, fail=.75, chat_ref=0,
                trash_talk=0, buildup=1, interruption=0, contrast=.5, jump=.3, silence=0, surprise=0, hype=0, gun=0, music=0, speech=.8, chat=None, visible=None, llm=None, tagger=None,
                voices=1, speaker=.9, words=9, text_conf=.9, db_over=12, semitones=1, found=["בן זונה"])
    casual = {**base, "raised": 0, "contrast": 0, "fail": 0, "jump": 0, "karma": 0}
    a, b = e.score(base), e.score(casual)
    assert not any("casual" in n["text"] for n in a["adjustments"]) and any("casual" in n["text"] for n in b["adjustments"])
    assert a["score"] >= 55 > b["score"]


def test_repeating_yourself_counts_even_when_quiet():
    """Quiet microphone mix: nothing is loud, but the words show the meltdown."""
    from clipfarm.audio import Analysis, extract
    rng = np.random.default_rng(0)
    a = Analysis(extract([rng.normal(0, 1e-3, 16000 * 60).astype(np.float32)]))
    text = "הוא יושב כאן הוא יושב כאן הוא יושב כאן הוא יושב כאן הוא יושב כאן הוא יושב כאן! איך!"
    segs = [{"start": 30.0, "end": 36.0, "text": text, "prob": .9, "words": []}]
    e = Engine(a, segs, None, Settings(), Lexicon.load(DEFAULT))
    c = e.finish(e.candidates())
    assert c and c[0]["start"] < 30 < c[0]["end"] and any("הוא יושב כאן" in r for r in c[0]["reasons"])


def test_neighbouring_clips_keep_their_setup_and_whole_words():
    from clipfarm.audio import Analysis, extract
    rng = np.random.default_rng(0)
    a = Analysis(extract([rng.normal(0, 1e-3, 16000 * 200).astype(np.float32)]))
    segs = []
    for t in range(0, 196, 4):
        ws = [{"w": f"מילה{k}", "s": t + k * .5, "e": t + k * .5 + .45} for k in range(7)]
        segs.append({"start": ws[0]["s"], "end": ws[-1]["e"], "text": " ".join(w["w"] for w in ws), "prob": .9, "words": ws})
    for t in (60, 92):
        segs[t // 4]["text"] = "כוס אמק בן זונה יא זין חרא"
        segs[t // 4]["words"] = [{"w": w, "s": t + k * .5, "e": t + k * .5 + .45} for k, w in enumerate(segs[t // 4]["text"].split())]
    e = Engine(a, segs, None, Settings(), Lexicon.load(DEFAULT))
    for c in e.finish(e.candidates()):
        f = c["features"]
        assert f["start"] - c["start"] >= 11.5 and c["end"] - f["end"] >= 9.5
        for w in e.words:
            assert not w["s"] + .06 < c["start"] < w["e"] - .06 and not w["s"] + .06 < c["end"] < w["e"] - .06


def test_a_loud_ordinary_callout_ranks_below_the_same_shout_with_an_insult(scene):
    plain = clips(engine(scene, [*filler(0, 58), seg(61, 64.5, "יש אחד בצד השמאלי ליד הבית")]))
    angry = clips(engine(scene, [*filler(0, 58), seg(61, 64.5, "יא בן זונה אחד בצד השמאלי")]))
    assert any("ordinary" in a["text"] for a in plain[0]["adjustments"])
    assert angry[0]["score"] > plain[0]["score"] + 15


def test_a_calm_run_of_strong_curses_is_worth_a_look():
    talk = [seg(40, 43, "מה יותר טוב שרמוטה או בן זונה"), seg(43.5, 47, "שרמוטה נשמע יותר טוב מבן זונה")]
    c = clips(engine(voice(80, seed=1), [*filler(0, 38), *talk, *filler(50, 75)]))
    assert c and max(x["score"] for x in c) >= 50
