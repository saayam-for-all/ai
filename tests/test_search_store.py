"""The navbar search's database reads (#273), against a fake connection.

No database is contacted: the fake records each statement, so these tests
check the SQL each method sends, its parameters, the read-only session and
the connection handling."""
import subprocess
import sys
from pathlib import Path

import pytest

import services.search_store as ss
from services.id_handling import PersonRecord, RequestRecord
from services.search_store import PostgresSearchStore, StoreUnavailable

pytestmark = pytest.mark.unit

ROOT = Path(__file__).resolve().parent.parent


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn
        self.description = None
        self._rows = []

    def execute(self, sql, params=None):
        self.conn.executed.append((sql, params))
        if self.conn.fail_on and self.conn.fail_on in sql:
            raise RuntimeError("statement failed")
        columns, rows = self.conn.results.get(_key(sql), ((), []))
        self.description = [(c,) for c in columns] if columns else None
        self._rows = rows

    def fetchall(self):
        return list(self._rows)

    def close(self):
        pass


def _key(sql):
    for name, text in ss._SQL.items():
        if text == sql:
            return name
    return None


class FakeConnection:
    def __init__(self, results=None, fail_on=None):
        self.results = results or {}
        self.fail_on = fail_on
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


def _store(results=None, fail_on=None, clock=None):
    connections = []

    def connect():
        conn = FakeConnection(results, fail_on)
        connections.append(conn)
        return conn

    store = PostgresSearchStore(connect=connect, schema="test_schema", clock=clock or Clock())
    return store, connections


def _statements(conn):
    return [sql for sql, _ in conn.executed if not sql.startswith("SET ")]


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
    sent = [(sql, params) for conn in connections for sql, params in conn.executed if not sql.startswith("SET ")]
    assert sent == [
        (ss._SQL["help_requests"], ("winter coats", 20, "SID-9", 2)),
        (ss._SQL["people"], ("asha", 3, "SID-9", 3)),
        (ss._SQL["organizations"], ("coats", 20, 4)),
    ]
    assert "search_requests(" in ss._SQL["help_requests"]
    assert "search_users(" in ss._SQL["people"]
    assert "search_organizations(" in ss._SQL["organizations"]


def test_every_statement_is_a_parameterised_read():
    for name, sql in ss._SQL.items():
        assert sql.lstrip().upper().startswith("SELECT"), name
        assert "{" not in sql and "%(" not in sql, name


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
    assert connections[0].executed[-1] == (ss._SQL["user_id_for_email"], ("me@example.org",))
    store, _ = _store()
    assert store.user_id_for_email("nobody@example.org") is None


def test_a_request_record_carries_its_status_name():
    store, _ = _store({"get_request": (("req_id", "req_status"), [("REQ-00-000-001-0042", "CREATED")])})
    assert store.get_request("REQ-00-000-001-0042") == RequestRecord("REQ-00-000-001-0042", "CREATED")
    store, _ = _store()
    assert store.get_request("REQ-00-000-001-0042") is None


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
    assert _statements(connections[0]) == [ss._SQL["category_levels"]]


def test_importing_the_store_does_not_import_the_database_driver():
    code = "import sys, services.search_store; print('psycopg2' in sys.modules)"
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "False"
