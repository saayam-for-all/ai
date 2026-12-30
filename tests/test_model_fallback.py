"""Unit contract for the shared model fallback chain (issue #193).

These tests pin the public seam for generic ordering and error behaviour so the
same fallback loop is not reimplemented and tested four different ways in
classification, subject generation, answer generation, and organization
search.

The production module is expected to expose:

* ``ModelTarget(provider, model)`` -- one configured attempt;
* ``run_model_chain(...)`` -- try targets in order until one is valid; and
* ``ModelChainExhausted`` -- the explicit whole-chain failure.

No test in this file calls a live provider.
"""

from __future__ import annotations

import json
import logging

import httpx
import pytest
from google.genai import errors as google_errors
from groq import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    GroqError,
    InternalServerError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
)
# classify_provider_error matches these by class name. Newer langchain packages
# export them; older ones do not. Stub the names so the tests stay version-stable.
try:
    from langchain_google_genai.chat_models import (  # type: ignore
        GoogleAPIError,
        GoogleAuthenticationError,
        GoogleModelNotFoundError,
        GooglePermissionDeniedError,
        GoogleRateLimitError,
    )
except ImportError:  # pragma: no cover - older langchain-google-genai
    class GoogleAPIError(Exception):
        def __init__(self, message_or_code="", body=None, *, code=None):
            if isinstance(message_or_code, int):
                super().__init__(str(body) if body is not None else "")
                self.code = message_or_code
            else:
                super().__init__(message_or_code)
                self.code = code
            self.body = body

    class GoogleAuthenticationError(Exception):
        pass

    class GoogleModelNotFoundError(Exception):
        pass

    class GooglePermissionDeniedError(Exception):
        pass

    class GoogleRateLimitError(Exception):
        pass

    # classify_provider_error keys off the module name, not just the class name.
    for _cls in (
        GoogleAPIError,
        GoogleAuthenticationError,
        GoogleModelNotFoundError,
        GooglePermissionDeniedError,
        GoogleRateLimitError,
    ):
        _cls.__module__ = "langchain_google_genai.chat_models"

from utils.model_fallback import (
    DEFAULT_RETRY_AFTER_SECONDS,
    MAX_RETRY_AFTER_SECONDS,
    ModelChainBusy,
    ModelChainExhausted,
    ModelNotConfiguredError,
    ModelResponseError,
    ModelRoutingConfigError,
    ModelTarget,
    _load_model_chain,
    classify_provider_error,
    run_model_chain,
)


pytestmark = pytest.mark.unit


def _configured_targets():
    """Observe the private default chain through the public runner."""
    attempts = []

    def invoke(target):
        attempts.append(target)
        return None

    with pytest.raises(ModelChainExhausted):
        run_model_chain(
            invoke=invoke,
            is_valid=bool,
            operation="inspect-configuration",
        )

    return attempts


def test_checked_in_chain_is_groq_production_models_only():
    """No Gemini and no Groq Preview models for now (#277)."""
    targets = _configured_targets()
    assert [(t.provider, t.model) for t in targets] == [
        ("groq", "openai/gpt-oss-20b"),
        ("groq", "openai/gpt-oss-120b"),
    ]
    assert len(targets) >= 2
    assert not any(t.provider == "gemini" for t in targets)
    assert not any("safeguard" in t.model for t in targets)


def test_a_groq_only_routing_configuration_loads(tmp_path):
    payload = {
        "schema_version": 1,
        "model_chain": [_GROQ, {**_GROQ, "model": "g2"}],
    }
    targets = _load_model_chain(_routing_file(tmp_path, payload))
    assert [t.model for t in targets] == ["g1", "g2"]


def test_gpt_oss_targets_request_low_reasoning_effort():
    gpt_oss_targets = [
        target for target in _configured_targets() if "gpt-oss" in target.model
    ]
    assert gpt_oss_targets
    assert all(target.reasoning_effort == "low" for target in gpt_oss_targets)


@pytest.fixture
def fallback_api():
    """Expose the public API together to keep individual tests concise."""
    return ModelTarget, ModelChainExhausted, run_model_chain


@pytest.fixture
def targets(fallback_api):
    ModelTarget, _, _ = fallback_api
    return (
        ModelTarget(provider="groq", model="groq-primary"),
        ModelTarget(provider="groq", model="groq-secondary"),
        ModelTarget(provider="groq", model="groq-tertiary"),
        ModelTarget(provider="gemini", model="gemini-final"),
    )


def _invoke_from(outcomes, attempts):
    """Return a fake provider call driven by ``model -> value/exception``."""
    def invoke(target):
        attempts.append((target.provider, target.model))
        outcome = outcomes[target.model]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    return invoke


def test_primary_success_stops_the_chain(fallback_api, targets):
    _, _, run_model_chain = fallback_api
    attempts = []

    result = run_model_chain(
        targets=targets,
        invoke=_invoke_from({"groq-primary": "primary result"}, attempts),
        is_valid=bool,
        operation="test-primary-success",
    )

    assert result == "primary result"
    assert attempts == [("groq", "groq-primary")]


def test_primary_failure_tries_the_next_groq_model(fallback_api, targets):
    _, _, run_model_chain = fallback_api
    attempts = []
    outcomes = {
        "groq-primary": GroqError("404 model_not_found"),
        "groq-secondary": "secondary result",
    }

    result = run_model_chain(
        targets=targets,
        invoke=_invoke_from(outcomes, attempts),
        is_valid=bool,
        operation="test-secondary-success",
    )

    assert result == "secondary result"
    assert attempts == [
        ("groq", "groq-primary"),
        ("groq", "groq-secondary"),
    ]


def test_all_groq_models_failing_reaches_gemini(fallback_api, targets):
    _, _, run_model_chain = fallback_api
    attempts = []
    outcomes = {
        "groq-primary": GroqError("404 model_not_found"),
        "groq-secondary": TimeoutError("request timed out"),
        "groq-tertiary": GroqError("429 rate limited"),
        "gemini-final": "gemini result",
    }

    result = run_model_chain(
        targets=targets,
        invoke=_invoke_from(outcomes, attempts),
        is_valid=bool,
        operation="test-gemini-success",
    )

    assert result == "gemini result"
    assert attempts == [
        ("groq", "groq-primary"),
        ("groq", "groq-secondary"),
        ("groq", "groq-tertiary"),
        ("gemini", "gemini-final"),
    ]


def test_empty_or_invalid_result_advances_the_chain(fallback_api, targets):
    _, _, run_model_chain = fallback_api
    attempts = []
    outcomes = {
        "groq-primary": "",
        "groq-secondary": {"category": "not-a-valid-candidate"},
        "groq-tertiary": {"category": "valid"},
    }

    result = run_model_chain(
        targets=targets,
        invoke=_invoke_from(outcomes, attempts),
        is_valid=lambda value: value == {"category": "valid"},
        operation="test-result-validation",
    )

    assert result == {"category": "valid"}
    assert attempts == [
        ("groq", "groq-primary"),
        ("groq", "groq-secondary"),
        ("groq", "groq-tertiary"),
    ]


def test_every_target_is_attempted_once_in_configured_order(
    fallback_api, targets
):
    _, ModelChainExhausted, run_model_chain = fallback_api
    attempts = []
    outcomes = {
        target.model: RuntimeError(f"{target.model} unavailable")
        for target in targets
    }

    with pytest.raises(ModelChainExhausted):
        run_model_chain(
            targets=targets,
            invoke=_invoke_from(outcomes, attempts),
            is_valid=bool,
            operation="test-bounded-attempts",
        )

    assert attempts == [(target.provider, target.model) for target in targets]
    assert len(attempts) == len(
        set(attempts)), "a model was attempted more than once"


def test_total_failure_raises_a_clear_error(fallback_api, targets):
    _, ModelChainExhausted, run_model_chain = fallback_api
    attempts = []
    outcomes = {
        target.model: RuntimeError(f"{target.model} unavailable")
        for target in targets
    }

    with pytest.raises(ModelChainExhausted) as raised:
        run_model_chain(
            targets=targets,
            invoke=_invoke_from(outcomes, attempts),
            is_valid=bool,
            operation="predict_category",
        )

    message = str(raised.value)
    assert "predict_category" in message
    assert "exhaust" in message.lower() or "failed" in message.lower()


def test_warning_names_the_failed_model_and_reason(
    fallback_api, targets, caplog
):
    _, _, run_model_chain = fallback_api
    attempts = []
    outcomes = {
        "groq-primary": GroqError("404 model_not_found"),
        "groq-secondary": "secondary result",
    }

    with caplog.at_level(logging.WARNING):
        run_model_chain(
            targets=targets,
            invoke=_invoke_from(outcomes, attempts),
            is_valid=bool,
            operation="predict_category",
        )

    assert "groq-primary" in caplog.text
    assert "model_not_found" in caplog.text
    assert "reason=" in caplog.text
    assert "error_class=" in caplog.text


# ---------------------------------------------------------------------------
# The routing configuration is validated before any request is served
# ---------------------------------------------------------------------------
_GROQ = {"provider": "groq", "model": "g1"}
_GEMINI = {"provider": "gemini", "model": "m1"}


def _routing_file(tmp_path, payload):
    path = tmp_path / "model_routing.json"
    path.write_text(payload if isinstance(payload, str)
                    else json.dumps(payload), encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "payload,message",
    [
        ("{not json", "not valid JSON"),
        ([], "configuration must be an object"),
        (
            {"schema_version": 2, "model_chain": [_GEMINI]},
            "schema_version",
        ),
        (
            {"schema_version": 1, "model_chain": []},
            "non-empty list",
        ),
        (
            {"schema_version": 1, "model_chain": ["groq"]},
            r"model_chain\[0\] must be an object",
        ),
        (
            {
                "schema_version": 1,
                "model_chain": [{"provider": " ", "model": "m"}],
            },
            r"provider must be a non-empty string",
        ),
        (
            {
                "schema_version": 1,
                "model_chain": [{"provider": "openai", "model": "m"}],
            },
            "provider is unsupported",
        ),
        (
            {
                "schema_version": 1,
                "model_chain": [
                    {**_GROQ, "reasoning_effort": "max"},
                    _GEMINI,
                ],
            },
            "reasoning_effort is unsupported",
        ),
        (
            {
                "schema_version": 1,
                "model_chain": [
                    {**_GEMINI, "reasoning_effort": "low"}
                ],
            },
            "only valid for Groq",
        ),
        (
            {"schema_version": 1, "model_chain": [_GROQ, _GROQ, _GEMINI]},
            "duplicate target",
        ),
        (
            {"schema_version": 1, "model_chain": [_GROQ, _GEMINI]},
            "all model_chain targets must be Groq",
        ),
        (
            {"schema_version": 1, "model_chain": [_GEMINI, _GROQ]},
            "all model_chain targets must be Groq",
        ),
    ],
    ids=[
        "not-json",
        "not-object",
        "schema-version",
        "empty-chain",
        "entry-not-object",
        "blank-provider",
        "unknown-provider",
        "unknown-effort",
        "effort-on-gemini",
        "duplicate",
        "gemini-last",
        "gemini-first",
    ],
)
def test_an_invalid_routing_configuration_is_refused(
    tmp_path, payload, message
):
    """A bad model_routing.json fails the cold start, not a request later.

    The chain is loaded once at import, so each of these would otherwise
    surface as a confusing provider error on the first request.
    """
    with pytest.raises(ModelRoutingConfigError, match=message):
        _load_model_chain(_routing_file(tmp_path, payload))


def test_a_missing_routing_configuration_is_refused(tmp_path):
    with pytest.raises(ModelRoutingConfigError, match="not found"):
        _load_model_chain(tmp_path / "absent.json")


def test_a_duplicate_target_in_a_supplied_chain_is_tried_once(caplog):
    """The one-attempt-per-model bound also holds for a caller's own chain."""
    target = ModelTarget(provider="groq", model="g1")
    attempts = []

    with pytest.raises(ModelChainExhausted):
        run_model_chain(
            invoke=attempts.append,
            is_valid=bool,
            operation="op",
            targets=[target, target],
        )

    assert attempts == [target]
    assert "duplicate_target_skipped" in caplog.text


def test_a_validator_that_raises_advances_the_chain(caplog):
    """A result that crashes validation is a failed attempt, not an outage."""
    first = ModelTarget(provider="groq", model="g1")
    second = ModelTarget(provider="gemini", model="m1")

    def is_valid(result):
        if result == "unparseable":
            raise ValueError("cannot read result")
        return True

    result = run_model_chain(
        invoke=lambda target: "unparseable" if target == first else "answer",
        is_valid=is_valid,
        operation="op",
        targets=[first, second],
    )

    assert result == "answer"
    assert "result_validation_failed" in caplog.text


@pytest.mark.parametrize(
    "error_type, status, expected",
    [
        (NotFoundError, 404, "model_not_found"),
        (AuthenticationError, 401, "auth_or_entitlement"),
        (PermissionDeniedError, 403, "auth_or_entitlement"),
        (RateLimitError, 429, "rate_limited"),
        (InternalServerError, 503, "timeout_or_unavailable"),
    ],
)
def test_groq_error_classification(error_type, status, expected):
    request = httpx.Request("POST", "https://api.groq.com")
    response = httpx.Response(status, request=request)

    error = error_type(
        "Simulated provider error",
        response=response,
        body={},
    )

    assert classify_provider_error(error) == expected


@pytest.mark.parametrize(
    "error_type",
    [APITimeoutError, APIConnectionError],
)
def test_groq_connection_errors(error_type):
    request = httpx.Request("POST", "https://api.groq.com")

    error = error_type(request=request)

    assert classify_provider_error(error) == "timeout_or_unavailable"


@pytest.mark.parametrize(
    "status, expected",
    [
        (404, "model_not_found"),
        (401, "auth_or_entitlement"),
        (403, "auth_or_entitlement"),
        (429, "rate_limited"),
        (400, "other"),
    ],
)
def test_google_client_error_classification(status, expected):
    error = google_errors.ClientError(
        status,
        {"message": "Simulated Google error"},
    )

    assert classify_provider_error(error) == expected


@pytest.mark.parametrize("status", [500, 503, 504])
def test_google_server_error_classification(status):
    error = google_errors.ServerError(
        status,
        {"message": "Simulated server error"},
    )

    assert classify_provider_error(error) == "timeout_or_unavailable"


@pytest.mark.parametrize(
    "error_type, expected",
    [
        (GoogleModelNotFoundError, "model_not_found"),
        (GoogleAuthenticationError, "auth_or_entitlement"),
        (GooglePermissionDeniedError, "auth_or_entitlement"),
        (GoogleRateLimitError, "rate_limited"),
    ],
)
def test_langchain_google_error_classification(error_type, expected):
    error = error_type("Simulated LangChain Gemini error")

    assert classify_provider_error(error) == expected


def test_langchain_google_server_error_classification():
    error = GoogleAPIError(
        503,
        {"message": "Simulated Gemini server error"},
    )

    assert classify_provider_error(error) == "timeout_or_unavailable"


def test_langchain_wrapped_error():
    original = google_errors.ClientError(
        429,
        {"message": "Rate limit exceeded"},
    )

    wrapped = RuntimeError("LangChain call failed")
    wrapped.__cause__ = original

    assert classify_provider_error(wrapped) == "rate_limited"


def test_unknown_error():
    assert classify_provider_error(ValueError("Invalid JSON")) == "other"


def test_model_failover_warning_has_correct_error_class(caplog):
    target = ModelTarget(provider="groq", model="test-model")

    request = httpx.Request("POST", "https://api.groq.com")
    response = httpx.Response(404, request=request)

    error = NotFoundError(
        "Model not found",
        response=response,
        body={},
    )

    def invoke(_target):
        raise error

    with caplog.at_level(logging.WARNING):
        with pytest.raises(ModelChainExhausted):
            run_model_chain(
                targets=[target],
                invoke=invoke,
                is_valid=bool,
                operation="predict_category",
            )

    assert "MODEL_FAILOVER" in caplog.text
    assert "model=test-model" in caplog.text
    assert "reason=" in caplog.text
    assert "error_class=model_not_found" in caplog.text
    warning = next(
        record.getMessage()
        for record in caplog.records
        if "MODEL_FAILOVER" in record.getMessage()
    )

    assert warning.index("error_class=") < warning.index("reason=")


@pytest.mark.parametrize(
    "scenario",
    ["duplicate", "invalid_result", "validation_error"],
)
def test_all_failover_warnings_have_error_class(scenario, caplog):
    target = ModelTarget(provider="groq", model="test-model")

    targets = [target, target] if scenario == "duplicate" else [target]

    def invoke(_target):
        if scenario == "duplicate":
            raise ValueError("Simulated failure")
        return None

    def is_valid(_result):
        if scenario == "validation_error":
            raise ValueError("Invalid result")
        return False

    with caplog.at_level(logging.WARNING):
        with pytest.raises(ModelChainExhausted):
            run_model_chain(
                targets=targets,
                invoke=invoke,
                is_valid=is_valid,
                operation="test_all_warnings",
            )

    warnings = [
        record.getMessage()
        for record in caplog.records
        if "MODEL_FAILOVER" in record.getMessage()
    ]

    assert warnings
    assert all("reason=" in warning for warning in warnings)
    assert all("error_class=other" in warning for warning in warnings)
    assert all(
        warning.index("error_class=") < warning.index("reason=")
        for warning in warnings
    )


# --- Busy chain (#277) ------------------------------------------------------

_BUSY_TARGETS = (
    ModelTarget(provider="groq", model="groq-primary"),
    ModelTarget(provider="groq", model="groq-secondary"),
    ModelTarget(provider="gemini", model="gemini-final"),
)


def _groq_error(error_type, status, retry_after=None):
    request = httpx.Request("POST", "https://api.groq.com")
    headers = {"retry-after": str(retry_after)} if retry_after is not None else {}
    response = httpx.Response(status, request=request, headers=headers)
    return error_type("Simulated provider error", response=response, body={})


def _rate_limited(retry_after=None):
    return _groq_error(RateLimitError, 429, retry_after)


def _timed_out():
    return APITimeoutError(request=httpx.Request("POST", "https://api.groq.com"))


def _run(outcomes):
    attempts = []
    run_model_chain(
        invoke=_invoke_from(outcomes, attempts),
        is_valid=bool,
        operation="busy_test",
        targets=_BUSY_TARGETS,
    )


@pytest.mark.parametrize(
    "outcomes",
    [
        pytest.param(
            {"groq-primary": _rate_limited(), "groq-secondary": _rate_limited(),
             "gemini-final": _rate_limited()},
            id="every-model-rate-limited",
        ),
        pytest.param(
            {"groq-primary": _timed_out(), "groq-secondary": _timed_out(),
             "gemini-final": _timed_out()},
            id="every-model-timed-out",
        ),
        pytest.param(
            {"groq-primary": _rate_limited(), "groq-secondary": _timed_out(),
             "gemini-final": _groq_error(NotFoundError, 404)},
            id="busy-groq-and-retired-gemini",
        ),
        pytest.param(
            {"groq-primary": _rate_limited(), "groq-secondary": _rate_limited(),
             "gemini-final": ModelNotConfiguredError("Gemini client not initialized")},
            id="busy-groq-and-gemini-not-configured",
        ),
    ],
)
def test_a_chain_where_every_usable_model_is_busy_raises_busy(outcomes):
    with pytest.raises(ModelChainBusy) as caught:
        _run(outcomes)

    assert isinstance(caught.value, ModelChainExhausted)
    assert caught.value.retry_after_seconds == DEFAULT_RETRY_AFTER_SECONDS


@pytest.mark.parametrize(
    "outcomes",
    [
        pytest.param(
            {"groq-primary": _rate_limited(), "groq-secondary": _rate_limited(),
             "gemini-final": _groq_error(AuthenticationError, 401)},
            id="busy-mixed-with-auth-error",
        ),
        pytest.param(
            {"groq-primary": _rate_limited(), "groq-secondary": "",
             "gemini-final": _rate_limited()},
            id="busy-mixed-with-an-empty-answer",
        ),
        pytest.param(
            {"groq-primary": _groq_error(NotFoundError, 404),
             "groq-secondary": ModelNotConfiguredError("not configured"),
             "gemini-final": _groq_error(NotFoundError, 404)},
            id="nothing-busy-only-unusable",
        ),
        pytest.param(
            {"groq-primary": _rate_limited(), "groq-secondary": ValueError("bad json"),
             "gemini-final": _rate_limited()},
            id="busy-mixed-with-unknown-error",
        ),
    ],
)
def test_a_chain_that_is_not_only_busy_stays_a_plain_failure(outcomes):
    with pytest.raises(ModelChainExhausted) as caught:
        _run(outcomes)

    assert not isinstance(caught.value, ModelChainBusy)


def test_a_validator_that_raises_means_a_model_answered_so_not_busy():
    def invoke(target):
        if target.model == "groq-primary":
            return "answer"
        raise _rate_limited()

    def is_valid(_result):
        raise ValueError("validator broke")

    with pytest.raises(ModelChainExhausted) as caught:
        run_model_chain(invoke=invoke, is_valid=is_valid,
                        operation="busy_test", targets=_BUSY_TARGETS)

    assert not isinstance(caught.value, ModelChainBusy)


def test_busy_uses_the_soonest_retry_after_from_the_provider():
    outcomes = {
        "groq-primary": _rate_limited(retry_after=13.5),
        "groq-secondary": _rate_limited(retry_after=40),
        "gemini-final": _groq_error(NotFoundError, 404),
    }

    with pytest.raises(ModelChainBusy) as caught:
        _run(outcomes)

    assert caught.value.retry_after_seconds == 14


def test_busy_caps_a_long_retry_after():
    outcomes = {
        "groq-primary": _rate_limited(retry_after=600),
        "groq-secondary": _rate_limited(retry_after=900),
        "gemini-final": _rate_limited(retry_after=3600),
    }

    with pytest.raises(ModelChainBusy) as caught:
        _run(outcomes)

    assert caught.value.retry_after_seconds == MAX_RETRY_AFTER_SECONDS


def test_busy_reads_retry_after_through_a_wrapped_error():
    def invoke(_target):
        try:
            raise _rate_limited(retry_after=7)
        except RateLimitError as error:
            raise ModelResponseError("provider call failed") from error

    with pytest.raises(ModelChainBusy) as caught:
        run_model_chain(invoke=invoke, is_valid=bool,
                        operation="busy_test", targets=_BUSY_TARGETS)

    assert caught.value.retry_after_seconds == 7


# ---------------------------------------------------------------------------
# Request deadline and skip-after-timeout (#283)
# ---------------------------------------------------------------------------

import time  # noqa: E402

from utils.model_fallback import (  # noqa: E402
    DEFAULT_MIN_INVOCABLE_SECONDS,
    is_timeout_error,
)


def test_is_timeout_error_matches_known_timeout_types():
    class APITimeoutError(Exception):
        pass

    assert is_timeout_error(TimeoutError("request timed out"))
    assert is_timeout_error(APITimeoutError("read timed out"))
    assert not is_timeout_error(RuntimeError("model_not_found"))
    assert not is_timeout_error(GroqError("404 model_not_found"))


def test_deadline_stops_starting_a_target_that_cannot_finish(fallback_api, targets):
    """Do not begin a call when remaining time is below the per-call budget."""
    _, ModelChainExhausted, run_model_chain = fallback_api
    attempts = []

    with pytest.raises(ModelChainExhausted, match="insufficient time remaining"):
        run_model_chain(
            targets=targets,
            invoke=_invoke_from(
                {target.model: "should-not-run" for target in targets}, attempts
            ),
            is_valid=bool,
            operation="predict_category",
            deadline_monotonic=time.monotonic() + 0.01,
            min_invocable_seconds=DEFAULT_MIN_INVOCABLE_SECONDS,
        )

    assert attempts == []


def test_timeout_error_is_added_to_skip_targets(fallback_api, targets, caplog):
    """A hang marks the model so a later chain call in the same request skips it."""
    _, _, run_model_chain = fallback_api
    skip_targets: set[tuple[str, str]] = set()
    attempts = []
    outcomes = {
        "groq-primary": TimeoutError("request timed out"),
        "groq-secondary": "secondary result",
    }

    with caplog.at_level(logging.WARNING):
        result = run_model_chain(
            targets=targets,
            invoke=_invoke_from(outcomes, attempts),
            is_valid=bool,
            operation="predict_category.depth_0",
            skip_targets=skip_targets,
        )

    assert result == "secondary result"
    assert ("groq", "groq-primary") in skip_targets
    assert attempts[:2] == [("groq", "groq-primary"), ("groq", "groq-secondary")]

    later_attempts = []
    with caplog.at_level(logging.WARNING):
        later = run_model_chain(
            targets=targets,
            invoke=_invoke_from(
                {"groq-primary": "must-not-run", "groq-secondary": "again"},
                later_attempts,
            ),
            is_valid=bool,
            operation="predict_category.depth_1",
            skip_targets=skip_targets,
        )

    assert later == "again"
    assert ("groq", "groq-primary") not in later_attempts
    assert later_attempts == [("groq", "groq-secondary")]
    assert "skipped_after_timeout" in caplog.text


# --- Busy cooldown: fall back without waiting (#277) ------------------------

import utils.model_fallback as _mf  # noqa: E402


class _FakeClock:
    """A monotonic clock the test moves by hand."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    fake = _FakeClock()
    monkeypatch.setattr(_mf, "_clock", fake)
    return fake


def _run_counting(outcomes, attempts):
    return run_model_chain(
        invoke=_invoke_from(outcomes, attempts),
        is_valid=bool,
        operation="cooldown_test",
        targets=_BUSY_TARGETS,
    )


def test_cold_start_has_no_cooldowns_and_tries_every_model(clock):
    # Like a fresh Lambda container: nothing is cooling down yet.
    attempts = []
    outcomes = {
        "groq-primary": _rate_limited(retry_after=30),
        "groq-secondary": "answer",
        "gemini-final": "unused",
    }

    assert _run_counting(outcomes, attempts) == "answer"
    assert [model for _, model in attempts] == ["groq-primary", "groq-secondary"]


def test_a_rate_limited_model_is_skipped_on_the_next_request(clock):
    outcomes = {
        "groq-primary": _rate_limited(retry_after=30),
        "groq-secondary": "answer",
        "gemini-final": "unused",
    }
    _run_counting(outcomes, [])

    clock.advance(10)
    attempts = []
    assert _run_counting(outcomes, attempts) == "answer"

    assert [model for _, model in attempts] == ["groq-secondary"]


def test_a_model_is_tried_again_once_its_retry_after_has_passed(clock):
    outcomes = {
        "groq-primary": _rate_limited(retry_after=30),
        "groq-secondary": "answer",
        "gemini-final": "unused",
    }
    _run_counting(outcomes, [])

    clock.advance(30.1)
    outcomes["groq-primary"] = "primary is back"
    attempts = []

    assert _run_counting(outcomes, attempts) == "primary is back"
    assert [model for _, model in attempts] == ["groq-primary"]


def test_cooldown_uses_the_full_retry_after_not_the_60s_cap(clock):
    # A daily-limit 429 can ask for far longer than a minute.
    outcomes = {
        "groq-primary": _rate_limited(retry_after=600),
        "groq-secondary": "answer",
        "gemini-final": "unused",
    }
    _run_counting(outcomes, [])

    clock.advance(MAX_RETRY_AFTER_SECONDS + 1)
    attempts = []
    _run_counting(outcomes, attempts)

    assert ("groq", "groq-primary") not in attempts


def test_a_429_without_retry_after_cools_down_for_the_default(clock):
    outcomes = {
        "groq-primary": _rate_limited(),
        "groq-secondary": "answer",
        "gemini-final": "unused",
    }
    _run_counting(outcomes, [])

    clock.advance(DEFAULT_RETRY_AFTER_SECONDS - 1)
    attempts = []
    _run_counting(outcomes, attempts)
    assert ("groq", "groq-primary") not in attempts

    clock.advance(2)
    attempts = []
    _run_counting(outcomes, attempts)
    assert ("groq", "groq-primary") in attempts


def test_every_model_cooling_down_is_busy_without_calling_any(clock):
    first = {
        "groq-primary": _rate_limited(retry_after=40),
        "groq-secondary": _rate_limited(retry_after=25),
        "gemini-final": _rate_limited(retry_after=90),
    }
    with pytest.raises(ModelChainBusy):
        _run_counting(first, [])

    clock.advance(5)
    attempts = []
    with pytest.raises(ModelChainBusy) as caught:
        _run_counting(first, attempts)

    assert attempts == []
    # Soonest model frees up in 25 - 5 = 20 seconds.
    assert caught.value.retry_after_seconds == 20


def test_busy_response_hint_is_still_capped_while_the_skip_is_not(clock):
    outcomes = {
        "groq-primary": _rate_limited(retry_after=600),
        "groq-secondary": _rate_limited(retry_after=900),
        "gemini-final": _rate_limited(retry_after=3600),
    }
    with pytest.raises(ModelChainBusy):
        _run_counting(outcomes, [])

    clock.advance(1)
    with pytest.raises(ModelChainBusy) as caught:
        _run_counting(outcomes, [])

    assert caught.value.retry_after_seconds == MAX_RETRY_AFTER_SECONDS


def test_a_cooling_model_plus_a_real_failure_is_not_busy(clock):
    _run_counting({
        "groq-primary": _rate_limited(retry_after=30),
        "groq-secondary": "answer",
        "gemini-final": "unused",
    }, [])

    clock.advance(1)
    outcomes = {
        "groq-primary": "unused",
        "groq-secondary": _groq_error(AuthenticationError, 401),
        "gemini-final": _groq_error(AuthenticationError, 401),
    }
    with pytest.raises(ModelChainExhausted) as caught:
        _run_counting(outcomes, [])

    assert not isinstance(caught.value, ModelChainBusy)


def test_timeouts_are_not_cooled_down(clock):
    # A hang is skipped within one request by the caller (#283), not across
    # requests here, so the next request tries the model again.
    outcomes = {
        "groq-primary": _timed_out(),
        "groq-secondary": "answer",
        "gemini-final": "unused",
    }
    _run_counting(outcomes, [])

    attempts = []
    _run_counting(outcomes, attempts)

    assert ("groq", "groq-primary") in attempts


def test_skipped_busy_model_is_logged_with_its_own_reason(clock, caplog):
    outcomes = {
        "groq-primary": _rate_limited(retry_after=30),
        "groq-secondary": "answer",
        "gemini-final": "unused",
    }
    _run_counting(outcomes, [])
    caplog.clear()

    with caplog.at_level("WARNING", logger=_mf.logger.name):
        _run_counting(outcomes, [])

    lines = [r.getMessage() for r in caplog.records]
    assert any(
        "model=groq-primary" in line
        and "error_class=rate_limited" in line
        and "reason=skipped_busy" in line
        for line in lines
    )


def test_a_later_shorter_retry_after_does_not_shorten_the_cooldown(clock):
    _mf.mark_model_busy(("groq", "groq-primary"), 60)
    _mf.mark_model_busy(("groq", "groq-primary"), 5)

    clock.advance(30)

    assert _mf.busy_seconds_left(("groq", "groq-primary")) == pytest.approx(30)


# ---------------------------------------------------------------------------
# Each service's model order comes from config (#375)
# ---------------------------------------------------------------------------
_SMALL = "openai/gpt-oss-20b"
_BIG = "openai/gpt-oss-120b"

# Every operation name passed to run_model_chain, by service. A new service
# should get its own service_order entry instead of silently using the default.
_KNOWN_SERVICES = (
    "search_orgs",
    "generate_answer",
    "predict_category",
    "suggest_skills",
    "generate_subject",
    "summarize_memory",
)


def _models(targets):
    return [target.model for target in targets]


def _attempted_models(operation, targets=None):
    """The models run_model_chain tries, in order, for ``operation``."""
    attempts = []

    def invoke(target):
        attempts.append(target)
        return None

    with pytest.raises(ModelChainExhausted):
        run_model_chain(
            invoke=invoke,
            is_valid=bool,
            operation=operation,
            targets=targets,
        )
    return _models(attempts)


def test_more_organizations_starts_on_120b_then_falls_back_to_20b():
    assert _models(_mf.targets_for("search_orgs")) == [_BIG, _SMALL]
    assert _attempted_models("search_orgs") == [_BIG, _SMALL]


@pytest.mark.parametrize(
    "service", [s for s in _KNOWN_SERVICES if s != "search_orgs"]
)
def test_other_services_keep_starting_on_20b(service):
    assert _models(_mf.targets_for(service)) == [_SMALL, _BIG]


def test_every_known_service_has_its_order_in_config():
    assert set(_KNOWN_SERVICES) <= set(_mf._SERVICE_ORDER)


@pytest.mark.parametrize(
    "operation",
    ["predict_category.single.depth_0", "predict_category.ranked.depth_2"],
)
def test_an_operation_is_looked_up_by_the_part_before_the_first_dot(
    operation, monkeypatch
):
    monkeypatch.setitem(_mf._SERVICE_ORDER, "predict_category", (_BIG, _SMALL))
    assert _mf.service_name(operation) == "predict_category"
    assert _attempted_models(operation) == [_BIG, _SMALL]


def test_an_unlisted_service_uses_the_default_chain():
    assert _mf.targets_for("not_a_service") == _mf._DEFAULT_MODEL_CHAIN
    assert _attempted_models("not_a_service") == _models(
        _mf._DEFAULT_MODEL_CHAIN
    )


def test_a_callers_own_targets_win_over_config():
    own = [ModelTarget(provider="groq", model=_SMALL)]
    assert _attempted_models("search_orgs", targets=own) == [_SMALL]


def test_models_a_service_does_not_list_stay_as_fallbacks(monkeypatch):
    monkeypatch.setitem(_mf._SERVICE_ORDER, "search_orgs", (_BIG,))
    assert _models(_mf.targets_for("search_orgs")) == [_BIG, _SMALL]

    extra = ModelTarget(provider="gemini", model="gemini-test-model")
    monkeypatch.setattr(
        _mf, "_DEFAULT_MODEL_CHAIN", _mf._DEFAULT_MODEL_CHAIN + (extra,)
    )
    assert _mf.targets_for("search_orgs")[-1] == extra


def test_a_config_without_service_order_still_loads(tmp_path):
    path = _routing_file(
        tmp_path,
        {"schema_version": 1, "model_chain": [_GROQ, {**_GROQ, "model": "g2"}]},
    )
    assert _mf._load_service_order(path) == {}


def test_a_service_order_loads_in_the_order_given(tmp_path):
    path = _routing_file(
        tmp_path,
        {
            "schema_version": 1,
            "model_chain": [_GROQ, {**_GROQ, "model": "g2"}],
            "service_order": {"search_orgs": ["g2", "g1"]},
        },
    )
    assert _mf._load_service_order(path) == {"search_orgs": ("g2", "g1")}


@pytest.mark.parametrize(
    "service_order,message",
    [
        (["g1"], "service_order must be an object"),
        ({"search_orgs": []}, "must be a non-empty list"),
        ({"search_orgs": "g1"}, "must be a non-empty list"),
        ({"search_orgs": ["g1", 3]}, "must list model ids as strings"),
        ({"search_orgs": ["g1", "missing"]}, "not in model_chain: missing"),
        ({"search_orgs": ["g1", "g1"]}, "lists a model twice"),
        ({"search_orgs.v2": ["g1"]}, "must not contain a dot"),
        ({" ": ["g1"]}, "non-empty strings"),
    ],
    ids=[
        "not-object",
        "empty-list",
        "not-a-list",
        "non-string-id",
        "unknown-model",
        "duplicate-model",
        "dot-in-name",
        "blank-name",
    ],
)
def test_an_invalid_service_order_is_refused(tmp_path, service_order, message):
    path = _routing_file(
        tmp_path,
        {
            "schema_version": 1,
            "model_chain": [_GROQ, {**_GROQ, "model": "g2"}],
            "service_order": service_order,
        },
    )
    with pytest.raises(ModelRoutingConfigError, match=message):
        _mf._load_service_order(path)

