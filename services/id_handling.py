"""ID handling for the navbar search (#273, Saayam Search Design step 4).

- A full Request ID (REQ-00-000-001-0042) or SID (SID-00-000-001-042) opens that
  record if the role can see it, and otherwise behaves as not found.
- Part of an ID (4 or more digits, such as 0042) matches only inside the role's
  partial ID scope, as an exact digit match, never fuzzily.
- ID lookups are rate limited per user (30 a minute by default).
- A full Request ID the database doesn't have is tried in the S3 archive
  (design step 7) before it counts as not found. The archive is tried only
  when the database returns nothing, the same role checks apply, and the
  result is marked archived.

The database is not needed yet: everything goes through the IdStore interface,
which gets a real implementation once database#262 lands. The archive goes
through the ArchiveStore interface, which gets a real S3 implementation once
the Data team shares how an archived request is found.
"""
import logging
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

logger = logging.getLogger(__name__)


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


# ---------- data the archive will provide ----------

@dataclass(frozen=True)
class ArchivedRequest:
    """A help request the Data team's LRU job moved to S3. It keeps the people
    on the request, so the role checks work without the database rows."""
    id: str
    status: str
    creator_sid: str = ""
    beneficiary_sid: str = ""
    volunteers_assigned: tuple[str, ...] = ()
    category: str = ""


class ArchiveStore(Protocol):
    """What ID handling needs from the S3 archive. A full Request ID is one
    direct lookup. Stubbed until the Data team shares the archive format."""

    def get_archived_request(self, request_id: str) -> Optional[ArchivedRequest]: ...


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


def archived_request_view(record: ArchivedRequest, user_sid: str,
                          role: str) -> Optional[str]:
    """Same rules as request_view, using the people kept with the archived
    record instead of the database's own and managed request lists."""
    if record.status == "DELETED":
        return None
    if role in STEWARD_AND_ABOVE:
        return "full"
    if user_sid and user_sid in (record.creator_sid, record.beneficiary_sid):
        return "full"
    if role == VOLUNTEER and user_sid and user_sid in record.volunteers_assigned:
        return "full"
    if record.status in OPEN_STATUSES:
        return "summary"
    return None


def lookup_archive(request_id: str, user_sid: str, role: str,
                   archive: Optional[ArchiveStore]):
    """Try the archive for one full Request ID. Returns (record, view), or
    (None, None) when it is missing, not visible, or the archive fails."""
    if archive is None:
        return None, None
    try:
        record = archive.get_archived_request(request_id)
    except Exception as error:  # archive down: count the ID as not found
        logger.warning("archive lookup skipped: error=%s", type(error).__name__)
        return None, None
    if record is None:
        return None, None
    return record, archived_request_view(record, user_sid, role)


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
    open_record: Optional[object] = None  # RequestRecord, ArchivedRequest or PersonRecord
    view: Optional[str] = None            # 'full', 'summary' or 'public'
    archived: bool = False                # True when open_record came from the archive
    id_matches: list[str] = field(default_factory=list)
    rate_limited: bool = False


def handle_ids(q: str, user_sid: str, role: str, store: IdStore,
               limiter: RateLimiter,
               archive: Optional[ArchiveStore] = None) -> IdResult:
    """Run on the cleaned text. If open_record is set, the caller opens it and
    stops; otherwise the normal search continues with id_matches added.
    archive is optional: without it, ID handling works exactly as before."""
    result = IdResult()
    for token in q.split():
        kind = classify_token(token)
        if kind is None:
            continue
        if not limiter.allow(user_sid):
            result.rate_limited = True
            break

        if kind == "request":
            request_id = normalize_id(token)
            record = store.get_request(request_id)
            if record is None:  # only then try the archive (step 7)
                archived, view = lookup_archive(request_id, user_sid, role, archive)
                if view:
                    return IdResult(open_record=archived, view=view, archived=True)
                continue
            view = request_view(record, user_sid, role, store)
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
