"""ID handling for the navbar search (#273, Saayam Search Design step 4).

- A full Request ID (REQ-00-000-001-0042) or SID (SID-00-000-001-042) opens that
  record if the role can see it, and otherwise behaves as not found.
- Part of an ID (4 or more digits, such as 0042) matches only inside the role's
  partial ID scope, as an exact digit match, never fuzzily.
- ID lookups are rate limited per user (30 a minute by default).

The database is not needed yet: everything goes through the IdStore interface,
which gets a real implementation once database#262 lands.
"""
import re
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Callable, Optional, Protocol

BENEFICIARY = "Beneficiary"
VOLUNTEER = "Volunteer"
STEWARD = "Steward"
ADMIN = "Admin"
SUPER_ADMIN = "Super Admin"
STEWARD_AND_ABOVE = (STEWARD, ADMIN, SUPER_ADMIN)

OPEN_STATUSES = {"CREATED", "MATCHING_VOLUNTEER", "IN_PROGRESS"}

# clean() lowercases the text before this step, so match case-insensitively.
REQUEST_ID = re.compile(r"req-\d{2}-\d{3}-\d{3}-\d{4}", re.IGNORECASE)
SID = re.compile(r"sid-\d{2}-\d{3}-\d{3}-\d{3}", re.IGNORECASE)
PARTIAL_ID = re.compile(r"\d{4,}")


# ---------- data the database will provide ----------

@dataclass(frozen=True)
class RequestRecord:
    id: str
    status: str


@dataclass(frozen=True)
class PersonRecord:
    sid: str
    role: str


class IdStore(Protocol):
    """What ID handling needs from the database. Stubbed until database#262."""

    def get_request(self, request_id: str) -> Optional[RequestRecord]: ...
    def get_person(self, sid: str) -> Optional[PersonRecord]: ...
    def own_request_ids(self, user_sid: str) -> set[str]: ...
    def managed_request_ids(self, user_sid: str) -> set[str]: ...  # volunteers_assigned
    def all_request_ids(self) -> set[str]: ...                     # excludes DELETED
    def volunteer_sids(self) -> set[str]: ...
    def all_sids(self) -> set[str]: ...


# ---------- rate limiting ----------

class RateLimiter:
    """Sliding-window limit per user. In-memory; swap for a shared store if
    the search runs on several instances."""

    def __init__(self, limit: int = 30, window_seconds: float = 60.0,
                 clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.window = window_seconds
        self.clock = clock
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, user_sid: str) -> bool:
        now = self.clock()
        with self._lock:
            hits = self._hits[user_sid]
            while hits and now - hits[0] >= self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            return True


# ---------- token classification ----------

def classify_token(token: str) -> Optional[str]:
    if REQUEST_ID.fullmatch(token):
        return "request"
    if SID.fullmatch(token):
        return "sid"
    if PARTIAL_ID.fullmatch(token):
        return "partial"
    return None


def normalize_id(token: str) -> str:
    return token.upper()


# ---------- visibility for full IDs ----------

def request_view(record: RequestRecord, user_sid: str, role: str,
                 store: IdStore) -> Optional[str]:
    """Return 'full', 'summary' or None (not visible) for one request."""
    if record.status == "DELETED":
        return None
    if role in STEWARD_AND_ABOVE:
        return "full"
    if record.id in store.own_request_ids(user_sid):
        return "full"
    if role == VOLUNTEER and record.id in store.managed_request_ids(user_sid):
        return "full"
    if record.status in OPEN_STATUSES:
        return "summary"  # as in Others' Requests
    return None  # RESOLVED / CANCELLED only for people on it and Stewards+


def person_view(person: PersonRecord, user_sid: str, role: str) -> Optional[str]:
    """Return 'full', 'public' or None for one person, per Who sees what."""
    if role in (ADMIN, SUPER_ADMIN):
        return "full"
    if role == STEWARD and person.role == VOLUNTEER:
        return "full"
    if role == VOLUNTEER and person.role == VOLUNTEER and person.sid != user_sid:
        return "public"  # public profile fields only, never contact details
    return None  # Beneficiaries: people are not in search


# ---------- partial ID scope ----------

def partial_scope(user_sid: str, role: str, store: IdStore) -> set[str]:
    """IDs a partial ID may match, from the 'Partial IDs match' column."""
    if role in (ADMIN, SUPER_ADMIN):
        return store.all_request_ids() | store.all_sids()
    if role == STEWARD:
        return store.all_request_ids() | store.volunteer_sids()
    scope = set(store.own_request_ids(user_sid))
    if role == VOLUNTEER:
        scope |= store.managed_request_ids(user_sid)
    return scope


def match_partial(digits: str, ids: set[str]) -> list[str]:
    """Exact digit match inside an ID, ignoring dashes. Never fuzzy."""
    return sorted(i for i in ids if digits in re.sub(r"\D", "", i))


# ---------- entry point ----------

@dataclass
class IdResult:
    open_record: Optional[object] = None  # RequestRecord or PersonRecord
    view: Optional[str] = None            # 'full', 'summary' or 'public'
    id_matches: list[str] = field(default_factory=list)
    rate_limited: bool = False


def handle_ids(q: str, user_sid: str, role: str, store: IdStore,
               limiter: RateLimiter) -> IdResult:
    """Run on the cleaned text. If open_record is set, the caller opens it and
    stops; otherwise the normal search continues with id_matches added."""
    result = IdResult()
    for token in q.split():
        kind = classify_token(token)
        if kind is None:
            continue
        if not limiter.allow(user_sid):
            result.rate_limited = True
            break

        if kind == "request":
            record = store.get_request(normalize_id(token))
            view = record and request_view(record, user_sid, role, store)
            if view:
                return IdResult(open_record=record, view=view)
        elif kind == "sid":
            person = store.get_person(normalize_id(token))
            view = person and person_view(person, user_sid, role)
            if view:
                return IdResult(open_record=person, view=view)
        else:  # partial
            for match in match_partial(token, partial_scope(user_sid, role, store)):
                if match not in result.id_matches:
                    result.id_matches.append(match)
        # A full ID the role can't see falls through as not found.
    return result
