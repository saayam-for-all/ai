"""Question words per language for the navbar search's fallback rule (#273, step 9).

config/question_words.json lists, per language, words that make a search a
question: "lead" words when they come first, "anywhere" words wherever they
appear. A question turns on the fallback.
"""
import glob
import json
from pathlib import Path

import pytest

from services import search_categories as sc
from services.search_categories import is_question, to_help_categories
from services.search_text import fold

ROOT = Path(__file__).resolve().parent.parent
FILE = ROOT / "config" / "question_words.json"
SUPPORTED = {"ar", "bn", "de", "en", "es", "fr", "hi", "pt", "ru", "te", "ur", "zh"}


@pytest.fixture(scope="module")
def languages():
    with open(FILE, encoding="utf-8") as f:
        return json.load(f)["languages"]


# ---------- the file ----------

def test_only_saayams_languages_are_listed(languages):
    assert set(languages) <= SUPPORTED


def test_each_language_has_words_and_no_duplicates(languages):
    for code, entry in languages.items():
        words = entry.get("lead", []) + entry.get("anywhere", [])
        assert words, code
        folded = [fold(w) for w in words]
        assert len(folded) == len(set(folded)), code
        assert all(w and " " not in w for w in folded), code


def test_native_review_needs_a_reviewer(languages):
    for code, entry in languages.items():
        if code == "en":
            continue
        assert entry["native_review"] in {"pending", "done"}, code
        if entry["native_review"] == "done":
            assert entry.get("reviewer"), f"{code}: 'done' needs a reviewer's GitHub handle"


def test_english_matches_the_eval_sets_rule(languages):
    """The eval set keeps its own copy of the English list; the two must agree."""
    from tests.test_navbar_search_eval_set import QUESTION_WORDS
    assert set(languages["en"]["lead"]) == QUESTION_WORDS
    assert languages["en"]["anywhere"] == []


def test_no_question_word_appears_in_a_category_term():
    """Otherwise a plain category search would turn on the fallback."""
    _, anywhere = sc.question_words()
    for path in glob.glob(str(ROOT / "config" / "category_synonyms" / "*.json")):
        with open(path, encoding="utf-8") as f:
            words = set(fold(f.read()).split())
        assert not (anywhere & words), (path, anywhere & words)


# ---------- the rule ----------

@pytest.mark.parametrize("text", [
    "where can i get free tutoring",
    "how do i find a food bank",
    "खाना कहाँ मिलेगा",
    "खाना कहां मिलेगा",           # anusvara spelling
    "डॉक्टर कैसे मिलेगा",
    "क्या मुफ्त खाना मिलता है",
    "khana kahan milega",
    "doctor kaise milega",
    "భోజనం ఎక్కడ దొరుకుతుంది",
    "ఇంగ్లీష్ ఎలా నేర్చుకోవాలి",
    "అద్దె ఎంత",
    "bhojanam ekkada dorukutundi",
    "english elaa nerchukovali",
    "hospital ki ekkadiki vellali",
    "ఆసుపత్రికి ఎక్కడికి వెళ్ళాలి",
    "ఎన్ని రోజులు పడుతుంది",
    "khana kidhar milega",
    "यह किसका अनुरोध है",
    "free food?",
    "¿dónde hay comida gratis",
])
def test_questions(text):
    assert is_question(text)
    assert to_help_categories(text).is_question


@pytest.mark.parametrize("text", [
    "free tutoring",
    "मुफ्त खाना",
    "किराए पर मकान चाहिए",
    "kiraye pe ghar chahiye",
    "उसने कहा खाना चाहिए",          # कहा ('said') is not कहाँ ('where')
    "ఉచిత భోజనం",
    "అద్దెకు ఇల్లు కావాలి",
    "illu addeki kavali",
    "ela precisa de ajuda",        # Portuguese 'she'; Telugu 'ela' is left out
    "comida em casa",              # Portuguese 'in'; Telugu 'em' is left out
    "donar ropa",
])
def test_not_questions(text):
    assert not is_question(text)


def test_the_file_is_read_once(monkeypatch):
    sc.question_words.cache_clear()
    opened = []
    real_open = open

    def counting_open(path, *args, **kwargs):
        if Path(path) == sc.QUESTION_WORDS_FILE:
            opened.append(path)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", counting_open)
    is_question("where")
    is_question("ఎక్కడ")
    assert len(opened) == 1
    sc.question_words.cache_clear()
