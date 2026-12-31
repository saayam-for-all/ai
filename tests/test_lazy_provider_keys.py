"""Provider keys load from SSM on first use, not at import (#237).
Successful reads are cached; failed reads back off, then retry."""
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from botocore.exceptions import ClientError

import utils.client as client_module


pytestmark = pytest.mark.unit

REPO_ROOT = Path(__file__).resolve().parent.parent


_COLD_START_SCRIPT = textwrap.dedent(
    """
    import json, sys, urllib.request
    import boto3

    created = []

    class _Stub:
        def get_parameters(self, **kwargs):
            return {"Parameters": []}

    def _client(service_name, *args, **kwargs):
        created.append(service_name)
        return _Stub()

    def _no_network(*args, **kwargs):
        raise AssertionError("cold-start check opened a URL")

    boto3.client = _client
    urllib.request.urlopen = _no_network

    import lambda_function as LF
    provider_sdks = ("groq", "google.genai", "langchain_groq", "langchain_google_genai")
    after_import = list(created)
    sdks_after_import = [m for m in provider_sdks if m in sys.modules]
    response = LF.emergency_contacts_handler(
        {"queryStringParameters": {"country": "IN"},
         "requestContext": {"identity": {"sourceIp": "8.8.8.8"}}},
        None,
    )
    sdks_after_handler = [m for m in provider_sdks if m in sys.modules]
    print(json.dumps({
        "after_import": after_import,
        "after_handler": created,
        "sdks_after_import": sdks_after_import,
        "sdks_after_handler": sdks_after_handler,
        "status": response["statusCode"],
    }))
    """
)


@pytest.mark.integration
def test_cold_start_and_emergency_contacts_never_create_an_ssm_client():
    # Subprocess: conftest has already imported lambda_function in this one.
    env = {
        k: v for k, v in os.environ.items()
        if not k.startswith("EMERGENCY_NUMBERS_")
    }
    result = subprocess.run(
        [sys.executable, "-c", _COLD_START_SCRIPT],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout.strip().splitlines()[-1])

    assert "ssm" not in report["after_import"], "SSM client created at import"
    assert "ssm" not in report["after_handler"], "SSM client created by Emergency Contacts"
    assert report["sdks_after_import"] == [], f"Provider SDKs imported at cold start: {report['sdks_after_import']}"
    assert report["sdks_after_handler"] == [], f"Provider SDKs imported by Emergency Contacts: {report['sdks_after_handler']}"
    assert report["status"] == 200


def test_emergency_contacts_does_not_load_provider_keys(handlers, monkeypatch):
    calls = []
    monkeypatch.setattr(client_module, "_load_keys", lambda: calls.append(1))

    response = handlers.emergency_contacts_handler(
        {"queryStringParameters": {"country": "IN"},
         "requestContext": {"identity": {"sourceIp": "8.8.8.8"}}},
        None,
    )

    assert response["statusCode"] == 200
    assert calls == []


class _FakeSSM:
    def __init__(self, *outcomes):
        self._outcomes = list(outcomes)
        self.calls = 0
        self.names = []

    def get_parameters(self, Names, WithDecryption):
        self.calls += 1
        self.names.append(list(Names))
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return {
            "Parameters": [
                {"Name": name, "Value": value}
                for name, value in outcome.items()
                if name in Names
            ]
        }


class _PermissionedSSM:
    """Like IAM: a call naming any denied parameter fails as a whole."""

    def __init__(self, values, denied=()):
        self._values = values
        self._denied = set(denied)
        self.names = []

    def get_parameters(self, Names, WithDecryption):
        self.names.append(list(Names))
        if self._denied.intersection(Names):
            raise _ACCESS_DENIED
        return {
            "Parameters": [
                {"Name": name, "Value": self._values[name]}
                for name in Names
                if name in self._values
            ]
        }


def _install_ssm(monkeypatch, fake):
    monkeypatch.setattr(
        client_module,
        "boto3",
        type("FakeBoto3", (), {"client": staticmethod(lambda *a, **k: fake)}),
    )


class _Clock:
    def __init__(self, now=1000.0):
        self.now = now

    def monotonic(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    fake = _Clock()
    monkeypatch.setattr(client_module, "time", fake)
    return fake


_BACKOFF = client_module.FAILURE_BACKOFF_SECONDS

_BOTH_KEYS = {
    client_module.GROQ_PARAM: "groq-key",
    client_module.GEMINI_PARAM: "gemini-key",
}

_ACCESS_DENIED = ClientError(
    {"Error": {"Code": "AccessDeniedException", "Message": "denied"}},
    "GetParameters",
)

# Backoff tests use a non-permission error: AccessDenied falls back to per-key reads.
_THROTTLED = ClientError(
    {"Error": {"Code": "ThrottlingException", "Message": "slow down"}},
    "GetParameters",
)


def test_a_successful_read_is_cached(monkeypatch):
    fake = _FakeSSM(_BOTH_KEYS)
    _install_ssm(monkeypatch, fake)

    assert client_module._load_keys() == ("groq-key", "gemini-key")
    assert client_module._load_keys() == ("groq-key", "gemini-key")
    assert fake.calls == 1


def test_parameter_not_found_is_a_successful_read_and_is_cached(monkeypatch):
    fake = _FakeSSM({})
    _install_ssm(monkeypatch, fake)

    assert client_module._load_keys() == (None, None)
    assert client_module._load_keys() == (None, None)
    assert fake.calls == 1


@pytest.mark.parametrize(
    "failure",
    [_THROTTLED, TimeoutError("ssm timed out")],
    ids=["client-error", "unexpected-error"],
)
def test_a_failed_read_is_not_cached_and_the_next_call_retries(
    monkeypatch, clock, failure
):
    fake = _FakeSSM(failure, _BOTH_KEYS)
    _install_ssm(monkeypatch, fake)

    assert client_module._load_keys() == (None, None)
    clock.advance(_BACKOFF)
    assert client_module._load_keys() == ("groq-key", "gemini-key")
    assert fake.calls == 2


def test_calls_inside_the_backoff_window_do_not_call_ssm(monkeypatch, clock):
    fake = _FakeSSM(_THROTTLED)
    _install_ssm(monkeypatch, fake)

    assert client_module._load_keys() == (None, None)
    for _ in range(5):
        clock.advance((_BACKOFF - 1) / 5)
        assert client_module._load_keys() == (None, None)
        assert client_module.get_groq_client() is None
        assert client_module.get_groq_llm() is None

    assert fake.calls == 1


def test_a_call_29_seconds_after_a_failure_does_not_reach_ssm(monkeypatch, clock):
    """A call 29s after a failure stays inside the 30s backoff window."""
    fake = _FakeSSM(_THROTTLED, _BOTH_KEYS)
    _install_ssm(monkeypatch, fake)

    assert client_module._load_keys() == (None, None)
    clock.advance(29)
    assert client_module._load_keys() == (None, None)
    assert fake.calls == 1
    clock.advance(1)
    assert client_module._load_keys() == ("groq-key", "gemini-key")
    assert fake.calls == 2


def test_a_retry_that_fails_again_starts_a_new_window(monkeypatch, clock):
    fake = _FakeSSM(_THROTTLED, _THROTTLED, _BOTH_KEYS)
    _install_ssm(monkeypatch, fake)

    client_module._load_keys()
    clock.advance(_BACKOFF)
    assert client_module._load_keys() == (None, None)
    clock.advance(_BACKOFF - 1)
    assert client_module._load_keys() == (None, None)
    assert fake.calls == 2
    clock.advance(1)
    assert client_module._load_keys() == ("groq-key", "gemini-key")
    assert fake.calls == 3


def test_ssm_client_is_created_with_short_timeouts(monkeypatch):
    created = []

    def _client(service_name, **kwargs):
        created.append((service_name, kwargs))
        return _FakeSSM({})

    monkeypatch.setattr(
        client_module, "boto3", type("RecordingBoto3", (), {"client": staticmethod(_client)})
    )

    client_module._load_keys()

    ((service_name, kwargs),) = created
    config = kwargs["config"]
    assert service_name == "ssm"
    assert config.connect_timeout == 2
    assert config.read_timeout == 2
    assert config.retries == {"mode": "standard", "total_max_attempts": 2}


def test_accessors_recover_once_keys_become_available(monkeypatch, clock):
    fake = _FakeSSM(_THROTTLED, _BOTH_KEYS)
    _install_ssm(monkeypatch, fake)
    built = []
    monkeypatch.setattr(
        client_module,
        "Groq",
        lambda api_key, **_kwargs: built.append(api_key) or object(),
    )

    assert client_module.get_groq_client() is None
    clock.advance(_BACKOFF)
    first = client_module.get_groq_client()
    second = client_module.get_groq_client()

    assert first is not None and first is second
    assert built == ["groq-key"]


def test_default_parameter_names_are_used_when_env_vars_are_unset(monkeypatch):
    monkeypatch.delenv("GROQ_PARAM_NAME", raising=False)
    monkeypatch.delenv("GEMINI_PARAM_NAME", raising=False)
    fake = _FakeSSM(_BOTH_KEYS)
    _install_ssm(monkeypatch, fake)

    assert client_module._load_keys() == ("groq-key", "gemini-key")
    assert fake.names == [[client_module.GROQ_PARAM, client_module.GEMINI_PARAM]]


def test_env_var_parameter_names_are_passed_to_ssm(monkeypatch):
    monkeypatch.setenv("GROQ_PARAM_NAME", "/prod/groq")
    monkeypatch.setenv("GEMINI_PARAM_NAME", "/prod/gemini")
    fake = _FakeSSM({"/prod/groq": "groq-key", "/prod/gemini": "gemini-key"})
    _install_ssm(monkeypatch, fake)

    assert client_module._load_keys() == ("groq-key", "gemini-key")
    assert fake.names == [["/prod/groq", "/prod/gemini"]]


def test_a_missing_gemini_key_is_logged_and_groq_still_works(monkeypatch, caplog):
    _install_ssm(monkeypatch, _FakeSSM({client_module.GROQ_PARAM: "groq-key"}))
    built = []
    monkeypatch.setattr(
        client_module,
        "Groq",
        lambda api_key, **_kwargs: built.append(api_key) or object(),
    )

    with caplog.at_level("WARNING", logger=client_module.logger.name):
        assert client_module.get_groq_client() is not None

    assert built == ["groq-key"]
    assert client_module.has_groq() is True
    assert client_module.get_gemini_client() is None
    assert client_module.get_gemini_llm() is None
    assert client_module.GEMINI_PARAM in caplog.text
    assert client_module.GROQ_PARAM not in caplog.text


def test_access_denied_on_gemini_alone_still_loads_groq(monkeypatch, caplog):
    groq, gemini = client_module.GROQ_PARAM, client_module.GEMINI_PARAM
    fake = _PermissionedSSM(_BOTH_KEYS, denied=[gemini])
    _install_ssm(monkeypatch, fake)

    with caplog.at_level("WARNING", logger=client_module.logger.name):
        assert client_module._load_keys() == ("groq-key", None)

    assert fake.names == [[groq, gemini], [groq], [gemini]]
    assert "Access denied" in caplog.text and gemini in caplog.text
    assert "not found" not in caplog.text
    assert client_module.has_groq() is True
    assert client_module.get_gemini_client() is None
    assert len(fake.names) == 3, "a partial read is cached like any success"


def test_access_denied_on_both_keys_is_a_failure_and_backs_off(monkeypatch, clock):
    fake = _PermissionedSSM(
        _BOTH_KEYS, denied=[client_module.GROQ_PARAM, client_module.GEMINI_PARAM]
    )
    _install_ssm(monkeypatch, fake)

    assert client_module._load_keys() == (None, None)
    clock.advance(_BACKOFF - 1)
    assert client_module._load_keys() == (None, None)
    assert len(fake.names) == 3


def test_a_non_permission_error_during_per_key_reads_is_a_failure(monkeypatch, clock):
    fake = _FakeSSM(_ACCESS_DENIED, _THROTTLED, _BOTH_KEYS)
    _install_ssm(monkeypatch, fake)

    assert client_module._load_keys() == (None, None)
    assert fake.calls == 2, "the remaining per-key read is skipped once one fails"
    clock.advance(_BACKOFF - 1)
    assert client_module._load_keys() == (None, None)
    assert fake.calls == 2
    clock.advance(1)
    assert client_module._load_keys() == ("groq-key", "gemini-key")
    assert fake.calls == 3


def test_access_denied_on_the_only_configured_key_is_one_call_and_backs_off(monkeypatch, clock):
    monkeypatch.setenv("GEMINI_PARAM_NAME", "")
    fake = _PermissionedSSM(_BOTH_KEYS, denied=[client_module.GROQ_PARAM])
    _install_ssm(monkeypatch, fake)

    assert client_module._load_keys() == (None, None)
    clock.advance(_BACKOFF - 1)
    assert client_module._load_keys() == (None, None)
    assert fake.names == [[client_module.GROQ_PARAM]]


def test_key_found_lines_are_printed_once_per_container(monkeypatch, capsys):
    _install_ssm(monkeypatch, _FakeSSM({client_module.GROQ_PARAM: "groq-key"}))

    client_module._load_keys()
    client_module._load_keys()

    out = capsys.readouterr().out
    assert out.count("INIT LOG: Groq Key Found: True") == 1
    assert out.count("INIT LOG: Gemini Key Found: False") == 1


def test_accessors_return_none_without_keys(monkeypatch):
    monkeypatch.setattr(client_module, "_load_keys", lambda: (None, None))

    assert client_module.get_groq_client() is None
    assert client_module.get_gemini_client() is None
    assert client_module.get_groq_llm() is None
    assert client_module.get_gemini_llm() is None
    assert client_module.has_groq() is False


def test_replacing_load_keys_supplies_the_key_to_the_groq_client(monkeypatch):
    """Replacing _load_keys() is enough to run the Groq client on a supplied key."""
    # onboarding_check.py on the NewJoineeTask branch gives a new joiner's .env
    # key to the real services this way. Nothing on dev runs that script, so if
    # this fails, update _wire_local_client() there as well (#406).
    monkeypatch.setattr(client_module, "_load_keys", lambda: ("joiner-key", None))
    built = []
    monkeypatch.setattr(
        client_module,
        "Groq",
        lambda api_key, **_kwargs: built.append(api_key) or object(),
    )

    assert client_module.get_groq_client() is not None
    assert built == ["joiner-key"]
    assert client_module.has_groq() is True
    assert client_module.get_gemini_client() is None


def test_accessor_swallows_a_constructor_failure(monkeypatch):
    monkeypatch.setattr(client_module, "_load_keys", lambda: ("groq-key", None))

    def broken(**_kwargs):
        raise RuntimeError("bad SDK")

    monkeypatch.setattr(client_module, "Groq", broken)

    assert client_module.get_groq_client() is None


def test_gemini_client_accessor_swallows_a_constructor_failure(monkeypatch):
    monkeypatch.setattr(client_module, "_load_keys", lambda: (None, "gemini-key"))

    def broken(**_kwargs):
        raise RuntimeError("bad SDK")

    monkeypatch.setattr(client_module.genai, "Client", broken)

    assert client_module.get_gemini_client() is None


def test_groq_llm_accessor_swallows_a_constructor_failure(monkeypatch):
    monkeypatch.setattr(client_module, "_load_keys", lambda: ("groq-key", None))

    def broken(**_kwargs):
        raise RuntimeError("bad SDK")

    monkeypatch.setattr(client_module, "ChatGroq", broken)

    assert client_module.get_groq_llm() is None


def test_gemini_llm_accessor_swallows_a_constructor_failure(monkeypatch):
    monkeypatch.setattr(client_module, "_load_keys", lambda: (None, "gemini-key"))

    def broken(**_kwargs):
        raise RuntimeError("bad SDK")

    monkeypatch.setattr(client_module, "ChatGoogleGenerativeAI", broken)

    assert client_module.get_gemini_llm() is None
