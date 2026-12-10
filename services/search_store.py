"""Database reads for the navbar search (#273, steps 4 and 6).

Read only: the session is read-only, every query is parameterised, and each
statement stops after STATEMENT_TIMEOUT_MS. psycopg2 is imported on the first
search that needs it, as Generate Answer does, so no other service pays for it.

The three result types call the Database team's search functions from
database#262: search_requests, search_users and search_organizations. They
filter by role in SQL. Today they return everything from access level 4
(Admin) and only the caller's own rows below that; #273 asks the Database team
to bring them in line with the design. Until then results below Admin are
narrower than the design, never wider, and services/navbar_search.py also
drops anything a role must not see.

ID handling (services/id_handling.py) reads request and user IDs directly. The
partial ID scopes load the IDs a role may match, which is fine at today's
volumes; a large database would want that match done in SQL instead.

Connections are kept between searches in a small pool, since opening one
costs more than the 300 ms a result type gets. After a failed connection the
store reports itself unavailable for UNAVAILABLE_SECONDS, so a database that
cannot be reached doesn't hold up every search.
"""
from __future__ import annotations

import logging
import os
import re
import threading
import time
from typing import Any, Callable, Optional, Sequence

from services.id_handling import (
    ADMIN,
    BENEFICIARY,
    STEWARD,
    SUPER_ADMIN,
    VOLUNTEER,
    PersonRecord,
    RequestRecord,
)

logger = logging.getLogger(__name__)

STATEMENT_TIMEOUT_MS = 1000
CONNECT_TIMEOUT_SECONDS = 2
UNAVAILABLE_SECONDS = 30
MAX_IDLE_CONNECTIONS = 4
DEFAULT_SCHEMA = "virginia_dev_saayam_rdbms"

ROLE_BY_LEVEL = {1: BENEFICIARY, 2: VOLUNTEER, 3: STEWARD, 4: ADMIN, 5: SUPER_ADMIN}

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

_SQL = {
    "user_id_for_email": (
        "SELECT user_id FROM users "
        "WHERE lower(primary_email_address) = lower(%s) ORDER BY user_id LIMIT 1"
    ),
    "help_requests": (
        "SELECT * FROM search_requests(%s::text, %s::int, %s::varchar, %s::smallint, "
        "NULL::varchar[])"
    ),
    "people": (
        "SELECT * FROM search_users(%s::text, %s::int, %s::varchar, %s::smallint, "
        "NULL::varchar[])"
    ),
    "organizations": (
        "SELECT * FROM search_organizations(%s::text, %s::int, %s::smallint, NULL::varchar[])"
    ),
    "category_levels": "SELECT user_category_id, user_access_level FROM user_category",
    "get_request": (
        "SELECT r.req_id, s.req_status FROM request r "
        "LEFT JOIN request_status s ON s.req_status_id = r.req_status_id "
        "WHERE r.req_id = %s"
    ),
    "get_person": (
        "SELECT u.user_id, uc.user_access_level FROM users u "
        "LEFT JOIN user_category uc ON uc.user_category_id = u.user_category_id "
        "WHERE u.user_id = %s"
    ),
    "own_request_ids": "SELECT req_id FROM request WHERE req_user_id = %s",
    "managed_request_ids": "SELECT request_id FROM volunteers_assigned WHERE volunteer_id = %s",
    "all_request_ids": (
        "SELECT r.req_id FROM request r "
        "LEFT JOIN request_status s ON s.req_status_id = r.req_status_id "
        "WHERE coalesce(s.req_status, '') <> 'DELETED'"
    ),
    "volunteer_sids": (
        "SELECT u.user_id FROM users u "
        "JOIN user_category uc ON uc.user_category_id = u.user_category_id "
        "WHERE uc.user_access_level = 2"
    ),
    "all_sids": "SELECT user_id FROM users",
}


class StoreUnavailable(RuntimeError):
    """The database could not be reached; the search goes on without it."""


def _default_connect():
    """Open a connection with the same settings Generate Answer reads."""
    import psycopg2

    from utils.request_db import _load_db_config

    db = _load_db_config()
    return psycopg2.connect(
        host=db["host"] or os.getenv("DB_HOST"),
        port=db["port"] or os.getenv("DB_PORT"),
        dbname=db["dbname"] or os.getenv("DB_NAME"),
        user=db["user"] or os.getenv("DB_USER"),
        password=db["password"] or os.getenv("DB_PASSWORD"),
        sslmode=db["sslmode"] or os.getenv("DB_SSLMODE"),
        connect_timeout=CONNECT_TIMEOUT_SECONDS,
        application_name="saayam-navbar-search",
    )


class PostgresSearchStore:
    """The search's database reads. Safe to share between threads."""

    def __init__(self, connect: Optional[Callable[[], Any]] = None,
                 schema: Optional[str] = None,
                 clock: Callable[[], float] = time.monotonic):
        self._connect = connect or _default_connect
        schema = schema or os.getenv("SAAYAM_DB_SCHEMA", DEFAULT_SCHEMA)
        if not _IDENTIFIER.match(schema):
            raise ValueError("invalid database schema name")
        self._schema = schema
        self._clock = clock
        self._idle: list = []
        self._lock = threading.Lock()
        self._unavailable_until = 0.0
        self._category_levels: Optional[dict] = None

    # ---------- connections ----------

    def _open(self):
        with self._lock:
            if self._clock() < self._unavailable_until:
                raise StoreUnavailable("database recently unreachable")
            while self._idle:
                conn = self._idle.pop()
                if not getattr(conn, "closed", 0):
                    return conn
        conn = None
        try:
            conn = self._connect()
            conn.set_session(readonly=True, autocommit=True)
            cur = conn.cursor()
            try:
                cur.execute("SET statement_timeout = %s", (STATEMENT_TIMEOUT_MS,))
                cur.execute(f"SET search_path TO {self._schema}")
            finally:
                cur.close()
            return conn
        except Exception as error:
            if conn is not None:
                self._close(conn, broken=True)
            with self._lock:
                self._unavailable_until = self._clock() + UNAVAILABLE_SECONDS
            # The class names the failure; the message can quote the host.
            logger.warning("search database connect failed: error=%s", type(error).__name__)
            raise StoreUnavailable("database unreachable") from None

    def _close(self, conn, broken: bool) -> None:
        if not broken and not getattr(conn, "closed", 0):
            with self._lock:
                if len(self._idle) < MAX_IDLE_CONNECTIONS:
                    self._idle.append(conn)
                    return
        # Closing a broken connection can fail too, and there is nothing more to do.
        try:
            conn.close()
        except Exception:  # nosec B110
            pass

    def _rows(self, name: str, params: Sequence[Any] = ()) -> list[dict]:
        conn = self._open()
        broken = False
        try:
            cur = conn.cursor()
            try:
                cur.execute(_SQL[name], tuple(params))
                columns = [c[0] for c in cur.description or ()]
                return [dict(zip(columns, row)) for row in cur.fetchall()]
            finally:
                cur.close()
        except Exception:
            broken = True
            raise
        finally:
            self._close(conn, broken)

    def _column(self, name: str, params: Sequence[Any] = ()) -> set[str]:
        return {str(next(iter(row.values()))) for row in self._rows(name, params) if row}

    # ---------- the caller ----------

    def user_id_for_email(self, email: str) -> Optional[str]:
        rows = self._rows("user_id_for_email", (email,))
        return str(rows[0]["user_id"]) if rows else None

    def category_levels(self) -> dict:
        """{user_category_id: access level}, read once per container."""
        if self._category_levels is None:
            self._category_levels = {
                row["user_category_id"]: row["user_access_level"]
                for row in self._rows("category_levels")
            }
        return self._category_levels

    # ---------- the three result types ----------

    def help_requests(self, query: str, user_id: Optional[str], access_level: int,
                      limit: int) -> list[dict]:
        return self._rows("help_requests", (query, limit, user_id, access_level))

    def people(self, query: str, user_id: Optional[str], access_level: int,
               limit: int) -> list[dict]:
        return self._rows("people", (query, limit, user_id, access_level))

    def organizations(self, query: str, access_level: int, limit: int) -> list[dict]:
        return self._rows("organizations", (query, limit, access_level))

    # ---------- IdStore, for services/id_handling.py ----------

    def get_request(self, request_id: str) -> Optional[RequestRecord]:
        rows = self._rows("get_request", (request_id,))
        if not rows:
            return None
        return RequestRecord(id=str(rows[0]["req_id"]), status=str(rows[0]["req_status"] or ""))

    def get_person(self, sid: str) -> Optional[PersonRecord]:
        rows = self._rows("get_person", (sid,))
        if not rows:
            return None
        role = ROLE_BY_LEVEL.get(rows[0]["user_access_level"], BENEFICIARY)
        return PersonRecord(sid=str(rows[0]["user_id"]), role=role)

    def own_request_ids(self, user_sid: str) -> set[str]:
        return self._column("own_request_ids", (user_sid,)) if user_sid else set()

    def managed_request_ids(self, user_sid: str) -> set[str]:
        return self._column("managed_request_ids", (user_sid,)) if user_sid else set()

    def all_request_ids(self) -> set[str]:
        return self._column("all_request_ids")

    def volunteer_sids(self) -> set[str]:
        return self._column("volunteer_sids")

    def all_sids(self) -> set[str]:
        return self._column("all_sids")
