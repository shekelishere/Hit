from pathlib import Path

import pytest

from clipfarm.lexicon import Lexicon, norm, save, words

L = Lexicon.load(Path("missing"))


def groups(s):
    return {h["group"] for h in L.find(words(s)) if h["severity"] >= 1}


@pytest.mark.parametrize("s,g", [
    ("כוס אמק", "profanity"), ("כוסאמק", "profanity"), ("כוס אמא שלך", "profanity"), ("בן זונה", "profanity"), ("יא זין", "profanity"),
    ("לך תזדיין", "profanity"), ("מה זה החרא הזה", "profanity"), ("איזה משחק מזדיין", "profanity"), ("סתום תפה", "profanity"),
    ("יא חתיכת חרא", "profanity"), ("פאקקקק", "profanity"), ("אני שובר את המחשב", "rage"), ("אני מוחק את המשחק", "rage"), ("אני פורש", "rage"),
    ("איך הוא הרג אותי", "fail"), ("מה אתה עושהההה", "argument"),
    # stretched, misheard, glued and mixed-language variants
    ("כוססס אמאאאק", "profanity"), ("כוס עמק", "profanity"), ("לכככ תזדייןןן", "profanity"), ("בנזונהההה", "profanity"), ("לך תזדין", "profanity"),
    ("אני שוביר את המחשב", "rage"), ("וואט דה פאאאק", "profanity"), ("what the fuckkkk", "profanity"), ("החרא", "profanity")])
def test_requested_phrases(s, g):
    assert g in groups(s)


@pytest.mark.parametrize("s", ["כוס קפה בבוקר", "תזונה נכונה לילדים", "הוא מאזין למוזיקה", "האזינו לשידור", "פתח את המזגן", "הכוחות המזוינים",
                               "חרות וגפנים", "מזונות", "הבאתי כוס מים קרים", "ו או"])
def test_ordinary_words_are_not_profanity(s):
    assert "profanity" not in groups(s)


def test_ambiguous_word_needs_support():
    alone = [h for h in L.find(words("ראיתי שם כוס על השולחן"))]
    assert all(h["severity"] < 1 for h in alone)
    assert any(h["phrase"] == "כוס" and h["severity"] >= 2 for h in L.find(words("כוס בן זונה")))


def test_norm():
    assert norm("עושהההה") == norm("עושה") and norm("שלום") == norm("שלומ") and norm("חחחחח") == norm("חחח")


def test_custom_dictionary(tmp_path):
    p = tmp_path / "l.json"
    save(p, [{"phrase": "בלה בלה", "group": "rage", "severity": 9}])
    assert Lexicon.load(p).find(words("אז בלה בלה"))[0]["severity"] == 5
    with pytest.raises(ValueError):
        save(p, [{"phrase": "x", "group": "nope"}])
