"""Checks config/category_synonyms.json, the navbar search synonyms (issue #273)."""

import json
from pathlib import Path

import pytest

from services.search_service import normalize_query
from utils.predict_category_list import help_categories

pytestmark = pytest.mark.dataset

SYNONYMS_PATH = (
    Path(__file__).resolve().parent.parent / "config" / "category_synonyms.json"
)
GENERAL_CATEGORY_ID = "0.0.0.0.0"
MIN_TERMS_PER_CATEGORY = 3


@pytest.fixture(scope="module")
def synonyms():
    return json.loads(SYNONYMS_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def categories(synonyms):
    return synonyms["categories"]


@pytest.fixture(scope="module")
def spelling(synonyms):
    return synonyms["spelling"]


def _all_terms(categories):
    return [term for terms in categories.values() for term in terms]


def _all_words(categories):
    return {word for term in _all_terms(categories) for word in term.split()}


def test_every_category_id_exists_in_the_taxonomy(categories):
    unknown = sorted(set(categories) - set(help_categories))
    assert unknown == [], f"IDs not in help_categories: {unknown}"


def test_every_category_except_general_has_terms(categories):
    expected = set(help_categories) - {GENERAL_CATEGORY_ID}
    missing = sorted(expected - set(categories))
    assert missing == [], f"categories with no terms: {missing}"


def test_the_general_category_has_no_terms(categories):
    assert GENERAL_CATEGORY_ID not in categories


def test_each_category_has_enough_terms(categories):
    thin = {cid: len(terms) for cid, terms in categories.items()
            if len(terms) < MIN_TERMS_PER_CATEGORY}
    assert thin == {}, f"fewer than {MIN_TERMS_PER_CATEGORY} terms: {thin}"


def test_terms_are_already_normalized(categories):
    for cid, terms in categories.items():
        for term in terms:
            assert term == normalize_query(term), (cid, term)


def test_no_term_is_repeated_within_a_category(categories):
    for cid, terms in categories.items():
        assert len(terms) == len(set(terms)), cid


def test_no_term_is_listed_under_two_categories(categories):
    seen = {}
    clashes = []
    for cid, terms in categories.items():
        for term in terms:
            if term in seen:
                clashes.append((term, seen[term], cid))
            seen[term] = cid
    assert clashes == [], f"terms under two categories: {clashes}"


def test_spelling_fixes_are_single_lowercase_words(spelling):
    for wrong, right in spelling.items():
        for word in (wrong, right):
            assert word == word.lower().strip() and " " not in word, (wrong, right)


def test_no_fix_rewrites_a_word_the_terms_use(categories, spelling):
    real_words = _all_words(categories)
    rewritten = sorted(set(spelling) & real_words)
    assert rewritten == [], f"fixes that rewrite real words: {rewritten}"


def test_every_fix_points_at_a_word_the_terms_use(categories, spelling):
    real_words = _all_words(categories)
    dead = sorted(w for w, right in spelling.items() if right not in real_words)
    assert dead == [], f"fixes to words no term uses: {dead}"


def test_fixes_do_not_chain(spelling):
    chained = sorted(w for w, right in spelling.items() if right in spelling)
    assert chained == []


def test_the_file_meets_the_minimum_size(categories, spelling):
    assert len(_all_terms(categories)) >= 500
    assert len(spelling) >= 50
