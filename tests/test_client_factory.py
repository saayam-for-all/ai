"""Unit tests for target-aware LangChain client construction."""

from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from contextlib import contextmanager
from types import SimpleNamespace
import socket
import threading
import time

import httpx
import pytest
from groq import APITimeoutError, Groq
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq

import utils.client as client_module
from utils.model_fallback import ModelTarget, _load_model_chain, run_model_chain

try:
    import httpx2
except ImportError:  # pragma: no cover - httpx2 is pinned in requirements.txt
    httpx2 = None


pytestmark = pytest.mark.unit

# google-genai may raise through httpx or httpx2 depending on the installed stack.
_GEMINI_TIMEOUT_ERRORS = (httpx.TimeoutException,) + (
    (httpx2.TimeoutException,) if httpx2 is not None else ()
)


@pytest.fixture(autouse=True)
def clear_chat_model_cache():
    client_module._create_chat_model_cached.cache_clear()
    client_module._build_groq_client.cache_clear()
    client_module._build_gemini_client.cache_clear()
    client_module._build_nvidia_client.cache_clear()
    client_module._fetch_nvidia_key.cache_clear()
    yield
    client_module._create_chat_model_cached.cache_clear()
    client_module._build_groq_client.cache_clear()
    client_module._build_gemini_client.cache_clear()
    client_module._build_nvidia_client.cache_clear()
    client_module._fetch_nvidia_key.cache_clear()


def _set_keys(monkeypatch, groq=None, gemini=None, nvidia=None):
    monkeypatch.setattr(client_module, "_load_keys", lambda: (groq, gemini))
    monkeypatch.setattr(client_module, "_load_nvidia_key", lambda: nvidia)


def _recording_constructor(calls, result):
    def construct(**kwargs):
        calls.append(kwargs)
        return result

    return construct


@contextmanager
def _silent_http_server():
    """Accept TCP connections and never reply — no external network needed."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(4)
    held = []
    stop = threading.Event()

    def _accept():
        srv.settimeout(0.2)
        while not stop.is_set():
            try:
                held.append(srv.accept())
            except socket.timeout:
                continue
            except OSError:
                break

    thread = threading.Thread(target=_accept, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{srv.getsockname()[1]}"
    finally:
        stop.set()
        srv.close()
        for conn, _addr in held:
            try:
                conn.close()
            except OSError:
                pass
        thread.join(timeout=1)


def _call_with_deadline(fn, *, deadline_s=3.0):
    """Run ``fn`` in a worker so a missing timeout fails CI instead of hanging."""
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(fn)
        try:
            return future.result(timeout=deadline_s)
        except FuturesTimeout as exc:
            raise AssertionError(
                f"call did not finish within {deadline_s}s — timeout likely unset"
            ) from exc


def test_groq_factory_uses_the_target_model_temperature_and_credentials(monkeypatch):
    calls = []
    expected = object()
    _set_keys(monkeypatch, groq="test-groq-key")
    monkeypatch.setattr(
        client_module,
        "ChatGroq",
        _recording_constructor(calls, expected),
    )
    target = ModelTarget(
        provider="groq",
        model="groq-secondary",
        reasoning_effort="low",
    )

    actual = client_module.create_chat_model(target, temperature=0.17)

    assert actual is expected
    assert calls == [
        {
            "api_key": "test-groq-key",
            "model": "groq-secondary",
            "temperature": 0.17,
            "request_timeout": client_module.DEFAULT_MODEL_REQUEST_TIMEOUT_SECONDS,
            "max_retries": client_module.DEFAULT_MODEL_MAX_RETRIES,
            "http_client": client_module.groq_http_client(),
            "reasoning_effort": "low",
        }
    ]


def test_groq_factory_omits_unconfigured_reasoning_effort(monkeypatch):
    calls = []
    _set_keys(monkeypatch, groq="test-groq-key")
    monkeypatch.setattr(
        client_module,
        "ChatGroq",
        _recording_constructor(calls, object()),
    )

    client_module.create_chat_model(
        ModelTarget(provider="groq", model="groq-without-reasoning"),
        temperature=0.3,
    )

    assert "reasoning_effort" not in calls[0]


def test_nvidia_factory_uses_base_url_and_skips_reasoning_effort(monkeypatch):
    calls = []
    expected = object()
    _set_keys(monkeypatch, nvidia="test-nvidia-key")
    monkeypatch.setattr(
        client_module,
        "ChatGroq",
        _recording_constructor(calls, expected),
    )
    target = ModelTarget(provider="nvidia", model="openai/gpt-oss-20b")

    actual = client_module.create_chat_model(target, temperature=0.17)

    assert actual is expected
    assert calls == [
        {
            "api_key": "test-nvidia-key",
            "model": "openai/gpt-oss-20b",
            "temperature": 0.17,
            "request_timeout": client_module.DEFAULT_MODEL_REQUEST_TIMEOUT_SECONDS,
            "max_retries": client_module.DEFAULT_MODEL_MAX_RETRIES,
            "http_client": client_module.nvidia_http_client(),
            "base_url": client_module.NVIDIA_BASE_URL,
        }
    ]


def test_gemini_factory_uses_the_target_model_temperature_and_credentials(monkeypatch):
    calls = []
    expected = object()
    _set_keys(monkeypatch, gemini="test-gemini-key")
    monkeypatch.setattr(
        client_module,
        "ChatGoogleGenerativeAI",
        _recording_constructor(calls, expected),
    )
    target = ModelTarget(provider="gemini", model="gemini-final")

    actual = client_module.create_chat_model(target, temperature=0.42)

    assert actual is expected
    assert calls == [
        {
            "google_api_key": "test-gemini-key",
            "model": "gemini-final",
            "temperature": 0.42,
            "timeout": client_module.DEFAULT_MODEL_REQUEST_TIMEOUT_SECONDS,
            "max_retries": client_module.DEFAULT_MODEL_MAX_RETRIES,
        }
    ]


def test_factory_reuses_cached_model_for_same_configuration(monkeypatch):
    calls = []
    expected = object()
    _set_keys(monkeypatch, groq="test-groq-key")
    monkeypatch.setattr(
        client_module,
        "ChatGroq",
        _recording_constructor(calls, expected),
    )
    target = ModelTarget(
        provider="groq",
        model="groq-primary",
        reasoning_effort="low",
    )

    first = client_module.create_chat_model(target, temperature=0.3)
    second = client_module.create_chat_model(target, temperature=0.3)

    assert first is second is expected
    assert len(calls) == 1


def test_factory_does_not_reuse_model_for_different_configuration(monkeypatch):
    calls = []

    def construct(**kwargs):
        model = object()
        calls.append((kwargs, model))
        return model

    _set_keys(monkeypatch, groq="test-groq-key")
    monkeypatch.setattr(client_module, "ChatGroq", construct)

    target = ModelTarget(
        provider="groq",
        model="groq-primary",
        reasoning_effort="low",
    )

    first = client_module.create_chat_model(target, temperature=0.3)
    same_config = client_module.create_chat_model(target, temperature=0.3)
    different_temperature = client_module.create_chat_model(
        target, temperature=0.4
    )

    assert first is same_config
    assert first is not different_temperature
    assert len(calls) == 2


@pytest.mark.parametrize(
    ("target", "keys", "expected_message"),
    [
        (
            ModelTarget(provider="groq", model="groq-primary"),
            (None, "test-gemini-key"),
            "Groq API key is not configured",
        ),
        (
            ModelTarget(provider="gemini", model="gemini-final"),
            ("test-groq-key", None),
            "Gemini API key is not configured",
        ),
    ],
)
def test_factory_rejects_a_target_whose_provider_has_no_key(
    monkeypatch, target, keys, expected_message
):
    monkeypatch.setattr(client_module, "_load_keys", lambda: keys)

    with pytest.raises(ValueError, match=expected_message):
        client_module.create_chat_model(target, temperature=0.3)


def test_factory_rejects_an_unsupported_provider(monkeypatch):
    _set_keys(monkeypatch, groq="test-groq-key", gemini="test-gemini-key")
    target = ModelTarget(provider="meta", model="some-model")

    with pytest.raises(ValueError, match="Unsupported model provider: meta"):
        client_module.create_chat_model(target, temperature=0.3)


def test_constructor_failure_can_fall_through_to_another_provider(monkeypatch):
    attempts = []
    gemini_model = SimpleNamespace(provider="gemini")
    _set_keys(monkeypatch, groq="test-groq-key", gemini="test-gemini-key")

    def failing_groq(**_kwargs):
        raise TimeoutError("Groq client construction timed out")

    monkeypatch.setattr(client_module, "ChatGroq", failing_groq)
    monkeypatch.setattr(
        client_module,
        "ChatGoogleGenerativeAI",
        lambda **_kwargs: gemini_model,
    )
    targets = (
        ModelTarget(provider="groq", model="groq-primary"),
        ModelTarget(provider="gemini", model="gemini-final"),
    )

    def invoke(target):
        attempts.append((target.provider, target.model))
        return client_module.create_chat_model(target, temperature=0.3)

    result = run_model_chain(
        targets=targets,
        invoke=invoke,
        is_valid=bool,
        operation="construct-chat-model",
    )

    assert result is gemini_model
    assert attempts == [
        ("groq", "groq-primary"),
        ("gemini", "gemini-final"),
    ]


def test_legacy_groq_defaults_include_low_reasoning_effort():
    assert client_module.GROQ_REASONING_EFFORT == "low"


def test_default_timeout_budget_fits_under_api_gateway_limit():
    """Configured chain × per-call limit (plus client overhead) stays under 29 s."""
    chain_length = len(_load_model_chain())
    per_call_ceiling = client_module.DEFAULT_MODEL_REQUEST_TIMEOUT_SECONDS + 1.2
    worst_case = (
        chain_length
        * per_call_ceiling
        * (1 + client_module.DEFAULT_MODEL_MAX_RETRIES)
    )
    assert client_module.DEFAULT_MODEL_MAX_RETRIES == 0
    assert worst_case < 29


def test_factory_passes_timeout_and_max_retries_to_both_providers(monkeypatch):
    groq_calls = []
    gemini_calls = []
    _set_keys(monkeypatch, groq="test-groq-key", gemini="test-gemini-key")
    monkeypatch.setattr(
        client_module,
        "ChatGroq",
        _recording_constructor(groq_calls, object()),
    )
    monkeypatch.setattr(
        client_module,
        "ChatGoogleGenerativeAI",
        _recording_constructor(gemini_calls, object()),
    )

    client_module.create_chat_model(
        ModelTarget(provider="groq", model="groq-a"),
        temperature=0.1,
        timeout=3.5,
        max_retries=1,
    )
    client_module.create_chat_model(
        ModelTarget(provider="gemini", model="gemini-a"),
        temperature=0.1,
        timeout=3.5,
        max_retries=1,
    )

    assert groq_calls[0]["request_timeout"] == 3.5
    assert groq_calls[0]["max_retries"] == 1
    assert gemini_calls[0]["timeout"] == 3.5
    assert gemini_calls[0]["max_retries"] == 1


def test_different_timeout_limits_produce_different_cached_clients(monkeypatch):
    """timeout is part of _create_chat_model_cached's key (#223 / #263)."""
    built = []

    class _DistinctClient:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            built.append(self)

    _set_keys(monkeypatch, groq="test-groq-key")
    monkeypatch.setattr(client_module, "ChatGroq", _DistinctClient)
    target = ModelTarget(provider="groq", model="groq-cache")

    first = client_module.create_chat_model(target, temperature=0.2, timeout=2.0)
    second = client_module.create_chat_model(target, temperature=0.2, timeout=2.0)
    third = client_module.create_chat_model(target, temperature=0.2, timeout=9.0)

    assert first is second
    assert first is not third
    assert len(built) == 2


def test_create_chat_model_groq_gives_up_on_a_silent_server(monkeypatch):
    """request_timeout from create_chat_model must make a hung Groq call raise."""
    timeout_s = 0.5
    with _silent_http_server() as base_url:
        RealChatGroq = ChatGroq

        def _chat_groq_at_silent_server(**kwargs):
            kwargs["base_url"] = base_url
            return RealChatGroq(**kwargs)

        _set_keys(monkeypatch, groq="test-groq-key")
        monkeypatch.setattr(client_module, "ChatGroq", _chat_groq_at_silent_server)
        client_module._create_chat_model_cached.cache_clear()

        model = client_module.create_chat_model(
            ModelTarget(provider="groq", model="groq-hang"),
            temperature=0.1,
            timeout=timeout_s,
            max_retries=0,
        )
        started = time.perf_counter()
        with pytest.raises(APITimeoutError):
            _call_with_deadline(lambda: model.invoke("ping"), deadline_s=3.0)
        elapsed = time.perf_counter() - started
        assert elapsed >= timeout_s
        assert elapsed < 3


def test_create_chat_model_gemini_gives_up_on_a_silent_server(monkeypatch):
    """timeout from create_chat_model must make a hung Gemini call raise."""
    timeout_s = 0.5
    with _silent_http_server() as base_url:
        RealGemini = ChatGoogleGenerativeAI

        def _gemini_at_silent_server(**kwargs):
            kwargs["base_url"] = base_url
            return RealGemini(**kwargs)

        _set_keys(monkeypatch, gemini="test-gemini-key")
        monkeypatch.setattr(
            client_module, "ChatGoogleGenerativeAI", _gemini_at_silent_server
        )
        client_module._create_chat_model_cached.cache_clear()

        model = client_module.create_chat_model(
            ModelTarget(provider="gemini", model="gemini-hang"),
            temperature=0.1,
            timeout=timeout_s,
            max_retries=0,
        )
        started = time.perf_counter()
        with pytest.raises(_GEMINI_TIMEOUT_ERRORS):
            _call_with_deadline(lambda: model.invoke("ping"), deadline_s=3.0)
        elapsed = time.perf_counter() - started
        assert elapsed >= timeout_s
        assert elapsed < 3


def test_raw_groq_client_gives_up_on_a_silent_server():
    """Predict Category's raw Groq client must honour the shared timeout."""
    timeout_s = 0.5
    with _silent_http_server() as base_url:
        raw = Groq(
            api_key="test-groq-key",
            base_url=base_url,
            timeout=timeout_s,
            max_retries=client_module.DEFAULT_MODEL_MAX_RETRIES,
        )
        started = time.perf_counter()
        with pytest.raises(APITimeoutError):
            _call_with_deadline(
                lambda: raw.chat.completions.create(
                    model="m",
                    messages=[{"role": "user", "content": "ping"}],
                ),
                deadline_s=3.0,
            )
        elapsed = time.perf_counter() - started
        assert elapsed >= timeout_s
        assert elapsed < 3


def test_raw_sdk_clients_are_built_with_shared_limits(monkeypatch):
    """Predict Category / volunteer skills share the LangChain timeout budget."""
    groq_kwargs = []
    gemini_kwargs = []

    class _RecordingGroq:
        def __init__(self, **kwargs):
            groq_kwargs.append(kwargs)

    class _RecordingGeminiClient:
        def __init__(self, **kwargs):
            gemini_kwargs.append(kwargs)

    _set_keys(monkeypatch, groq="test-groq-key", gemini="test-gemini-key")
    monkeypatch.setattr(client_module, "Groq", _RecordingGroq)
    monkeypatch.setattr(client_module, "genai", SimpleNamespace(Client=_RecordingGeminiClient))
    client_module._build_groq_client.cache_clear()
    client_module._build_gemini_client.cache_clear()

    assert client_module.get_groq_client() is not None
    assert client_module.get_gemini_client() is not None

    assert groq_kwargs[0]["timeout"] == client_module.DEFAULT_MODEL_REQUEST_TIMEOUT_SECONDS
    assert groq_kwargs[0]["max_retries"] == client_module.DEFAULT_MODEL_MAX_RETRIES
    # Rate-limit headers are read through the shared httpx client (#277).
    assert groq_kwargs[0]["http_client"] is client_module.groq_http_client()
    assert gemini_kwargs[0]["http_options"]["timeout"] == int(
        client_module.DEFAULT_MODEL_REQUEST_TIMEOUT_SECONDS * 1000
    )


def test_timed_out_invoke_falls_through_to_the_next_target(monkeypatch):
    """A real timed-out Groq call must let run_model_chain try the next target."""
    attempts = []
    gemini_model = SimpleNamespace(name="gemini-ok")
    _set_keys(monkeypatch, groq="test-groq-key", gemini="test-gemini-key")

    with _silent_http_server() as base_url:
        RealChatGroq = ChatGroq

        def _chat_groq_at_silent_server(**kwargs):
            kwargs["base_url"] = base_url
            return RealChatGroq(**kwargs)

        monkeypatch.setattr(client_module, "ChatGroq", _chat_groq_at_silent_server)
        monkeypatch.setattr(
            client_module,
            "ChatGoogleGenerativeAI",
            lambda **_kwargs: gemini_model,
        )
        client_module._create_chat_model_cached.cache_clear()

        targets = (
            ModelTarget(provider="groq", model="groq-hang"),
            ModelTarget(provider="gemini", model="gemini-final"),
        )

        def invoke(target):
            attempts.append(target.provider)
            model = client_module.create_chat_model(
                target, temperature=0.3, timeout=0.5, max_retries=0
            )
            if hasattr(model, "invoke"):
                return model.invoke("ping")
            return model

        started = time.perf_counter()
        result = _call_with_deadline(
            lambda: run_model_chain(
                targets=targets,
                invoke=invoke,
                is_valid=bool,
                operation="timeout-failover",
            ),
            deadline_s=3.0,
        )
        elapsed = time.perf_counter() - started

    assert result is gemini_model
    assert attempts == ["groq", "gemini"]
    assert elapsed >= 0.5
    assert elapsed < 3.0


def test_shared_groq_model_is_built_with_low_reasoning_effort(monkeypatch):
    """get_groq_llm serves subject generation; it must request low effort."""
    built = []
    _set_keys(monkeypatch, groq="test-groq-key")
    monkeypatch.setattr(
        client_module, "ChatGroq", _recording_constructor(built, object())
    )

    assert client_module.get_groq_llm() is not None
    assert built and built[0]["reasoning_effort"] == "low"


def test_accessors_reuse_one_client_per_container(monkeypatch):
    built = []
    _set_keys(monkeypatch, groq="test-groq-key", gemini="test-gemini-key")
    monkeypatch.setattr(
        client_module,
        "Groq",
        lambda api_key, **kwargs: built.append(("groq", api_key)) or object(),
    )

    class _Genai:
        @staticmethod
        def Client(api_key, **kwargs):
            built.append(("gemini", api_key))
            return object()

    monkeypatch.setattr(client_module, "genai", _Genai)

    assert client_module.get_groq_client() is client_module.get_groq_client()
    assert client_module.get_gemini_client() is client_module.get_gemini_client()
    assert built == [("groq", "test-groq-key"), ("gemini", "test-gemini-key")]
