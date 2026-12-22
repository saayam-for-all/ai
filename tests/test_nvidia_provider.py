"""NVIDIA as the opt-in test/eval/local provider (#277).

Offline only: no live NVIDIA or Groq calls. Covers key loading, LangChain
construction, and the three services that branch on provider for a raw SDK.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

import services.classification_service as cs
import services.skill_suggestion_service as ss
import utils.client as client_module
import utils.subject_generator as sg
from utils import token_usage
from utils.model_fallback import ModelTarget


pytestmark = pytest.mark.unit

_NVIDIA_TARGET = ModelTarget(provider="nvidia", model="openai/gpt-oss-20b")
TEST_NVIDIA_PARAM = "/dev/saayam/GenAI/test/nvidia/key"


def _returning(value):
    return lambda: value


def _chat_response(payload):
    content = payload if isinstance(payload, str) else json.dumps(payload)
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


class _FakeChatClient:
    """Raw OpenAI-compatible client used for both Groq and NVIDIA branches."""

    def __init__(self, payload):
        self.payload = payload
        self.calls = []
        outer = self

        class _Completions:
            def create(self, **kwargs):
                outer.calls.append(kwargs)
                return _chat_response(outer.payload)

        class _Chat:
            completions = _Completions()

        self.chat = _Chat()


class _RecordingSSM:
    def __init__(self, calls, values=None):
        self.calls = calls
        self.values = values or {}

    def get_parameters(self, Names, WithDecryption):
        self.calls.append(list(Names))
        return {
            "Parameters": [
                {"Name": n, "Value": self.values.get(n, f"key-for-{n}")}
                for n in Names
                if n in self.values or not self.values
            ]
        }


# --- Key loading -------------------------------------------------------------


def test_empty_nvidia_param_name_does_not_ask_parameter_store(monkeypatch):
    calls = []
    monkeypatch.delenv("NVIDIA_PARAM_NAME", raising=False)
    monkeypatch.delenv("SAAYAM_LOCAL_MODEL_KEYS", raising=False)
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.setattr(
        client_module,
        "boto3",
        type(
            "RecordingBoto3",
            (),
            {"client": staticmethod(lambda *a, **k: _RecordingSSM(calls))},
        ),
    )
    client_module._fetch_nvidia_key.cache_clear()

    assert client_module._load_nvidia_key() is None
    assert calls == []


def test_local_nvidia_api_key_fills_when_enabled(monkeypatch):
    monkeypatch.delenv("NVIDIA_PARAM_NAME", raising=False)
    monkeypatch.setenv("SAAYAM_LOCAL_MODEL_KEYS", "1")
    monkeypatch.setenv("NVIDIA_API_KEY", "local-nvidia-key")
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
    monkeypatch.delenv("AWS_EXECUTION_ENV", raising=False)
    client_module._fetch_nvidia_key.cache_clear()

    assert client_module._load_nvidia_key() == "local-nvidia-key"


def test_named_nvidia_param_is_read_from_ssm(monkeypatch):
    calls = []
    monkeypatch.setenv("NVIDIA_PARAM_NAME", TEST_NVIDIA_PARAM)
    monkeypatch.delenv("SAAYAM_LOCAL_MODEL_KEYS", raising=False)
    monkeypatch.setattr(
        client_module,
        "boto3",
        type(
            "RecordingBoto3",
            (),
            {
                "client": staticmethod(
                    lambda *a, **k: _RecordingSSM(
                        calls, {TEST_NVIDIA_PARAM: "ssm-nvidia-key"}
                    )
                )
            },
        ),
    )
    client_module._fetch_nvidia_key.cache_clear()

    assert client_module._load_nvidia_key() == "ssm-nvidia-key"
    assert calls == [[TEST_NVIDIA_PARAM]]


# --- LangChain factory -------------------------------------------------------


def test_create_chat_model_for_nvidia_uses_nvidia_key_and_base_url(monkeypatch):
    calls = []
    expected = object()
    monkeypatch.setattr(client_module, "_load_keys", lambda: ("groq-key", None))
    monkeypatch.setattr(client_module, "_load_nvidia_key", lambda: "nvidia-key")
    monkeypatch.setattr(
        client_module,
        "ChatGroq",
        lambda **kwargs: calls.append(kwargs) or expected,
    )

    actual = client_module.create_chat_model(_NVIDIA_TARGET, temperature=0.2)

    assert actual is expected
    assert len(calls) == 1
    assert calls[0]["api_key"] == "nvidia-key"
    assert calls[0]["base_url"] == client_module.NVIDIA_BASE_URL
    assert calls[0]["model"] == "openai/gpt-oss-20b"
    assert "reasoning_effort" not in calls[0]
    assert calls[0]["http_client"] is client_module.nvidia_http_client()


def test_create_chat_model_nvidia_does_not_use_groq_key(monkeypatch):
    from utils.model_fallback import ModelNotConfiguredError

    monkeypatch.setattr(client_module, "_load_keys", lambda: ("groq-only-key", None))
    monkeypatch.setattr(client_module, "_load_nvidia_key", lambda: None)

    with pytest.raises(ModelNotConfiguredError, match="NVIDIA API key is not configured"):
        client_module.create_chat_model(_NVIDIA_TARGET, temperature=0.2)


# --- Service call sites ------------------------------------------------------


def test_predict_category_accepts_an_nvidia_target(monkeypatch):
    client = _FakeChatClient({"category": "1", "confidence": 0.91})
    monkeypatch.setattr(cs, "get_nvidia_client", _returning(client))

    def _groq_must_not_run():
        raise AssertionError("Groq must not be called")

    monkeypatch.setattr(cs, "get_groq_client", _groq_must_not_run)

    result = cs.GroqClassificationService()._request_json(
        _NVIDIA_TARGET,
        "Need food near me",
        token_usage.new_accumulator(),
        depth=0,
    )

    assert result == {"category": "1", "confidence": 0.91}
    assert client.calls[0]["model"] == "openai/gpt-oss-20b"
    assert "reasoning_effort" not in client.calls[0]


def test_volunteer_skills_accepts_an_nvidia_target(monkeypatch):
    payload = {
        "skills": [
            {
                "category": "1",
                "confidence": 0.9,
                "evidence": "tutoring",
                "reason": "teaching",
            }
        ]
    }
    client = _FakeChatClient(payload)
    monkeypatch.setattr(ss, "get_nvidia_client", _returning(client))

    def _groq_must_not_run():
        raise AssertionError("Groq must not be called")

    monkeypatch.setattr(ss, "get_groq_client", _groq_must_not_run)

    decoded = ss.SkillSuggestionService()._request_json(
        _NVIDIA_TARGET,
        "I can tutor math",
        token_usage.new_accumulator(),
    )

    assert decoded == payload
    assert client.calls[0]["model"] == "openai/gpt-oss-20b"
    assert "reasoning_effort" not in client.calls[0]


def test_generate_subject_accepts_an_nvidia_target(monkeypatch):
    client = _FakeChatClient("Food Bank Help")
    monkeypatch.setattr(sg, "get_nvidia_client", _returning(client))
    monkeypatch.setattr(
        sg,
        "run_model_chain",
        lambda **kwargs: kwargs["invoke"](_NVIDIA_TARGET),
    )

    result = sg.generate_subject_from_description(
        "I need help finding a food bank this week."
    )

    assert result == "Food Bank Help"
    assert client.calls[0]["model"] == "openai/gpt-oss-20b"
    assert "reasoning_effort" not in client.calls[0]
