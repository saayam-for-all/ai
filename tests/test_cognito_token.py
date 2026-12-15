"""The sign-in check behind the navbar search (#273): Cognito ID tokens are
verified with the user pool's public keys. The keys are made here and the key
fetch is faked, so nothing touches the network or a real pool."""
import base64
import json

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

import services.cognito_token as ct
from services.cognito_token import (
    CognitoVerifier,
    KeysUnavailable,
    TokenError,
    bearer_token,
    verifier_from_env,
)

pytestmark = pytest.mark.unit

POOL = "aa-test-1_TestPool1"
ISSUER = "https://cognito-idp.aa-test-1.amazonaws.com/aa-test-1_TestPool1"
CLIENT = "test-client-a"
NOW = 1_800_000_000.0


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _int_b64(n: int) -> str:
    return _b64(n.to_bytes((n.bit_length() + 7) // 8, "big"))


@pytest.fixture(scope="module")
def keys():
    return {name: rsa.generate_private_key(public_exponent=65537, key_size=2048)
            for name in ("pool", "other")}


def _jwk(kid, private_key):
    numbers = private_key.public_key().public_numbers()
    return {"kid": kid, "kty": "RSA", "alg": "RS256", "use": "sig",
            "e": _int_b64(numbers.e), "n": _int_b64(numbers.n)}


def _token(private_key, kid="kid-1", alg="RS256", **overrides):
    claims = {"iss": ISSUER, "aud": CLIENT, "token_use": "id", "exp": NOW + 3600, "iat": NOW - 60,
              "email": "me@example.org", "email_verified": True, "cognito:groups": ["Volunteers"]}
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    header = _b64(json.dumps({"alg": alg, "kid": kid}).encode())
    payload = _b64(json.dumps(claims).encode())
    signature = private_key.sign(f"{header}.{payload}".encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{header}.{payload}.{_b64(signature)}"


class Published:
    """The pool's published keys, counting fetches."""

    def __init__(self, *jwks, fail=False):
        self.jwks = list(jwks)
        self.fail = fail
        self.fetches = []

    def __call__(self, host, path):
        self.fetches.append((host, path))
        if self.fail:
            raise OSError("network down")
        return {"keys": list(self.jwks)}


class Clock:
    def __init__(self, now=NOW):
        self.now = now

    def __call__(self):
        return self.now


def _verifier(keys, published=None, clock=None):
    published = published or Published(_jwk("kid-1", keys["pool"]))
    return CognitoVerifier(POOL, [CLIENT], fetch=published, clock=clock or Clock()), published


# ---------- tokens that pass ----------

def test_a_real_token_gives_its_claims(keys):
    verifier, published = _verifier(keys)
    claims = verifier.verify(_token(keys["pool"]))
    assert claims["email"] == "me@example.org" and claims["cognito:groups"] == ["Volunteers"]
    assert published.fetches == [("cognito-idp.aa-test-1.amazonaws.com", "/aa-test-1_TestPool1/.well-known/jwks.json")]


def test_the_keys_are_fetched_once(keys):
    verifier, published = _verifier(keys)
    for _ in range(3):
        verifier.verify(_token(keys["pool"]))
    assert len(published.fetches) == 1


def test_a_token_just_past_expiry_is_within_the_leeway(keys):
    verifier, _ = _verifier(keys)
    assert verifier.verify(_token(keys["pool"], exp=NOW - ct.LEEWAY_SECONDS + 1))


# ---------- tokens that fail ----------

def test_a_token_signed_with_another_key_is_refused(keys):
    verifier, _ = _verifier(keys)
    with pytest.raises(TokenError):
        verifier.verify(_token(keys["other"]))


def test_a_token_whose_claims_were_changed_is_refused(keys):
    verifier, _ = _verifier(keys)
    header, payload, signature = _token(keys["pool"]).split(".")
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    claims["cognito:groups"] = ["SuperAdmins"]
    with pytest.raises(TokenError):
        verifier.verify(f"{header}.{_b64(json.dumps(claims).encode())}.{signature}")


@pytest.mark.parametrize("alg", ["none", "HS256", "RS512"])
def test_only_rs256_is_accepted(keys, alg):
    verifier, published = _verifier(keys)
    with pytest.raises(TokenError):
        verifier.verify(_token(keys["pool"], alg=alg))
    assert published.fetches == []


@pytest.mark.parametrize("overrides", [
    {"iss": "https://cognito-idp.aa-test-1.amazonaws.com/aa-test-1_OtherPool"},
    {"aud": "another-app"},
    {"aud": [CLIENT]},
    {"token_use": "access"},
    {"exp": NOW - ct.LEEWAY_SECONDS - 1},
    {"exp": None},
    {"exp": "never"},
    {"exp": True},
    {"iat": NOW + ct.LEEWAY_SECONDS + 1},
])
def test_claims_that_do_not_fit_are_refused(keys, overrides):
    verifier, _ = _verifier(keys)
    with pytest.raises(TokenError):
        verifier.verify(_token(keys["pool"], **overrides))


@pytest.mark.parametrize("token", [
    None, 42, "", "abc", "a.b", "a.b.c.d", "a..c", "e30.e30.", "e30.e30.e30", "a.b.c",
    "ä.b.c", "x" * (ct.MAX_TOKEN_LENGTH + 1),
])
def test_malformed_tokens_are_refused_without_fetching_keys(keys, token):
    verifier, published = _verifier(keys)
    with pytest.raises(TokenError):
        verifier.verify(token)
    assert published.fetches == []


# ---------- the pool's keys ----------

def test_an_unknown_key_fetches_again_at_most_every_5_minutes(keys):
    clock = Clock()
    verifier, published = _verifier(keys, clock=clock)
    verifier.verify(_token(keys["pool"]))
    rotated = _token(keys["other"], kid="kid-2")
    with pytest.raises(TokenError):
        verifier.verify(rotated)
    assert len(published.fetches) == 1
    published.jwks.append(_jwk("kid-2", keys["other"]))  # the pool adds a key
    clock.now += ct.REFRESH_SECONDS
    assert verifier.verify(rotated)
    assert len(published.fetches) == 2


def test_unreachable_keys_wait_before_the_next_fetch(keys):
    clock = Clock()
    published = Published(fail=True)
    verifier, _ = _verifier(keys, published, clock)
    token = _token(keys["pool"])
    for _ in range(2):
        with pytest.raises(KeysUnavailable):
            verifier.verify(token)
    assert len(published.fetches) == 1
    published.fail = False
    published.jwks = [_jwk("kid-1", keys["pool"])]
    clock.now += ct.RETRY_SECONDS
    assert verifier.verify(token)
    assert len(published.fetches) == 2


@pytest.mark.parametrize("document", [{"nokeys": []}, {"keys": "x"}, ["x"], None])
def test_a_bad_key_document_means_keys_unavailable(keys, document):
    verifier = CognitoVerifier(POOL, [CLIENT], fetch=lambda host, path: document, clock=Clock())
    with pytest.raises(KeysUnavailable):
        verifier.verify(_token(keys["pool"]))


def test_keys_of_other_kinds_are_skipped(keys):
    published = Published({"kid": "kid-1", "kty": "EC"},
                          {**_jwk("kid-1", keys["pool"]), "use": "enc"},
                          {**_jwk("kid-1", keys["pool"]), "alg": "RS512"})
    verifier, _ = _verifier(keys, published)
    with pytest.raises(TokenError):
        verifier.verify(_token(keys["pool"]))


class FakeHTTPS:
    def __init__(self, status=200, body=b'{"keys": []}'):
        self.status, self.body = status, body
        self.calls = []
        self.closed = False

    def __call__(self, host, timeout):
        self.calls.append((host, timeout))
        return self

    def request(self, method, path, headers=None):
        self.calls.append((method, path))

    def getresponse(self):
        return self

    def read(self, limit):
        return self.body[:limit]

    def close(self):
        self.closed = True


def test_keys_are_fetched_over_https_with_a_timeout(monkeypatch):
    fake = FakeHTTPS(body=b'{"keys": [{"kid": "k"}]}')
    monkeypatch.setattr(ct.http.client, "HTTPSConnection", fake)
    assert ct._fetch_keys("keys.example", "/path") == {"keys": [{"kid": "k"}]}
    assert fake.calls == [("keys.example", ct.FETCH_TIMEOUT_SECONDS), ("GET", "/path")]
    assert fake.closed


@pytest.mark.parametrize("status, body", [(500, b"{}"), (200, b"x" * (ct.MAX_KEYS_BYTES + 1))])
def test_a_failed_or_oversized_key_fetch_means_keys_unavailable(monkeypatch, status, body):
    fake = FakeHTTPS(status, body)
    monkeypatch.setattr(ct.http.client, "HTTPSConnection", fake)
    with pytest.raises(KeysUnavailable):
        ct._fetch_keys("keys.example", "/path")
    assert fake.closed


# ---------- settings and the header ----------

@pytest.mark.parametrize("pool_id", ["", "pool", "aa-test-1", "aa-test-1_", "aa-test-1_x/../y",
                                     "AA-TEST-1_X", "aa-test-1_x y", "aa-test-1_x.evil.example"])
def test_a_pool_id_of_the_wrong_form_is_refused(pool_id):
    with pytest.raises(ValueError):
        CognitoVerifier(pool_id, [CLIENT])


def test_at_least_one_app_client_is_needed():
    with pytest.raises(ValueError):
        CognitoVerifier(POOL, ["", " "])


def test_settings_from_the_environment():
    verifier = verifier_from_env({"SAAYAM_COGNITO_USER_POOL_ID": POOL, "SAAYAM_COGNITO_CLIENT_IDS": "a, b"})
    assert verifier is not None and verifier.issuer == ISSUER
    assert verifier_from_env({}) is None
    assert verifier_from_env({"SAAYAM_COGNITO_USER_POOL_ID": POOL}) is None
    assert verifier_from_env({"SAAYAM_COGNITO_USER_POOL_ID": "nope", "SAAYAM_COGNITO_CLIENT_IDS": "a"}) is None


@pytest.mark.parametrize("event, token", [
    ({"headers": {"Authorization": "abc"}}, "abc"),
    ({"headers": {"authorization": "Bearer abc"}}, "abc"),
    ({"headers": {"AUTHORIZATION": "bearer  abc "}}, "abc"),
    ({"headers": {"Authorization": "bearerabc"}}, "bearerabc"),
    ({"headers": {"Authorization": ""}}, None),
    ({"headers": {"Authorization": "Bearer "}}, None),
    ({"headers": {"Authorization": None}}, None),
    ({"headers": None}, None),
    ({"headers": {"X-Other": "abc"}}, None),
    ({}, None),
    (None, None),
    ({"requestContext": {"authorizer": {"claims": {"cognito:groups": "SuperAdmins"}}}}, None),
])
def test_the_token_comes_only_from_the_authorization_header(event, token):
    assert bearer_token(event) == token
