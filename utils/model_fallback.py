"""Shared model fallback configuration and execution utilities.

Contains model-routing configuration validation, model target and error types,
and the runner that tries configured models in order.
"""

from __future__ import annotations

import json
import logging
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
import re
import socket
import time
from typing import Any, TypeVar

import httpx


logger = logging.getLogger(__name__)
ResultT = TypeVar("ResultT")


_MODEL_ROUTING_PATH = (
    Path(__file__).resolve().parent.parent / "config" / "model_routing.json"
)
_SUPPORTED_PROVIDERS = frozenset({"groq", "gemini"})
_SUPPORTED_REASONING_EFFORTS = frozenset({"low", "medium", "high"})

# Matches utils.client.DEFAULT_MODEL_REQUEST_TIMEOUT_SECONDS (#263/#264).
# Kept here so run_model_chain does not import client (client imports us).
DEFAULT_MIN_INVOCABLE_SECONDS = 5.0


class ModelRoutingConfigError(ValueError):
    """The checked-in model-routing configuration is missing or invalid."""


class ModelChainExhausted(RuntimeError):
    """Every configured model failed to produce a valid result."""


class ModelChainBusy(ModelChainExhausted):
    """Every model in the chain was busy: rate limited or timed out.

    Raised instead of a plain ``ModelChainExhausted`` so a handler can answer
    with a fast, retryable busy response. It subclasses the exhausted error,
    so any handler that only catches ``ModelChainExhausted`` keeps working.
    """

    def __init__(self, message: str, retry_after_seconds: int):
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


@dataclass(frozen=True)
class ModelTarget:
    """One provider/model attempt in the order it should be tried."""

    provider: str
    model: str
    reasoning_effort: str | None = None


def _non_empty_string(value: Any, field: str, index: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ModelRoutingConfigError(
            f"model_chain[{index}].{field} must be a non-empty string"
        )
    return value.strip()


def _read_routing_file(path: Path) -> dict[str, Any]:
    """Read model_routing.json and check the parts every loader relies on."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ModelRoutingConfigError(
            f"Model routing configuration not found: {path}"
        ) from exc
    except json.JSONDecodeError as exc:
        raise ModelRoutingConfigError(
            f"Model routing configuration is not valid JSON: {path}: {exc}"
        ) from exc

    if not isinstance(raw, dict):
        raise ModelRoutingConfigError(
            "Model routing configuration must be an object")
    if raw.get("schema_version") != 1:
        raise ModelRoutingConfigError(
            "Unsupported model routing schema_version")
    return raw


def _load_model_chain(
    path: Path = _MODEL_ROUTING_PATH,
) -> tuple[ModelTarget, ...]:
    """Load and validate the bounded Groq chain from JSON."""
    raw = _read_routing_file(path)

    configured = raw.get("model_chain")
    if not isinstance(configured, list) or not configured:
        raise ModelRoutingConfigError("model_chain must be a non-empty list")

    targets: list[ModelTarget] = []
    for index, entry in enumerate(configured):
        if not isinstance(entry, dict):
            raise ModelRoutingConfigError(
                f"model_chain[{index}] must be an object"
            )

        provider = _non_empty_string(
            entry.get("provider"), "provider", index).lower()
        model = _non_empty_string(entry.get("model"), "model", index)
        if provider not in _SUPPORTED_PROVIDERS:
            raise ModelRoutingConfigError(
                f"model_chain[{index}].provider is unsupported: {provider}"
            )

        reasoning_effort = entry.get("reasoning_effort")
        if reasoning_effort is not None:
            reasoning_effort = _non_empty_string(
                reasoning_effort, "reasoning_effort", index
            ).lower()
            if reasoning_effort not in _SUPPORTED_REASONING_EFFORTS:
                raise ModelRoutingConfigError(
                    f"model_chain[{index}].reasoning_effort is unsupported: "
                    f"{reasoning_effort}"
                )
        if provider != "groq" and reasoning_effort is not None:
            raise ModelRoutingConfigError(
                f"model_chain[{index}].reasoning_effort is only valid for Groq"
            )

        targets.append(
            ModelTarget(
                provider=provider,
                model=model,
                reasoning_effort=reasoning_effort,
            )
        )

    identities = [(target.provider, target.model) for target in targets]
    if len(identities) != len(set(identities)):
        raise ModelRoutingConfigError(
            "model_chain contains a duplicate target")
    # Groq only for now (#277). Gemini can go back as the last target once
    # there is a paid key.
    if any(target.provider != "groq" for target in targets):
        raise ModelRoutingConfigError(
            "all model_chain targets must be Groq")

    return tuple(targets)


def _load_service_order(
    path: Path = _MODEL_ROUTING_PATH,
) -> dict[str, tuple[str, ...]]:
    """Load each service's model order (#375).

    ``service_order`` maps a service name to the model ids it tries first,
    for example ``"search_orgs": ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]``.
    Each id must be a model in ``model_chain``, which still holds the
    per-model options. A service that isn't listed uses ``model_chain`` as is.
    The key is optional, so a file without it loads as before.
    """
    raw = _read_routing_file(path)
    known_models = {target.model for target in _load_model_chain(path)}

    configured = raw.get("service_order", {})
    if not isinstance(configured, dict):
        raise ModelRoutingConfigError("service_order must be an object")

    orders: dict[str, tuple[str, ...]] = {}
    for service, models in configured.items():
        if not isinstance(service, str) or not service.strip():
            raise ModelRoutingConfigError(
                "service_order names must be non-empty strings")
        service = service.strip()
        if "." in service:
            # Lookups use the part of the operation before the first dot.
            raise ModelRoutingConfigError(
                f"service_order name must not contain a dot: {service}")
        if service in orders:
            raise ModelRoutingConfigError(
                f"service_order lists {service} twice")
        if not isinstance(models, list) or not models:
            raise ModelRoutingConfigError(
                f"service_order.{service} must be a non-empty list")
        if not all(isinstance(m, str) and m.strip() for m in models):
            raise ModelRoutingConfigError(
                f"service_order.{service} must list model ids as strings")
        models = [m.strip() for m in models]
        unknown = [m for m in models if m not in known_models]
        if unknown:
            raise ModelRoutingConfigError(
                f"service_order.{service} names a model that is not in "
                f"model_chain: {unknown[0]}")
        if len(models) != len(set(models)):
            raise ModelRoutingConfigError(
                f"service_order.{service} lists a model twice")
        orders[service] = tuple(models)
    return orders


def service_name(operation: str) -> str:
    """The service an operation belongs to: the part before the first dot.

    ``predict_category.single.depth_2`` belongs to ``predict_category``.
    """
    return str(operation or "").strip().split(".", 1)[0]


def targets_for(service: str) -> tuple[ModelTarget, ...]:
    """The model order for ``service``, from config.

    Models the service doesn't list are kept, after the listed ones and in
    their ``model_chain`` order, so a service never loses a fallback.
    """
    order = _SERVICE_ORDER.get(service_name(service))
    if not order:
        return _DEFAULT_MODEL_CHAIN
    rank = {model: index for index, model in enumerate(order)}
    return tuple(
        sorted(
            _DEFAULT_MODEL_CHAIN,
            key=lambda target: rank.get(target.model, len(order)),
        )
    )


def _error_class_from_status(status: int) -> str:
    """Convert an HTTP status code into an error category."""

    if status == 404:
        return "model_not_found"

    if status in (401, 403):
        return "auth_or_entitlement"

    if status == 429:
        return "rate_limited"

    if 500 <= status <= 599:
        return "timeout_or_unavailable"

    return "other"


def classify_provider_error(error: Exception) -> str:
    """
    Classify Groq and Google Gemini provider errors.

    Supports:
    - Groq SDK
    - google-genai SDK
    - LangChain Google exceptions
    - Wrapped exceptions
    """

    seen = set()
    current = error

    while current is not None and id(current) not in seen:
        seen.add(id(current))

        # Find which exception class was raised.
        class_name = type(current).__name__
        module_name = type(current).__module__

        # Some failures have no HTTP status code.
        if isinstance(
            current,
            (
                TimeoutError,
                ConnectionError,
                httpx.TimeoutException,
                httpx.NetworkError,
            ),
        ):
            return "timeout_or_unavailable"

        # Groq connection and timeout errors.
        if module_name.startswith("groq") and class_name in (
            "APITimeoutError",
            "APIConnectionError",
        ):
            return "timeout_or_unavailable"

        # Newer LangChain Google errors.
        if module_name.startswith("langchain_google_genai"):

            if class_name == "GoogleModelNotFoundError":
                return "model_not_found"

            if class_name in (
                "GoogleAuthenticationError",
                "GooglePermissionDeniedError",
            ):
                return "auth_or_entitlement"

            if class_name == "GoogleRateLimitError":
                return "rate_limited"

            if class_name == "GoogleAPIError":
                return "timeout_or_unavailable"

        # Groq uses status_code.
        # Google SDKs typically use code.
        status = getattr(current, "status_code", None)

        if status is None:
            status = getattr(current, "code", None)

        if isinstance(status, int) and not isinstance(status, bool):
            return _error_class_from_status(status)

        # Check underlying error if an SDK wrapped it.
        current = current.__cause__ or current.__context__

    return "other"


class ModelResponseError(ValueError):
    """A model call failed for a reason our own code describes.

    Raise this, not a bare ``ValueError``, when a service rejects a provider
    response ("groq response content is empty"). Its message is written by us
    and never contains the request text or the model's output, so the failover
    log may quote it. Every other exception is reduced to safe fields by
    ``describe_model_error``.
    """


class ModelNotConfiguredError(ModelResponseError):
    """A target can't be tried here, for example its API key isn't set.

    Kept apart from other failures so the busy check can skip it: a missing
    Gemini key must not turn "every Groq model is busy" into a plain failure.
    """


# Provider error codes worth keeping when an SDK reports them in message text.
# The rest is not logged because the Groq SDK may include the full HTTP
# response body. For ``json_validate_failed``, it can contain
# ``failed_generation``, which might quote the user's input.
_KNOWN_ERROR_CODES = (
    "context_length_exceeded",
    "invalid_api_key",
    "json_validate_failed",
    "model_decommissioned",
    "model_not_found",
    "rate_limit_exceeded",
    "request_too_large",
    "service_unavailable",
)
_KNOWN_ERROR_CODE = re.compile(r"\b(" + "|".join(_KNOWN_ERROR_CODES) + r")\b")


def _error_status(error: Exception) -> int | None:
    """The HTTP status a provider SDK attached to its exception, if any."""
    # Groq and OpenAI-style SDKs use ``status_code``; google-genai uses
    # ``code``.
    for attribute in ("status_code", "code"):
        value = getattr(error, attribute, None)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def _error_code(error: Exception) -> str | None:
    """A provider error code such as ``rate_limit_exceeded``, if one is known.

    Only single identifiers are returned, never free text.
    """
    body = getattr(error, "body", None)
    if isinstance(body, dict):
        detail = body.get("error", body)
        code = detail.get("code") if isinstance(detail, dict) else None
        if isinstance(code, str) and code.isidentifier():
            return code
        # google-genai may use status="RESOURCE_EXHAUSTED".
    for attribute in ("code", "status"):
        value = getattr(error, attribute, None)
        if isinstance(value, str) and value.isidentifier():
            return value
    match = _KNOWN_ERROR_CODE.search(str(error))
    return match.group(1) if match else None


def describe_model_error(error: Exception) -> str:
    """A one-line reason for a failed model call that is safe to log.

    Keeps what diagnoses an outage (the exception type, the HTTP status and the
    provider's error code), so a 429 or a timeout still shows in CloudWatch.
    Drops the free text of the message, which can quote the prompt or the
    model's output, and so the user's own words.
    """
    name = type(error).__name__
    if isinstance(error, ModelResponseError):
        detail = " ".join(str(error).split())
        return f"{name}: {detail}" if detail else name
    parts = [name]
    status = _error_status(error)
    if status is not None:
        parts.append(f"status={status}")
    code = _error_code(error)
    if code is not None:
        parts.append(f"code={code}")
    return " ".join(parts)


def _failure_reason(error: Exception) -> str:
    return describe_model_error(error)


# Failures that mean "try again shortly", and failures that mean the target
# can't be used at all. A chain is busy when at least one attempt was busy and
# every other attempt was unusable. Anything else (an auth error, a model that
# answered with bad output) is a real failure, not load.
_BUSY_CLASSES = frozenset({"rate_limited", "timeout_or_unavailable"})
_UNUSABLE_CLASSES = frozenset({"model_not_found", "not_configured"})
_ANSWERED = "answered"

DEFAULT_RETRY_AFTER_SECONDS = 15
MAX_RETRY_AFTER_SECONDS = 60


def _attempt_class(error: Exception) -> str:
    """Classify one failed attempt for the busy check."""
    if isinstance(error, ModelNotConfiguredError):
        return "not_configured"
    return classify_provider_error(error)


def _is_busy(attempt_classes: Sequence[str]) -> bool:
    if not any(cls in _BUSY_CLASSES for cls in attempt_classes):
        return False
    return all(cls in _BUSY_CLASSES | _UNUSABLE_CLASSES for cls in attempt_classes)


def _retry_after_from_error(error: Exception) -> float | None:
    """Read the provider's retry-after header, if the error carries one."""
    seen = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        response = getattr(current, "response", None)
        headers = getattr(response, "headers", None)
        if headers is not None:
            try:
                value = float(headers.get("retry-after"))
            except (TypeError, ValueError):
                value = None
            if value is not None and value >= 0:
                return value
        current = current.__cause__ or current.__context__
    return None


def busy_retry_after_seconds(hints: Sequence[float]) -> int:
    """Turn retry-after hints into the number we send the client.

    Uses the soonest hint, since that's when the first model frees up, rounded
    up and capped. Falls back to the default when no provider sent one.
    """
    if not hints:
        return DEFAULT_RETRY_AFTER_SECONDS
    soonest = math.ceil(min(hints))
    return max(1, min(soonest, MAX_RETRY_AFTER_SECONDS))


def busy_error(
    errors: Sequence[Exception], operation: str
) -> ModelChainBusy | None:
    """Return ``ModelChainBusy`` if these provider failures add up to busy.

    For services that run their own provider loop instead of
    ``run_model_chain`` (Generate Subject, More Organizations). ``errors`` is
    every exception their providers raised, in order. A provider that was
    skipped because it isn't configured should simply not be in the list.
    """
    if _is_busy([_attempt_class(error) for error in errors]):
        hints = [
            hint
            for hint in (_retry_after_from_error(error) for error in errors)
            if hint is not None
        ]
        return ModelChainBusy(
            f"{operation} failed: every model is busy after "
            f"{len(errors)} attempt(s)",
            retry_after_seconds=busy_retry_after_seconds(hints),
        )
    return None


def is_timeout_error(error: Exception) -> bool:
    """True when a provider call failed because it ran out of time.

    Matches ``TimeoutError``, ``socket.timeout``, and SDK types whose class
    name includes ``timeout`` (``APITimeoutError``, ``ReadTimeout``,
    ``httpx.TimeoutException``, ...). Class names only — never the exception
    message, which can quote the prompt.
    """
    if isinstance(error, (TimeoutError, socket.timeout)):
        return True
    for cls in type(error).mro():
        if "timeout" in cls.__name__.lower():
            return True
    return False


# --- Busy cooldown (#277, "Fall back without waiting") ----------------------
#
# A model that answered 429 stays busy until its retry-after passes, so later
# requests skip it instead of spending a call to get another 429. This lives
# at module level, so it lasts across requests in the same Lambda container and
# starts empty on a cold start, which is fine: the first 429 refills it.
# Timeouts are not cooled down here; a model that hangs is skipped for the rest
# of one request by the caller (#283).

# Swapped for a fake clock in tests.
_clock = time.monotonic
_busy_until: dict[tuple[str, str], float] = {}


def mark_model_busy(identity: tuple[str, str], seconds: float) -> None:
    """Skip ``identity`` for ``seconds``. Keeps the later end if already busy.

    Uses the provider's full retry-after, not ``MAX_RETRY_AFTER_SECONDS``:
    that cap only limits what we tell the client to wait. A daily-limit 429
    can ask for much longer than a minute.
    """
    if seconds <= 0:
        return
    until = _clock() + seconds
    _busy_until[identity] = max(until, _busy_until.get(identity, 0.0))


def busy_seconds_left(identity: tuple[str, str]) -> float | None:
    """Seconds until ``identity`` may be tried again, or None if it's free."""
    until = _busy_until.get(identity)
    if until is None:
        return None
    left = until - _clock()
    if left <= 0:
        del _busy_until[identity]
        return None
    return left


def reset_busy_cooldowns() -> None:
    """Forget every cooldown. For tests, and for a container that must start clean."""
    _busy_until.clear()


# --- Token budget (#277, "Fall back without waiting" follow-up) -------------
#
# Groq reports each model's remaining per-minute tokens on every response
# (x-ratelimit-remaining-tokens) and when that budget refills
# (x-ratelimit-reset-tokens). utils.client records them here through an httpx
# response hook. A budget is only trusted until its refill time; after that it
# is unknown, and an unknown budget never causes a skip.

# Used when Groq sends a remaining count but no refill time. The limit is per
# minute, so a reading is never trusted for longer than that.
DEFAULT_TOKEN_REFILL_SECONDS = 60.0

_token_budget: dict[tuple[str, str], tuple[int, float]] = {}


def record_token_budget(
    identity: tuple[str, str], remaining: int, refills_in: float | None
) -> None:
    """Remember that ``identity`` has ``remaining`` tokens until it refills."""
    if remaining < 0:
        return
    if refills_in is None or refills_in <= 0:
        refills_in = DEFAULT_TOKEN_REFILL_SECONDS
    _token_budget[identity] = (int(remaining), _clock() + refills_in)


def known_token_budget(identity: tuple[str, str]) -> tuple[int, float] | None:
    """Return ``(remaining_tokens, seconds_until_refill)``, or None if unknown."""
    entry = _token_budget.get(identity)
    if entry is None:
        return None
    remaining, refills_at = entry
    left = refills_at - _clock()
    if left <= 0:
        del _token_budget[identity]
        return None
    return remaining, left


def reset_token_budgets() -> None:
    """Forget every recorded budget. For tests and a clean container."""
    _token_budget.clear()


# Roughly four characters per token for English text. Dividing by four, and
# counting only the prompt (not the reply), keeps the estimate on the low
# side, so a model is skipped only when it is clearly short. A wrong estimate
# then costs one 429 at worst, never a false AI_BUSY.
_CHARS_PER_TOKEN = 4


def estimate_prompt_tokens(*texts: str | None) -> int:
    """A deliberately low token estimate for the prompt text in ``texts``."""
    return sum(len(text) for text in texts if text) // _CHARS_PER_TOKEN


def run_model_chain(
    *,
    invoke: Callable[[ModelTarget], ResultT],
    is_valid: Callable[[ResultT], bool],
    operation: str,
    targets: Sequence[ModelTarget] | None = None,
    deadline_monotonic: float | None = None,
    skip_targets: set[tuple[str, str]] | None = None,
    min_invocable_seconds: float = DEFAULT_MIN_INVOCABLE_SECONDS,
    estimated_tokens: int | None = None,
) -> ResultT:
    """Try each configured target once and return the first valid result.

    Without ``targets``, the order is the one set for this operation's
    service in ``config/model_routing.json`` (see ``targets_for``).

    ``estimated_tokens`` is the caller's low estimate of the request size (see
    ``estimate_prompt_tokens``). When given, a model whose recorded per-minute
    budget is below it is skipped like a busy one. Without it, or when a
    model's budget is unknown, every model is tried as before.

    ``invoke`` owns the provider-specific request.  It receives the target so a
    service can use the correct SDK, model id, prompt, and per-model options.
    ``is_valid`` owns the service contract: a category result, subject, answer,
    and organization list do not share the same definition of valid.

    Provider errors and invalid results are fallback signals.  Every failed
    attempt emits one warning naming the operation, provider, model,
    and reason.
    If no target succeeds, ``ModelChainExhausted`` makes the outage explicit to
    the calling service instead of returning an empty success.

    ``deadline_monotonic`` (optional) is an absolute ``time.monotonic()`` cutoff
    for the whole request. A target is not started when remaining time is below
    ``min_invocable_seconds`` (the per-call client timeout). ``skip_targets`` is
    a request-scoped set of ``(provider, model)`` identities to leave alone —
    typically models that already timed out earlier in the same request. When a
    call times out and ``skip_targets`` is provided, that identity is added so
    later levels do not pay the hang cost again (#283).
    """
    operation = str(operation or "model_operation").strip()
    # A caller's own targets win. Otherwise the order comes from config
    # (service_order, then model_chain), so the split is config only (#375).
    chain = targets_for(operation) if targets is None else tuple(targets)
    attempted: set[tuple[str, str]] = set()
    attempt_classes: list[str] = []
    retry_after_hints: list[float] = []
    skipped = skip_targets if skip_targets is not None else set()

    for target in chain:
        identity = (target.provider, target.model)
        if identity in attempted:
            # The checked-in configuration rejects duplicates.  Keep the same
            # bounded guarantee for a caller that supplies a custom test chain.
            logger.warning(
                "MODEL_FAILOVER operation=%s provider=%s model=%s "
                "error_class=other reason=duplicate_target_skipped",
                operation,
                target.provider,
                target.model,
            )
            continue

        if identity in skipped:
            logger.warning(
                "MODEL_FAILOVER operation=%s provider=%s model=%s "
                "error_class=timeout_or_unavailable reason=skipped_after_timeout",
                operation,
                target.provider,
                target.model,
            )
            attempted.add(identity)
            continue

        if deadline_monotonic is not None:
            remaining = deadline_monotonic - time.monotonic()
            if remaining < min_invocable_seconds:
                logger.warning(
                    "MODEL_FAILOVER operation=%s provider=%s model=%s "
                    "error_class=timeout_or_unavailable "
                    "reason=deadline_insufficient remaining=%.2f",
                    operation,
                    target.provider,
                    target.model,
                    remaining,
                )
                raise ModelChainExhausted(
                    f"{operation} failed: insufficient time remaining "
                    f"({remaining:.2f}s < {min_invocable_seconds}s) before "
                    f"{target.provider}/{target.model}"
                )

        attempted.add(identity)

        # Still inside its retry-after from an earlier 429: don't call it.
        # Record it as rate limited, so a chain where every model is cooling
        # down still ends in AI_BUSY, with the soonest end as the hint.
        seconds_left = busy_seconds_left(identity)
        if seconds_left is not None:
            attempt_classes.append("rate_limited")
            retry_after_hints.append(seconds_left)
            logger.warning(
                "MODEL_FAILOVER operation=%s provider=%s model=%s "
                "error_class=rate_limited reason=skipped_busy seconds_left=%.1f",
                operation,
                target.provider,
                target.model,
                seconds_left,
            )
            continue

        # Clearly can't fit this request in what's left of its per-minute
        # budget: skip it rather than spend a call on a certain 429.
        budget = (
            known_token_budget(identity) if estimated_tokens else None
        )
        if budget is not None and budget[0] < estimated_tokens:
            remaining, refills_in = budget
            attempt_classes.append("rate_limited")
            retry_after_hints.append(refills_in)
            logger.warning(
                "MODEL_FAILOVER operation=%s provider=%s model=%s "
                "error_class=rate_limited reason=skipped_no_tokens "
                "remaining=%d estimate=%d",
                operation,
                target.provider,
                target.model,
                remaining,
                estimated_tokens,
            )
            continue

        try:
            result = invoke(target)
        except Exception as error:
            if is_timeout_error(error) and skip_targets is not None:
                skip_targets.add(identity)
            attempt_class = _attempt_class(error)
            attempt_classes.append(attempt_class)
            hint = _retry_after_from_error(error)
            if hint is not None:
                retry_after_hints.append(hint)
            if attempt_class == "rate_limited":
                mark_model_busy(
                    identity,
                    hint if hint is not None else DEFAULT_RETRY_AFTER_SECONDS,
                )
            logger.warning(
                "MODEL_FAILOVER operation=%s provider=%s model=%s "
                "error_class=%s reason=%s",
                operation,
                target.provider,
                target.model,
                classify_provider_error(error),
                _failure_reason(error),
            )
            continue

        # From here on the model answered, so this chain isn't busy.
        try:
            valid = bool(is_valid(result))
        except Exception as error:
            attempt_classes.append(_ANSWERED)
            logger.warning(
                "MODEL_FAILOVER operation=%s provider=%s model=%s "
                "error_class=%s reason=result_validation_failed: %s",
                operation,
                target.provider,
                target.model,
                classify_provider_error(error),
                _failure_reason(error),
            )
            continue

        if valid:
            return result

        attempt_classes.append(_ANSWERED)
        logger.warning(
            "MODEL_FAILOVER operation=%s provider=%s model=%s "
            "error_class=other reason=invalid_or_empty_result",
            operation,
            target.provider,
            target.model,
        )

    if _is_busy(attempt_classes):
        raise ModelChainBusy(
            f"{operation} failed: every model is busy after "
            f"{len(attempted)} attempt(s)",
            retry_after_seconds=busy_retry_after_seconds(retry_after_hints),
        )

    raise ModelChainExhausted(
        f"{operation} failed: model chain exhausted after "
        f"{len(attempted)} attempt(s)"
    )


# Load and validate the checked-in configuration once, after every type and
# function has been defined.  Lambda cold starts fail early on a bad
# deployment;
# individual requests reuse this immutable tuple without reopening the JSON.
_DEFAULT_MODEL_CHAIN = _load_model_chain()
_SERVICE_ORDER = _load_service_order()
