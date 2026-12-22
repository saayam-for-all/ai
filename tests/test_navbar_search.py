"""The navbar search (#273): roles from the login, what each role sees, IDs,
fallback flags and the Lambda route. Uses an in-memory store; no database."""
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import lambda_function as LF
from services.caller import Caller, caller_from_claims, parse_groups, role_from_groups
from services.id_handling import RateLimiter, RequestRecord, PersonRecord
from services.navbar_search import search
from services.search_service import InvalidQuery
from tools import smoke_check as smoke

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
# The database repo's numbers; the Request service's start one higher.
STATUS = dict(enumerate(["CREATED", "MATCHING_VOLUNTEER", "IN_PROGRESS", "RESOLVED", "CANCELLED",
                         "DELETED", "RATED_BY_REQUESTER", "RATED_BY_VOLUNTEER"]))
ME = "SID-00-000-001-042"
OTHER = "SID-00-000-001-077"
VOLUNTEER_CATEGORY, STEWARD_CATEGORY, ADMIN_CATEGORY = 20, 30, 40


def _request(n, status=0, category="2.1", subject="Giving away winter jackets", days=2):
    return {
        "req_id": f"REQ-00-000-001-{n:04d}", "req_cat_id": category, "cat_name": "DONATE_CLOTHES",
        "req_subj": subject, "req_desc": "private description", "req_loc": "Raleigh",
        "req_status_id": status, "submission_date": NOW - timedelta(days=days),
    }


class FakeStore:
    def __init__(self, **overrides):
        self.calls = []
        self.requests = [
            _request(1, status=0),                 # someone else's, open
            _request(2, status=3),                 # someone else's, resolved
            _request(3, status=3),                 # mine, resolved
            _request(4, status=2),                 # one I manage
            _request(5, status=5),                 # deleted
        ]
        self.people_rows = [
            {"user_id": OTHER, "full_name": "Asha Winter", "primary_email_address": "asha@example.org",
             "user_category_id": VOLUNTEER_CATEGORY},
            {"user_id": ME, "full_name": "Me Winter", "primary_email_address": "me@example.org",
             "user_category_id": VOLUNTEER_CATEGORY},
            {"user_id": "SID-00-000-001-088", "full_name": "Sam Winter", "primary_email_address": "sam@example.org",
             "user_category_id": ADMIN_CATEGORY},
        ]
        self.orgs = [{"org_id": "ORG-1", "org_name": "Winter Coats Drive", "city_name": "Durham", "state_code": "NC"}]
        self.records = {"REQ-00-000-001-0001": RequestRecord("REQ-00-000-001-0001", "CREATED"),
                        "REQ-00-000-001-0002": RequestRecord("REQ-00-000-001-0002", "RESOLVED")}
        self.persons = {OTHER: PersonRecord(OTHER, "Volunteer")}
        self.statuses = STATUS
        self.__dict__.update(overrides)

    def _log(self, name, *args):
        self.calls.append((name, args))

    def user_id_for_email(self, email):
        self._log("user_id_for_email", email)
        return ME

    def category_levels(self):
        return {VOLUNTEER_CATEGORY: 2, STEWARD_CATEGORY: 3, ADMIN_CATEGORY: 4}

    def status_names(self):
        return dict(self.statuses)

    def help_requests(self, query, user_id, level, limit):
        self._log("help_requests", query, user_id, level, limit)
        return list(self.requests)

    def people(self, query, user_id, level, limit):
        self._log("people", query, user_id, level, limit)
        return list(self.people_rows)

    def organizations(self, query, level, limit):
        self._log("organizations", query, level, limit)
        return list(self.orgs)

    def get_request(self, request_id):
        return self.records.get(request_id)

    def get_person(self, sid):
        return self.persons.get(sid)

    def own_request_ids(self, user_sid):
        return {"REQ-00-000-001-0003"} if user_sid == ME else set()

    def managed_request_ids(self, user_sid):
        return {"REQ-00-000-001-0004"} if user_sid == ME else set()

    def all_request_ids(self):
        return {r["req_id"] for r in self.requests if r["req_status_id"] != 5}

    def volunteer_sids(self):
        return {OTHER, ME}

    def all_sids(self):
        return {OTHER, ME, "SID-00-000-001-088"}


def _run(role, text="donat winter cloths", store=None, **kwargs):
    store = store or FakeStore()
    out = search(text, Caller(role=role, email="me@example.org"), store,
                 limiter=RateLimiter(), now=NOW, **kwargs)
    return out, store


def _section(out, kind):
    return next((s for s in out.get("sections", []) if s["type"] == kind), None)


def _ids(out, kind):
    section = _section(out, kind)
    return [r["id"] for r in section["results"]] if section else []


# ---------- step 2: the role from the login ----------

@pytest.mark.parametrize("raw, groups", [
    (["Admins", "Volunteers"], ("Admins", "Volunteers")),
    ("[Admins Volunteers]", ("Admins", "Volunteers")),
    ("Admins,Volunteers", ("Admins", "Volunteers")),
    ("Stewards", ("Stewards",)),
    (None, ()),
    ("", ()),
])
def test_groups_in_any_format_api_gateway_sends(raw, groups):
    assert parse_groups(raw) == groups


@pytest.mark.parametrize("groups, role", [
    (("Volunteers", "Admins"), "Admin"),
    (("Beneficiaries", "Volunteers"), "Volunteer"),
    (("SuperAdmins",), "Super Admin"),
    (("Stewards", "SomethingElse"), "Steward"),
    ((), "Beneficiary"),
    (("Unknown",), "Beneficiary"),
])
def test_the_highest_group_wins_and_no_group_means_beneficiary(groups, role):
    assert role_from_groups(groups) == role


def test_caller_from_verified_claims():
    claims = {"cognito:groups": ["Stewards"], "email": " Me@Example.org ", "email_verified": True}
    assert caller_from_claims(claims) == Caller(role="Steward", email="me@example.org", groups=("Stewards",))
    assert caller_from_claims({"email": "b@example.org", "email_verified": "true"}).role == "Beneficiary"


@pytest.mark.parametrize("claims", [
    {"email": "me@example.org"},
    {"email": "me@example.org", "email_verified": False},
    {"email": "me@example.org", "email_verified": "false"},
    {"email": "not an email", "email_verified": True},
    {"email_verified": True},
])
def test_an_unverified_email_is_not_used_to_find_the_callers_records(claims):
    assert caller_from_claims(claims).email is None


# ---------- step 1 and modes ----------

@pytest.mark.parametrize("text", ["a", "  b  ", "x" * 201, None, 42])
def test_text_outside_2_to_200_characters_is_refused(text):
    with pytest.raises(InvalidQuery):
        _run("Beneficiary", text=text)


def test_an_unknown_mode_is_refused():
    with pytest.raises(InvalidQuery):
        _run("Beneficiary", mode="everything")


def test_suggest_mode_asks_for_three_results_per_type():
    _, store = _run("Admin", mode="suggest")
    limits = {name: args[-1] for name, args in store.calls if name in ("help_requests", "people", "organizations")}
    assert limits == {"help_requests": 3, "people": 3, "organizations": 3}


def test_results_mode_asks_for_twenty():
    _, store = _run("Admin")
    assert ("help_requests", ("donat winter cloths", ME, 4, 20)) in store.calls


# ---------- step 3: crisis words ----------

def test_crisis_words_put_the_card_on_top_and_the_search_still_runs():
    out, store = _run("Beneficiary", text="i want to end my life")
    assert out["crisis"] == {"show_emergency_contacts": True, "kinds": ["self_harm"]}
    assert "sections" in out and any(name == "help_requests" for name, _ in store.calls)


def test_no_crisis_card_for_ordinary_text():
    out, _ = _run("Beneficiary")
    assert out["crisis"] == {"show_emergency_contacts": False, "kinds": []}


# ---------- step 4: IDs ----------

def test_a_full_request_id_the_role_can_see_opens_it():
    out, store = _run("Beneficiary", text="REQ-00-000-001-0001")
    assert out["open"] == {"type": "help_request", "id": "REQ-00-000-001-0001", "view": "summary"}
    assert "sections" not in out
    assert not any(name == "help_requests" for name, _ in store.calls)


def test_a_full_request_id_the_role_cannot_see_is_not_found():
    out, _ = _run("Beneficiary", text="REQ-00-000-001-0002")
    assert "open" not in out
    assert "sections" in out


def test_a_volunteer_opens_another_volunteers_public_profile():
    out, _ = _run("Volunteer", text=OTHER.lower())
    assert out["open"] == {"type": "person", "id": OTHER, "view": "public"}


def test_a_partial_id_matches_only_inside_the_roles_scope():
    out, _ = _run("Beneficiary", text="0003")
    assert out["id_matches"] == ["REQ-00-000-001-0003"]
    out, _ = _run("Beneficiary", text="0004")  # managed requests are a Volunteer's scope
    assert out["id_matches"] == []


def test_partial_ids_are_rate_limited_per_caller():
    store, limiter = FakeStore(), RateLimiter(limit=2)
    caller = Caller(role="Admin", email="me@example.org")
    results = [search("0001", caller, store, limiter=limiter, now=NOW)["rate_limited"] for _ in range(3)]
    assert results == [False, False, True]


# ---------- steps 6 and 8: what each role sees ----------

def test_a_beneficiary_sees_requests_only():
    out, store = _run("Beneficiary")
    names = {name for name, _ in store.calls}
    assert "people" not in names and "organizations" not in names
    assert [s["type"] for s in out["sections"]] == ["help_requests"]


def test_a_beneficiary_sees_their_own_in_full_and_others_open_as_a_summary():
    out, _ = _run("Beneficiary")
    views = {r["id"]: r["view"] for r in _section(out, "help_requests")["results"]}
    assert views == {
        "REQ-00-000-001-0001": "summary",  # someone else's, open
        "REQ-00-000-001-0003": "full",     # mine, even though resolved
        "REQ-00-000-001-0004": "summary",  # someone else's, in progress
    }


def test_a_volunteer_also_sees_the_requests_they_manage_in_full():
    out, _ = _run("Volunteer")
    views = {r["id"]: r["view"] for r in _section(out, "help_requests")["results"]}
    assert views["REQ-00-000-001-0004"] == "full"
    assert "REQ-00-000-001-0002" not in views  # someone else's resolved request


def test_deleted_requests_never_show():
    for role in ("Beneficiary", "Volunteer", "Steward", "Admin", "Super Admin"):
        out, _ = _run(role)
        assert "REQ-00-000-001-0005" not in _ids(out, "help_requests"), role


@pytest.mark.parametrize("role", ["Beneficiary", "Volunteer", "Steward", "Admin", "Super Admin"])
def test_statuses_go_by_the_databases_names_not_by_number(role):
    """The Request service counts from 1 where the database repo counts from 0."""
    from_one = {number + 1: name for number, name in STATUS.items()}
    as_usual, _ = _run(role)
    store = FakeStore(statuses=from_one)
    store.requests = [{**r, "req_status_id": r["req_status_id"] + 1} for r in store.requests]
    renumbered, _ = _run(role, store=store)

    def shown(out):
        return {r["id"]: (r["status"], r["view"], r["points"]) for r in _section(out, "help_requests")["results"]}

    assert shown(renumbered) == shown(as_usual)
    assert "REQ-00-000-001-0005" not in shown(renumbered)  # deleted


def test_a_request_whose_status_has_no_name_stays_hidden():
    store = FakeStore(statuses={0: "CREATED", 3: ""})
    out, _ = _run("Admin", store=store)
    assert _ids(out, "help_requests") == ["REQ-00-000-001-0001"]


def test_help_requests_are_left_out_when_the_status_names_cannot_be_read():
    class NoStatuses(FakeStore):
        def status_names(self):
            raise RuntimeError("statement failed")

    out, _ = _run("Admin", store=NoStatuses())
    assert out["skipped"] == ["help_requests"]
    assert _ids(out, "help_requests") == [] and _ids(out, "organizations") == ["ORG-1"]


def test_stewards_and_above_see_every_request_in_full():
    for role in ("Steward", "Admin", "Super Admin"):
        out, _ = _run(role)
        results = _section(out, "help_requests")["results"]
        assert len(results) == 4 and {r["view"] for r in results} == {"full"}, role


def test_a_volunteer_finds_other_volunteers_public_profiles_without_contact_details():
    out, _ = _run("Volunteer")
    people = _section(out, "people")["results"]
    assert [p["id"] for p in people] == [OTHER]
    assert people[0]["view"] == "public" and "email" not in people[0]


def test_a_steward_finds_volunteers_only():
    out, _ = _run("Steward")
    people = _section(out, "people")["results"]
    assert {p["id"] for p in people} == {OTHER}
    assert people[0]["email"] == "asha@example.org"


def test_an_admin_finds_all_users():
    out, _ = _run("Admin")
    assert len(_section(out, "people")["results"]) == 3


def test_organizations_for_every_role_but_beneficiary():
    for role in ("Volunteer", "Steward", "Admin", "Super Admin"):
        out, _ = _run(role)
        assert _ids(out, "organizations") == ["ORG-1"], role


def test_raw_database_fields_never_reach_the_response():
    for role in ("Beneficiary", "Volunteer", "Steward", "Admin"):
        out, _ = _run(role)
        text = json.dumps(out, default=str)
        assert "private description" not in text, role
        assert '"row"' not in text and "_view" not in text, role


def test_the_designs_worked_example_ranks_90_then_70():
    store = FakeStore(requests=[
        _request(1, category="2.1", subject="Giving away winter jackets", days=2),
        _request(6, status=1, category="2.2", subject="Winter clothes for two kids", days=21),
    ])
    out, _ = _run("Volunteer", store=store)
    results = _section(out, "help_requests")["results"]
    assert [(r["subject"], r["points"]) for r in results] == [
        ("Giving away winter jackets", 90), ("Winter clothes for two kids", 70)]
    assert results[0]["reason_text"] == (
        "some of your words in the subject, same help category: Donate Clothes, updated 2 days ago")
    assert out["categories"][0] == {"id": "2.1", "name": "DONATE_CLOTHES", "score": 1.0}


# ---------- step 9: the fallback flag ----------

def test_a_question_flags_the_fallback():
    out, _ = _run("Beneficiary", text="where can i get free tutoring?")
    assert out["fallback"] == {"needed": True, "reason": "question"}


def test_a_low_score_flags_the_fallback():
    out, _ = _run("Beneficiary", text="asdfgh qwerty", store=FakeStore(requests=[]))
    assert out["best_points"] == 0
    assert out["fallback"] == {"needed": True, "reason": "low_score"}


def test_a_good_match_needs_no_fallback():
    out, _ = _run("Volunteer")
    assert out["fallback"] == {"needed": False, "reason": None}


# ---------- the database failing ----------

class _Down(FakeStore):
    def user_id_for_email(self, email):
        raise RuntimeError("connection refused to db.internal:5432 for 'secret text'")

    def get_request(self, request_id):
        raise RuntimeError("down")

    def help_requests(self, *args):
        raise RuntimeError("down")


def test_the_search_still_answers_when_the_database_is_down():
    out, _ = _run("Beneficiary", text="REQ-00-000-001-0001 free food", store=_Down())
    assert "open" not in out
    assert out["skipped"] == ["help_requests"]
    assert out["categories"]


def test_a_slow_result_type_is_left_out():
    class Slow(FakeStore):
        def organizations(self, *args):
            time.sleep(0.5)
            return []

    out, _ = _run("Admin", store=Slow(), timeout_s=0.1)
    assert out["skipped"] == ["organizations"]
    assert _section(out, "help_requests")


def test_the_search_text_is_never_logged(caplog):
    caplog.set_level(logging.DEBUG)
    _run("Admin", text="my private search text", store=_Down())
    assert "my private search text" not in caplog.text
    assert "secret text" not in caplog.text


# ---------- the Lambda route ----------

DEFAULT_CLAIMS = {
    "sub": "user-sub-1",
    "cognito:groups": "Volunteers",
    "email": "me@example.org",
    "email_verified": "true",
}
SMOKE_SAMPLE_PATH = Path(__file__).resolve().parent / "smoke" / "07_navbar_search.json"


def _event(q="donat winter cloths", mode=None, claims=DEFAULT_CLAIMS, headers=None):
    params = {"q": q, **({"mode": mode} if mode else {})}
    event = {"queryStringParameters": params}
    if claims is not None:
        event["requestContext"] = {"authorizer": {"claims": dict(claims)}}
    if headers is not None:
        event["headers"] = dict(headers)
    return event


def _body(response):
    return json.loads(response["body"])


@pytest.fixture
def fake_store(monkeypatch):
    store = FakeStore()
    monkeypatch.setattr(LF, "_navbar_search_store", lambda: store)
    return store


def test_the_handler_answers_200_with_proxy_shape(fake_store):
    response = LF.navbar_search_handler(_event(), None)
    assert response["statusCode"] == 200
    assert isinstance(response["body"], str)
    body = _body(response)
    assert body["role"] == "Volunteer" and body["sections"]

    beneficiary = {"sub": "user-sub-2", "email": "me@example.org", "email_verified": "true"}
    response = LF.navbar_search_handler(_event(claims=beneficiary), None)
    assert response["statusCode"] == 200
    body = _body(response)
    assert body["role"] == "Beneficiary"
    assert [s["type"] for s in body["sections"]] == ["help_requests"]


@pytest.mark.parametrize("raw_groups, expected_groups, expected_role", [
    ("Volunteers", ("Volunteers",), "Volunteer"),
    ("Volunteers,Stewards", ("Volunteers", "Stewards"), "Steward"),
    ("[Volunteers, Stewards]", ("Volunteers", "Stewards"), "Steward"),
    ("[Volunteers Stewards]", ("Volunteers", "Stewards"), "Steward"),
    ('["Volunteers", "Stewards"]', ("Volunteers", "Stewards"), "Steward"),
    (["Volunteers", "Stewards"], ("Volunteers", "Stewards"), "Steward"),
])
def test_the_handler_reads_every_group_string_form(fake_store, raw_groups, expected_groups, expected_role):
    assert parse_groups(raw_groups) == expected_groups
    claims = {**DEFAULT_CLAIMS, "cognito:groups": raw_groups}
    response = LF.navbar_search_handler(_event(claims=claims), None)
    assert response["statusCode"] == 200
    assert _body(response)["role"] == expected_role


def test_email_verified_as_string_controls_user_lookup(fake_store):
    verified = {"sub": "user-sub-1", "email": "me@example.org", "email_verified": "true"}
    response = LF.navbar_search_handler(_event(claims=verified), None)
    assert response["statusCode"] == 200
    assert ("user_id_for_email", ("me@example.org",)) in fake_store.calls
    assert "REQ-00-000-001-0003" in _ids(_body(response), "help_requests")

    fake_store.calls.clear()
    unverified = {"sub": "user-sub-1", "email": "me@example.org", "email_verified": "false"}
    response = LF.navbar_search_handler(_event(claims=unverified), None)
    assert response["statusCode"] == 200
    assert not any(name == "user_id_for_email" for name, _ in fake_store.calls)
    assert "REQ-00-000-001-0003" not in _ids(_body(response), "help_requests")


@pytest.mark.parametrize("event", [
    {"queryStringParameters": {"q": "food bank"}},
    {"queryStringParameters": {"q": "food bank"}, "requestContext": None},
    {"queryStringParameters": {"q": "food bank"}, "requestContext": "bad"},
])
def test_the_handler_refuses_a_call_without_request_context(fake_store, event):
    response = LF.navbar_search_handler(event, None)
    assert response["statusCode"] == 401
    assert _body(response) == {"error": "Sign in to search"}
    assert fake_store.calls == []


@pytest.mark.parametrize("request_context", [
    {},
    {"authorizer": None},
    {"authorizer": "bad"},
    {"authorizer": {}},
    {"authorizer": {"claims": None}},
    {"authorizer": {"claims": "bad"}},
    {"authorizer": {"claims": ["sub"]}},
])
def test_request_context_without_authorizer_or_claims_gets_401(fake_store, request_context):
    event = {"queryStringParameters": {"q": "food bank"}, "requestContext": request_context}
    response = LF.navbar_search_handler(event, None)
    assert response["statusCode"] == 401
    assert _body(response) == {"error": "Sign in to search"}
    assert fake_store.calls == []


@pytest.mark.parametrize("claims", [
    {"cognito:groups": "Volunteers", "email": "me@example.org", "email_verified": "true"},
    {"sub": "", "cognito:groups": "Volunteers"},
    {"sub": "   ", "cognito:groups": "Volunteers"},
    {"sub": None, "cognito:groups": "Volunteers"},
    {"sub": 123, "cognito:groups": "Volunteers"},
])
def test_claims_without_sub_get_401(fake_store, claims):
    response = LF.navbar_search_handler(_event(claims=claims), None)
    assert response["statusCode"] == 401
    assert _body(response) == {"error": "Sign in to search"}
    assert fake_store.calls == []


def test_bad_claims_from_caller_builder_get_401(fake_store, monkeypatch):
    import services.caller as caller_module

    def bad_claims(_claims):
        raise ValueError("bad claims")

    monkeypatch.setattr(caller_module, "caller_from_claims", bad_claims)
    response = LF.navbar_search_handler(_event(), None)
    assert response["statusCode"] == 401
    assert _body(response) == {"error": "Sign in to search"}
    assert fake_store.calls == []


@pytest.mark.parametrize("header", ["Authorization", "authorization"])
def test_an_authorization_header_alone_gets_401(fake_store, header):
    event = _event(claims=None, headers={header: "Bearer volunteer-token"})
    response = LF.navbar_search_handler(event, None)
    assert response["statusCode"] == 401
    assert _body(response) == {"error": "Sign in to search"}
    assert fake_store.calls == []


def test_a_role_field_in_the_body_is_ignored(fake_store):
    beneficiary = {"sub": "user-sub-2", "email": "me@example.org", "email_verified": "true"}
    event = _event(claims=beneficiary)
    event["queryStringParameters"] = None
    event["body"] = json.dumps({"q": "donat winter cloths", "role": "Super Admin"})
    response = LF.navbar_search_handler(event, None)
    assert response["statusCode"] == 200
    body = _body(response)
    assert body["role"] == "Beneficiary"
    assert [s["type"] for s in body["sections"]] == ["help_requests"]


@pytest.mark.parametrize("event", [
    {
        "service": "navbar_search",
        "q": "winter",
        "requestContext": {"authorizer": {"claims": {"sub": "user-1", "cognito:groups": "SuperAdmins"}}},
    },
    {
        "body": json.dumps({"service": "navbar_search", "q": "winter"}),
        "requestContext": {"authorizer": {"claims": {"sub": "user-1", "cognito:groups": "SuperAdmins"}}},
    },
    {
        "queryStringParameters": {"service": "navbar_search", "q": "winter"},
        "requestContext": {"authorizer": {"claims": {"sub": "user-1", "cognito:groups": "SuperAdmins"}}},
    },
])
def test_a_call_through_the_router_with_claims_gets_401(fake_store, event):
    event = dict(event)
    original_context = event["requestContext"]
    response = LF.lambda_handler(event, None)
    assert response["statusCode"] == 401
    assert _body(response) == {"error": "Sign in to search"}
    assert fake_store.calls == []
    assert event["requestContext"] is original_context


def test_the_smoke_sample_gets_401_with_an_error_key(fake_store):
    sample = json.loads(SMOKE_SAMPLE_PATH.read_text(encoding="utf-8"))
    response = LF.lambda_handler(smoke.build_event(sample), None)
    status, body = smoke.parse_response(response)
    assert status == 401
    assert isinstance(body, dict) and "error" in body
    assert smoke.check(sample, status, body) == []
    assert fake_store.calls == []


def test_the_sign_in_check_is_built_once_from_the_functions_settings(monkeypatch):
    monkeypatch.setattr(LF, "_SIGN_IN_VERIFIER", None)
    monkeypatch.setenv("SAAYAM_COGNITO_USER_POOL_ID", "aa-test-1_TestPool1")
    monkeypatch.setenv("SAAYAM_COGNITO_CLIENT_IDS", "test-client-a")
    first = LF._sign_in_verifier()
    assert first is not None and LF._sign_in_verifier() is first
    monkeypatch.setattr(LF, "_SIGN_IN_VERIFIER", None)
    monkeypatch.delenv("SAAYAM_COGNITO_USER_POOL_ID")
    assert LF._sign_in_verifier() is None


def test_the_handler_answers_400_for_bad_text(fake_store):
    response = LF.navbar_search_handler(_event(q="a"), None)
    assert response["statusCode"] == 400
    assert "2 characters" in _body(response)["error"]


def test_the_handler_reads_a_json_body_too(fake_store):
    event = _event()
    event["queryStringParameters"] = None
    event["body"] = json.dumps({"q": "free food", "mode": "suggest"})
    assert _body(LF.navbar_search_handler(event, None))["mode"] == "suggest"


def test_the_handler_hides_unexpected_errors(monkeypatch):
    def broken():
        raise RuntimeError("password=hunter2 host=db.internal")

    monkeypatch.setattr(LF, "_navbar_search_store", broken)
    response = LF.navbar_search_handler(_event(), None)
    assert response["statusCode"] == 500
    assert _body(response) == {"error": "Search failed"}


def test_the_router_keeps_the_proxy_shape_when_routing_fails(monkeypatch):
    def broken(event, context):
        raise RuntimeError("boom")

    monkeypatch.setattr(LF, "navbar_search_handler", broken)
    response = LF.lambda_handler({"queryStringParameters": {"service": "navbar_search"}}, None)
    assert response["statusCode"] == 500
    assert json.loads(response["body"]) == {"error": "Search failed"}
