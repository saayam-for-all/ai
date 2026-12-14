"""The navbar search's database reads (#273), against a fake connection.

No database is contacted: the fake records each statement, so these tests
check the SQL each method sends, its parameters, the read-only session, the
connection handling, and the table names picked for each layout."""
import logging
import re
import subprocess
import sys
from pathlib import Path

import pytest

import services.search_store as ss
from services.id_handling import PersonRecord, RequestRecord
from services.search_store import Names, PostgresSearchStore, StoreUnavailable, build_statements
from utils.request_db import reset_schema_cache

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parent.parent

REQUEST = {"req_id", "req_subj", "req_desc", "req_status_id"}
# The live database, after database#73 and database#224.
LIVE = {
    "requests": REQUEST | {"creator_id", "beneficiary_id", "lead_volunteer_id"},
    "request_statuses": {"req_status_id", "req_status"},
    "user_categories": {"user_category_id", "user_access_level"},
    "user_category_map": {"user_id", "user_category_id"},
    "users": {"user_id", "full_name", "primary_email_address"},
}
# What the database repo and the Ireland scripts still describe.
OLD = {
    "request": REQUEST | {"req_user_id"},
    "request_status": {"req_status_id", "req_status"},
    "user_category": {"user_category_id", "user_access_level"},
    "users": {"user_id", "full_name", "primary_email_address", "user_category_id"},
}
OLD_NAMES = Names(requests="request", owner_columns=("req_user_id",), statuses="request_status",
                  categories="user_category", category_map=False, category_column=True)
STATEMENTS = build_statements(Names())


@pytest.fixture(autouse=True)
def _fresh_names(monkeypatch):
    for name in ("SAAYAM_DB_REQUESTS_TABLE", "SAAYAM_DB_REQUEST_OWNER_COLUMNS",
                 "SAAYAM_DB_SCHEMA_INTROSPECTION"):
        monkeypatch.delenv(name, raising=False)
    reset_schema_cache()
    yield
    reset_schema_cache()


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn
        self.description = None
        self._rows = []

    def execute(self, sql, params=None):
        self.conn.executed.append((sql, params))
        if self.conn.fail_on and self.conn.fail_on in sql:
            raise RuntimeError("statement failed")
        if "information_schema" in sql:
            known = {t: c for t, c in self.conn.layout.items() if t in params[1]}
            self._rows = ([(t, c) for t in known for c in sorted(known[t])]
                          if "column_name" in sql else [(t,) for t in known])
            return
        columns, rows = self.conn.results.get(_key(sql), ((), []))
        self.description = [(c,) for c in columns] if columns else None
        self._rows = rows

    def fetchall(self):
        return list(self._rows)

    def close(self):
        pass


def _key(sql):
    for names in (Names(), OLD_NAMES):
        for name, text in build_statements(names).items():
            if text == sql:
                return name
    return None


class FakeConnection:
    def __init__(self, results=None, fail_on=None, layout=None):
        self.results = results or {}
        self.fail_on = fail_on
        self.layout = LIVE if layout is None else layout
        self.executed = []
        self.session = None
        self.closed = 0

    def set_session(self, **kwargs):
        self.session = kwargs

    def cursor(self):
        return FakeCursor(self)

    def close(self):
        self.closed = 1


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def _store(results=None, fail_on=None, clock=None, layout=None):
    connections = []

    def connect():
        conn = FakeConnection(results, fail_on, layout)
        connections.append(conn)
        return conn

    store = PostgresSearchStore(connect=connect, schema="test_schema", clock=clock or Clock())
    return store, connections


def _sent(conn):
    """Statements sent, without the session setup and the one look at the names."""
    return [(sql, params) for sql, params in conn.executed
            if not sql.startswith("SET ") and "information_schema" not in sql]


def _statements(conn):
    return [sql for sql, _ in _sent(conn)]


def test_each_connection_is_read_only_with_a_statement_timeout_and_the_schema():
    store, connections = _store({"own_request_ids": (("req_id",), [("REQ-1",)])})
    store.own_request_ids("SID-1")
    conn = connections[0]
    assert conn.session == {"readonly": True, "autocommit": True}
    assert conn.executed[0] == ("SET statement_timeout = %s", (ss.STATEMENT_TIMEOUT_MS,))
    assert conn.executed[1] == ("SET search_path TO test_schema", None)


@pytest.mark.parametrize("schema", ["bad schema", "x; DROP TABLE users", "1abc"])
def test_an_unsafe_schema_name_is_refused(schema):
    with pytest.raises(ValueError):
        PostgresSearchStore(connect=lambda: None, schema=schema)


def test_the_schema_comes_from_the_same_setting_as_generate_answer(monkeypatch):
    monkeypatch.setenv("SAAYAM_DB_SCHEMA", "x; DROP TABLE users")
    with pytest.raises(ValueError):
        PostgresSearchStore(connect=lambda: None)
    monkeypatch.delenv("SAAYAM_DB_SCHEMA")
    assert PostgresSearchStore(connect=lambda: None)._schema == ss.DEFAULT_SCHEMA


def test_a_connection_whose_setup_failed_is_closed():
    conn = FakeConnection(fail_on="SET search_path")
    store = PostgresSearchStore(connect=lambda: conn, schema="s", clock=Clock())
    with pytest.raises(StoreUnavailable):
        store.all_sids()
    assert conn.closed


def test_the_three_result_types_call_the_database_teams_functions():
    store, connections = _store({
        "help_requests": (("req_id", "req_subj"), [("REQ-1", "Winter coats")]),
        "people": (("user_id", "full_name"), [("SID-1", "Asha")]),
        "organizations": (("org_id", "org_name"), [("ORG-1", "Coats Drive")]),
    })
    assert store.help_requests("winter coats", "SID-9", 2, 20) == [{"req_id": "REQ-1", "req_subj": "Winter coats"}]
    assert store.people("asha", "SID-9", 3, 3) == [{"user_id": "SID-1", "full_name": "Asha"}]
    assert store.organizations("coats", 4, 20) == [{"org_id": "ORG-1", "org_name": "Coats Drive"}]
    sent = [statement for conn in connections for statement in _sent(conn)]
    assert sent == [
        (STATEMENTS["help_requests"], ("winter coats", 20, "SID-9", 2)),
        (STATEMENTS["people"], ("asha", 3, "SID-9", 3)),
        (STATEMENTS["organizations"], ("coats", 20, 4)),
    ]
    assert "search_requests(" in STATEMENTS["help_requests"]
    assert "search_users(" in STATEMENTS["people"]
    assert "search_organizations(" in STATEMENTS["organizations"]


@pytest.mark.parametrize("names", [Names(), OLD_NAMES])
def test_every_statement_is_a_parameterised_read(names):
    for name, sql in build_statements(names).items():
        assert sql.lstrip().upper().startswith("SELECT"), name
        assert "{" not in sql and "%(" not in sql, name


# ---------- the table names ----------

def _words(sql):
    return set(re.findall(r"[a-z_]+", sql))


def _used(store):
    return set().union(*(_words(sql) for sql in store._sql.values()))


def test_the_live_names_are_used_when_the_database_has_them():
    store, _ = _store()
    store.all_sids()
    assert {"requests", "creator_id", "beneficiary_id", "request_statuses",
            "user_categories", "user_category_map"} <= _used(store)
    assert not {"request", "req_user_id", "request_status", "user_category"} & _used(store)


def test_the_old_names_are_used_when_the_database_still_has_those():
    store, _ = _store(layout=OLD)
    store.all_sids()
    assert store._sql == build_statements(OLD_NAMES)
    assert {"request", "req_user_id", "request_status", "user_category"} <= _used(store)
    assert not {"requests", "creator_id", "request_statuses", "user_categories",
                "user_category_map"} & _used(store)


def test_the_names_are_read_once_per_container():
    store, connections = _store()
    store.all_sids()
    looked = [sql for sql, _ in connections[0].executed if "information_schema" in sql]
    store.all_request_ids()
    store.own_request_ids("SID-1")
    assert looked and [sql for sql, _ in connections[0].executed if "information_schema" in sql] == looked


def test_the_live_names_are_the_fallback_when_the_database_cannot_be_asked(caplog):
    store, _ = _store(fail_on="information_schema", layout=OLD)
    with caplog.at_level(logging.WARNING):
        store.all_sids()
    assert store._sql == STATEMENTS
    assert "statement failed" not in caplog.text


def test_a_request_table_pinned_for_generate_answer_is_pinned_here_too(monkeypatch):
    monkeypatch.setenv("SAAYAM_DB_REQUESTS_TABLE", "requests_v2")
    store, _ = _store(layout={**LIVE, "requests_v2": LIVE["requests"]})
    store.all_sids()
    assert "FROM requests_v2 r" in store._sql["get_request"]


def test_turning_the_lookup_off_for_generate_answer_turns_it_off_here_too(monkeypatch):
    monkeypatch.setenv("SAAYAM_DB_SCHEMA_INTROSPECTION", "off")
    store, connections = _store(layout=OLD)
    store.all_sids()
    assert store._sql == STATEMENTS
    assert not [sql for sql, _ in connections[0].executed if "information_schema" in sql]


def test_a_database_without_a_request_table_still_searches_the_rest():
    store, _ = _store({"all_sids": (("user_id",), [("SID-1",)])}, layout={"users": LIVE["users"]})
    assert store.all_sids() == {"SID-1"}
    assert store._sql == STATEMENTS


@pytest.mark.parametrize("names", [
    Names(requests="requests; DROP TABLE users"),
    Names(statuses="request statuses"),
    Names(categories="1st"),
    Names(owner_columns=("creator_id", "x = x OR req_id")),
    Names(owner_columns=()),
])
def test_a_name_that_is_not_a_bare_identifier_is_refused(names):
    with pytest.raises(ValueError):
        build_statements(names)


def test_own_requests_take_one_parameter_however_many_owner_columns_there_are():
    for names in (Names(), OLD_NAMES):
        assert build_statements(names)["own_request_ids"].count("%s") == 1


def test_a_persons_level_is_the_highest_of_their_categories():
    both = build_statements(Names(category_column=True))["get_person"]
    assert "max(c.user_access_level)" in both
    assert both.index("user_category_map") < both.index("u.user_category_id")
    neither = build_statements(Names(category_map=False))
    assert "NULL::int AS user_access_level" in neither["get_person"]
    assert neither["volunteer_sids"].endswith("WHERE NULL::int = 2")


def test_status_names_are_the_databases_own_and_read_once():
    store, connections = _store({"status_names": (("req_status_id", "req_status"),
                                                  [(1, "CREATED"), (2, "Matching Volunteer"), (9, None)])})
    expected = {1: "CREATED", 2: "MATCHING_VOLUNTEER", 9: ""}
    assert store.status_names() == expected and store.status_names() == expected
    assert _statements(connections[0]) == [STATEMENTS["status_names"]]


# ---------- the connection ----------


def test_connections_are_reused_between_searches():
    store, connections = _store({"all_sids": (("user_id",), [("SID-1",)])})
    store.all_sids()
    store.all_sids()
    assert len(connections) == 1


def test_a_connection_whose_statement_failed_is_closed_not_reused():
    store, connections = _store(fail_on="FROM users")
    with pytest.raises(RuntimeError):
        store.all_sids()
    assert connections[0].closed
    with pytest.raises(RuntimeError):
        store.all_sids()
    assert len(connections) == 2


def test_an_unreachable_database_is_not_retried_for_a_while():
    clock = Clock()
    attempts = []

    def connect():
        attempts.append(1)
        raise OSError("could not connect to server: host=db.internal password=hunter2")

    store = PostgresSearchStore(connect=connect, schema="s", clock=clock)
    with pytest.raises(StoreUnavailable) as raised:
        store.all_sids()
    assert "hunter2" not in str(raised.value) and raised.value.__cause__ is None
    with pytest.raises(StoreUnavailable):
        store.all_sids()
    assert len(attempts) == 1
    clock.now += ss.UNAVAILABLE_SECONDS + 1
    with pytest.raises(StoreUnavailable):
        store.all_sids()
    assert len(attempts) == 2


def test_the_caller_is_found_by_email():
    store, connections = _store({"user_id_for_email": (("user_id",), [("SID-00-000-001-042",)])})
    assert store.user_id_for_email("me@example.org") == "SID-00-000-001-042"
    assert connections[0].executed[-1] == (STATEMENTS["user_id_for_email"], ("me@example.org",))
    store, _ = _store()
    assert store.user_id_for_email("nobody@example.org") is None


def test_a_request_record_carries_its_status_name():
    store, _ = _store({"get_request": (("req_id", "req_status"), [("REQ-00-000-001-0042", "CREATED")])})
    assert store.get_request("REQ-00-000-001-0042") == RequestRecord("REQ-00-000-001-0042", "CREATED")
    store, _ = _store()
    assert store.get_request("REQ-00-000-001-0042") is None


def test_a_deleted_request_is_recognised_however_the_database_writes_it():
    store, _ = _store({"get_request": (("req_id", "req_status"), [("REQ-00-000-001-0042", "Deleted ")])})
    assert store.get_request("REQ-00-000-001-0042").status == "DELETED"
    assert "upper(" in STATEMENTS["all_request_ids"]


@pytest.mark.parametrize("level, role", [(1, "Beneficiary"), (2, "Volunteer"), (3, "Steward"),
                                         (4, "Admin"), (5, "Super Admin"), (None, "Beneficiary")])
def test_a_person_record_carries_the_role_of_their_access_level(level, role):
    store, _ = _store({"get_person": (("user_id", "user_access_level"), [("SID-1", level)])})
    assert store.get_person("SID-1") == PersonRecord("SID-1", role)


def test_id_scopes_read_one_column_and_skip_the_query_without_a_user():
    store, connections = _store({
        "own_request_ids": (("req_id",), [("REQ-1",), ("REQ-2",)]),
        "managed_request_ids": (("request_id",), [("REQ-3",)]),
    })
    assert store.own_request_ids("SID-1") == {"REQ-1", "REQ-2"}
    assert store.managed_request_ids("SID-1") == {"REQ-3"}
    sent = len(_statements(connections[0]))
    assert store.own_request_ids("") == set() and store.managed_request_ids("") == set()
    assert len(_statements(connections[0])) == sent


def test_category_levels_are_read_once():
    store, connections = _store({"category_levels": (("user_category_id", "user_access_level"), [(7, 2), (9, 4)])})
    assert store.category_levels() == {7: 2, 9: 4}
    assert store.category_levels() == {7: 2, 9: 4}
    assert _statements(connections[0]) == [STATEMENTS["category_levels"]]


def test_importing_the_store_does_not_import_the_database_driver():
    code = "import sys, services.search_store; print('psycopg2' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"
