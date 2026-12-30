"""Predict Category request deadline and skip-after-timeout (#283).

A hung primary model must cost one per-call timeout per request, not one per
taxonomy level. A tight Lambda remaining-time budget must yield a clear 502
or a partial answer rather than letting the function hard-timeout.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from groq import GroqError

import lambda_function as LF
import services.classification_service as cs
from utils import token_usage
from utils.model_fallback import ModelChainBusy, ModelChainExhausted


pytestmark = pytest.mark.unit


_ROUTING_CONFIG = json.loads(
    (Path(__file__).resolve().parent.parent / "config" / "model_routing.json")
    .read_text(encoding="utf-8")
)
_CONFIGURED_GROQ_MODELS = [
    entry["model"]
    for entry in _ROUTING_CONFIG["model_chain"]
    if entry["provider"] == "groq"
]


def _groq_response(payload):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))]
    )


class _DeadlineAwareGroq:
    """Fake raw Groq client: primary always times out; secondary answers by level."""

    def __init__(self, primary: str, secondary: str):
        self.primary = primary
        self.secondary = secondary
        self.calls = []
        outer = self

        class _Completions:
            def create(self, **kwargs):
                outer.calls.append(kwargs)
                model = kwargs["model"]
                if model == outer.primary:
                    raise TimeoutError("request timed out")
                if model != outer.secondary:
                    raise GroqError(f"{model} unavailable")

                prompt = kwargs["messages"][0]["content"]
                # Second-level food children look like "1.1:"; top level has "1:".
                if "\n1.1:" in prompt or prompt.startswith("1.1:"):
                    payload = {
                        "categories": [{"category": "1.1", "confidence": 0.94}]
                    }
                else:
                    payload = {
                        "categories": [{"category": "1", "confidence": 0.93}]
                    }
                return _groq_response(payload)

        class _Chat:
            completions = _Completions()

        self.chat = _Chat()


def test_timed_out_primary_is_skipped_on_later_taxonomy_levels(monkeypatch):
    """A hang at depth 0 must not burn another 5 s on the same model at depth 1."""
    assert len(_CONFIGURED_GROQ_MODELS) >= 2
    primary, secondary = _CONFIGURED_GROQ_MODELS[:2]
    groq = _DeadlineAwareGroq(primary, secondary)
    monkeypatch.setattr(cs, "get_groq_client", lambda: groq)
    monkeypatch.setattr(cs, "get_gemini_client", lambda: None)

    results, _usage = cs.predict_categories("Need help getting food this week")

    primary_calls = [c for c in groq.calls if c["model"] == primary]
    secondary_calls = [c for c in groq.calls if c["model"] == secondary]

    assert len(primary_calls) == 1, "timed-out primary must be tried once per request"
    assert len(secondary_calls) >= 2, "secondary must answer more than one level"
    assert results
    assert results[0]["category_number"] == "1.1"


def test_two_model_chain_skips_the_timed_out_primary(monkeypatch):
    """#283 Done-when: the shorter two-Groq chain still tries a hang once."""
    assert _CONFIGURED_GROQ_MODELS == [
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b",
    ]
    test_timed_out_primary_is_skipped_on_later_taxonomy_levels(monkeypatch)


def test_tight_deadline_returns_clear_502_when_nothing_usable(monkeypatch):
    """No time left for even one call -> explicit unavailability, not a hang."""
    monkeypatch.setattr(
        "services.classification_service.predict_categories",
        lambda _description, **_kwargs: (_ for _ in ()).throw(
            ModelChainExhausted(
                "predict_category failed: insufficient time remaining "
                "(0.01s < 5.0s) before groq/openai/gpt-oss-20b"
            )
        ),
    )
    context = SimpleNamespace(get_remaining_time_in_millis=lambda: 50)

    response = LF.predict_category_handler(
        {"body": json.dumps({"description": "I need help with math"})},
        context,
    )

    assert response["statusCode"] == 502
    assert response["body"]["code"] == "CATEGORY_PREDICTION_UNAVAILABLE"


def test_later_level_deadline_reraises_when_only_top_level_succeeded(monkeypatch):
    """Top-level parents are not client-facing, so an empty partial is a 502."""
    service = cs.GroqClassificationService()
    calls = {"n": 0}

    def fake_ranked(description, candidates, accumulator, depth, **kwargs):
        calls["n"] += 1
        if depth == 0:
            return [{"category": "1", "confidence": 0.9}]
        raise ModelChainExhausted(
            "predict_category.ranked.depth_1 failed: insufficient time remaining"
        )

    monkeypatch.setattr(service, "_predict_ranked_level", fake_ranked)

    with pytest.raises(ModelChainExhausted):
        service.predict_categories(
            "Need groceries",
            deadline_monotonic=time.monotonic() + 30,
        )

    assert calls["n"] == 2


def test_handler_later_level_exhausted_returns_502_without_empty_categories(
    monkeypatch,
):
    def fake_ranked(self, description, candidates, accumulator, depth, **kwargs):
        if depth == 0:
            return [{"category": "1", "confidence": 0.9}]
        raise ModelChainExhausted(
            "predict_category.ranked.depth_1 failed: insufficient time remaining"
        )

    monkeypatch.setattr(
        cs.GroqClassificationService, "_predict_ranked_level", fake_ranked
    )

    response = LF.predict_category_handler(
        {"body": json.dumps({"description": "Need groceries"})},
        None,
    )

    assert response["statusCode"] == 502
    assert response["body"]["code"] == "CATEGORY_PREDICTION_UNAVAILABLE"
    assert "categories" not in response["body"]


def test_later_level_busy_is_reraised(monkeypatch):
    """ModelChainBusy must not be swallowed as an empty 200 partial answer."""
    service = cs.GroqClassificationService()

    def fake_ranked(description, candidates, accumulator, depth, **kwargs):
        if depth == 0:
            return [{"category": "1", "confidence": 0.9}]
        raise ModelChainBusy(
            "predict_category.ranked.depth_1 failed: every model is busy",
            retry_after_seconds=20,
        )

    monkeypatch.setattr(service, "_predict_ranked_level", fake_ranked)

    with pytest.raises(ModelChainBusy) as caught:
        service.predict_categories("Need groceries")

    assert caught.value.retry_after_seconds == 20


def test_handler_later_level_busy_returns_503(monkeypatch):
    def fake_ranked(self, description, candidates, accumulator, depth, **kwargs):
        if depth == 0:
            return [{"category": "1", "confidence": 0.9}]
        raise ModelChainBusy(
            "predict_category.ranked.depth_1 failed: every model is busy",
            retry_after_seconds=20,
        )

    monkeypatch.setattr(
        cs.GroqClassificationService, "_predict_ranked_level", fake_ranked
    )

    response = LF.predict_category_handler(
        {"body": json.dumps({"description": "Need groceries"})},
        None,
    )

    assert response["statusCode"] == 503
    assert response["body"]["code"] == "AI_BUSY"
    assert response["body"]["retry_after_seconds"] == 20


def test_partial_answer_returns_mid_level_when_deeper_level_fails(monkeypatch):
    """A successful mid-level ranking is returned when the next level times out."""
    service = cs.GroqClassificationService()

    def fake_ranked(description, candidates, accumulator, depth, **kwargs):
        if depth == 0:
            return [{"category": "4", "confidence": 0.95}]
        if depth == 1:
            return [{"category": "4.3", "confidence": 0.92}]
        raise ModelChainExhausted(
            "predict_category.ranked.depth_2 failed: insufficient time remaining"
        )

    monkeypatch.setattr(service, "_predict_ranked_level", fake_ranked)

    results, _usage = service.predict_categories("Need math tutoring")

    assert results
    assert results[0]["category_number"] == "4.3"


def test_request_deadline_helper_uses_lambda_remaining_time():
    context = SimpleNamespace(get_remaining_time_in_millis=lambda: 12_000)
    before = time.monotonic()
    deadline = LF._request_deadline(context)
    after = time.monotonic()

    assert deadline is not None
    # 12 s remaining minus 0.25 s cushion, allowing for a little wall-clock skew.
    assert before + 11.5 <= deadline <= after + 12.0
    assert LF._request_deadline(None) is None


def test_handler_forwards_deadline_to_predict_categories(monkeypatch):
    seen = {}

    def fake_predict(description, *, deadline_monotonic=None):
        seen["description"] = description
        seen["deadline_monotonic"] = deadline_monotonic
        return [], token_usage.new_accumulator()

    monkeypatch.setattr(
        "services.classification_service.predict_categories", fake_predict
    )
    context = SimpleNamespace(get_remaining_time_in_millis=lambda: 8_000)

    response = LF.predict_category_handler(
        {"body": json.dumps({"description": "Need tutoring"})},
        context,
    )

    assert response["statusCode"] == 200
    assert seen["description"] == "Need tutoring"
    assert seen["deadline_monotonic"] is not None
    assert seen["deadline_monotonic"] > time.monotonic()
