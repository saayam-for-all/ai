"""Generate Answer and the login: who can ask about a request that isn't theirs.

A request is found only for the people it belongs to. Stewards, Admins and
Super Admins see every request in their dashboards, so their login lets them ask
about any of them. Everyone else is answered exactly as before, and so is
everyone when the login is missing, fails the check or can't be checked.

The logins here are signed with a key made for the test, and the database is a
stand-in that answers by the statement it is sent. Events have the shape the API
Gateway template gives them: the body, plus the Authorization header.
"""
import base64
import json
import sys
import time
from unittest import mock

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

import lambda_function as LF
from services.cognito_token import CognitoVerifier
from utils import request_db

pytestmark = pytest.mark.contract

POOL = "aa-test-1_TestPool1"
ISSUER = f"https://cognito-idp.aa-test-1.amazonaws.com/{POOL}"
CLIENT = "test-client-a"
REQ_ID = "REQ-00-000-000-0788"
OWNER, BENEFICIARY, SOMEONE_ELSE = "SID-owner", "SID-beneficiary", "SID-someone-else"
DESCRIPTION = "The pipe under my kitchen sink has been leaking since last night."
FOLLOW_UP = [{"role": "assistant", "content": "Look for a local plumber."},
             {"role": "user", "content": "Which of those work on weekends?"}]


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _int_b64(n):
    return _b64(n.to_bytes((n.bit_length() + 7) // 8, "big"))


@pytest.fixture(scope="module")
def pool_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="module")
def login(pool_key):
    """A signed ID token, the one the web app sends. `claims` replace the usual ones."""
    def sign(groups=("Admins",), key=pool_key, **claims):
        now = time.time()
        payload = {"iss": ISSUER, "aud": CLIENT, "token_use": "id", "iat": now - 60, "exp": now + 3600,
                   "email": "me@example.org", "email_verified": True, "cognito:groups": list(groups or ())}
        payload.update(claims)
        signed = ".".join(_b64(json.dumps(part).encode())
                          for part in ({"alg": "RS256", "kid": "kid-1"}, payload))
        return f"{signed}.{_b64(key.sign(signed.encode(), padding.PKCS1v15(), hashes.SHA256()))}"
    return sign


@pytest.fixture
def pool(pool_key, monkeypatch):
    """The user pool's published keys. Setting `down` makes them unreachable."""
    numbers = pool_key.public_key().public_numbers()
    published = mock.Mock(down=False, fetches=0)

    def fetch(host, path):
        published.fetches += 1
        if published.down:
            raise OSError("network down")
        return {"keys": [{"kid": "kid-1", "kty": "RSA", "alg": "RS256", "use": "sig",
                          "e": _int_b64(numbers.e), "n": _int_b64(numbers.n)}]}

    monkeypatch.setattr(LF, "_SIGN_IN_VERIFIER", CognitoVerifier(POOL, [CLIENT], fetch=fetch))
    return published


class _Database:
    """One request, answered by what the statement asks for. `reads` says
    whether each lookup matched the owner or took the request by its ID alone."""

    def __init__(self):
        self.reads = []
        self.fails = None
        self._rows = []

    def cursor(self, **_kwargs):
        return self

    def close(self):
        pass

    def execute(self, query, params=None):
        if "information_schema.columns" in query:
            columns = ("req_id", "creator_id", "beneficiary_id", "req_subj", "req_desc", "req_loc", "req_cat_id")
            self._rows = [{"table_name": "requests", "column_name": c} for c in columns]
        elif "information_schema.tables" in query:
            self._rows = [{"table_name": t} for t in request_db.ADDITIONAL_INFO_TABLES]
        else:
            if self.fails:
                raise self.fails
            checks_owner = "r.creator_id = %s OR r.beneficiary_id = %s" in query
            self.reads.append("owner" if checks_owner else "any owner")
            req_id, *people = params
            found = req_id == REQ_ID and (not checks_owner or {OWNER, BENEFICIARY} & set(people))
            self._rows = [{"req_id": REQ_ID, "creator_id": OWNER, "beneficiary_id": BENEFICIARY,
                           "req_subj": "Need a plumber", "req_desc": DESCRIPTION,
                           "req_loc": "Raleigh", "req_cat_id": "3.3"}] if found else []

    def fetchall(self):
        return self._rows


@pytest.fixture
def database(monkeypatch):
    db = _Database()
    request_db.reset_schema_cache()
    monkeypatch.setattr(request_db, "get_connection", lambda: db)
    yield db
    request_db.reset_schema_cache()


@pytest.fixture
def model():
    with mock.patch("utils.generate_answer_service.generate_ai_answer", return_value="Call a plumber.") as generate:
        yield generate


def _ask(token=None, user_id=SOMEONE_ELSE, req_id=REQ_ID, history=(), **extra):
    body = {"req_id": req_id, "conversation_history": list(history), **extra}
    if user_id:
        body["user_id"] = user_id
    return LF.generate_answer_handler({"body": body, "headers": {"Authorization": token or ""}}, None)


def _assert_not_found(response, database, model):
    """What someone who isn't on the request has always been told."""
    assert response["statusCode"] == 404
    assert response["body"] == {"error": "No request found for the given user_id and req_id"}
    assert database.reads == ["owner"]
    model.assert_not_called()


# -------------------------------------------------------------------
# Stewards and above
# -------------------------------------------------------------------

@pytest.mark.parametrize("groups", [["Stewards"], ["Admins"], ["SuperAdmins"], ["Beneficiaries", "Stewards"]])
def test_a_steward_or_above_can_ask_about_anyones_request(login, pool, database, model, groups):
    response = _ask(login(groups))

    assert response["statusCode"] == 200
    assert response["body"] == {"answer": "Call a plumber.", "source": "database"}
    assert database.reads == ["owner", "any owner"]
    assert model.call_args.kwargs["description"] == DESCRIPTION


def test_bearer_before_the_token_is_accepted(login, pool, database, model):
    assert _ask(f"Bearer {login()}")["body"]["source"] == "database"


def test_their_follow_up_uses_the_request_too(login, pool, database, model):
    """Without the login this answered from the conversation alone (#219)."""
    response = _ask(login(), history=FOLLOW_UP)

    assert response["body"] == {"answer": "Call a plumber.", "source": "database"}


def test_they_can_leave_out_user_id(login, pool, database, model):
    assert _ask(login(), user_id=None)["statusCode"] == 200
    assert database.reads == ["any owner"]


def test_a_request_that_does_not_exist_is_still_not_found(login, pool, database, model):
    assert _ask(login(), req_id="REQ-nope")["statusCode"] == 404
    assert database.reads == ["owner", "any owner"]
    model.assert_not_called()


def test_a_database_that_fails_on_the_second_lookup_is_an_outage(login, pool, database, model):
    """The owner lookup finds nothing, then the store goes away."""
    real = LF._lookup_request

    def lookup(user_id, req_id, any_owner=False):
        if any_owner:
            database.fails = ConnectionError("host=db.internal password=hunter2")
        return real(user_id, req_id, any_owner=any_owner)

    with mock.patch.object(LF, "_lookup_request", side_effect=lookup):
        response = _ask(login())

    assert response["statusCode"] == 503
    assert response["body"]["code"] == "REQUEST_STORE_UNAVAILABLE"
    assert "hunter2" not in json.dumps(response)


def test_the_router_passes_the_login_on(login, pool, database, model):
    event = {"body": {"service": "generate_answer", "req_id": REQ_ID, "user_id": SOMEONE_ELSE},
             "headers": {"Authorization": login()}}

    assert LF.lambda_handler(event, None)["body"]["source"] == "database"


# -------------------------------------------------------------------
# Everyone else, exactly as before
# -------------------------------------------------------------------

@pytest.mark.parametrize("groups", [["Beneficiaries"], ["Volunteers"], [], ["admins"], ["Admins-old"]])
def test_other_roles_get_the_answer_they_got_before(login, pool, database, model, groups):
    _assert_not_found(_ask(login(groups)), database, model)


@pytest.mark.parametrize("person", [OWNER, BENEFICIARY])
def test_the_people_on_the_request_are_answered_with_optional_cache_verification(
        login, pool, database, model, person):
    assert _ask(login(["Beneficiaries"]), user_id=person)["statusCode"] == 200
    assert database.reads == ["owner"]
    assert pool.fetches == 1


def test_direct_request_text_needs_no_database_lookup(login, pool, database, model):
    response = _ask(login(), subject="Need a plumber", description="A leaking pipe.")

    assert response["body"]["source"] == "request"
    assert database.reads == [] and pool.fetches == 1


def test_a_database_that_is_down_is_reported_without_checking_the_login(login, pool, database, model):
    database.fails = ConnectionError("connection refused")

    assert _ask(login())["statusCode"] == 503
    assert pool.fetches == 0


def test_a_call_with_no_login_is_unchanged(pool, database, model):
    """How every call arrives until the API Gateway template passes the login on."""
    _assert_not_found(_ask(), database, model)
    database.reads.clear()
    response = LF.generate_answer_handler({"req_id": REQ_ID, "user_id": SOMEONE_ELSE}, None)
    _assert_not_found(response, database, model)
    assert pool.fetches == 0


# -------------------------------------------------------------------
# A login that isn't one
# -------------------------------------------------------------------

def test_a_role_written_into_the_request_opens_nothing(login, pool, database, model):
    """A role counts only inside a login that passes the check."""
    claims = {"cognito:groups": "SuperAdmins", "email": "boss@example.org"}
    event = {
        "body": {"req_id": REQ_ID, "user_id": SOMEONE_ELSE, "role": "Admin", "any_owner": True,
                 "caller": {"groups": ["Admins"]}, "groups": ["Admins"]},
        "headers": {"Authorization": login(["Beneficiaries"]), "cognito:groups": "Admins"},
        "requestContext": {"authorizer": {"claims": claims}},
        "caller": {"groups": ["Admins"]},
        "any_owner": True,
    }

    _assert_not_found(LF.generate_answer_handler(event, None), database, model)


@pytest.mark.parametrize("claims", [
    pytest.param({"exp": 1}, id="expired"),
    pytest.param({"aud": "another-app"}, id="another app"),
    pytest.param({"iss": ISSUER + "x"}, id="another user pool"),
    pytest.param({"token_use": "access"}, id="an access token"),
])
def test_a_login_that_fails_the_check_opens_nothing(login, pool, database, model, claims):
    _assert_not_found(_ask(login(**claims)), database, model)


def test_a_changed_or_forged_login_opens_nothing(login, pool, database, model):
    header, _, signature = login(["Beneficiaries"]).split(".")
    promoted = f"{header}.{login(['SuperAdmins']).split('.')[1]}.{signature}"
    another_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    for token in (promoted, login(key=another_key), "not-a-token", "a.b.c"):
        database.reads.clear()
        _assert_not_found(_ask(token), database, model)


# -------------------------------------------------------------------
# When the login can't be checked
# -------------------------------------------------------------------

def test_until_the_settings_are_there_nothing_changes(login, database, model, monkeypatch, capsys):
    """The template can go live before the two settings do."""
    monkeypatch.setattr(LF, "_SIGN_IN_VERIFIER", None)
    monkeypatch.delenv("SAAYAM_COGNITO_USER_POOL_ID", raising=False)

    _assert_not_found(_ask(login()), database, model)
    assert "its settings are not set" in capsys.readouterr().out
    assert _ask(login(), user_id=OWNER)["statusCode"] == 200


def test_unreachable_sign_in_keys_change_nothing(login, pool, database, model):
    pool.down = True

    _assert_not_found(_ask(login()), database, model)
    assert _ask(login(), user_id=OWNER)["statusCode"] == 200


@pytest.mark.parametrize("module", ["services.cognito_token", "services.caller"])
def test_a_broken_login_check_cannot_break_the_endpoint(login, pool, database, model, module):
    with mock.patch.dict(sys.modules, {module: None}):
        _assert_not_found(_ask(login()), database, model)
        assert _ask(login(), user_id=OWNER)["statusCode"] == 200


def test_the_login_check_does_not_load_the_search(login, pool, database, model):
    """The search's word lists take over a second to load."""
    with mock.patch.dict(sys.modules, {"services.navbar_search": None, "services.search_categories": None}):
        assert _ask(login())["statusCode"] == 200


def test_the_log_names_the_role_and_nobody(login, pool, database, model, capsys):
    good, bad = login(), login(exp=1)
    _ask(good)
    _ask(bad)
    logged = capsys.readouterr().out

    assert "for a verified Admin" in logged
    assert "TokenError: expired" in logged
    for private in (good, bad, good.split(".")[1], "me@example.org", REQ_ID, SOMEONE_ELSE, OWNER, DESCRIPTION):
        assert private not in logged


# Initial answer cache identity tests (#277)


def test_cache_identity_accepts_verified_caller(login, pool):
    LF._sign_in_verifier().verify(login(sub="warmup-user"))

    token = login(sub="user-123")
    event = {"headers": {"Authorization": f"Bearer {token}"}}

    assert LF._verified_answer_cache_identity(event) == (f"{ISSUER}:user-123")


def test_cache_identity_rejects_missing_subject(login, pool):
    LF._sign_in_verifier().verify(login(sub="warmup-user"))

    token = login()
    event = {"headers": {"Authorization": token}}

    assert LF._verified_answer_cache_identity(event) is None


def test_cache_identity_rejects_expired_token(login, pool):
    LF._sign_in_verifier().verify(login(sub="warmup-user"))

    token = login(
        sub="user-123",
        exp=time.time() - 300,
    )

    event = {"headers": {"Authorization": token}}

    assert LF._verified_answer_cache_identity(event) is None


def test_cache_identity_separates_verified_callers(login, pool):
    LF._sign_in_verifier().verify(login(sub="warmup-user"))

    first = {"headers": {"Authorization": login(sub="user-123")}}

    second = {"headers": {"Authorization": login(sub="user-456")}}

    assert LF._verified_answer_cache_identity(first) != (
        LF._verified_answer_cache_identity(second)
    )


@pytest.fixture
def answer_cache_ready(login, pool, monkeypatch):
    from utils.answer_cache import AnswerCache

    cache = AnswerCache()
    monkeypatch.setattr(LF, "_INITIAL_ANSWER_CACHE", cache)

    LF._sign_in_verifier().verify(login(sub="warmup-user"))

    return cache


def test_initial_answer_cache_reuses_answer(login, answer_cache_ready, database, model):
    token = login(sub="user-123")

    first = _ask(token, user_id=OWNER)
    second = _ask(token, user_id=OWNER)

    assert first["statusCode"] == 200
    assert second["statusCode"] == 200
    assert first["body"] == second["body"]
    assert model.call_count == 1
    assert database.reads == ["owner", "owner"]


def test_initial_answer_cache_isolates_callers(
    login, answer_cache_ready, database, model
):
    model.side_effect = ["Answer one", "Answer two"]

    first = _ask(login(sub="user-123"), user_id=OWNER)
    second = _ask(login(sub="user-456"), user_id=OWNER)

    assert first["body"]["answer"] == "Answer one"
    assert second["body"]["answer"] == "Answer two"
    assert model.call_count == 2


def test_initial_answer_cache_bypasses_follow_up(
    login, answer_cache_ready, database, model
):
    token = login(sub="user-123")

    _ask(token, user_id=OWNER)

    response = _ask(
        token,
        user_id=OWNER,
        history=FOLLOW_UP,
    )

    assert response["statusCode"] == 200
    assert model.call_count == 2


def test_initial_answer_cache_invalidates_changed_input(
    login, answer_cache_ready, database, model
):
    token = login(sub="user-123")

    _ask(token, user_id=OWNER, location="Michigan")
    _ask(token, user_id=OWNER, location="California")

    assert model.call_count == 2


def test_initial_answer_cache_does_not_store_failures(
    login, answer_cache_ready, database, model
):
    token = login(sub="user-123")

    model.side_effect = [
        RuntimeError("Provider unavailable"),
        "Recovered answer",
    ]

    first = _ask(token, user_id=OWNER)
    second = _ask(token, user_id=OWNER)
    third = _ask(token, user_id=OWNER)

    assert first["statusCode"] == 502
    assert second["statusCode"] == 200
    assert third["statusCode"] == 200
    assert third["body"]["answer"] == "Recovered answer"
    assert model.call_count == 2


def test_initial_answer_cache_bypasses_missing_login(
    answer_cache_ready, database, model
):
    _ask(user_id=OWNER)
    _ask(user_id=OWNER)

    assert model.call_count == 2


def test_initial_answer_cache_fetches_cold_signing_keys(
    login, pool, database, model, monkeypatch
):
    from utils.answer_cache import AnswerCache

    monkeypatch.setattr(LF, "_INITIAL_ANSWER_CACHE", AnswerCache())

    token = login(sub="user-123")

    first = _ask(token, user_id=OWNER)
    second = _ask(token, user_id=OWNER)

    assert first["statusCode"] == 200
    assert second["statusCode"] == 200
    assert first["body"] == second["body"]
    assert model.call_count == 1
    assert pool.fetches == 1


def test_initial_answer_cache_does_not_store_empty_answer(
    login, answer_cache_ready, database, model
):
    token = login(sub="user-123")
    model.side_effect = ["", "Valid answer"]

    first = _ask(token, user_id=OWNER)
    second = _ask(token, user_id=OWNER)
    third = _ask(token, user_id=OWNER)

    assert first["statusCode"] == 502
    assert second["statusCode"] == 200
    assert third["body"]["answer"] == "Valid answer"
    assert model.call_count == 2


def test_initial_answer_cache_bypasses_missing_request_id(
    login, answer_cache_ready, database, model
):
    token = login(sub="user-123")

    for _ in range(2):
        response = _ask(
            token,
            req_id=None,
            subject="Need help",
            description="Need housing assistance",
        )
        assert response["statusCode"] == 200

    assert model.call_count == 2


def test_initial_answer_cache_expires(
    login, answer_cache_ready, database, model, monkeypatch
):
    from utils.answer_cache import AnswerCache

    clock = [0.0]

    monkeypatch.setattr(
        LF,
        "_INITIAL_ANSWER_CACHE",
        AnswerCache(
            ttl_seconds=10,
            clock=lambda: clock[0],
        ),
    )

    token = login(sub="user-123")

    _ask(token, user_id=OWNER)

    clock[0] = 9
    _ask(token, user_id=OWNER)

    assert model.call_count == 1

    clock[0] = 10
    _ask(token, user_id=OWNER)

    assert model.call_count == 2


def test_initial_answer_cache_preserves_request_lookup(
    login, answer_cache_ready, database, model
):
    token = login(
        groups=["Beneficiaries"],
        sub="user-123",
    )

    first = _ask(token, user_id=OWNER)
    assert first["statusCode"] == 200

    second = _ask(token, user_id=SOMEONE_ELSE)

    assert second["statusCode"] == 404
    assert model.call_count == 1


def test_initial_answer_cache_lookup_failure_is_nonfatal(
    login, answer_cache_ready, database, model
):
    token = login(sub="user-123")

    with mock.patch.object(
        answer_cache_ready,
        "get",
        side_effect=RuntimeError("Cache unavailable"),
    ):
        response = _ask(token, user_id=OWNER)

    assert response["statusCode"] == 200
    assert model.call_count == 1


def test_initial_answer_cache_write_failure_is_nonfatal(
    login, answer_cache_ready, database, model
):
    token = login(sub="user-123")

    with mock.patch.object(
        answer_cache_ready,
        "put",
        side_effect=RuntimeError("Cache unavailable"),
    ):
        response = _ask(token, user_id=OWNER)

    assert response["statusCode"] == 200
    assert model.call_count == 1


def test_cache_identity_rejects_missing_token():
    assert LF._verified_answer_cache_identity({}) is None


def test_cache_identity_rejects_invalid_token(login, pool):
    LF._sign_in_verifier().verify(login(sub="warmup-user"))

    event = {"headers": {"Authorization": "invalid-token"}}

    assert LF._verified_answer_cache_identity(event) is None


def test_cache_identity_ignores_untrusted_body():
    event = {
        "body": {
            "user_id": "user-123",
            "sub": "user-123",
            "iss": ISSUER,
        }
    }

    assert LF._verified_answer_cache_identity(event) is None


def test_cache_identity_bypasses_when_verifier_unavailable(login, monkeypatch):
    monkeypatch.setattr(LF, "_sign_in_verifier", lambda: None)

    event = {"headers": {"Authorization": login(sub="user-123")}}

    assert LF._verified_answer_cache_identity(event) is None


def test_initial_answer_cache_bypasses_session_memory(
    login, answer_cache_ready, database, model
):
    token = login(sub="user-123")

    with mock.patch.object(
        LF,
        "_local_session_memory",
        return_value="Previous conversation summary",
    ):
        first = _ask(token, user_id=OWNER)
        second = _ask(token, user_id=OWNER)

    assert first["statusCode"] == 200
    assert second["statusCode"] == 200
    assert model.call_count == 2


def test_initial_answer_cache_reuses_direct_request(
    login, answer_cache_ready, database, model
):
    token = login(sub="user-123")

    inputs = {
        "subject": "Need housing assistance",
        "description": "Looking for affordable housing",
    }

    first = _ask(token, user_id=OWNER, **inputs)
    second = _ask(token, user_id=OWNER, **inputs)

    assert first["statusCode"] == 200
    assert second["statusCode"] == 200
    assert first["body"] == second["body"]
    assert first["body"]["source"] == "request"
    assert model.call_count == 1
    assert database.reads == []


def test_initial_answer_cache_does_not_store_busy_response(
    login, answer_cache_ready, database, model
):
    from utils.model_fallback import ModelChainBusy

    token = login(sub="user-123")

    model.side_effect = [
        ModelChainBusy(
            "model is busy",
            retry_after_seconds=30,
        ),
        "Recovered answer",
    ]

    first = _ask(token, user_id=OWNER)
    second = _ask(token, user_id=OWNER)
    third = _ask(token, user_id=OWNER)

    assert first["statusCode"] == 503
    assert first["body"]["code"] == "AI_BUSY"

    assert second["statusCode"] == 200
    assert third["statusCode"] == 200
    assert third["body"]["answer"] == "Recovered answer"

    assert model.call_count == 2

def test_initial_answer_cache_bypasses_unavailable_signing_keys(
    login, pool, database, model, monkeypatch
):
    from utils.answer_cache import AnswerCache

    monkeypatch.setattr(LF, "_INITIAL_ANSWER_CACHE", AnswerCache())
    pool.down = True
    token = login(sub="user-123")

    first = _ask(token, user_id=OWNER)

    assert first["statusCode"] == 200
    assert model.call_count == 1
    assert pool.fetches == 1


def test_initial_answer_cache_respects_key_fetch_retry_cooldown(
    login, pool, database, model, monkeypatch
):
    from utils.answer_cache import AnswerCache

    monkeypatch.setattr(LF, "_INITIAL_ANSWER_CACHE", AnswerCache())
    pool.down = True
    token = login(sub="user-123")

    first = _ask(token, user_id=OWNER)
    second = _ask(token, user_id=OWNER)

    assert first["statusCode"] == 200
    assert second["statusCode"] == 200
    assert model.call_count == 2
    assert pool.fetches == 1


def test_initial_answer_cache_uses_normalized_history(
    login, answer_cache_ready, database, model
):
    token = login(sub="user-123")

    first = _ask(
        token,
        user_id=OWNER,
        conversation_history="invalid history",
    )
    second = _ask(token, user_id=OWNER)

    assert first["statusCode"] == 200
    assert second["statusCode"] == 200
    assert first["body"] == second["body"]
    assert model.call_count == 1
    assert model.call_args.kwargs["conversation_history"] is None


# More Organizations cache authentication coverage (#277)


@pytest.fixture
def org_cache_ready(monkeypatch):
    from utils.org_search_cache import OrganizationSearchCache

    monkeypatch.setattr(
        LF, "_ORG_SEARCH_CACHE", OrganizationSearchCache()
    )


@pytest.fixture
def org_search_model():
    from utils.search_orgs import normalize_result

    result = normalize_result({
        "organizations": [
            {
                "organization_name": "Test Food Bank",
                "location": "Michigan",
                "rating": 4.5,
            }
        ]
    })

    with mock.patch(
        "utils.search_orgs.find_organizations",
        return_value=result,
    ) as model:
        yield model


def _ask_orgs(token=None, **extra):
    payload = {
        "subject": "Food assistance",
        "description": "Private grocery assistance request",
        "location": "Michigan",
        "category": "Food Security",
    }
    payload.update(extra)

    event = {"body": json.dumps(payload)}

    if token is not None:
        event["headers"] = {
            "Authorization": f"Bearer {token}"
        }

    return LF.search_orgs_handler(event, None)


def test_org_cache_accepts_verified_token(
    login, pool, org_cache_ready, org_search_model
):
    token = login(sub="org-user-1")

    first = _ask_orgs(token)
    second = _ask_orgs(token)

    assert first["statusCode"] == 200
    assert first == second
    assert org_search_model.call_count == 1
    assert pool.fetches == 1


def test_org_cache_isolates_verified_callers(
    login, pool, org_cache_ready, org_search_model
):
    first_token = login(sub="org-user-1")
    second_token = login(sub="org-user-2")

    _ask_orgs(first_token)
    _ask_orgs(second_token)
    _ask_orgs(first_token)

    assert org_search_model.call_count == 2


def test_org_cache_uses_shared_scope_for_invalid_token(
    login, pool, org_cache_ready, org_search_model
):
    valid_token = login(sub="org-user-1")

    _ask_orgs(valid_token)
    first = _ask_orgs("invalid-token")
    second = _ask_orgs("invalid-token")

    assert first["statusCode"] == 200
    assert second["statusCode"] == 200
    assert first == second
    assert org_search_model.call_count == 2


def test_org_cache_does_not_trust_body_identity(
    login, pool, org_cache_ready, org_search_model
):
    token = login(sub="org-user-1")

    _ask_orgs(token)

    first = _ask_orgs(user_id="org-user-1")
    second = _ask_orgs(user_id="org-user-1")

    assert first["statusCode"] == 200
    assert second["statusCode"] == 200
    assert first == second
    assert org_search_model.call_count == 2


def test_org_cache_uses_shared_scope_during_signing_key_outage(
    login, pool, org_cache_ready, org_search_model
):
    pool.down = True
    token = login(sub="org-user-1")

    first = _ask_orgs(token)
    second = _ask_orgs(token)

    assert first["statusCode"] == 200
    assert second["statusCode"] == 200
    assert first == second
    assert org_search_model.call_count == 1
    assert pool.fetches == 1


def test_org_cache_logs_do_not_expose_private_inputs(
    login, pool, org_cache_ready, org_search_model, caplog
):
    caller = "private-org-user-123"
    description = "Private medical and financial information"
    token = login(sub=caller)

    _ask_orgs(token, description=description)
    _ask_orgs(token, description=description)
    _ask_orgs(description=description)
    _ask_orgs(description=description)

    with mock.patch.object(
        LF._ORG_SEARCH_CACHE,
        "get",
        side_effect=RuntimeError(description),
    ):
        _ask_orgs(description=description)

    messages = [
        record.getMessage()
        for record in caplog.records
        if "org_search_cache" in record.getMessage()
    ]

    assert "org_search_cache status=miss" in messages
    assert "org_search_cache status=hit" in messages
    assert "org_search_cache status=bypass reason=cache_error" in messages
    assert messages.count("org_search_cache status=hit") == 2
    assert messages.count("org_search_cache status=miss") == 2

    logs = "\n".join(messages)

    assert caller not in logs
    assert description not in logs
    assert token not in logs
