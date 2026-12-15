"""Checks config/category_synonyms/, the navbar search synonyms in 12 languages (issue #273)."""

import json
from pathlib import Path

import pytest

from services.search_service import normalize_query
from utils.predict_category_list import help_categories

pytestmark = pytest.mark.dataset

SYNONYMS_DIR = (
    Path(__file__).resolve().parent.parent / "config" / "category_synonyms"
)
LANGUAGES = {"en", "es", "fr", "de", "pt", "ru", "hi", "bn", "te", "zh", "ar", "ur"}
GENERAL_CATEGORY_ID = "0.0.0.0.0"
MIN_TERMS_PER_CATEGORY = {"en": 3}


def _load(language):
    return json.loads((SYNONYMS_DIR / f"{language}.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def files():
    return {language: _load(language) for language in sorted(LANGUAGES)}


def _all_words(files):
    return {
        word
        for data in files.values()
        for terms in data["categories"].values()
        for term in terms
        for word in term.split()
    }


def _all_spelling(files):
    return {w: r for data in files.values() for w, r in data["spelling"].items()}


def test_there_is_one_file_per_language():
    found = {path.stem for path in SYNONYMS_DIR.glob("*.json")}
    assert found == LANGUAGES


@pytest.mark.parametrize("language", sorted(LANGUAGES))
def test_each_file_names_its_own_language(files, language):
    assert files[language]["language"] == language


@pytest.mark.parametrize("language", sorted(LANGUAGES))
def test_every_category_id_exists_in_the_taxonomy(files, language):
    unknown = sorted(set(files[language]["categories"]) - set(help_categories))
    assert unknown == [], f"IDs not in help_categories: {unknown}"


@pytest.mark.parametrize("language", sorted(LANGUAGES))
def test_every_category_except_general_has_enough_terms(files, language):
    minimum = MIN_TERMS_PER_CATEGORY.get(language, 1)
    categories = files[language]["categories"]
    expected = set(help_categories) - {GENERAL_CATEGORY_ID}
    thin = {cid: len(categories.get(cid, [])) for cid in expected
            if len(categories.get(cid, [])) < minimum}
    assert thin == {}, f"fewer than {minimum} terms: {thin}"


@pytest.mark.parametrize("language", sorted(LANGUAGES))
def test_the_general_category_has_no_terms(files, language):
    assert GENERAL_CATEGORY_ID not in files[language]["categories"]


@pytest.mark.parametrize("language", sorted(LANGUAGES))
def test_terms_are_already_normalized(files, language):
    for cid, terms in files[language]["categories"].items():
        for term in terms:
            assert term == normalize_query(term), (cid, term)


@pytest.mark.parametrize("language", sorted(LANGUAGES))
def test_no_term_is_listed_under_two_categories(files, language):
    seen, clashes = {}, []
    for cid, terms in files[language]["categories"].items():
        for term in terms:
            if term in seen:
                clashes.append((term, seen[term], cid))
            seen[term] = cid
    assert clashes == [], f"terms listed twice: {clashes}"


def test_a_term_shared_by_two_languages_means_the_same_category(files):
    seen, clashes = {}, []
    for language, data in files.items():
        for cid, terms in data["categories"].items():
            for term in terms:
                if term in seen and seen[term][0] != cid:
                    clashes.append((term, seen[term], (cid, language)))
                seen.setdefault(term, (cid, language))
    assert clashes == [], f"same term, different categories: {clashes}"


def test_spelling_fixes_are_single_lowercase_words(files):
    for wrong, right in _all_spelling(files).items():
        for word in (wrong, right):
            assert word == word.lower().strip() and " " not in word, (wrong, right)


def test_no_fix_rewrites_a_word_the_terms_use(files):
    rewritten = sorted(set(_all_spelling(files)) & _all_words(files))
    assert rewritten == [], f"fixes that rewrite real words: {rewritten}"


def test_every_fix_points_at_a_word_the_terms_use(files):
    words = _all_words(files)
    dead = sorted(w for w, right in _all_spelling(files).items() if right not in words)
    assert dead == [], f"fixes to words no term uses: {dead}"


def test_fixes_do_not_chain(files):
    spelling = _all_spelling(files)
    assert sorted(w for w, right in spelling.items() if right in spelling) == []


def test_english_meets_the_minimum_size(files):
    terms = [t for ts in files["en"]["categories"].values() for t in ts]
    assert len(terms) >= 500
    assert len(files["en"]["spelling"]) >= 50
