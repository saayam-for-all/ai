"""The navbar search (#273): one function for suggestions while typing and
results on Enter.

    search(text, caller, store, mode="results")   # mode="suggest" while typing

runs the design's steps:

1. Clean the text (services/search_service.normalize_query): 2 to 200 characters.
2. The role comes from the login's Cognito groups, the ones the dashboards use,
   read from the ID token once its signature is checked
   (services/cognito_token.py), never from the request. The highest group
   wins; no group means Beneficiary, as in the web app.
3. Crisis words (services/crisis_words.py) put the Emergency Contacts card on
   top. The web app shows the card with numbers from our Emergency Contacts
   data, never from AI, and the search still runs.
4. IDs (services/id_handling.py): a full Request ID or SID the role can see
   opens that record; a partial ID matches only inside the role's scope.
5. Help categories (services/search_categories.py), with no AI.
6. Help requests, people and organizations are fetched in parallel
   (services/search_service.fetch_all); a type slower than 300 ms is left out.
   Beneficiaries search help requests only.
7. The archive lookup waits on the Data team's archive format.
8. Rank (services/search_ranking.py). Every row is checked against what the
   role's dashboards show, whatever the database returned, and only the
   fields that role sees are returned.
9. The fallback is flagged when the best score is under 50 or the text is a
   question. No AI is called: Product decides whether the AI fallback ships
   in 1.0.

Nothing here stores or logs the search text.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from typing import Any, Mapping, Optional, Protocol

from services.crisis_words import crisis_kinds
from services.id_handling import (
    ADMIN,
    BENEFICIARY,
    OPEN_STATUSES,
    STEWARD,
    STEWARD_AND_ABOVE,
    SUPER_ADMIN,
    VOLUNTEER,
    IdResult,
    IdStore,
    PersonRecord,
    RateLimiter,
    handle_ids,
)
from services.search_categories import to_help_categories
from services.search_ranking import HELP_REQUESTS, ORGANIZATIONS, PEOPLE, rank_results
from services.search_service import (
    DEFAULT_TIMEOUT_S,
    InvalidQuery,
    fetch_all,
    normalize_query,
)
from utils.predict_category_list import help_categories

logger = logging.getLogger(__name__)

# The web app's Cognito groups (src/utils/rbac.js) and the access levels
# 1 to 5 from the user_categories table.
ROLE_BY_GROUP = {
    "Beneficiaries": BENEFICIARY,
    "Volunteers": VOLUNTEER,
    "Stewards": STEWARD,
    "Admins": ADMIN,
    "SuperAdmins": SUPER_ADMIN,
}
ACCESS_LEVEL = {BENEFICIARY: 1, VOLUNTEER: 2, STEWARD: 3, ADMIN: 4, SUPER_ADMIN: 5}

LIMITS = {"results": 20, "suggest": 3}
FALLBACK_BELOW = 50
MAX_CATEGORIES = 5

DELETED_STATUS = "DELETED"
VOLUNTEER_LEVEL = ACCESS_LEVEL[VOLUNTEER]

_DEFAULT_LIMITER = RateLimiter()


class SearchStore(IdStore, Protocol):
    """What the search reads from the database (services/search_store.py)."""

    def user_id_for_email(self, email: str) -> Optional[str]: ...
    def category_levels(self) -> dict: ...
    def status_names(self) -> dict: ...
    def help_requests(self, query: str, user_id: Optional[str], access_level: int,
                      limit: int) -> list[dict]: ...
    def people(self, query: str, user_id: Optional[str], access_level: int,
               limit: int) -> list[dict]: ...
    def organizations(self, query: str, access_level: int, limit: int) -> list[dict]: ...


@dataclass(frozen=True)
class Caller:
    """The signed-in person, from the login's claims."""

    role: str
    email: Optional[str] = None
    groups: tuple = ()


# ---------- step 2: the role from the login ----------

def parse_groups(value: Any) -> tuple:
    """Cognito groups as a tuple. ID tokens carry a list; one string,
    "[Admins Volunteers]" or "Admins,Volunteers", is read the same way."""
    if value is None:
        return ()
    items = value if isinstance(value, (list, tuple)) else re.split(r"[\s,]+", str(value).strip().strip("[]"))
    cleaned = (str(item).strip().strip('"') for item in items)
    return tuple(item for item in cleaned if item)


def role_from_groups(groups) -> str:
    roles = [ROLE_BY_GROUP[g] for g in groups if g in ROLE_BY_GROUP]
    return max(roles, key=ACCESS_LEVEL.__getitem__) if roles else BENEFICIARY


def caller_from_claims(claims: Mapping[str, Any]) -> Caller:
    """The caller from a verified ID token's claims (services/cognito_token.py).

    Never pass claims from requestContext: through a non-proxy method the
    caller writes the whole event. The email finds the caller's own records,
    so it is used only once Cognito has verified it.
    """
    groups = parse_groups(claims.get("cognito:groups"))
    email = claims.get("email")
    verified = claims.get("email_verified") in (True, "true")
    email = email.strip().lower() if verified and isinstance(email, str) and "@" in email else None
    return Caller(role=role_from_groups(groups), email=email, groups=groups)


# ---------- the search ----------

class _CallerLimiter:
    """Counts ID lookups against the caller, even before their user ID is known."""

    def __init__(self, limiter: RateLimiter, key: str):
        self._limiter = limiter
        self._key = key

    def allow(self, _user_sid: str) -> bool:
        return self._limiter.allow(self._key)


def _user_id(store: SearchStore, caller: Caller) -> Optional[str]:
    if not caller.email:
        return None
    try:
        return store.user_id_for_email(caller.email)
    except Exception as error:  # the search goes on without the caller's own rows
        logger.warning("search user lookup failed: error=%s", type(error).__name__)
        return None


def _status_id(row: Mapping[str, Any]) -> Optional[int]:
    try:
        return int(row.get("req_status_id"))
    except (TypeError, ValueError):
        return None


def _help_requests(store: SearchStore, user_id: Optional[str], role: str, level: int,
                   limit: int, query: str) -> list:
    rows = store.help_requests(query, user_id, level, limit)
    if not rows:
        return []
    names = store.status_names()
    full_ids: Optional[set] = None  # None: the role sees every request in full
    if role not in STEWARD_AND_ABOVE:
        full_ids = set(store.own_request_ids(user_id)) if user_id else set()
        if role == VOLUNTEER and user_id:
            full_ids |= store.managed_request_ids(user_id)
    kept = []
    for row in rows:
        # By name, never by number: the numbers differ between the Request
        # service and the database repo. A status with no name stays hidden.
        status = names.get(_status_id(row))
        if not status or status == DELETED_STATUS:
            continue
        if full_ids is None or str(row.get("req_id")) in full_ids:
            view = "full"
        elif status in OPEN_STATUSES:
            view = "summary"  # as in Others' Requests
        else:
            continue  # resolved or cancelled: only for the people on it
        kept.append({**row, "_view": view, "req_status": status})
    return kept


def _people(store: SearchStore, user_id: Optional[str], role: str, level: int,
            limit: int, query: str) -> list:
    rows = store.people(query, user_id, level, limit)
    if role in (ADMIN, SUPER_ADMIN):
        return [{**row, "_view": "full"} for row in rows]
    levels = store.category_levels()
    kept = []
    for row in rows:
        if levels.get(row.get("user_category_id")) != VOLUNTEER_LEVEL:
            continue  # Stewards and Volunteers find volunteers only
        if user_id is not None and str(row.get("user_id")) == str(user_id):
            continue
        kept.append({**row, "_view": "full" if role == STEWARD else "public"})
    return kept


def _organizations(store: SearchStore, level: int, limit: int, query: str) -> list:
    return list(store.organizations(query, level, limit))


def _public_result(result_type: str, result: Mapping[str, Any]) -> dict:
    """Only the fields the role sees; never the raw database row."""
    row = result["row"]
    public = {
        "id": result["id"],
        "points": result["points"],
        "reasons": result["reasons"],
        "reason_text": result["reason_text"],
        "updated_at": result["updated_at"],
    }
    if result_type == HELP_REQUESTS:
        public.update({
            "subject": row.get("req_subj"),
            "category_id": row.get("req_cat_id"),
            "category": row.get("cat_name"),
            "location": row.get("req_loc"),
            "status": row.get("req_status"),
            "view": row.get("_view", "summary"),
        })
    elif result_type == PEOPLE:
        view = row.get("_view", "public")
        public.update({"name": row.get("full_name"), "view": view})
        if view == "full":
            public["email"] = row.get("primary_email_address")
    else:
        public.update({
            "name": row.get("org_name"),
            "city": row.get("city_name"),
            "state": row.get("state_code"),
        })
    return public


def _open_record(ids: IdResult) -> dict:
    record = ids.open_record
    if isinstance(record, PersonRecord):
        return {"type": "person", "id": record.sid, "view": ids.view}
    return {"type": "help_request", "id": record.id, "view": ids.view}


def search(text: Any, caller: Caller, store: SearchStore, mode: str = "results",
           limiter: Optional[RateLimiter] = None, now: Optional[datetime] = None,
           timeout_s: float = DEFAULT_TIMEOUT_S) -> dict:
    """Run one search for `caller`. Raises InvalidQuery for text outside 2 to
    200 characters, or for a mode other than "results" or "suggest"."""
    if mode not in LIMITS:
        raise InvalidQuery('mode must be "results" or "suggest"')
    query = normalize_query(text)
    role = caller.role if caller.role in ACCESS_LEVEL else BENEFICIARY
    level = ACCESS_LEVEL[role]

    kinds = crisis_kinds(query)
    out: dict = {
        "query": query,
        "mode": mode,
        "role": role,
        "crisis": {"show_emergency_contacts": bool(kinds), "kinds": kinds},
    }

    user_id = _user_id(store, caller)
    limiter_key = user_id or caller.email or "unknown"
    try:
        ids = handle_ids(query, user_id or "", role, store,
                         _CallerLimiter(limiter or _DEFAULT_LIMITER, limiter_key))
    except Exception as error:  # the database is down: search without IDs
        logger.warning("search id lookup skipped: error=%s", type(error).__name__)
        ids = IdResult()
    if ids.open_record is not None:
        out["open"] = _open_record(ids)
        return out

    plan = to_help_categories(query)
    out["question"] = plan.is_question
    out["categories"] = [
        {"id": c, "name": help_categories.get(c, c), "score": plan.scores[c]}
        for c in plan.categories[:MAX_CATEGORIES]
    ]
    out["id_matches"] = list(ids.id_matches)
    out["rate_limited"] = ids.rate_limited

    limit = LIMITS[mode]
    fetchers = {HELP_REQUESTS: partial(_help_requests, store, user_id, role, level, limit)}
    if role != BENEFICIARY:
        fetchers[PEOPLE] = partial(_people, store, user_id, role, level, limit)
        fetchers[ORGANIZATIONS] = partial(_organizations, store, level, limit)
    fetched = fetch_all(query, fetchers, timeout_s=timeout_s)

    ranked = rank_results(
        query,
        fetched["results"],
        categories=plan.categories,
        words=plan.words,
        category_names=help_categories,
        now=now,
    )
    out["sections"] = [
        {
            "type": section["type"],
            "best_points": section["best_points"],
            "results": [_public_result(section["type"], r) for r in section["results"]],
        }
        for section in ranked["sections"]
    ]
    out["best_points"] = ranked["best_points"]
    out["skipped"] = fetched["skipped"]

    reason = None
    if plan.is_question:
        reason = "question"
    elif ranked["best_points"] < FALLBACK_BELOW:
        reason = "low_score"
    out["fallback"] = {"needed": reason is not None, "reason": reason}
    return out
