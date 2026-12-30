"""Navbar search: query cleanup and the parallel result fetch (issue #273).

The searches are passed in as functions, so this needs no database; the real
scoped searches from database#262 plug in without changes here.
"""
from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any, Callable, Mapping

logger = logging.getLogger(__name__)

MIN_QUERY_LENGTH = 2
MAX_QUERY_LENGTH = 200
DEFAULT_TIMEOUT_S = 0.3

_WHITESPACE_RE = re.compile(r"\s+")

# A search for one result type: takes the cleaned query, returns a list of rows.
Fetcher = Callable[[str], list]


class InvalidQuery(ValueError):
    """The query is not a string, or is outside 2 to 200 characters once cleaned."""


def normalize_query(text: Any) -> str:
    """Return `text` lowercased, trimmed and with whitespace runs collapsed.

    The length check runs on the cleaned text, so "  a  " is one character and
    is rejected, and padding cannot push a long query under the limit.
    """
    if not isinstance(text, str):
        raise InvalidQuery("Search query must be a string")

    cleaned = _WHITESPACE_RE.sub(" ", text.lower()).strip()

    if len(cleaned) < MIN_QUERY_LENGTH:
        raise InvalidQuery(
            f"Search query must be at least {MIN_QUERY_LENGTH} characters"
        )
    if len(cleaned) > MAX_QUERY_LENGTH:
        raise InvalidQuery(
            f"Search query must be at most {MAX_QUERY_LENGTH} characters"
        )
    return cleaned


def fetch_all(
    query: str,
    fetchers: Mapping[str, Fetcher],
    timeout_s: float = DEFAULT_TIMEOUT_S,
) -> dict:
    """Run every fetcher in parallel and keep what finishes within `timeout_s`.

    Returns {"results": {type: list}, "skipped": [type, ...]}. A type is
    skipped when it is still running at the cutoff, raises, or returns
    something that is not a list. `skipped` keeps the order of `fetchers`, so
    the response is stable for the same inputs.

    The executor is shut down with wait=False. Leaving a `with` block would
    wait for every thread, and one slow search would then block the response,
    which is exactly what the cutoff exists to prevent. A thread that is still
    running finishes in the background and its result is dropped.
    """
    if timeout_s <= 0:
        raise ValueError("timeout_s must be positive")

    results: dict[str, list] = {}
    skipped: list[str] = []

    if not fetchers:
        return {"results": results, "skipped": skipped}

    executor = ThreadPoolExecutor(
        max_workers=len(fetchers), thread_name_prefix="search-fetch"
    )
    try:
        futures = {
            name: executor.submit(fetcher, query)
            for name, fetcher in fetchers.items()
        }
        wait(futures.values(), timeout=timeout_s)

        for name, future in futures.items():
            if not future.done():
                logger.warning("search fetch timed out: type=%s", name)
                skipped.append(name)
                continue

            error = future.exception()
            if error is not None:
                # The class name diagnoses the failure; the message could quote
                # the query or a database row, so it stays out of the log.
                logger.warning(
                    "search fetch failed: type=%s error=%s",
                    name,
                    type(error).__name__,
                )
                skipped.append(name)
                continue

            rows = future.result()
            if not isinstance(rows, list):
                logger.warning(
                    "search fetch returned %s, not a list: type=%s",
                    type(rows).__name__,
                    name,
                )
                skipped.append(name)
                continue

            results[name] = rows
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

    return {"results": results, "skipped": skipped}