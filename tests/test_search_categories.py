"""Help categories from navbar search text (#273, design step 5), scored
against Kashish's eval set in docs/metrics/navbar_search_eval/."""
import json
from pathlib import Path

import pytest

import services.search_categories as sc
from services.search_categories import to_help_categories
from services.search_service import InvalidQuery, normalize_query
from utils.predict_category_list import help_categories

pytestmark = pytest.mark.dataset

EVAL_DIR = Path(__file__).resolve().parent.parent / "docs" / "metrics" / "navbar_search_eval" / "cases"

# Misses that need a synonyms change rather than a matcher change. Report any
# new one on #273 and add it here until the synonyms cover it.
KNOWN_MISSES: set = set()


def _cases():
    cases = []
    for path in sorted(EVAL_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        cases += data["cases"] if isinstance(data, dict) else data
    return cases


CASES = _cases()


def _cleaned(case):
    try:
        return normalize_query(case["query"])
    except InvalidQuery:
        return None


SCORED = [c for c in CASES if c["expected"].get("top_category") is not None and _cleaned(c)]


def _passes(case):
    plan = to_help_categories(_cleaned(case))
    expected = case["expected"]["top_category"]
    top = plan.categories[0] if plan.categories else None
    return top is None if expected == [] else top in expected


def test_the_eval_set_is_loaded():
    assert len(CASES) >= 300
    assert len(SCORED) >= 260


def test_only_the_known_synonyms_gaps_miss():
    misses = {c["query"] for c in SCORED if not _passes(c)}
    assert misses <= KNOWN_MISSES, sorted(misses - KNOWN_MISSES)


@pytest.mark.parametrize("language", ["ar", "bn", "de", "es", "fr", "hi", "pt", "ru", "te", "ur", "zh"])
def test_every_scored_case_in_each_other_language_lands(language):
    cases = [c for c in SCORED if c["language"].split("-")[0] == language]
    assert cases
    assert [c["query"] for c in cases if not _passes(c)] == []


def test_a_festival_name_does_not_outrank_the_help_asked_for():
    """A festival listed on its own would score in full in any text that names it."""
    for query, category in (
        ("eid clothes", "2.2"),
        ("ride to the mosque for eid", "6.6"),
        ("diwali lights installation", "3.7"),
    ):
        assert to_help_categories(query).categories[0] == category, query
    assert to_help_categories("diwali").categories == ["1.3.2"]
    assert to_help_categories("eid").categories == ["1.3.2"]


def test_question_detection_matches_every_label():
    wrong = [
        c["query"] for c in CASES
        if _cleaned(c) and to_help_categories(_cleaned(c)).is_question != c["expected"]["question"]
    ]
    assert wrong == []


def test_the_designs_worked_example():
    plan = to_help_categories("donat winter cloths")
    assert plan.categories[0] == "2.1"
    assert plan.scores["2.1"] == 1.0
    assert "donate" in plan.words
    assert not plan.is_question


@pytest.mark.parametrize("query, top", [
    ("ropa", "2"),
    ("maths tuition chahiye", "4.3.1"),        # the child category wins a tie with its parent
    ("ride to my doctor appointment", "6.6"),  # explains all three words
    ("all housing requests", "3"),             # Rental adds no word of its own
    ("kitchen sink is leaking", "3.3.1"),
])
def test_tie_rules(query, top):
    plan = to_help_categories(query)
    assert plan.categories and plan.categories[0].startswith(top)


@pytest.mark.parametrize("query", [
    "find user priya sharma", "asdfgh qwerty", "football scores", "bitcoin price",
    "help me please",
])
def test_no_category_for_text_that_names_none(query):
    assert to_help_categories(query).categories == []


def test_every_category_returned_exists_and_general_is_never_returned():
    for case in SCORED:
        plan = to_help_categories(_cleaned(case))
        assert set(plan.categories) <= set(help_categories)
        assert "0.0.0.0.0" not in plan.categories


def test_scores_are_in_range_and_ordered():
    plan = to_help_categories("free food bank near me")
    scores = [plan.scores[c] for c in plan.categories]
    assert all(sc.MIN_SCORE <= s <= 1.0 for s in scores)
    assert scores == sorted(scores, reverse=True)


def test_the_same_text_always_gives_the_same_plan():
    assert to_help_categories("need a ride to the clinic") == to_help_categories("need a ride to the clinic")


def test_curated_spelling_fixes_always_apply():
    assert sc._fix_spelling("grocries") == "groceries"
    assert sc._fix_spelling("medicne") == "medicne"  # not curated: only guessed, as a last resort


@pytest.mark.parametrize("typo, fixed", [
    ("medicne", "medicine"), ("tutring", "tutoring"), ("elecrician", "electrician"),
    ("wheelchiar", "wheelchair"),
    ("admissios", "admission"),  # also one edit from "admissions", a form of the same word
])
def test_a_typo_one_edit_from_a_term_word_is_guessed(typo, fixed):
    assert sc._guess_spelling(typo) == fixed


@pytest.mark.parametrize("word", [
    "medicine",    # a term word already
    "मदद",         # not Latin script
    "2000",
    "pils",        # shorter than GUESS_MIN_LETTERS
    "apartement",  # one edit from both "apartment" and "appartement": not guessed between
    "alquilr",     # one edit from both "alquilar" and "alquiler"
])
def test_words_that_are_not_guessed(word):
    assert sc._guess_spelling(word) == word


def test_typos_are_guessed_only_when_the_text_as_typed_names_no_category():
    plan = to_help_categories("medicne")
    assert plan.words == ["medicine"] and plan.categories
    # "cooling" is one edit from "cooking", but "ac" already names HVAC.
    plan = to_help_categories("ac not cooling")
    assert plan.categories[0] == "3.3.6"
    assert "cooling" in plan.words


@pytest.mark.parametrize("word, stem", [
    ("clothes", "cloth"), ("cloths", "cloth"), ("clothing", "cloth"),
    ("groceries", "grocery"), ("donate", "donat"), ("care", "care"), ("cares", "care"),
])
def test_light_stemming(word, stem):
    assert sc._stem(word) == stem


def test_questions():
    assert to_help_categories("where can i get free tutoring?").is_question
    assert to_help_categories("how do i find a food bank").is_question
    assert to_help_categories("¿dónde hay comida gratis").is_question
    assert not to_help_categories("free tutoring").is_question


def test_the_synonyms_are_read_on_first_use_not_at_import(monkeypatch):
    monkeypatch.setattr(sc, "_VOCABULARY", None)
    loaded = []
    real = sc._Vocabulary
    monkeypatch.setattr(sc, "_Vocabulary", lambda directory: loaded.append(directory) or real(directory))
    sc._guess_spelling.cache_clear()
    to_help_categories("free food")
    to_help_categories("plumber")
    assert len(loaded) == 1
