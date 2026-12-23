"""Navbar search ranking and the reason on each result (#273, design step 7).

Takes the rows `search_service.fetch_all` returned for each result type and
scores them with the fixed points table in the Saayam Search Design:

    Match (one per result)                                   Points
    Exact phrase in the subject or name                          90
    Every word in the subject or name                            80
    Subject or name starts with the text                         70
    Some of the words in the subject or name                     60
    Close spelling only (the database's 0.45 similarity)         50
    Found only through its help category                         40

    Boosts (help requests only)
    Same help category as the top match / sibling / parent   +20 / +10 / +5
    Open and updated in the last 7 days                          +10

Results within a section are ordered by points, then the latest update, then
the ID, so the same text and role always give the same order. Organizations
are listed contributors first, then collaborators, then everyone else, and by
points within each group. Sections are ordered by their best result.

Like the fetch, this needs no database and makes no calls: everything it uses
arrives as arguments, and `now` can be passed in so tests are deterministic.

Every result carries `reasons`, a list of codes with their values, so the web
app can show them in each of Saayam's 12 languages, and `reason_text`, the same
reasons in English.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Mapping, Optional, Sequence

from services.search_text import fold, word_pieces

logger = logging.getLogger(__name__)

# ---------- the points table ----------

EXACT_PHRASE = 90
ALL_WORDS = 80
STARTS_WITH = 70
SOME_WORDS = 60
CLOSE_SPELLING = 50
CATEGORY_ONLY = 40

SAME_CATEGORY_BOOST = 20
SIBLING_CATEGORY_BOOST = 10
PARENT_CATEGORY_BOOST = 5
RECENT_OPEN_BOOST = 10

RECENT_DAYS = 7

# Open means CREATED, MATCHING_VOLUNTEER or IN_PROGRESS (request_status ids 0-2).
OPEN_STATUSES = {"CREATED", "MATCHING_VOLUNTEER", "IN_PROGRESS"}
OPEN_STATUS_IDS = {0, 1, 2}

# The general category matches everything, so it never earns a category boost.
GENERAL_CATEGORY = "0.0.0.0.0"

# Words that carry no meaning on their own for matching ("help for winter
# clothes" should not count "for" as a matched word).
STOPWORDS = frozenset(
    "a an and are at for from help i in is it me my need of on or please "
    "the to with".split()
)

# ---------- result types and their fields ----------
# Column names follow the database search functions (database#262):
# search_requests, search_users and search_organizations.

HELP_REQUESTS = "help_requests"
PEOPLE = "people"
ORGANIZATIONS = "organizations"

_FIELDS = {
    HELP_REQUESTS: {"id": "req_id", "text": "req_subj", "label": "subject"},
    PEOPLE: {"id": "user_id", "text": "full_name", "label": "name"},
    ORGANIZATIONS: {"id": "org_id", "text": "org_name", "label": "name"},
}

# Used only to break a tie between two sections with the same best points.
_SECTION_ORDER = (HELP_REQUESTS, PEOPLE, ORGANIZATIONS)

def _tokens(text: Any) -> list[str]:
    """Word tokens after the same folding step 5 uses (services/search_text.py),
    so accents, letter variants and apostrophes match either way ("fontaneria"
    and "Fontanería", "dont" and "Don't"), a word with vowel signs stays one
    word, and Chinese is matched by its two-character pieces."""
    if not isinstance(text, str):
        return []
    return [piece for word in fold(text).split() for piece in word_pieces(word)]


def _content(words: Iterable[str]) -> list[str]:
    kept = [w for w in words if w not in STOPWORDS]
    return kept or list(words)


def _contains_sequence(haystack: Sequence[str], needle: Sequence[str]) -> bool:
    n = len(needle)
    if n == 0 or n > len(haystack):
        return False
    return any(list(haystack[i:i + n]) == list(needle) for i in range(len(haystack) - n + 1))


# ---------- categories ----------

def _parent(category_id: Optional[str]) -> Optional[str]:
    """'2.1' -> '2'; a top-level id has no parent."""
    if not category_id or "." not in category_id:
        return None
    return category_id.rsplit(".", 1)[0]


def _category_boost(row_category: Optional[str], top_category: Optional[str]):
    """Return (points, code) for the row's help category against the top match."""
    if not row_category or not top_category:
        return 0, None
    if GENERAL_CATEGORY in (row_category, top_category):
        return 0, None
    if row_category == top_category:
        return SAME_CATEGORY_BOOST, "same_category"
    top_parent = _parent(top_category)
    if top_parent is not None and row_category == top_parent:
        return PARENT_CATEGORY_BOOST, "parent_category"
    if top_parent is not None and _parent(row_category) == top_parent:
        return SIBLING_CATEGORY_BOOST, "sibling_category"
    return 0, None


# ---------- status and time ----------

def _is_open(row: Mapping[str, Any]) -> bool:
    status = row.get("req_status")
    if isinstance(status, str):
        return status.upper() in OPEN_STATUSES
    status_id = row.get("req_status_id")
    try:
        return int(status_id) in OPEN_STATUS_IDS
    except (TypeError, ValueError):
        return False


def _as_utc(value: Any) -> Optional[datetime]:
    """Accept a datetime or an ISO 8601 string; a naive time is read as UTC."""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _updated_at(row: Mapping[str, Any]) -> Optional[datetime]:
    """The latest update. search_requests only returns submission_date today,
    so that is used until a last-updated column is added."""
    for field in ("last_updated_date", "updated_at", "submission_date"):
        when = _as_utc(row.get(field))
        if when is not None:
            return when
    return None


# ---------- scoring one result ----------

def _match(row_text: Any, query: str, match_words: Sequence[str],
           any_words: set[str], row_category: Optional[str],
           categories: Sequence[str]):
    """Return (points, code) for how the subject or name matches the text."""
    text_tokens = _tokens(row_text)
    token_set = set(text_tokens)
    query_tokens = _tokens(query)

    if _contains_sequence(text_tokens, query_tokens):
        return EXACT_PHRASE, "exact_phrase"
    if match_words and all(w in token_set for w in match_words):
        return ALL_WORDS, "all_words"
    folded_query = fold(query) if isinstance(query, str) else ""
    if isinstance(row_text, str) and folded_query and fold(row_text).startswith(folded_query):
        return STARTS_WITH, "starts_with"
    if token_set & any_words:
        return SOME_WORDS, "some_words"
    if row_category and row_category in categories:
        return CATEGORY_ONLY, "category_only"
    # The database returned the row, so it passed its 0.45 similarity cutoff.
    return CLOSE_SPELLING, "close_spelling"


def _days_ago(when: datetime, now: datetime) -> int:
    return max(0, (now - when).days)


def _score(result_type: str, row: Mapping[str, Any], query: str,
           match_words: Sequence[str], any_words: set[str],
           categories: Sequence[str], now: datetime) -> dict:
    fields = _FIELDS[result_type]
    is_request = result_type == HELP_REQUESTS
    row_category = row.get("req_cat_id") if is_request else None
    if row_category is not None:
        row_category = str(row_category)

    points, code = _match(row.get(fields["text"]), query, match_words,
                          any_words, row_category, categories)
    reasons = [{"code": code, "field": fields["label"]}]
    if code == "category_only":
        reasons[0]["category_id"] = row_category

    updated = _updated_at(row)

    if is_request:
        top = categories[0] if categories else None
        boost, boost_code = _category_boost(row_category, top)
        if boost:
            points += boost
            reasons.append({"code": boost_code, "category_id": row_category})

        if updated is not None and _is_open(row):
            age = now - updated
            if timedelta(0) <= age <= timedelta(days=RECENT_DAYS):
                points += RECENT_OPEN_BOOST
                reasons.append({"code": "recent", "days_ago": _days_ago(updated, now)})

    return {
        "type": result_type,
        "id": row.get(fields["id"]),
        "points": points,
        "reasons": reasons,
        "updated_at": updated,
        "row": row,
    }


# ---------- reasons in English ----------

def _category_label(category_id: Optional[str], names: Mapping[str, str]) -> str:
    name = names.get(category_id or "", category_id or "")
    return name.replace("_", " ").title() if name.isupper() or "_" in name else name


def _updated_label(days: int) -> str:
    if days == 0:
        return "updated today"
    if days == 1:
        return "updated 1 day ago"
    return f"updated {days} days ago"


def reason_text(reasons: Sequence[Mapping[str, Any]],
                category_names: Optional[Mapping[str, str]] = None) -> str:
    """Join a result's reason codes into one English line."""
    names = category_names or {}
    parts = []
    for reason in reasons:
        code = reason.get("code")
        field = reason.get("field", "subject")
        if code == "exact_phrase":
            parts.append(f"exact phrase in the {field}")
        elif code == "all_words":
            parts.append(f"all your words in the {field}")
        elif code == "starts_with":
            parts.append(f"{field} starts with your text")
        elif code == "some_words":
            parts.append(f"some of your words in the {field}")
        elif code == "close_spelling":
            parts.append("close spelling")
        elif code == "category_only":
            parts.append(f"help category: {_category_label(reason.get('category_id'), names)}")
        elif code == "same_category":
            parts.append(f"same help category: {_category_label(reason.get('category_id'), names)}")
        elif code == "sibling_category":
            parts.append(f"related help category: {_category_label(reason.get('category_id'), names)}")
        elif code == "parent_category":
            parts.append(f"broader help category: {_category_label(reason.get('category_id'), names)}")
        elif code == "recent":
            parts.append(_updated_label(int(reason.get("days_ago", 0))))
    return ", ".join(parts)


# ---------- ranking ----------

def _sort_key(result: dict):
    updated = result["updated_at"]
    # Newest first; a result with no date goes after every dated one.
    newest_first = -updated.timestamp() if updated is not None else float("inf")
    return (-result["points"], newest_first, str(result["id"]))


def _org_group(row: Mapping[str, Any]) -> int:
    if row.get("is_contributor"):
        return 0
    if row.get("is_collaborator"):
        return 1
    return 2


def rank_results(
    query: str,
    results: Mapping[str, Sequence[Mapping[str, Any]]],
    categories: Sequence[str] = (),
    words: Sequence[str] = (),
    category_names: Optional[Mapping[str, str]] = None,
    now: Optional[datetime] = None,
) -> dict:
    """Score, order and explain the fetched results.

    query           the cleaned text from normalize_query.
    results         fetch_all's "results": {type: [row, ...]} for the types
                    "help_requests", "people" and "organizations".
    categories      help category ids from step 5, best match first.
    words           the words after step 5's spelling fixes, if any. Matching
                    uses them in place of the raw words; a raw word can still
                    count towards "some of the words".
    category_names  {category id: name}, such as help_categories from
                    utils.predict_category_list, for the English reason text.
    now             the current time; defaults to the clock.

    Returns {"sections": [{"type", "best_points", "results": [...]}, ...],
    "best_points": int}. Each result has "id", "points", "reasons",
    "reason_text" and the original "row". Empty sections are left out, and
    best_points is 0 when nothing was found, so the caller can apply the
    "under 50" fallback rule directly.
    """
    now = _as_utc(now) if now is not None else datetime.now(timezone.utc)
    categories = [str(c) for c in categories]

    raw_words = _content(_tokens(query))
    fixed_words = _content([t for w in words for t in _tokens(w)])
    match_words = fixed_words or raw_words
    any_words = set(raw_words) | set(fixed_words)

    sections = []
    for result_type, rows in results.items():
        if result_type not in _FIELDS:
            logger.warning("search ranking skipped an unknown type: %s", result_type)
            continue
        scored = [
            _score(result_type, row, query, match_words, any_words, categories, now)
            for row in rows or []
            if isinstance(row, Mapping)
        ]
        if not scored:
            continue
        if result_type == ORGANIZATIONS:
            scored.sort(key=lambda r: (_org_group(r["row"]),) + _sort_key(r))
        else:
            scored.sort(key=_sort_key)
        for result in scored:
            result["reason_text"] = reason_text(result["reasons"], category_names)
            result["updated_at"] = (
                result["updated_at"].isoformat() if result["updated_at"] else None
            )
        sections.append({
            "type": result_type,
            "best_points": max(r["points"] for r in scored),
            "results": scored,
        })

    sections.sort(key=lambda s: (-s["best_points"], _SECTION_ORDER.index(s["type"])))
    best = max((s["best_points"] for s in sections), default=0)
    return {"sections": sections, "best_points": best}
