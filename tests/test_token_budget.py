"""
Groq token budget from rate-limit headers (#277, "Fall back without waiting").

Every Groq response says how many tokens the model has left this minute
(x-ratelimit-remaining-tokens) and when that refills
(x-ratelimit-reset-tokens). ChatGroq drops the headers, so utils.client sends
both Groq clients through one httpx client whose response hook records them in
utils.model_fallback. These tests cover reading the headers and how long a
reading is trusted. Skipping a model that can't fit a request comes next.

No network: responses come from httpx.MockTransport.
"""

import json

import httpx
import pytest

import utils.client as client_module
import utils.model_fallback as mf


pytestmark = pytest.mark.unit


class _FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    fake = _FakeClock()
    monkeypatch.setattr(mf, "_clock", fake)
    return fake


def _client_answering(status=200, headers=None):
    """An httpx client with our hook, answering every request with ``headers``."""

    def handler(request):
        return httpx.Response(status, headers=headers or {}, json={})

    return httpx.Client(
        transport=httpx.MockTransport(handler),
        event_hooks={"response": [client_module._record_groq_rate_limit]},
    )


def _post(client, body):
    content = body if isinstance(body, bytes) else json.dumps(body).encode()
    return client.post("https://api.groq.com/openai/v1/chat/completions", content=content)


GROQ_20B = ("groq", "openai/gpt-oss-20b")


# --- Reading Groq's reset duration ------------------------------------------

@pytest.mark.parametrize(
    "value, seconds",
    [
        ("7.66s", 7.66),
        ("2m59.56s", 179.56),
        ("1h2m3s", 3723.0),
        ("500ms", 0.5),
        ("1m", 60.0),
    ],
)
def test_groq_reset_durations_are_parsed(value, seconds):
    assert client_module._parse_groq_duration(value) == pytest.approx(seconds)


@pytest.mark.parametrize("value", [None, "", "soon", "12", "s"])
def test_unreadable_reset_durations_are_none(value):
    assert client_module._parse_groq_duration(value) is None


# --- The response hook ------------------------------------------------------

def test_hook_records_remaining_tokens_and_refill_time(clock):
    client = _client_answering(headers={
        "x-ratelimit-remaining-tokens": "5200",
        "x-ratelimit-reset-tokens": "7.5s",
    })

    _post(client, {"model": "openai/gpt-oss-20b", "messages": []})

    remaining, left = mf.known_token_budget(GROQ_20B)
    assert remaining == 5200
    assert left == pytest.approx(7.5)


def test_hook_records_the_budget_on_a_429_too(clock):
    client = _client_answering(status=429, headers={
        "x-ratelimit-remaining-tokens": "0",
        "x-ratelimit-reset-tokens": "13.5s",
    })

    _post(client, {"model": "openai/gpt-oss-20b"})

    assert mf.known_token_budget(GROQ_20B) == (0, pytest.approx(13.5))


def test_budgets_are_kept_per_model(clock):
    client = _client_answering(headers={"x-ratelimit-remaining-tokens": "100"})

    _post(client, {"model": "openai/gpt-oss-20b"})

    assert mf.known_token_budget(("groq", "openai/gpt-oss-120b")) is None


@pytest.mark.parametrize(
    "headers, body",
    [
        pytest.param({}, {"model": "openai/gpt-oss-20b"}, id="no-header"),
        pytest.param({"x-ratelimit-remaining-tokens": "lots"},
                     {"model": "openai/gpt-oss-20b"}, id="non-numeric"),
        pytest.param({"x-ratelimit-remaining-tokens": "100"}, b"not json", id="body-not-json"),
        pytest.param({"x-ratelimit-remaining-tokens": "100"}, {"messages": []}, id="no-model"),
        pytest.param({"x-ratelimit-remaining-tokens": "100"}, ["a", "list"], id="body-not-object"),
    ],
)
def test_hook_ignores_what_it_cannot_read_and_never_fails_the_call(clock, headers, body):
    client = _client_answering(headers=headers)

    response = _post(client, body)

    assert response.status_code == 200
    assert mf.known_token_budget(GROQ_20B) is None


# --- How long a reading is trusted ------------------------------------------

def test_a_budget_expires_at_its_refill_time(clock):
    mf.record_token_budget(GROQ_20B, 300, refills_in=10)

    clock.advance(9.9)
    assert mf.known_token_budget(GROQ_20B) is not None

    clock.advance(0.2)
    assert mf.known_token_budget(GROQ_20B) is None


def test_a_budget_without_refill_time_is_trusted_for_a_minute_at_most(clock):
    mf.record_token_budget(GROQ_20B, 300, refills_in=None)

    clock.advance(mf.DEFAULT_TOKEN_REFILL_SECONDS - 1)
    assert mf.known_token_budget(GROQ_20B) is not None

    clock.advance(2)
    assert mf.known_token_budget(GROQ_20B) is None


def test_a_newer_reading_replaces_the_older_one(clock):
    mf.record_token_budget(GROQ_20B, 300, refills_in=30)
    mf.record_token_budget(GROQ_20B, 7000, refills_in=5)

    remaining, left = mf.known_token_budget(GROQ_20B)
    assert remaining == 7000
    assert left == pytest.approx(5)


def test_cold_start_knows_no_budget():
    assert mf.known_token_budget(GROQ_20B) is None


# --- Wiring ------------------------------------------------------------------

def test_both_groq_clients_share_one_http_client_with_the_hook():
    shared = client_module.groq_http_client()

    assert shared is client_module.groq_http_client()
    assert client_module._record_groq_rate_limit in shared.event_hooks["response"]


def test_shared_http_client_keeps_the_groq_sdk_defaults():
    # Passing our own client replaces the SDK's, so it must keep what the SDK
    # would have set: following redirects and its connection limits.
    import groq

    shared = client_module.groq_http_client()

    assert isinstance(shared, groq.DefaultHttpxClient)
    assert shared.follow_redirects is True


# --- Skipping a model that can't fit the request (run_model_chain) ----------

from utils.model_fallback import (  # noqa: E402
    ModelChainBusy,
    ModelTarget,
    estimate_prompt_tokens,
    run_model_chain,
)

_TARGETS = (
    ModelTarget(provider="groq", model="groq-primary"),
    ModelTarget(provider="groq", model="groq-secondary"),
)
_PRIMARY = ("groq", "groq-primary")
_SECONDARY = ("groq", "groq-secondary")


def _run(estimate, attempts, answers=None):
    answers = answers or {"groq-primary": "primary", "groq-secondary": "secondary"}

    def invoke(target):
        attempts.append(target.model)
        return answers[target.model]

    return run_model_chain(
        invoke=invoke,
        is_valid=bool,
        operation="token_test",
        targets=_TARGETS,
        estimated_tokens=estimate,
    )


def test_a_model_with_enough_budget_is_called(clock):
    mf.record_token_budget(_PRIMARY, 5000, refills_in=30)
    attempts = []

    assert _run(1200, attempts) == "primary"
    assert attempts == ["groq-primary"]


def test_a_model_clearly_short_of_tokens_is_skipped(clock):
    mf.record_token_budget(_PRIMARY, 300, refills_in=30)
    attempts = []

    assert _run(1200, attempts) == "secondary"
    assert attempts == ["groq-secondary"]


def test_a_stale_budget_never_causes_a_skip(clock):
    mf.record_token_budget(_PRIMARY, 0, refills_in=10)
    clock.advance(11)
    attempts = []

    assert _run(1200, attempts) == "primary"


def test_cold_start_with_no_budget_calls_every_model(clock):
    attempts = []

    assert _run(1200, attempts) == "primary"
    assert attempts == ["groq-primary"]


def test_without_an_estimate_budgets_are_ignored(clock):
    mf.record_token_budget(_PRIMARY, 0, refills_in=30)
    attempts = []

    assert _run(None, attempts) == "primary"


def test_every_model_short_of_tokens_is_busy_without_calling_any(clock):
    mf.record_token_budget(_PRIMARY, 100, refills_in=40)
    mf.record_token_budget(_SECONDARY, 50, refills_in=12)
    attempts = []

    with pytest.raises(ModelChainBusy) as caught:
        _run(1200, attempts)

    assert attempts == []
    # The soonest refill is 12 seconds away.
    assert caught.value.retry_after_seconds == 12


def test_a_token_skip_is_logged_with_its_own_reason(clock, caplog):
    mf.record_token_budget(_PRIMARY, 300, refills_in=30)

    with caplog.at_level("WARNING", logger=mf.logger.name):
        _run(1200, [])

    assert any(
        "model=groq-primary" in r.getMessage()
        and "reason=skipped_no_tokens" in r.getMessage()
        and "remaining=300" in r.getMessage()
        and "estimate=1200" in r.getMessage()
        for r in caplog.records
    )


def test_a_cooling_model_is_skipped_before_the_token_check(clock, caplog):
    mf.mark_model_busy(_PRIMARY, 20)
    mf.record_token_budget(_PRIMARY, 0, refills_in=30)

    with caplog.at_level("WARNING", logger=mf.logger.name):
        _run(1200, [])

    reasons = [r.getMessage() for r in caplog.records if "groq-primary" in r.getMessage()]
    assert len(reasons) == 1
    assert "reason=skipped_busy" in reasons[0]


def test_prompt_estimate_is_on_the_low_side():
    # About four characters per token, prompt only.
    assert estimate_prompt_tokens("a" * 4000) == 1000
    assert estimate_prompt_tokens("a" * 2000, None, "b" * 2000) == 1000
    assert estimate_prompt_tokens() == 0
