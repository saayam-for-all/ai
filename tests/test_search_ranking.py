"""Ranking and the reason on each navbar search result (issue #273, step 7).

Pure functions only: no database, no network. `now` is fixed so the
"updated in the last 7 days" boost and the tie-breaks are deterministic.
"""
from datetime import datetime, timedelta, timezone

import pytest

from services.search_ranking import (
    ALL_WORDS,
    CATEGORY_ONLY,
    CLOSE_SPELLING,
    EXACT_PHRASE,
    PARENT_CATEGORY_BOOST,
    RECENT_OPEN_BOOST,
    SAME_CATEGORY_BOOST,
    SIBLING_CATEGORY_BOOST,
    SOME_WORDS,
    STARTS_WITH,
    rank_results,
    reason_text,
)

pytestmark = pytest.mark.unit

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
NAMES = {
    "2": "CLOTHING_ASSISTANCE",
    "2.1": "DONATE_CLOTHES",
    "2.2": "BORROW_CLOTHES",
    "1.1": "FOOD_ASSISTANCE",
}


def request(req_id, subject, cat="9.9", status_id=0, days_ago=30):
    return {
        "req_id": req_id,
        "req_subj": subject,
        "req_cat_id": cat,
        "req_status_id": status_id,
        "submission_date": (NOW - timedelta(days=days_ago)).replace(tzinfo=None),
        "relevance_score": 0.5,
    }


def rank_requests(query, rows, **kwargs):
    out = rank_results(query, {"help_requests": rows}, now=NOW,
                       category_names=NAMES, **kwargs)
    return out["sections"][0]["results"] if out["sections"] else []


def points_of(query, subject, **kwargs):
    return rank_requests(query, [request("REQ-1", subject)], **kwargs)[0]["points"]


# --- the match score -------------------------------------------------------


class TestMatch:
    def test_exact_phrase_in_the_subject(self):
        assert points_of("winter jackets", "Giving away winter jackets") == EXACT_PHRASE

    def test_phrase_ignores_punctuation_and_case(self):
        assert points_of("winter jackets", "WINTER, jackets!") == EXACT_PHRASE

    def test_every_word_in_any_order(self):
        assert points_of("jackets winter", "Giving away winter jackets") == ALL_WORDS

    def test_stopwords_do_not_have_to_match(self):
        assert points_of("help for winter jackets", "Jackets for the winter") == ALL_WORDS

    def test_subject_starts_with_the_text_while_typing(self):
        assert points_of("winter jack", "Winter jackets for kids") == STARTS_WITH

    def test_some_of_the_words(self):
        assert points_of("winter boots", "Giving away winter jackets") == SOME_WORDS

    def test_only_its_help_category(self):
        rows = [request("REQ-1", "Need a coat", cat="2.1")]
        result = rank_requests("donat winter cloths", rows, categories=["2.1"])[0]
        assert result["points"] == CATEGORY_ONLY + SAME_CATEGORY_BOOST
        assert result["reasons"][0] == {
            "code": "category_only", "field": "subject", "category_id": "2.1"}

    def test_anything_else_the_database_returned_is_close_spelling(self):
        assert points_of("wintr", "Giving away winter jackets") == CLOSE_SPELLING

    def test_spelling_fixed_words_are_used_for_every_word(self):
        rows = [request("REQ-1", "Donate winter clothes")]
        result = rank_requests("donat winter cloths", rows,
                               words=["donate", "winter", "clothes"])[0]
        assert result["points"] == ALL_WORDS

    def test_a_raw_word_still_counts_towards_some_words(self):
        rows = [request("REQ-1", "Cloths for the winter")]
        result = rank_requests("cloths boots", rows, words=["clothes", "boots"])[0]
        assert result["points"] == SOME_WORDS

    def test_non_latin_script(self):
        assert points_of("ropa de invierno", "Necesito ropa de invierno") == EXACT_PHRASE
        assert points_of("कपड़े", "सर्दियों के कपड़े चाहिए") == EXACT_PHRASE


# --- boosts ----------------------------------------------------------------


class TestBoosts:
    def test_same_sibling_and_parent_category(self):
        rows = [
            request("REQ-1", "coat", cat="2.1"),
            request("REQ-2", "coat", cat="2.2"),
            request("REQ-3", "coat", cat="2"),
            request("REQ-4", "coat", cat="1.1"),
        ]
        out = {r["id"]: r["points"] for r in rank_requests("coat", rows, categories=["2.1"])}
        assert out == {
            "REQ-1": EXACT_PHRASE + SAME_CATEGORY_BOOST,
            "REQ-2": EXACT_PHRASE + SIBLING_CATEGORY_BOOST,
            "REQ-3": EXACT_PHRASE + PARENT_CATEGORY_BOOST,
            "REQ-4": EXACT_PHRASE,
        }

    def test_top_level_categories_are_not_siblings(self):
        rows = [request("REQ-1", "coat", cat="1")]
        assert rank_requests("coat", rows, categories=["2"])[0]["points"] == EXACT_PHRASE

    def test_general_category_gets_no_boost(self):
        rows = [request("REQ-1", "coat", cat="0.0.0.0.0")]
        result = rank_requests("coat", rows, categories=["0.0.0.0.0"])[0]
        assert result["points"] == EXACT_PHRASE

    def test_no_categories_means_no_category_boost(self):
        assert points_of("coat", "coat") == EXACT_PHRASE

    @pytest.mark.parametrize("status_id", [0, 1, 2])
    def test_open_and_recent_gets_the_boost(self, status_id):
        rows = [request("REQ-1", "coat", status_id=status_id, days_ago=2)]
        result = rank_requests("coat", rows)[0]
        assert result["points"] == EXACT_PHRASE + RECENT_OPEN_BOOST
        assert {"code": "recent", "days_ago": 2} in result["reasons"]

    @pytest.mark.parametrize("status_id", [3, 4, 6, 7])
    def test_closed_requests_get_no_recent_boost(self, status_id):
        rows = [request("REQ-1", "coat", status_id=status_id, days_ago=1)]
        assert rank_requests("coat", rows)[0]["points"] == EXACT_PHRASE

    def test_status_name_works_as_well_as_the_id(self):
        row = request("REQ-1", "coat", days_ago=1)
        del row["req_status_id"]
        row["req_status"] = "IN_PROGRESS"
        assert rank_requests("coat", [row])[0]["points"] == EXACT_PHRASE + RECENT_OPEN_BOOST

    def test_exactly_seven_days_still_counts_eight_does_not(self):
        rows = [request("REQ-7", "coat", days_ago=7), request("REQ-8", "coat", days_ago=8)]
        out = {r["id"]: r["points"] for r in rank_requests("coat", rows)}
        assert out == {"REQ-7": EXACT_PHRASE + RECENT_OPEN_BOOST, "REQ-8": EXACT_PHRASE}

    def test_a_future_date_gets_no_boost(self):
        rows = [request("REQ-1", "coat", days_ago=-1)]
        assert rank_requests("coat", rows)[0]["points"] == EXACT_PHRASE

    def test_last_updated_date_wins_over_submission_date(self):
        row = request("REQ-1", "coat", days_ago=40)
        row["last_updated_date"] = (NOW - timedelta(days=1)).isoformat()
        assert rank_requests("coat", [row])[0]["points"] == EXACT_PHRASE + RECENT_OPEN_BOOST


# --- the worked example from the design -----------------------------------


def test_design_worked_example():
    """A Volunteer types "donat winter cloths" (Saayam Search Design)."""
    rows = [
        request("REQ-B", "Winter clothes for two kids", cat="2.2", days_ago=21),
        request("REQ-A", "Giving away winter jackets", cat="2.1", days_ago=2),
    ]
    results = rank_requests(
        "donat winter cloths", rows,
        categories=["2.1", "2.2", "2"],
        words=["donate", "winter", "clothes"],
    )
    assert [(r["id"], r["points"]) for r in results] == [("REQ-A", 90), ("REQ-B", 70)]
    assert results[0]["reason_text"] == (
        "some of your words in the subject, "
        "same help category: Donate Clothes, updated 2 days ago"
    )
    assert results[1]["reason_text"] == (
        "some of your words in the subject, related help category: Borrow Clothes"
    )


# --- ordering and ties -----------------------------------------------------


class TestOrdering:
    def test_ties_go_to_the_latest_update_then_the_id(self):
        rows = [
            request("REQ-3", "coat", status_id=3, days_ago=5),
            request("REQ-2", "coat", status_id=3, days_ago=1),
            request("REQ-1", "coat", status_id=3, days_ago=5),
        ]
        assert [r["id"] for r in rank_requests("coat", rows)] == ["REQ-2", "REQ-1", "REQ-3"]

    def test_a_row_without_a_date_sorts_after_dated_ties(self):
        undated = request("REQ-0", "coat", status_id=3)
        del undated["submission_date"]
        rows = [undated, request("REQ-9", "coat", status_id=3, days_ago=100)]
        assert [r["id"] for r in rank_requests("coat", rows)] == ["REQ-9", "REQ-0"]

    def test_same_input_in_any_order_gives_the_same_output(self):
        rows = [request(f"REQ-{i}", "coat", days_ago=i % 3) for i in range(6)]
        forward = [r["id"] for r in rank_requests("coat", rows)]
        backward = [r["id"] for r in rank_requests("coat", list(reversed(rows)))]
        assert forward == backward

    def test_sections_come_best_match_first(self):
        out = rank_results(
            "riverside",
            {
                "help_requests": [request("REQ-1", "Help near the river side park")],
                "people": [{"user_id": "SID-1", "full_name": "Riverside"}],
            },
            now=NOW,
        )
        assert [s["type"] for s in out["sections"]] == ["people", "help_requests"]
        assert out["best_points"] == EXACT_PHRASE

    def test_section_ties_keep_the_fixed_type_order(self):
        out = rank_results(
            "ana",
            {
                "organizations": [{"org_id": "ORG-1", "org_name": "Ana"}],
                "people": [{"user_id": "SID-1", "full_name": "Ana"}],
            },
            now=NOW,
        )
        assert [s["type"] for s in out["sections"]] == ["people", "organizations"]


class TestOrganizations:
    def test_contributors_then_collaborators_then_everyone_by_points(self):
        orgs = [
            {"org_id": "ORG-1", "org_name": "Food Bank of Nashville"},
            {"org_id": "ORG-2", "org_name": "Food Bank", "is_collaborator": True},
            {"org_id": "ORG-3", "org_name": "Nashville Food", "is_contributor": True},
            {"org_id": "ORG-4", "org_name": "Food Bank", "is_contributor": True},
        ]
        out = rank_results("food bank", {"organizations": orgs}, now=NOW)
        ids = [r["id"] for r in out["sections"][0]["results"]]
        assert ids == ["ORG-4", "ORG-3", "ORG-2", "ORG-1"]

    def test_works_before_the_flags_exist(self):
        orgs = [
            {"org_id": "ORG-2", "org_name": "Food Pantry"},
            {"org_id": "ORG-1", "org_name": "Food Bank"},
        ]
        out = rank_results("food bank", {"organizations": orgs}, now=NOW)
        assert [r["id"] for r in out["sections"][0]["results"]] == ["ORG-1", "ORG-2"]

    def test_people_and_organizations_get_no_request_boosts(self):
        out = rank_results(
            "ana",
            {"people": [{"user_id": "SID-1", "full_name": "Ana", "req_cat_id": "2.1"}]},
            categories=["2.1"],
            now=NOW,
        )
        result = out["sections"][0]["results"][0]
        assert result["points"] == EXACT_PHRASE
        assert result["reason_text"] == "exact phrase in the name"


# --- shape and edge cases --------------------------------------------------


class TestShape:
    def test_nothing_found(self):
        assert rank_results("coat", {}, now=NOW) == {"sections": [], "best_points": 0}

    def test_empty_sections_are_left_out(self):
        out = rank_results("coat", {"help_requests": [], "people": []}, now=NOW)
        assert out == {"sections": [], "best_points": 0}

    def test_unknown_type_is_skipped(self):
        out = rank_results("coat", {"pets": [{"id": 1}]}, now=NOW)
        assert out["sections"] == []

    def test_rows_that_are_not_mappings_are_skipped(self):
        out = rank_results("coat", {"help_requests": [None, "x", request("REQ-1", "coat")]}, now=NOW)
        assert [r["id"] for r in out["sections"][0]["results"]] == ["REQ-1"]

    def test_missing_subject_is_close_spelling(self):
        row = request("REQ-1", None)
        assert rank_requests("coat", [row])[0]["points"] == CLOSE_SPELLING

    def test_result_keeps_the_original_row_and_a_serialisable_date(self):
        row = request("REQ-1", "coat")
        result = rank_requests("coat", [row])[0]
        assert result["row"] is row
        assert result["updated_at"] == "2026-11-10T12:00:00+00:00"

    def test_best_points_drives_the_under_50_fallback(self):
        out = rank_results("coat", {"help_requests": [request("REQ-1", "Need a jacket", cat="2.1")]},
                           categories=["2.1"], now=NOW)
        # category only (40) plus same category (20)
        assert out["best_points"] == CATEGORY_ONLY + SAME_CATEGORY_BOOST

    def test_now_defaults_to_the_clock(self):
        out = rank_results("coat", {"help_requests": [request("REQ-1", "coat")]})
        assert out["best_points"] == EXACT_PHRASE


class TestReasonText:
    def test_category_names_fall_back_to_the_id(self):
        assert reason_text([{"code": "same_category", "category_id": "7.7"}]) == (
            "same help category: 7.7")

    def test_day_wording(self):
        assert reason_text([{"code": "recent", "days_ago": 0}]) == "updated today"
        assert reason_text([{"code": "recent", "days_ago": 1}]) == "updated 1 day ago"

    def test_unknown_codes_are_ignored(self):
        assert reason_text([{"code": "something_new"}]) == ""


# --- the same folding as step 5 (services/search_text.py) -------------------


class TestFolding:
    """Words are split the way step 5 splits them, so a match doesn't depend
    on accents, letter forms, apostrophes or vowel signs, and Chinese, which
    has no spaces, still matches."""

    @pytest.mark.parametrize("query, subject", [
        ("fontaneria urgente", "Fontanería urgente en casa"),
        ("moebel abholen", "Möbel abholen und spenden"),
        ("dont have food", "Don't have food for tonight"),
        ("أريد طعام", "اريد طعام للعائلة"),
        ("数学辅导", "需要数学辅导老师"),
    ])
    def test_an_exact_phrase_in_any_spelling_or_script(self, query, subject):
        assert points_of(query, subject) == EXACT_PHRASE

    def test_chinese_words_in_any_order(self):
        assert points_of("辅导 数学", "需要数学辅导老师") == ALL_WORDS

    def test_a_shared_letter_is_not_a_shared_word(self):
        # "पानी" (water) and "पैसे" (money) share only the letter प.
        assert points_of("पानी", "पैसे नहीं हैं") == CLOSE_SPELLING

    def test_text_that_folds_to_nothing_is_not_a_prefix_of_everything(self):
        assert points_of("!!", "Anything at all") == CLOSE_SPELLING
