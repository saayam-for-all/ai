"""Provider clients, built on first use (#237).

Keys and provider SDKs are loaded on first use, not at import; call the accessors where used."""
from functools import lru_cache
import importlib
import json
import logging
import os
import re
import sys
import time

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from utils.model_fallback import (
    ModelNotConfiguredError,
    ModelTarget,
    record_token_budget,
)

logger = logging.getLogger(__name__)
_THIS_MODULE = sys.modules[__name__]

_LAZY_SDK_ATTRS = {
    "Groq": ("groq", "Groq"),
    "genai": ("google.genai", None),
    "ChatGroq": ("langchain_groq", "ChatGroq"),
    "ChatGoogleGenerativeAI": ("langchain_google_genai", "ChatGoogleGenerativeAI"),
}


def __getattr__(name: str):
    """Load provider SDKs on first attribute access rather than at cold start."""
    if name in _LAZY_SDK_ATTRS:
        module_name, attr_name = _LAZY_SDK_ATTRS[name]
        module = importlib.import_module(module_name)
        value = getattr(module, attr_name) if attr_name else module
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# Default Parameter Store names of the provider keys; GROQ_PARAM_NAME and
# GEMINI_PARAM_NAME override them, read when the keys load. The test function
# sets GROQ_PARAM_NAME to its own test-only key and GEMINI_PARAM_NAME to an
# empty string, so it runs Groq-only and never asks for a key its role cannot
# read (#252). An empty name skips that provider.
GROQ_PARAM = "/dev/saayam/GenAI/groq/key"
GEMINI_PARAM = "/dev/saayam/GenAI/gemini/key"

# Legacy defaults for get_groq_llm() / get_gemini_llm().
GROQ_MODEL = "openai/gpt-oss-20b"
GROQ_TEMPERATURE = 0.3
GROQ_REASONING_EFFORT = "low"
GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_TEMPERATURE = 0.3

# Per-call limits for LangChain models and the raw SDK clients (#263).
# API Gateway's integration timeout is 29 s. model_routing.json has four
# targets (3 Groq + 1 Gemini). With max_retries=0, each target makes one
# attempt. Timed-out calls also burn ~0.6–1.2 s of connection/client
# overhead beyond the configured limit, so 4 × 5 s ≈ 20 s of wait plus
# ~5 s of overhead ≈ 25 s wall — under the gateway limit, leaving a few
# seconds for SSM, DB, and response building. The same limits apply to
# the raw Groq / Gemini clients used by Predict Category and volunteer
# skills, so a 429 retry-after or hung provider cannot burn past the
# caller's budget (Groq's SDK default was 2 retries and a 60 s timeout).
DEFAULT_MODEL_REQUEST_TIMEOUT_SECONDS = 5.0
DEFAULT_MODEL_MAX_RETRIES = 0

# After a failed read, skip SSM for this long so one request can't stack slow retries.
FAILURE_BACKOFF_SECONDS = 30

_SSM_CONFIG = Config(
    connect_timeout=2,
    read_timeout=2,
    # total_max_attempts counts the first try (legacy max_attempts doesn't).
    retries={"mode": "standard", "total_max_attempts": 2},
)

_last_failure_at: float | None = None


def _print_key_status(groq_key, gemini_key):
    print(f"INIT LOG: Groq Key Found: {bool(groq_key)}")
    print(f"INIT LOG: Gemini Key Found: {bool(gemini_key)}")


def _param_names() -> tuple[str, str]:
    """SSM parameter names, read from the environment when keys load. Unset uses the default."""
    return (
        os.environ.get("GROQ_PARAM_NAME", GROQ_PARAM),
        os.environ.get("GEMINI_PARAM_NAME", GEMINI_PARAM),
    )


def _is_access_denied(error: ClientError) -> bool:
    return error.response.get("Error", {}).get("Code") == "AccessDeniedException"


def _get_parameters(ssm, names: list[str]) -> dict[str, str]:
    response = ssm.get_parameters(Names=names, WithDecryption=True)
    return {p["Name"]: p["Value"] for p in response.get("Parameters", [])}


def _get_each_parameter(ssm, names: list[str]) -> tuple[dict[str, str], list[str]]:
    """Read names one at a time; returns (params, denied). Raises if all are denied."""
    params, denied = {}, []
    for name in names:
        try:
            params.update(_get_parameters(ssm, [name]))
        except ClientError as e:
            if not _is_access_denied(e):
                raise
            denied.append(name)
            last_denial = e
    if len(denied) == len(names):
        raise last_denial
    return params, denied


# lru_cache doesn't cache a call that raised, so failed reads aren't cached.
@lru_cache(maxsize=1)
def _fetch_keys() -> tuple[str | None, str | None]:
    """Read the configured keys from SSM; raises on failure.

    An empty name is skipped. A missing or denied key is not a failure."""
    groq_param, gemini_param = _param_names()
    names = [n for n in (groq_param, gemini_param) if n]
    params, denied = {}, []
    if names:
        ssm = boto3.client("ssm", config=_SSM_CONFIG)
        try:
            params = _get_parameters(ssm, names)
        except ClientError as e:
            if len(names) < 2 or not _is_access_denied(e):
                raise
            # One denied name fails the whole batch; read each so the other key still loads.
            params, denied = _get_each_parameter(ssm, names)

    if denied:
        logger.warning("INIT: Access denied to SSM parameters, continuing without them: %s", denied)

    missing = [n for n in names if n not in params and n not in denied]
    if missing:
        logger.warning("INIT: Parameters not found in SSM, continuing without them: %s", missing)

    keys = (params.get(groq_param), params.get(gemini_param))
    _print_key_status(*keys)
    return keys


def _with_local_keys(groq_key, gemini_key) -> tuple[str | None, str | None]:
    """Off Lambda, SAAYAM_LOCAL_MODEL_KEYS=1 fills missing keys from the environment."""
    if (
        os.getenv("SAAYAM_LOCAL_MODEL_KEYS") == "1"
        and not os.getenv("AWS_LAMBDA_FUNCTION_NAME")
        and not os.getenv("AWS_EXECUTION_ENV")
    ):
        groq_key = groq_key or os.getenv("GROQ_API_KEY")
        gemini_key = gemini_key or os.getenv("GEMINI_API_KEY")
    return groq_key, gemini_key


def _load_keys() -> tuple[str | None, str | None]:
    """Return (groq_key, gemini_key), or (None, None) if SSM is failing."""
    return _with_local_keys(*_load_ssm_keys())


def _load_ssm_keys() -> tuple[str | None, str | None]:
    global _last_failure_at
    if (
        _last_failure_at is not None
        and time.monotonic() - _last_failure_at < FAILURE_BACKOFF_SECONDS
    ):
        return None, None

    try:
        keys = _fetch_keys()
    except (BotoCoreError, ClientError) as e:
        logger.error("INIT: Failed to fetch from Parameter Store: %s", str(e))
    except Exception as e:
        logger.exception("INIT: Unexpected error fetching from Parameter Store: %s", str(e))
    else:
        _last_failure_at = None
        return keys

    _last_failure_at = time.monotonic()
    _print_key_status(None, None)
    return None, None


# --- Groq rate-limit headers (#277) -----------------------------------------
#
# Every Groq response, 429s included, says how many tokens the model has left
# this minute and when that refills. ChatGroq drops the headers, so both Groq
# clients share one httpx client whose response hook records them in
# utils.model_fallback. The hook must never break a request: any problem
# reading a header is ignored.

_GROQ_DURATION = re.compile(
    r"^(?:(?P<h>\d+(?:\.\d+)?)h)?"
    r"(?:(?P<m>\d+(?:\.\d+)?)m(?!s))?"
    r"(?:(?P<s>\d+(?:\.\d+)?)s)?"
    r"(?:(?P<ms>\d+(?:\.\d+)?)ms)?$"
)


def _parse_groq_duration(value: str | None) -> float | None:
    """Turn Groq's reset value ("7.66s", "2m59.56s", "500ms") into seconds."""
    if not value:
        return None
    match = _GROQ_DURATION.match(value.strip())
    if not match or not any(match.groupdict().values()):
        return None
    parts = {k: float(v) for k, v in match.groupdict().items() if v}
    return (
        parts.get("h", 0.0) * 3600
        + parts.get("m", 0.0) * 60
        + parts.get("s", 0.0)
        + parts.get("ms", 0.0) / 1000
    )


def _record_groq_rate_limit(response) -> None:
    """httpx response hook: record this model's remaining tokens, if reported."""
    try:
        remaining = response.headers.get("x-ratelimit-remaining-tokens")
        if remaining is None:
            return
        body = json.loads(response.request.content or b"{}")
        model = body.get("model") if isinstance(body, dict) else None
        if not model:
            return
        record_token_budget(
            ("groq", str(model)),
            int(float(remaining)),
            _parse_groq_duration(response.headers.get("x-ratelimit-reset-tokens")),
        )
    except Exception:  # noqa: BLE001 - a bad header must never fail a call
        logger.debug("Ignoring unreadable Groq rate-limit headers", exc_info=True)


_groq_http_client = None


def groq_http_client():
    """The httpx client both Groq clients send through, built on first use.

    Built from the Groq SDK's own `DefaultHttpxClient`, so it keeps the SDK's
    defaults (redirects followed, connection limits) that a plain
    `httpx.Client` would drop. The SDKs still apply their own per-request
    timeout and retry settings, so #263's limits are unchanged.
    """
    global _groq_http_client
    if _groq_http_client is None:
        from groq import DefaultHttpxClient

        _groq_http_client = DefaultHttpxClient(
            event_hooks={"response": [_record_groq_rate_limit]}
        )
    return _groq_http_client


@lru_cache(maxsize=32)
def _create_chat_model_cached(
    provider: str,
    model_name: str,
    temperature: float,
    reasoning_effort: str | None,
    api_key: str,
    timeout: float,
    max_retries: int,
):
    """Build one LangChain client. Cache key includes api_key, timeout, retries."""
    if provider == "groq":
        kwargs = {
            "api_key": api_key,
            "model": model_name,
            "temperature": temperature,
            "request_timeout": timeout,
            "max_retries": max_retries,
            "http_client": groq_http_client(),
        }
        if reasoning_effort:
            kwargs["reasoning_effort"] = reasoning_effort
        return _THIS_MODULE.ChatGroq(**kwargs)

    if provider == "gemini":
        return _THIS_MODULE.ChatGoogleGenerativeAI(
            google_api_key=api_key,
            model=model_name,
            temperature=temperature,
            timeout=timeout,
            max_retries=max_retries,
        )

    raise ValueError(f"Unsupported model provider: {provider}")


def create_chat_model(
    target: ModelTarget,
    *,
    temperature: float,
    timeout: float = DEFAULT_MODEL_REQUEST_TIMEOUT_SECONDS,
    max_retries: int = DEFAULT_MODEL_MAX_RETRIES,
):
    """Return a cached LangChain model for the configured target.

    ``timeout`` and ``max_retries`` are forwarded into
    ``_create_chat_model_cached`` so they are part of the cache key next to
    the API key (#223 / #263). Callers that need a tighter budget do not
    receive a client built with different limits.
    """
    groq_key, gemini_key = _load_keys()
    if target.provider == "groq":
        api_key = groq_key
    elif target.provider == "gemini":
        api_key = gemini_key
    else:
        raise ValueError(f"Unsupported model provider: {target.provider}")

    if not api_key:
        provider_name = "Groq" if target.provider == "groq" else "Gemini"
        # A ValueError subclass, so existing callers still catch it. The busy
        # check (#277) skips it: a missing key isn't the same as a busy model.
        raise ModelNotConfiguredError(f"{provider_name} API key is not configured")

    return _create_chat_model_cached(
        target.provider,
        target.model,
        temperature,
        target.reasoning_effort,
        api_key,
        timeout,
        max_retries,
    )


@lru_cache(maxsize=4)
def _build_groq_client(api_key: str):
    client = _THIS_MODULE.Groq(
        api_key=api_key,
        timeout=DEFAULT_MODEL_REQUEST_TIMEOUT_SECONDS,
        max_retries=DEFAULT_MODEL_MAX_RETRIES,
        http_client=groq_http_client(),
    )
    print("INIT LOG: Groq raw client initialized.")
    return client


@lru_cache(maxsize=4)
def _build_gemini_client(api_key: str):
    # google-genai HttpOptions.timeout is milliseconds.
    client = _THIS_MODULE.genai.Client(
        api_key=api_key,
        http_options={
            "timeout": int(DEFAULT_MODEL_REQUEST_TIMEOUT_SECONDS * 1000),
        },
    )
    print("INIT LOG: Gemini raw client initialized.")
    return client


def get_groq_client():
    """Raw Groq SDK client, or None if unavailable."""
    groq_key, _ = _load_keys()
    if not groq_key:
        return None
    try:
        return _build_groq_client(groq_key)
    except Exception as e:
        print(f"INIT ERROR: Groq client initialization failed: {str(e)}")
        return None


def get_gemini_client():
    """Raw google.genai client, or None if unavailable."""
    _, gemini_key = _load_keys()
    if not gemini_key:
        return None
    try:
        return _build_gemini_client(gemini_key)
    except Exception as e:
        print(f"INIT ERROR: Gemini client initialization failed: {str(e)}")
        return None


def get_groq_llm():
    """Legacy LangChain Groq model, or None if unavailable."""
    if not has_groq():
        return None
    try:
        return create_chat_model(
            ModelTarget(
                provider="groq",
                model=GROQ_MODEL,
                reasoning_effort=GROQ_REASONING_EFFORT,
            ),
            temperature=GROQ_TEMPERATURE,
        )
    except Exception as e:
        print(f"INIT ERROR: Groq LangChain model initialization failed: {str(e)}")
        return None


def get_gemini_llm():
    """Legacy LangChain Gemini model, or None if unavailable."""
    if not _load_keys()[1]:
        return None
    try:
        return create_chat_model(
            ModelTarget(provider="gemini", model=GEMINI_MODEL),
            temperature=GEMINI_TEMPERATURE,
        )
    except Exception as e:
        print(f"INIT ERROR: Gemini LangChain model initialization failed: {str(e)}")
        return None


def has_groq() -> bool:
    """True when a Groq key is configured."""
    return bool(_load_keys()[0])
