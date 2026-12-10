"""
Unit tests for the Generate Subject service.

These tests mock the LLM entirely. They make NO network calls and do NOT touch
AWS SSM or any external model: the service asks utils.client for its models at
the point of use, and the tests replace those accessors in the module namespace.
"""

from types import SimpleNamespace

import pytest

# Subject generation from a request description.
pytestmark = pytest.mark.unit
import utils.subject_generator as sg


def _returning(value):
    """An accessor stand-in that always hands back the same object."""
    return lambda: value


def _groq_response(content, prompt_tokens=120, completion_tokens=8):
    """A raw Groq ChatCompletion: .choices[0].message.content and .usage."""
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
        ),
    )


class _FakeGroqClient:
    """Stands in for groq.Groq: records .chat.completions.create(**kwargs)."""

    def __init__(self, response=None, error=None):
        self.calls = []
        self._response = response
        self._error = error
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return self._response



def _use_fake(monkeypatch, content):
    monkeypatch.setattr(sg, "get_groq_client", _returning(_FakeGroqClient(_groq_response(content))))


# ---------- _clean_subject ----------

def test_clean_subject_strips_leading_label():
    assert sg._clean_subject("Subject: Roommate Wanted") == "Roommate Wanted"
    assert sg._clean_subject("Title - Toothache Relief") == "Toothache Relief"


def test_clean_subject_strips_surrounding_quotes():
    assert sg._clean_subject('"Ear Congestion and Ringing"') == "Ear Congestion and Ringing"
    assert sg._clean_subject("'General Checkup'") == "General Checkup"


def test_clean_subject_strips_label_and_quotes_together():
    assert sg._clean_subject('Subject: "Heart Concern"') == "Heart Concern"


def test_clean_subject_empty_falls_back():
    assert sg._clean_subject("") == "General Inquiry"
    assert sg._clean_subject("   ") == "General Inquiry"


# ---------- _truncate_with_word_boundary ----------

def test_truncate_enforces_max_length():
    out = sg._truncate_with_word_boundary("word " * 40, 70)
    assert len(out) <= 70


# ---------- generate_subject_from_description ----------

def test_generate_cleans_label_and_quotes(monkeypatch):
    _use_fake(monkeypatch, 'Subject: "Single Male Roommate for Rent"')
    result = sg.generate_subject_from_description("Looking for a roommate to share a room for rent.")
    assert result == "Single Male Roommate for Rent"


def test_generate_enforces_max_length(monkeypatch):
    _use_fake(monkeypatch, "This is an excessively long subject line " * 5)
    result = sg.generate_subject_from_description("Some description text here.", max_length=70)
    assert len(result) <= 70


def test_generate_empty_description_returns_fallback():
    assert sg.generate_subject_from_description("") == "General Inquiry"
    assert sg.generate_subject_from_description("   ") == "General Inquiry"


def test_generate_falls_back_to_description_when_no_llm(monkeypatch):
    monkeypatch.setattr(sg, "get_groq_client", _returning(None))
    desc = "I need help finding a food bank near me this week."
    result = sg.generate_subject_from_description(desc)
    assert result  # non-empty
    assert len(result) <= 70


def test_generate_never_asks_gemini_even_with_a_key(monkeypatch):
    """#277: Generate Subject is Groq only until it moves onto the shared chain."""
    import utils.client as client

    monkeypatch.setattr(sg, "get_groq_client", _returning(None))
    monkeypatch.setattr(
        client, "get_gemini_llm",
        lambda: pytest.fail("Generate Subject must not call Gemini"),
    )
    assert not hasattr(sg, "get_gemini_llm")
    desc = "I need help finding a food bank near me this week."
    assert sg.generate_subject_from_description(desc) == desc


# ---------- prompt guard ----------
# The tuned prompt lives on the deployed generate-subject branch. dev previously
# carried an older, generic version, so a merge in the wrong direction would
# silently undo the tuning while every other test still passed. These assertions
# fail loudly if that happens.

def _capture_prompt(monkeypatch, description="I need help with math"):
    client = _FakeGroqClient(_groq_response("Recorded"))
    monkeypatch.setattr(sg, "get_groq_client", _returning(client))
    sg.generate_subject_from_description(description)
    assert client.calls, "service did not call the model"
    (message,) = client.calls[0]["messages"]
    assert message["role"] == "user"
    assert message["content"], "service did not build a prompt"
    return message["content"]


def test_prompt_keeps_concern_framing_rule(monkeypatch):
    # A subject must read as the person's own concern, not as a diagnosis.
    prompt = _capture_prompt(monkeypatch)
    assert "Heart Concern" in prompt
    assert "diagnosis" in prompt.lower()


def test_prompt_keeps_no_status_word_rule(monkeypatch):
    # Guards against subjects like "Knee Injury Physiotherapy Needed".
    prompt = _capture_prompt(monkeypatch)
    for word in ("Needed", "Required", "Seeking"):
        assert word in prompt, f"status word rule lost the {word!r} example"


def test_prompt_forbids_subject_label_in_output(monkeypatch):
    # The model must not prepend "Subject:"; _clean_subject is the safety net.
    prompt = _capture_prompt(monkeypatch)
    assert "Output ONLY the subject text" in prompt


def test_prompt_includes_the_description(monkeypatch):
    prompt = _capture_prompt(monkeypatch, "my roommate moved out suddenly")
    assert "my roommate moved out suddenly" in prompt

def test_subject_sends_the_same_model_settings(monkeypatch):
    client = _FakeGroqClient(_groq_response("Rent Help"))
    monkeypatch.setattr(sg, "get_groq_client", _returning(client))
    sg.generate_subject_from_description("I need help paying rent this month")
    (call,) = client.calls
    assert call["model"] == "openai/gpt-oss-20b"
    assert call["temperature"] == 0.3
    assert call["reasoning_effort"] == "low"