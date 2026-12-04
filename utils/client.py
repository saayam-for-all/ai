"""Provider clients, built on first use (#237).

Keys and provider SDKs are loaded on first use, not at import; call the accessors where used."""
from functools import lru_cache
import importlib
import logging
import sys
import time

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from utils.model_fallback import ModelNotConfiguredError, ModelTarget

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


# lru_cache doesn't cache a call that raised, so failed reads aren't cached.
@lru_cache(maxsize=1)
def _fetch_keys() -> tuple[str | None, str | None]:
    """Read both provider keys from SSM; raises on failure."""
    names = [GROQ_PARAM, GEMINI_PARAM]
    ssm = boto3.client("ssm", config=_SSM_CONFIG)
    response = ssm.get_parameters(Names=names, WithDecryption=True)
    params = {p["Name"]: p["Value"] for p in response.get("Parameters", [])}

    missing = [n for n in names if n not in params]
    if missing:
        logger.warning("INIT: Parameters not found in SSM: %s", missing)

    keys = (params.get(GROQ_PARAM), params.get(GEMINI_PARAM))
    _print_key_status(*keys)
    return keys


def _load_keys() -> tuple[str | None, str | None]:
    """Return (groq_key, gemini_key), or (None, None) if SSM is failing."""
    return _load_ssm_keys()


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
def _build_groq_client(
    api_key: str,
    timeout: float = DEFAULT_MODEL_REQUEST_TIMEOUT_SECONDS,
    max_retries: int = DEFAULT_MODEL_MAX_RETRIES,
):
    client = _THIS_MODULE.Groq(
        api_key=api_key,
        timeout=timeout,
        max_retries=max_retries,
    )
    print("INIT LOG: Groq raw client initialized.")
    return client


@lru_cache(maxsize=4)
def _build_gemini_client(
    api_key: str,
    timeout: float = DEFAULT_MODEL_REQUEST_TIMEOUT_SECONDS,
):
    # google-genai HttpOptions.timeout is milliseconds.
    client = _THIS_MODULE.genai.Client(
        api_key=api_key,
        http_options={"timeout": int(timeout * 1000)},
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
