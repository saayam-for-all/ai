"""
Every model busy: the services answer fast with AI_BUSY (#277).

When Groq rate limits every model (or every call times out), a service must
not wait out retry delays or return a generic 502. It returns statusCode 503
with body.code == "AI_BUSY", so the screen can fall back to its manual path.

The real service code runs here. Only the provider clients are faked: the
Groq fake raises the same RateLimitError the SDK raises on a 429. No network
and no API keys.
"""

import json
import time
from types import SimpleNamespace

import httpx
import pytest
from groq import AuthenticationError, RateLimitError

import lambda_function as LF
import services.classification_service as cs
import services.skill_suggestion_service as ss
from utils.model_fallback import DEFAULT_RETRY_AFTER_SECONDS


pytestmark = pytest.mark.contract


def _groq_error(error_type, status, retry_after=None):
    request = httpx.Request("POST", "https://api.groq.com")
    headers = {"retry-after": str(retry_after)} if retry_after is not None else {}
    response = httpx.Response(status, request=request, headers=headers)
    return error_type("Simulated provider error", response=response, body={})


class _FailingGroq:
    """Raw Groq client fake: every completion raises ``error``."""

    def __init__(self, error):
        self.calls = 0
        outer = self

        class _Completions:
            def create(self, **_kwargs):
                outer.calls += 1
                raise error

        self.chat = SimpleNamespace(completions=_Completions())


class _FailingGemini:
    """Raw Gemini client fake: every call raises ``error``."""

    def __init__(self, error):
        def generate_content(**_kwargs):
            raise error

        self.models = SimpleNamespace(generate_content=generate_content)


def _install(monkeypatch, module, groq, gemini):
    """Stub the raw provider clients a service reads.

    `test` reads them through getters (#253), `dev` through module globals.
    Patch whichever this branch has, so the file is the same on both.
    """
    if hasattr(module, "get_groq_client"):
        monkeypatch.setattr(module, "get_groq_client", lambda: groq)
        monkeypatch.setattr(module, "get_gemini_client", lambda: gemini)
    else:
        monkeypatch.setattr(module, "client", groq)
        monkeypatch.setattr(module, "_use_groq", groq is not None)
        monkeypatch.setattr(module, "_gemini_client", gemini)


def _predict(body):
    return LF.predict_category_handler({"body": json.dumps(body)}, None)


def _assert_busy(res, retry_after=DEFAULT_RETRY_AFTER_SECONDS):
    assert res["statusCode"] == 503
    assert res["body"]["code"] == "AI_BUSY"
    assert res["body"]["retryable"] is True
    assert res["body"]["retry_after_seconds"] == retry_after


# --- Predict Category -------------------------------------------------------

def test_predict_category_returns_busy_when_every_model_is_rate_limited(monkeypatch):
    groq = _FailingGroq(_groq_error(RateLimitError, 429))
    _install(monkeypatch, cs, groq, gemini=None)

    started = time.perf_counter()
    res = _predict({"description": "I need help with math"})

    _assert_busy(res)
    assert groq.calls >= 1
    assert time.perf_counter() - started < 1, "busy must not wait"


def test_predict_category_busy_passes_on_the_providers_retry_after(monkeypatch):
    groq = _FailingGroq(_groq_error(RateLimitError, 429, retry_after=13.5))
    _install(monkeypatch, cs, groq, gemini=None)

    _assert_busy(_predict({"description": "I need help with math"}), retry_after=14)


def test_predict_category_busy_when_gemini_is_retired(monkeypatch):
    from google.genai import errors as google_errors

    retired = google_errors.ClientError(404, {"error": {"message": "no longer available"}})
    _install(
        monkeypatch, cs,
        _FailingGroq(_groq_error(RateLimitError, 429)),
        _FailingGemini(retired),
    )

    _assert_busy(_predict({"description": "I need help with math"}))


def test_predict_category_auth_failure_is_not_busy(monkeypatch):
    _install(monkeypatch, cs, _FailingGroq(_groq_error(AuthenticationError, 401)), gemini=None)

    res = _predict({"description": "I need help with math"})

    assert res["statusCode"] == 502
    assert res["body"]["code"] == "CATEGORY_PREDICTION_UNAVAILABLE"


def test_predict_category_busy_does_not_log_the_description(monkeypatch, capsys):
    _install(monkeypatch, cs, _FailingGroq(_groq_error(RateLimitError, 429)), gemini=None)

    _predict({"description": "my landlord at 12 Elm Street"})

    assert "Elm Street" not in capsys.readouterr().out


# --- Volunteer skills (same endpoint, mode "volunteer_skills") -------------

def test_volunteer_skills_returns_busy_when_every_model_is_rate_limited(monkeypatch):
    # The skills service re-raises provider errors as ModelResponseError
    # "from None"; the 429 must still be found underneath.
    groq = _FailingGroq(_groq_error(RateLimitError, 429, retry_after=7))
    _install(monkeypatch, ss, groq, gemini=None)

    res = _predict({"description": "I can tutor math", "mode": "volunteer_skills"})

    _assert_busy(res, retry_after=7)


def test_volunteer_skills_auth_failure_is_not_busy(monkeypatch):
    _install(monkeypatch, ss, _FailingGroq(_groq_error(AuthenticationError, 401)), gemini=None)

    res = _predict({"description": "I can tutor math", "mode": "volunteer_skills"})

    assert res["statusCode"] == 502
    assert res["body"]["code"] == "SKILL_SUGGESTION_UNAVAILABLE"


# --- Generate Answer --------------------------------------------------------

class _FailingChatModel:
    """LangChain chat model fake: invoke raises ``error``."""

    def __init__(self, error):
        self.error = error

    def invoke(self, _messages):
        raise self.error


def _answer(monkeypatch, error):
    import utils.chat_service

    monkeypatch.setattr(
        utils.chat_service, "create_chat_model",
        lambda target, temperature: _FailingChatModel(error),
    )
    body = {"subject": "Broken heater", "description": "My heater stopped working"}
    return LF.generate_answer_handler({"body": json.dumps(body)}, None)


def test_generate_answer_returns_busy_when_every_model_is_rate_limited(monkeypatch):
    res = _answer(monkeypatch, _groq_error(RateLimitError, 429, retry_after=20))

    _assert_busy(res, retry_after=20)


def test_generate_answer_busy_skips_a_provider_with_no_key(monkeypatch):
    import utils.chat_service
    from utils.model_fallback import ModelNotConfiguredError

    def create(target, temperature):
        if target.provider == "gemini":
            raise ModelNotConfiguredError("Gemini API key is not configured")
        return _FailingChatModel(_groq_error(RateLimitError, 429))

    monkeypatch.setattr(utils.chat_service, "create_chat_model", create)
    body = {"subject": "Broken heater", "description": "My heater stopped working"}

    _assert_busy(LF.generate_answer_handler({"body": json.dumps(body)}, None))


def test_generate_answer_auth_failure_is_not_busy(monkeypatch):
    res = _answer(monkeypatch, _groq_error(AuthenticationError, 401))

    assert res["statusCode"] == 502
    assert res["body"]["code"] == "ANSWER_GENERATION_FAILED"


# --- Generate Subject (shared Groq model chain) ----------------------

_SHORT = "My heater stopped working at 12 Elm Street"
_LONG = "My heater stopped working at 12 Elm Street. " * 5


class _FailingGroqClient:
    """Raw Groq client fake: chat.completions.create raises ``error``."""

    def __init__(self, error):
        def create(**_kwargs):
            raise error
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=create))


def _install_subject_llms(monkeypatch, groq_error=None):
    import utils.subject_generator as sg

    groq = _FailingGroqClient(groq_error) if groq_error else None
    monkeypatch.setattr(sg, "get_groq_client", lambda: groq)


def _subject(description):
    return LF.generate_subject_handler({"body": json.dumps({"description": description})}, None)


@pytest.mark.parametrize("description", [_SHORT, _LONG], ids=["short", "long"])
def test_generate_subject_returns_busy_instead_of_the_description(monkeypatch, description):
    _install_subject_llms(
        monkeypatch, groq_error=_groq_error(RateLimitError, 429, retry_after=9)
    )

    res = _subject(description)

    _assert_busy(res, retry_after=9)
    assert "subject" not in res["body"]


def test_generate_subject_non_busy_failure_keeps_the_old_fallback(monkeypatch):
    # Not busy (an auth error), so behaviour is unchanged: the truncated
    # description comes back as before. Making that visible is its own item.
    _install_subject_llms(
        monkeypatch, groq_error=_groq_error(AuthenticationError, 401)
    )

    res = _subject(_SHORT)

    assert res["statusCode"] == 200
    assert res["body"]["subject"] == _SHORT


@pytest.mark.parametrize("description", [_SHORT, _LONG], ids=["short", "long"])
def test_generate_subject_never_logs_the_description(monkeypatch, capsys, description):
    _install_subject_llms(
        monkeypatch, groq_error=_groq_error(AuthenticationError, 401)
    )

    _subject(description)

    assert "Elm Street" not in capsys.readouterr().out


# --- More Organizations (shared 120b then 20b model chain) ---

def _orgs(monkeypatch, providers):
    """Run the real shared model-chain loop with controlled model outcomes."""
    import utils.search_orgs as so
    from utils.model_fallback import ModelNotConfiguredError

    targets = so._get_search_orgs_targets()
    outcomes = {
        targets[index].model: outcome
        for index, (_, outcome) in enumerate(providers)
    }

    def invoke(target, *_args):
        outcome = outcomes[target.model]

        if outcome is None:
            raise ModelNotConfiguredError(
                f"{target.model} is not configured"
            )

        if isinstance(outcome, Exception):
            raise outcome

        return outcome

    monkeypatch.setattr(so, "_invoke_target", invoke)
    monkeypatch.setattr(so, "build_prompt", lambda *_args: object())

    body = {
        "subject": "Food",
        "description": "No groceries this week",
        "location": "Austin, TX",
    }
    return LF.search_orgs_handler(
        {"body": json.dumps(body)},
        None,
    )


def test_more_organizations_returns_busy_and_keeps_the_organizations_list(monkeypatch):
    res = _orgs(monkeypatch, [
        ("120b", _groq_error(RateLimitError, 429, retry_after=11)),
        ("20b", _groq_error(RateLimitError, 429)),
    ])

    _assert_busy(res, retry_after=11)
    # The data team's aggregator reads body.organizations directly.
    assert res["body"]["organizations"] == []


def test_more_organizations_busy_when_second_model_is_not_configured(monkeypatch):
    res = _orgs(monkeypatch, [
        ("120b", _groq_error(RateLimitError, 429)),
        ("20b", None),
    ])

    _assert_busy(res)


def test_more_organizations_a_provider_that_answered_empty_is_not_busy(monkeypatch):
    res = _orgs(monkeypatch, [
        ("120b", _groq_error(RateLimitError, 429)),
        ("20b", {"organizations": []}),
    ])

    assert res["statusCode"] == 502
    assert res["body"]["code"] == "ORG_SEARCH_UNAVAILABLE"


def test_more_organizations_auth_failure_is_not_busy(monkeypatch):
    res = _orgs(monkeypatch, [
        ("120b", _groq_error(RateLimitError, 429)),
        ("20b", _groq_error(AuthenticationError, 401)),
    ])

    assert res["statusCode"] == 502
    assert res["body"]["code"] == "ORG_SEARCH_UNAVAILABLE"
    assert res["body"]["organizations"] == []


def test_busy_org_search_is_still_an_organization_search_error():
    from utils.search_orgs import OrganizationSearchBusy, OrganizationSearchError

    assert issubclass(OrganizationSearchBusy, OrganizationSearchError)


def test_more_organizations_empty_response_then_busy_is_unavailable(monkeypatch):
    from utils.model_fallback import ModelChainBusy

    busy = ModelChainBusy(
        "model is busy",
        retry_after_seconds=30,
    )
    response = _orgs(
        monkeypatch,
        [
            ("120b", {"organizations": []}),
            ("20b", busy),
        ],
    )

    assert response["statusCode"] == 502
    assert response["body"]["code"] == "ORG_SEARCH_UNAVAILABLE"
    assert response["body"]["organizations"] == []


# --- Fall back without waiting: later requests skip busy models -------------

def test_second_request_returns_busy_without_calling_groq_again(monkeypatch):
    groq = _FailingGroq(_groq_error(RateLimitError, 429, retry_after=30))
    _install(monkeypatch, cs, groq, gemini=None)

    _assert_busy(_predict({"description": "I need help with math"}), retry_after=30)
    calls_after_first = groq.calls

    res = _predict({"description": "I need help with a leaking pipe"})

    # Still about 30 s of cooldown left, rounded up.
    _assert_busy(res, retry_after=30)
    assert groq.calls == calls_after_first, "a cooling model must not be called"


def test_generate_answer_skips_a_model_still_in_its_retry_after(monkeypatch):
    import utils.chat_service

    made = []

    def create(target, temperature):
        made.append(target.model)
        return _FailingChatModel(_groq_error(RateLimitError, 429, retry_after=45))

    monkeypatch.setattr(utils.chat_service, "create_chat_model", create)
    body = {"subject": "Broken heater", "description": "My heater stopped working"}
    LF.generate_answer_handler({"body": json.dumps(body)}, None)
    first = list(made)

    res = LF.generate_answer_handler({"body": json.dumps(body)}, None)

    _assert_busy(res, retry_after=45)
    assert made == first, "no model should be built or called on the second request"


# --- Token check: a model that can't fit the request is skipped -------------

def _all_chain_models_short(refills_in=20):
    from utils import model_fallback as mf

    for target in mf._DEFAULT_MODEL_CHAIN:
        mf.record_token_budget((target.provider, target.model), 0, refills_in)


def test_predict_category_is_busy_without_a_call_when_no_model_can_fit(monkeypatch):
    groq = _FailingGroq(_groq_error(RateLimitError, 429))
    _install(monkeypatch, cs, groq, gemini=None)
    _all_chain_models_short()

    res = _predict({"description": "I need help with math"})

    _assert_busy(res, retry_after=20)
    assert groq.calls == 0


def test_volunteer_skills_is_busy_without_a_call_when_no_model_can_fit(monkeypatch):
    groq = _FailingGroq(_groq_error(RateLimitError, 429))
    _install(monkeypatch, ss, groq, gemini=None)
    _all_chain_models_short()

    res = _predict({"description": "I can tutor math", "mode": "volunteer_skills"})

    _assert_busy(res, retry_after=20)
    assert groq.calls == 0


def test_generate_answer_is_busy_without_a_call_when_no_model_can_fit(monkeypatch):
    import utils.chat_service

    made = []
    monkeypatch.setattr(
        utils.chat_service, "create_chat_model",
        lambda target, temperature: made.append(target.model)
        or _FailingChatModel(_groq_error(RateLimitError, 429)),
    )
    _all_chain_models_short()
    body = {"subject": "Broken heater", "description": "My heater stopped working"}

    res = LF.generate_answer_handler({"body": json.dumps(body)}, None)

    _assert_busy(res, retry_after=20)
    assert made == []
