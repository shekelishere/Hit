from clipfarm import llm
from clipfarm.config import Settings

L = [{"start": i * 5.0, "end": i * 5.0 + 4, "text": f"אתה אשם, הוא אמר {i}"} for i in range(5)]


def test_parse_accepts_thinking_and_clamps():
    r = llm.parse('<think>{x}</think>```json\n{"funny": 14, "unexpected": 3, "category": "nope", "setup_line": 1, "title": "\\"הוא אשם\\"", "reason": "He blames his teammate"}\n```', L, 3)
    assert r == {"funny": 10, "unexpected": 3, "category": None, "setup_time": 5.0, "title": "הוא אשם", "reason": "He blames his teammate"}


def test_parse_rejects_junk_and_late_setup():
    assert llm.parse("sorry", L, 3) is None and llm.parse('{"funny": "x"}', L, 3) is None and llm.parse("", L, 3) is None
    assert llm.parse('{"funny":1,"unexpected":1,"setup_line":4,"title":"english"}', L, 3)["setup_time"] is None


def test_invented_titles_and_looping_reasons_are_dropped():
    r = llm.parse('{"funny":5,"unexpected":5,"title":"האימא והקברים","reason":"the the the the the the"}', L, 3)
    assert r["title"] == "" and r["reason"] == ""
    assert llm.parse('{"funny":5,"unexpected":5,"title":"x","reason":"הוא כועס מאוד על זה"}', L, 3)["reason"] == ""


def test_only_this_pc():
    import pytest
    with pytest.raises(ValueError):
        Settings(llm_url="https://api.example.com/v1")
    assert not llm.status(Settings(llm_mode="server", llm_url="http://127.0.0.1:9/v1"))["ready"]
