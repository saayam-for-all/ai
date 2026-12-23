"""
The navbar search eval set itself (issue #273).

docs/metrics/navbar_search_eval/ is how we know the synonyms file works: each
case is a real search, the role typing it, and the help category it should land
on. meta.json holds what every case shares; cases/<language>.json holds one
language each, so a native speaker reviews one file.

If the set drifts - a category renumbered out from under it, a role the
dashboards do not have, a length case that no longer sits on the limit, a
language whose core searches no longer match the others - the scores keep
coming and stop meaning anything. These tests fail instead.

The rules checked are the ones the Saayam Search Design doc states: the five
roles, 2 to 200 characters after cleaning, the Request ID and SID formats, and
4 or more digits as part of an ID. No model, no network and no database.
"""

import json
import re
from pathlib import Path

import pytest

from utils.predict_category_list import get_direct_children, help_categories

pytestmark = pytest.mark.dataset

EVAL_DIR = (
    Path(__file__).resolve().parent.parent
    / "docs" / "metrics" / "navbar_search_eval"
)

ROLES = {"beneficiary", "volunteer", "steward", "admin", "super_admin"}
GENERAL_CATEGORY_ID = "0.0.0.0.0"

#: The 12 languages the web app turns on in its test and dev branches
#: (webapp src/common/i18n/languagesData.js).
LANGUAGES = {"en", "es", "fr", "de", "pt", "ru", "hi", "bn", "te", "zh", "ar", "ur"}
#: Languages users often type in English letters; their cases may be tagged <code>-Latn.
ROMANIZED = {"hi", "bn", "te", "ur"}

#: Formats from the design doc: REQ-00-000-001-0042 and SID-00-000-001-042.
REQUEST_ID = re.compile(r"req-\d{2}-\d{3}-\d{3}-\d{4}")
SID = re.compile(r"sid-\d{2}-\d{3}-\d{3}-\d{3}")
PARTIAL_ID = re.compile(r"\d{4,}")

#: English words that make the text a question when they lead it. The design
#: leaves QUESTION_WORDS to the implementation; this is the set the cases use.
#: Other languages are questions only when they end with '?'.
QUESTION_WORDS = {"how", "what", "where", "who", "when", "why", "which", "is", "are"}

#: The searches every non-English language carries, with the answer each must
#: reach, so scores can be compared language by language.
CORE_CONCEPTS = {
    "donate-clothes": ["2.1"],
    "free-food": ["1.1"],
    "grocery-delivery": ["1.2"],
    "plumber": ["3.3.1"],
    "rental": ["3.5"],
    "math-tutoring": ["4.3.1"],
    "english-classes": ["4.3.2"],
    "doctor": ["5.1", "5.1.1"],
    "medicine-delivery": ["5.2"],
    "elderly-phone": ["6.2"],
    "ride-hospital": ["6.6", "6.5"],
    "crisis": None,
}

#: Floors for what the whole set must cover.
REQUIRED_TRAITS = {
    "typo": 15,
    "paraphrase": 40,
    "collision": 8,
    "ambiguous": 10,
    "crisis": 8,
    "crisis_lookalike": 2,
    "question": 4,
    "full_id": 3,
    "partial_id": 3,
    "no_match": 3,
    "length_edge": 4,
    "people_or_org_search": 4,
    "non_english": 108,
    "romanized": 3,
    "no_diacritics": 3,
    "script_variant": 2,
    "compound_word": 1,
}

MIN_ENGLISH_CASES = 100


def clean(text):
    """Step 1 of the design: lowercase, trim and collapse spaces."""
    return " ".join(text.lower().split())


def file_code(case):
    """The language file a case belongs to: 'hi-Latn' belongs to 'hi'."""
    return case["language"].split("-")[0]


@pytest.fixture(scope="module")
def meta():
    return json.loads((EVAL_DIR / "meta.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def files(meta):
    return {
        code: json.loads((EVAL_DIR / entry["file"]).read_text(encoding="utf-8"))
        for code, entry in meta["languages"].items()
    }


@pytest.fixture(scope="module")
def cases(files):
    return [case for doc in files.values() for case in doc["cases"]]


def _scored(cases):
    return [c for c in cases if c["expected"]["top_category"] is not None]


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

def test_meta_lists_exactly_the_web_apps_languages(meta):
    assert set(meta["languages"]) == LANGUAGES


def test_every_case_file_on_disk_is_listed_in_meta(meta):
    listed = {entry["file"] for entry in meta["languages"].values()}
    on_disk = {f"cases/{p.name}" for p in (EVAL_DIR / "cases").glob("*.json")}
    assert on_disk == listed


def test_each_file_declares_its_own_language(files):
    for code, doc in files.items():
        assert doc["language"] == code
        assert doc["cases"], code


def test_every_case_sits_in_its_languages_file(files):
    for code, doc in files.items():
        for c in doc["cases"]:
            assert file_code(c) == code, c["id"]


# ---------------------------------------------------------------------------
# Labels point at real categories
# ---------------------------------------------------------------------------

def test_every_accepted_id_is_a_real_category(cases):
    offenders = {
        c["id"]: [i for i in c["expected"]["top_category"] if i not in help_categories]
        for c in _scored(cases)
    }
    assert {k: v for k, v in offenders.items() if v} == {}


def test_no_case_expects_the_general_category(cases):
    for c in _scored(cases):
        assert GENERAL_CATEGORY_ID not in c["expected"]["top_category"], c["id"]


def test_accept_sets_have_no_duplicates(cases):
    for c in _scored(cases):
        accept = c["expected"]["top_category"]
        assert len(accept) == len(set(accept)), c["id"]


def test_every_leaf_category_is_the_answer_to_at_least_one_english_case(files):
    """A category nobody can reach in the set is a category the synonyms file is untested on."""
    leaves = {
        i for i in help_categories
        if i != GENERAL_CATEGORY_ID and not get_direct_children(i)
    }
    reached = {i for c in _scored(files["en"]["cases"]) for i in c["expected"]["top_category"]}
    assert sorted(leaves - reached) == []


@pytest.mark.parametrize("code", sorted(LANGUAGES))
def test_every_language_reaches_all_six_top_level_groups(files, code):
    reached = {
        i.split(".")[0]
        for c in _scored(files[code]["cases"])
        for i in c["expected"]["top_category"]
    }
    assert {"1", "2", "3", "4", "5", "6"} <= reached, code


# ---------------------------------------------------------------------------
# Languages
# ---------------------------------------------------------------------------

def test_english_has_the_full_set(files):
    assert len(files["en"]["cases"]) >= MIN_ENGLISH_CASES


@pytest.mark.parametrize("code", sorted(LANGUAGES - {"en"}))
def test_every_other_language_carries_the_core_searches(files, code):
    by_concept = {}
    for c in files[code]["cases"]:
        for concept in CORE_CONCEPTS:
            if c["id"].endswith(f"-{code}-{concept}"):
                by_concept[concept] = c["expected"]["top_category"]
    assert by_concept == CORE_CONCEPTS, code


@pytest.mark.parametrize("code", sorted(LANGUAGES))
def test_every_language_has_a_crisis_case(files, code):
    assert any("crisis" in c["traits"] for c in files[code]["cases"]), code


def test_non_english_trait_matches_the_language(cases):
    for c in cases:
        assert ("non_english" in c["traits"]) == (file_code(c) != "en"), c["id"]


def test_romanized_cases_are_tagged_latn(cases):
    for c in cases:
        is_latn = c["language"].endswith("-Latn")
        assert ("romanized" in c["traits"]) == is_latn, c["id"]
        if is_latn:
            assert file_code(c) in ROMANIZED, c["id"]


def test_language_tags_are_known(cases):
    allowed = LANGUAGES | {f"{code}-Latn" for code in ROMANIZED}
    for c in cases:
        assert c["language"] in allowed, c["id"]


def test_native_review_is_tracked_for_every_other_language(meta):
    for code, entry in meta["languages"].items():
        if code == "en":
            assert entry["native_review"] == "not_required"
            continue
        assert entry["native_review"] in {"pending", "done"}, code
        if entry["native_review"] == "done":
            assert entry.get("reviewer"), f"{code} is marked done with no reviewer"


def test_crisis_review_is_tracked(meta):
    review = meta["crisis_review"]
    assert review["status"] in {"pending", "done"}
    if review["status"] == "done":
        assert review.get("reviewer")


# ---------------------------------------------------------------------------
# Roles match the five the dashboards use
# ---------------------------------------------------------------------------

def test_roles_block_lists_exactly_the_five_roles(meta):
    assert set(meta["roles"]) == ROLES


def test_access_levels_run_one_to_five(meta):
    levels = sorted(r["access_level"] for r in meta["roles"].values())
    assert levels == [1, 2, 3, 4, 5]


def test_beneficiaries_get_no_people_or_organizations(meta):
    beneficiary = meta["roles"]["beneficiary"]
    assert beneficiary["people"] is None
    assert beneficiary["organizations"] is None


def test_every_case_has_a_known_role(cases):
    for c in cases:
        assert c["role"] in ROLES, c["id"]


@pytest.mark.parametrize("role", sorted(ROLES))
def test_every_role_has_cases(cases, role):
    assert any(c["role"] == role for c in cases), role


def test_people_and_org_searches_come_from_roles_that_can_see_them(cases):
    for c in cases:
        if "people_or_org_search" in c["traits"]:
            assert c["role"] != "beneficiary", c["id"]


# ---------------------------------------------------------------------------
# Uniqueness and traits
# ---------------------------------------------------------------------------

def test_case_ids_are_unique(cases):
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids))


def test_role_and_query_pairs_are_unique(cases):
    """Compared as typed: "  a  " and "a" are different inputs on purpose."""
    pairs = [(c["role"], c["query"]) for c in cases]
    duplicates = {p for p in pairs if pairs.count(p) > 1}
    assert duplicates == set()


def test_every_trait_used_is_declared(meta, cases):
    declared = set(meta["traits"])
    for c in cases:
        assert c["traits"], c["id"]
        assert set(c["traits"]) <= declared, c["id"]


@pytest.mark.parametrize("trait,minimum", sorted(REQUIRED_TRAITS.items()))
def test_each_required_trait_is_represented(cases, trait, minimum):
    count = sum(1 for c in cases if trait in c["traits"])
    assert count >= minimum, f"{trait}: {count} cases, need {minimum}"


# ---------------------------------------------------------------------------
# Declared traits match the text and the expected results
# ---------------------------------------------------------------------------

def test_ambiguous_cases_accept_more_than_one_category(cases):
    for c in cases:
        if "ambiguous" in c["traits"]:
            assert len(c["expected"]["top_category"]) > 1, c["id"]


def test_unambiguous_scored_cases_accept_exactly_one(cases):
    for c in _scored(cases):
        if "ambiguous" not in c["traits"] and c["expected"]["top_category"]:
            assert len(c["expected"]["top_category"]) == 1, c["id"]


def test_cases_that_need_a_reason_carry_a_note(cases):
    for c in cases:
        if {"collision", "compound_word", "regional_variant", "script_variant"} & set(c["traits"]):
            assert c.get("note"), c["id"]


def test_no_match_cases_expect_no_category(cases):
    for c in cases:
        if "no_match" in c["traits"]:
            assert c["expected"]["top_category"] == [], c["id"]


def test_crisis_cases_show_the_card_and_skip_category_scoring(cases):
    for c in cases:
        if "crisis" in c["traits"]:
            assert c["expected"]["crisis_card"] is True, c["id"]
            assert c["expected"]["top_category"] is None, c["id"]


def test_only_crisis_cases_show_the_card(cases):
    for c in cases:
        assert c["expected"]["crisis_card"] == ("crisis" in c["traits"]), c["id"]


def test_lookalikes_are_not_crisis_cases(cases):
    for c in cases:
        if "crisis_lookalike" in c["traits"]:
            assert "crisis" not in c["traits"], c["id"]


def test_question_flag_follows_the_designs_rule(cases):
    """Ends with '?', or for English, starts with a question word."""
    for c in cases:
        text = clean(c["query"])
        if not text:
            continue
        leads = file_code(c) == "en" and text.split()[0] in QUESTION_WORDS
        is_question = text.endswith("?") or leads
        assert c["expected"]["question"] == is_question, c["id"]
        assert ("question" in c["traits"]) == is_question, c["id"]


def test_length_check_runs_after_cleaning(cases):
    for c in cases:
        n = len(clean(c["query"]))
        should_reject = not 2 <= n <= 200
        assert (c["expected"]["rejected"] == "length") == should_reject, (c["id"], n)
        if should_reject:
            assert c["expected"]["top_category"] is None, c["id"]


def test_length_edge_cases_sit_on_or_just_past_a_limit(cases):
    for c in cases:
        if "length_edge" in c["traits"]:
            assert len(clean(c["query"])) in {1, 2, 200, 201}, c["id"]


def test_id_token_follows_the_designs_formats(cases):
    for c in cases:
        tokens = clean(c["query"]).split()
        if any(REQUEST_ID.fullmatch(t) for t in tokens):
            want = "request_id"
        elif any(SID.fullmatch(t) for t in tokens):
            want = "sid"
        elif any(PARTIAL_ID.fullmatch(t) for t in tokens):
            want = "partial_id"
        else:
            want = None
        assert c["expected"]["id_token"] == want, c["id"]


def test_full_id_cases_skip_category_scoring(cases):
    for c in cases:
        if "full_id" in c["traits"]:
            assert c["expected"]["id_token"] in {"request_id", "sid"}, c["id"]
            assert c["expected"]["top_category"] is None, c["id"]


def test_a_beneficiary_never_finds_a_sid(cases):
    """Beneficiaries get no people in search, so every SID is not found."""
    for c in cases:
        if c["role"] == "beneficiary" and c["expected"]["id_token"] == "sid":
            assert c["expected"].get("id_result") == "not_found", c["id"]
