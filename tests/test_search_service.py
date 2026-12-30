"""Query cleanup and the parallel result fetch for navbar search (issue #273).

Every fetcher here is a fake: no database, no network. The timing tests use
short sleeps and generous margins so they stay reliable on a slow CI runner.
"""

import logging
import threading
import time

import pytest

from services.search_service import (
    DEFAULT_TIMEOUT_S,
    MAX_QUERY_LENGTH,
    MIN_QUERY_LENGTH,
    InvalidQuery,
    fetch_all,
    normalize_query,
)

pytestmark = pytest.mark.unit


def _returns(rows):
    return lambda query: rows


def _sleeps(seconds, rows=None):
    def fetch(query):
        time.sleep(seconds)
        return rows if rows is not None else []

    return fetch


def _raises(error):
    def fetch(query):
        raise error

    return fetch


# --- normalize_query -------------------------------------------------------


class TestNormalizeQuery:
    def test_lowercases_trims_and_collapses_spaces(self):
        assert normalize_query("  Winter   CLOTHES ") == "winter clothes"

    def test_collapses_tabs_and_newlines(self):
        assert normalize_query("food\t\n bank") == "food bank"

    def test_keeps_non_english_text(self):
        assert normalize_query("  ROPA  de Invierno ") == "ropa de invierno"

    def test_keeps_ids_intact_apart_from_case(self):
        assert normalize_query(" SID-00-000-000-058 ") == "sid-00-000-000-058"

    @pytest.mark.parametrize("length", [MIN_QUERY_LENGTH, MAX_QUERY_LENGTH])
    def test_accepts_the_length_limits(self, length):
        assert normalize_query("a" * length) == "a" * length

    @pytest.mark.parametrize("length", [0, MIN_QUERY_LENGTH - 1, MAX_QUERY_LENGTH + 1])
    def test_rejects_lengths_outside_the_limits(self, length):
        with pytest.raises(InvalidQuery):
            normalize_query("a" * length)

    def test_length_is_checked_after_cleanup(self):
        with pytest.raises(InvalidQuery):
            normalize_query("   a   ")
        # 200 characters of text plus padding is still 200 once trimmed.
        assert len(normalize_query("   " + "a" * MAX_QUERY_LENGTH + "   ")) == MAX_QUERY_LENGTH

    def test_rejects_only_whitespace(self):
        with pytest.raises(InvalidQuery):
            normalize_query(" \t\n ")

    @pytest.mark.parametrize("value", [None, 42, 4.2, ["food"], {"q": "food"}, b"food"])
    def test_rejects_non_strings(self, value):
        with pytest.raises(InvalidQuery):
            normalize_query(value)

    def test_invalid_query_is_a_value_error(self):
        assert issubclass(InvalidQuery, ValueError)


# --- fetch_all -------------------------------------------------------------


class TestFetchAll:
    def test_all_fast_types_return(self):
        out = fetch_all(
            "food",
            {
                "requests": _returns([{"id": "REQ-1"}]),
                "people": _returns([{"id": "SID-1"}]),
                "organizations": _returns([]),
            },
        )
        assert out == {
            "results": {
                "requests": [{"id": "REQ-1"}],
                "people": [{"id": "SID-1"}],
                "organizations": [],
            },
            "skipped": [],
        }

    def test_each_fetcher_receives_the_query(self):
        seen = []

        def record(query):
            seen.append(query)
            return []

        fetch_all("winter clothes", {"requests": record, "people": record})
        assert seen == ["winter clothes", "winter clothes"]

    def test_slow_type_is_skipped_and_does_not_block_the_rest(self):
        start = time.monotonic()
        out = fetch_all(
            "food",
            {
                "requests": _returns([{"id": "REQ-1"}]),
                "people": _sleeps(1.0),
                "organizations": _returns([{"id": "ORG-1"}]),
            },
        )
        elapsed = time.monotonic() - start

        assert out["skipped"] == ["people"]
        assert out["results"] == {
            "requests": [{"id": "REQ-1"}],
            "organizations": [{"id": "ORG-1"}],
        }
        # The cutoff is 0.3 s; the slow fetcher sleeps a full second.
        assert elapsed < 0.6

    def test_types_run_in_parallel_not_one_after_another(self):
        # Three fetchers of 0.15 s each: in sequence that is 0.45 s, past the
        # cutoff. In parallel all three finish inside it.
        out = fetch_all(
            "food",
            {
                "requests": _sleeps(0.15, ["r"]),
                "people": _sleeps(0.15, ["p"]),
                "organizations": _sleeps(0.15, ["o"]),
            },
        )
        assert out["skipped"] == []
        assert out["results"] == {
            "requests": ["r"],
            "people": ["p"],
            "organizations": ["o"],
        }

    def test_failing_type_is_skipped_and_the_rest_return(self):
        out = fetch_all(
            "food",
            {
                "requests": _raises(RuntimeError("db down")),
                "people": _returns([{"id": "SID-1"}]),
            },
        )
        assert out == {"results": {"people": [{"id": "SID-1"}]}, "skipped": ["requests"]}

    def test_non_list_result_is_skipped(self):
        out = fetch_all(
            "food",
            {"requests": _returns(None), "people": _returns({"id": "SID-1"})},
        )
        assert out == {"results": {}, "skipped": ["requests", "people"]}

    def test_every_type_skipped_still_returns(self):
        out = fetch_all(
            "food",
            {"requests": _sleeps(1.0), "people": _raises(TimeoutError())},
        )
        assert out == {"results": {}, "skipped": ["requests", "people"]}

    def test_skipped_keeps_the_order_fetchers_were_given(self):
        out = fetch_all(
            "food",
            {
                "organizations": _raises(RuntimeError()),
                "requests": _sleeps(1.0),
                "people": _raises(RuntimeError()),
            },
        )
        assert out["skipped"] == ["organizations", "requests", "people"]

    def test_no_fetchers_returns_empty(self):
        assert fetch_all("food", {}) == {"results": {}, "skipped": []}

    def test_default_cutoff_is_300_ms(self):
        assert DEFAULT_TIMEOUT_S == 0.3

    def test_custom_timeout_is_respected(self):
        fetchers = {"requests": _sleeps(0.4, ["r"])}
        assert fetch_all("food", fetchers)["skipped"] == ["requests"]
        assert fetch_all("food", fetchers, timeout_s=1.0)["results"] == {"requests": ["r"]}

    @pytest.mark.parametrize("timeout_s", [0, -1])
    def test_rejects_a_non_positive_timeout(self, timeout_s):
        with pytest.raises(ValueError):
            fetch_all("food", {"requests": _returns([])}, timeout_s=timeout_s)

    def test_slow_thread_finishing_later_does_not_change_the_result(self):
        finished = threading.Event()

        def slow(query):
            time.sleep(0.5)
            finished.set()
            return ["late"]

        out = fetch_all("food", {"requests": slow, "people": _returns(["p"])})
        assert out == {"results": {"people": ["p"]}, "skipped": ["requests"]}

        assert finished.wait(2.0)
        assert out == {"results": {"people": ["p"]}, "skipped": ["requests"]}

    def test_logs_type_and_error_class_but_never_the_query_or_message(self, caplog):
        query = "my private search text"
        with caplog.at_level(logging.WARNING, logger="services.search_service"):
            fetch_all(
                query,
                {
                    "requests": _raises(RuntimeError(f"row for {query}")),
                    "people": _sleeps(1.0),
                },
            )

        assert "type=requests" in caplog.text
        assert "error=RuntimeError" in caplog.text
        assert "type=people" in caplog.text
        assert query not in caplog.text
        assert "row for" not in caplog.text