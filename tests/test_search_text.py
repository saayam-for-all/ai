"""Text folding shared by the navbar search's category and crisis checks (#273)."""
import pytest

from services.search_text import contains_phrase, fold, has_cjk, is_latin_word, word_pieces


pytestmark = pytest.mark.unit


@pytest.mark.parametrize("text, folded", [
    ("Fontanería", "fontaneria"),
    ("Möbel verkaufen", "moebel verkaufen"),
    ("Straße", "strasse"),
    ("don't", "dont"),
    ("I’m hungry", "im hungry"),
    ("fuite d'eau sous l'évier", "fuite d eau sous l evier"),
    ("cours d’anglais", "cours d anglais"),
    ("qu'il", "qu il"),
    ("ｆｏｏｄ　ｂａｎｋ", "food bank"),
    ("  free   food!!  ", "free food"),
    ("ёлка", "елка"),
])
def test_latin_and_cyrillic_folding(text, folded):
    assert fold(text) == folded


def test_marks_on_other_scripts_are_kept():
    assert fold("मदद चाहिए") == "मदद चाहिए"
    assert fold("సహాయం") == "సహాయం"


def test_hindi_nukta_and_chandrabindu_variants_are_one_word():
    assert fold("ज़रूरत") == fold("जरूरत")
    assert fold("मैं मरना चाहता हूँ") == fold("मैं मरना चाहता हूं")


def test_arabic_and_urdu_letter_variants_are_one_word():
    assert fold("أريد") == fold("اريد")
    assert fold("مساعدة") == fold("مساعده")
    assert fold("في") == fold("فی")
    assert fold("كتاب") == fold("کتاب")
    assert fold("ضَرُورِيّ") == fold("ضروري")


def test_invisible_joiners_are_dropped():
    assert fold("ख‍ुद") == fold("खुद")


def test_cjk_detection():
    assert has_cjk("我不想活了")
    assert has_cjk("數學輔導")
    assert not has_cjk("free food")
    assert not has_cjk("मदद")


def test_latin_word_detection():
    assert is_latin_word("tuition")
    assert is_latin_word("fontaneria")
    assert not is_latin_word("मदद")
    assert not is_latin_word("2000")


def test_phrases_match_whole_words_only():
    assert contains_phrase("i want to end my life", "end my life")
    assert not contains_phrase("weekend my life", "end my life")
    assert not contains_phrase("kill time", "")


def test_chinese_phrases_match_anywhere():
    assert contains_phrase(fold("我真的不想活了"), fold("不想活"))


@pytest.mark.parametrize("word, pieces", [
    ("food", ["food"]),
    ("मदद", ["मदद"]),
    ("数学辅导", ["数学", "学辅", "辅导"]),
    ("药", ["药"]),
    ("iphone维修", ["iphone", "维修"]),
])
def test_word_pieces(word, pieces):
    assert word_pieces(word) == pieces
