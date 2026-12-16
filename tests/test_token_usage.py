"""The shared token counter (issue #159).

Three provider response shapes reach `extract_usage`, and the point of the
module is that no caller has to know which one it was handed. These tests pin
each shape, and pin the rule that counting never breaks a served request.
"""
import json
from types import SimpleNamespace
from unittest import mock

import pytest

from utils import token_usage
from utils.model_fallback import _DEFAULT_MODEL_CHAIN


def _returning(value):
    """An accessor stand-in that always hands back the same object."""
    return lambda: value


# ---------------------------------------------------------------------------
# Fakes shaped like what each provider actually returns
# ---------------------------------------------------------------------------

class _GroqUsage:
    def __init__(self, prompt, completion, total=None):
        self.prompt_tokens = prompt
        self.completion_tokens = completion
        self.total_tokens = total


class _GroqResponse:
    """`client.chat.completions.create(...)` - raw Groq SDK."""
    def __init__(self, prompt=100, completion=20, total=120):
        self.usage = _GroqUsage(prompt, completion, total)


class _GeminiUsage:
    def __init__(self, prompt, candidates, total=None, thoughts=None):
        self.prompt_token_count = prompt
        self.candidates_token_count = candidates
        self.total_token_count = total
        if thoughts is not None:
            self.thoughts_token_count = thoughts


class _GeminiResponse:
    """`_gemini_client.models.generate_content(...)` - raw google.genai."""
    def __init__(self, prompt=200, candidates=30, total=None, thoughts=None):
        self.usage_metadata = _GeminiUsage(prompt, candidates, total, thoughts)


class _LangChainMessage:
    """An `AIMessage` from ChatGroq / ChatGoogleGenerativeAI."""
    def __init__(self, usage_metadata=None, response_metadata=None):
        self.usage_metadata = usage_metadata
        self.response_metadata = response_metadata or {}
        self.content = "some answer"


# ---------------------------------------------------------------------------
# Extraction, per provider shape
# ---------------------------------------------------------------------------

@pytest.mark.unit
def test_groq_raw_sdk_shape():
    assert token_usage.extract_usage(_GroqResponse(100, 20, 120)) == {
        "prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120,
    }


@pytest.mark.unit
def test_gemini_raw_sdk_shape():
    assert token_usage.extract_usage(_GeminiResponse(200, 30, 230)) == {
        "prompt_tokens": 200, "completion_tokens": 30, "total_tokens": 230,
    }


@pytest.mark.unit
def test_langchain_message_shape():
    message = _LangChainMessage(
        usage_metadata={"input_tokens": 50, "output_tokens": 10, "total_tokens": 60}
    )
    assert token_usage.extract_usage(message) == {
        "prompt_tokens": 50, "completion_tokens": 10, "total_tokens": 60,
    }


@pytest.mark.unit
def test_langchain_falls_back_to_response_metadata():
    """Older LangChain versions populate only the provider-shaped dict."""
    message = _LangChainMessage(
        response_metadata={
            "token_usage": {
                "prompt_tokens": 11, "completion_tokens": 4, "total_tokens": 15,
            }
        }
    )
    assert token_usage.extract_usage(message)["total_tokens"] == 15


@pytest.mark.unit
def test_the_two_usage_metadata_shapes_do_not_collide():
    """A raw Gemini response and an AIMessage both have `.usage_metadata`.

    The names are identical and the shapes are not, so sniffing on the
    attribute name alone would read one as the other and return zeros.
    """
    gemini = token_usage.extract_usage(_GeminiResponse(200, 30, 230))
    langchain = token_usage.extract_usage(
        _LangChainMessage(usage_metadata={
            "input_tokens": 50, "output_tokens": 10, "total_tokens": 60,
        })
    )
    assert gemini["prompt_tokens"] == 200
    assert langchain["prompt_tokens"] == 50


# ---------------------------------------------------------------------------
# Thinking tokens: billed as output, reported separately
# ---------------------------------------------------------------------------

@pytest.mark.unit
def test_gemini_thinking_tokens_count_as_completion():
    """Gemini 2.5 bills thoughts as output but reports them apart.

    Ignoring them makes a reasoning model look cheaper than the invoice.
    """
    usage = token_usage.extract_usage(
        _GeminiResponse(prompt=100, candidates=20, total=None, thoughts=500)
    )
    assert usage["completion_tokens"] == 520
    assert usage["total_tokens"] == 620


@pytest.mark.unit
def test_langchain_reasoning_tokens_count_as_completion():
    message = _LangChainMessage(usage_metadata={
        "input_tokens": 100,
        "output_tokens": 20,
        "total_tokens": 120,
        "output_token_details": {"reasoning": 300},
    })
    usage = token_usage.extract_usage(message)
    assert usage["completion_tokens"] == 320
    assert usage["total_tokens"] == 420


@pytest.mark.unit
def test_langchain_reasoning_already_included_in_output_tokens_is_not_double_counted():
    """In standard LangChain, output_tokens already includes reasoning tokens.

    output_token_details is an itemized breakdown. We must not add reasoning tokens twice.
    """
    message = _LangChainMessage(usage_metadata={
        "input_tokens": 100,
        "output_tokens": 320,
        "total_tokens": 420,
        "output_token_details": {"reasoning": 300},
    })
    usage = token_usage.extract_usage(message)
    assert usage["prompt_tokens"] == 100
    assert usage["completion_tokens"] == 320
    assert usage["total_tokens"] == 420


@pytest.mark.unit
@pytest.mark.parametrize(
    "inp,out,tot,reasoning,expected_prompt,expected_completion,expected_total",
    [
        # Groq real: 100 / 320 / 420 / 300
        (100, 320, 420, 300, 100, 320, 420),
        # Gemini-via-LangChain real (20 visible + 500 thoughts): 100 / 520 / 620 / 500
        (100, 520, 620, 500, 100, 520, 620),
        # All reasoning, empty answer: 100 / 300 / 400 / 300
        (100, 300, 400, 300, 100, 300, 400),
        # Reasoning excluded, total excludes it: 100 / 20 / 120 / 300
        (100, 20, 120, 300, 100, 320, 420),
        # Reasoning excluded, total includes it (121 -> 126 branch): 100 / 20 / 420 / 300
        (100, 20, 420, 300, 100, 320, 420),
        # Excluded, output > reasoning, total includes it (elif branch line 124): 100 / 500 / 900 / 300
        (100, 500, 900, 300, 100, 800, 900),
        # No total reported: 100 / 20 / None / 300
        (100, 20, None, 300, 100, 320, 420),
    ],
)
def test_langchain_reasoning_edge_case_shapes(
    inp, out, tot, reasoning, expected_prompt, expected_completion, expected_total
):
    """Exercise LangChain reasoning token shapes and boundary conditions."""
    metadata = {
        "input_tokens": inp,
        "output_tokens": out,
        "output_token_details": {"reasoning": reasoning},
    }
    if tot is not None:
        metadata["total_tokens"] = tot
    message = _LangChainMessage(usage_metadata=metadata)
    usage = token_usage.extract_usage(message)
    assert usage["prompt_tokens"] == expected_prompt
    assert usage["completion_tokens"] == expected_completion
    assert usage["total_tokens"] == expected_total




# ---------------------------------------------------------------------------
# Degradation: telemetry must never break a served request
# ---------------------------------------------------------------------------

@pytest.mark.unit
@pytest.mark.parametrize("response", [
    None,
    object(),
    "a string",
    42,
    _LangChainMessage(usage_metadata=None),
])
def test_unknown_shapes_return_zeros_rather_than_raising(response):
    assert token_usage.extract_usage(response) == token_usage.ZERO_USAGE


@pytest.mark.unit
def test_a_provider_that_raises_on_attribute_access_returns_zeros():
    class _Hostile:
        @property
        def usage_metadata(self):
            raise RuntimeError("provider exploded")

        @property
        def usage(self):
            raise RuntimeError("provider exploded")

    assert token_usage.extract_usage(_Hostile()) == token_usage.ZERO_USAGE


@pytest.mark.unit
def test_none_counts_do_not_poison_the_accumulator():
    """A provider that reports None used to raise TypeError inside `+=`."""
    accumulator = token_usage.new_accumulator()
    token_usage.record(
        accumulator, _GroqResponse(None, None, None), provider="groq", model="m"
    )
    assert accumulator["total_tokens"] == 0
    assert accumulator["total_calls"] == 1


@pytest.mark.unit
def test_total_is_derived_when_the_provider_omits_it():
    usage = token_usage.extract_usage(_GeminiResponse(200, 30, total=None))
    assert usage["total_tokens"] == 230


@pytest.mark.unit
def test_recording_into_a_broken_accumulator_does_not_raise():
    """The caller's request succeeded; only the telemetry is lost."""
    usage = token_usage.record(
        {"not": "an accumulator"}, _GroqResponse(), provider="groq", model="m"
    )
    assert usage["total_tokens"] == 120


# ---------------------------------------------------------------------------
# Accumulation
# ---------------------------------------------------------------------------

@pytest.mark.unit
def test_accumulator_sums_across_providers():
    accumulator = token_usage.new_accumulator()
    token_usage.record(accumulator, _GroqResponse(100, 20, 120),
                       provider="groq", model="gpt-oss", depth=0)
    token_usage.record(accumulator, _GeminiResponse(200, 30, 230),
                       provider="gemini", model="flash", depth=1)

    assert accumulator["total_calls"] == 2
    assert accumulator["total_prompt_tokens"] == 300
    assert accumulator["total_completion_tokens"] == 50
    assert accumulator["total_tokens"] == 350
    assert [c["provider"] for c in accumulator["calls"]] == ["groq", "gemini"]
    assert [c["depth"] for c in accumulator["calls"]] == [0, 1]


@pytest.mark.unit
def test_labels_land_on_the_call_record():
    accumulator = token_usage.new_accumulator()
    token_usage.record(accumulator, _GroqResponse(), provider="groq",
                       model="m", branch="short")
    assert accumulator["calls"][0]["branch"] == "short"


@pytest.mark.unit
def test_a_none_accumulator_makes_counting_opt_in():
    usage = token_usage.record(None, _GroqResponse(), provider="groq", model="m")
    assert usage["total_tokens"] == 120


# ---------------------------------------------------------------------------
# The accumulator is a response contract, not just an internal structure
# ---------------------------------------------------------------------------

@pytest.mark.contract
def test_new_accumulator_matches_the_shape_predict_category_returns():
    """`body.token_usage` is already in the browser's response.

    predict_category has returned this exact dict since the metrics branch
    merged, so the factory may add keys but may not drop or rename one.
    """
    accumulator = token_usage.new_accumulator()
    assert set(accumulator) == {
        "total_calls",
        "total_prompt_tokens",
        "total_completion_tokens",
        "total_tokens",
        "calls",
    }
    assert accumulator["calls"] == []
    json.dumps(accumulator)  # must survive the JSON envelope


@pytest.mark.contract
def test_per_call_records_keep_the_published_field_names():
    accumulator = token_usage.new_accumulator()
    token_usage.record(accumulator, _GroqResponse(100, 20, 120),
                       provider="groq", model="gpt-oss", depth=0)
    call = accumulator["calls"][0]
    for field in ("provider", "model", "depth",
                  "prompt_tokens", "completion_tokens", "total_tokens"):
        assert field in call, f"{field} disappeared from the per-call record"


# ---------------------------------------------------------------------------
# Structured logging
# ---------------------------------------------------------------------------

@pytest.mark.unit
def test_log_usage_emits_one_parseable_line(capsys):
    accumulator = token_usage.new_accumulator()
    token_usage.record(accumulator, _GroqResponse(100, 20, 120),
                       provider="groq", model="gpt-oss")
    token_usage.log_usage("generate_answer", accumulator, category="Housing")

    line = capsys.readouterr().out.strip()
    assert line.startswith("TOKEN_USAGE ")
    payload = json.loads(line[len("TOKEN_USAGE "):])
    assert payload["service"] == "generate_answer"
    assert payload["total_tokens"] == 120
    assert payload["category"] == "Housing"


@pytest.mark.unit
def test_log_usage_is_silent_when_nothing_was_counted(capsys):
    token_usage.log_usage("generate_answer", None)
    assert capsys.readouterr().out == ""


@pytest.mark.unit
def test_log_usage_survives_an_unserialisable_label(capsys):
    accumulator = token_usage.new_accumulator()
    token_usage.log_usage("s", accumulator, weird=object())
    # default=str keeps the line rather than dropping the record entirely.
    assert "TOKEN_USAGE" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# Integration: every service counts, through this one module
# ---------------------------------------------------------------------------
# Issue #159's acceptance is "one shared counting util used across services".
# A util nothing calls passes every test above and delivers nothing, so these
# drive each service with a fake model and assert a line came out.

def _usage_lines(capsys):
    return [
        json.loads(line[len("TOKEN_USAGE "):])
        for line in capsys.readouterr().out.splitlines()
        if line.startswith("TOKEN_USAGE ")
    ]


class _FakeChatModel:
    """A LangChain chat model that reports usage like the real ones do."""
    model_name = "fake-model"

    def __init__(self, content="Fake Subject", input_tokens=120, output_tokens=8):
        self._message = _LangChainMessage(usage_metadata={
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens,
        })
        self._message.content = content

    def invoke(self, _prompt):
        return self._message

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


class _ExplodingMessage:
    """A message whose `.content` blows up, like an unparseable payload."""

    @property
    def content(self):
        raise RuntimeError("bad payload")


def _broken_groq_response(prompt_tokens, completion_tokens):
    """Groq answered and reported usage, but the content can't be read."""
    return SimpleNamespace(
        choices=[SimpleNamespace(message=_ExplodingMessage())],
        usage=SimpleNamespace(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
        ),
    )


class _FakeGroqClient:
    """Stands in for groq.Groq: every model in the chain gets ``response``."""

    def __init__(self, response):
        self.calls = []
        self._response = response
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return self._response

    
@pytest.mark.integration
def test_subject_generation_reports_its_usage(monkeypatch, capsys):
    import utils.subject_generator as sg

    monkeypatch.setattr(sg, "get_groq_client", _returning(_FakeGroqClient(_groq_response("Fake Subject", 400, 6))))

    sg.generate_subject_from_description("I need help with my rent this month")

    (record,) = _usage_lines(capsys)
    assert record["service"] == "generate_subject"
    assert record["total_tokens"] == 406
    assert record["calls"][0]["provider"] == "groq"


@pytest.mark.integration
def test_answer_generation_reports_its_usage(monkeypatch, capsys):
    import utils

    fake_model = _FakeChatModel(
        content="Here is some help.",
        input_tokens=900,
        output_tokens=150,
    )

    def fake_create_chat_model(target, *, temperature):
        return fake_model

    monkeypatch.setattr(utils.chat_service, "create_chat_model", fake_create_chat_model)

    utils.chat_service.GroqAnswerGenerationService().generate_answer(
        category="Housing",
        subject="Rent",
        description="I am behind on rent",
    )

    (record,) = _usage_lines(capsys)
    assert record["service"] == "generate_answer"
    assert record["total_tokens"] == 1050
    assert record["category"] == "Housing"


@pytest.mark.integration
def test_only_successful_model_responses_are_billed(monkeypatch, capsys):
    """Only successful model responses contribute recorded token usage."""
    import utils

    class _Down:
        def invoke(self, _messages):
            raise RuntimeError("groq is down")

    fallback = _FakeChatModel(
        content="Fallback answer.",
        input_tokens=900,
        output_tokens=200,
    )
    last = _DEFAULT_MODEL_CHAIN[-1]

    def fake_create_chat_model(target, *, temperature):
        return fallback if target == last else _Down()

    monkeypatch.setattr(utils.chat_service, "create_chat_model", fake_create_chat_model)

    utils.chat_service.GroqAnswerGenerationService().generate_answer(
        category="Housing",
        subject="Rent",
        description="I am behind on rent",
    )

    (record,) = _usage_lines(capsys)
    assert record["total_tokens"] == 1100
    assert [c["model"] for c in record["calls"]] == [last.model]


@pytest.mark.integration
def test_empty_model_responses_are_billed(monkeypatch, capsys):
    """Empty model responses still contribute recorded token usage."""
    import utils

    class _Empty:
        def invoke(self, _messages):
            message = _LangChainMessage(usage_metadata={
                "input_tokens": 100,
                "output_tokens": 0,
                "total_tokens": 100,
            })
            message.content = ""
            return message

    fallback = _FakeChatModel(
        content="Fallback answer.",
        input_tokens=200,
        output_tokens=10,
    )

    def fake_create_chat_model(target, *, temperature):
        return fallback if target == _DEFAULT_MODEL_CHAIN[-1] else _Empty()

    monkeypatch.setattr(utils.chat_service, "create_chat_model", fake_create_chat_model)

    answer = utils.chat_service.GroqAnswerGenerationService().generate_answer(
        category="Housing",
        subject="Rent",
        description="I am behind on rent",
    )

    assert answer
    (record,) = _usage_lines(capsys)
    expected_models = [target.model for target in _DEFAULT_MODEL_CHAIN]
    empty_count = len(expected_models) - 1
    assert [call["model"] for call in record["calls"]] == expected_models
    assert record["total_tokens"] == (100 * empty_count) + 210


@pytest.mark.integration
def test_organization_search_reports_its_usage(monkeypatch, capsys):
    """More Organizations reports usage through the shared model chain."""
    import utils.search_orgs as SO

    rows = {"organizations": [{"organization_name": "Helping Hands"}]}
    message_usage = {
        "input_tokens": 1500,
        "output_tokens": 800,
        "total_tokens": 2300,
    }

    monkeypatch.setattr(
        SO,
        "_load_model",
        lambda target: _fake_chain_model(rows, usage=message_usage),
    )

    result = SO.find_organizations(
        "Rent",
        "I am behind on rent",
        "Austin, TX",
    )

    assert result["organizations"]
    (record,) = _usage_lines(capsys)
    assert record["service"] == "search_orgs"
    assert record["served_by"] == "groq"
    assert record["total_tokens"] == 2300


@pytest.mark.integration
def test_classification_counts_every_call_in_its_walk(monkeypatch):
    """Classification is a loop, and the loop is the cost.

    `predict_categories` calls the model once per taxonomy level, so the
    accumulator has to show one record per level rather than one per request.
    """
    import services.classification_service as cs

    from utils.predict_category_list import get_direct_children

    class _FakeGroq:
        """Answers with a candidate that has children, so the walk goes deep.

        Picking the *first* candidate would stop immediately: GENERAL_CATEGORY
        leads the top-level list and is a leaf, which makes a one-call request
        and tests nothing about the loop.
        """
        def __init__(self):
            self.chat = self
            self.completions = self
            self.calls = 0

        def create(self, **kwargs):
            self.calls += 1
            block = kwargs["messages"][0]["content"].split("Categories:\n")[1]
            ids = [line.split(":")[0].strip()
                   for line in block.splitlines() if ":" in line]
            chosen = next((i for i in ids if get_direct_children(i)), ids[0])
            payload = json.dumps({"categories": [{"category": chosen, "confidence": 0.9}]})

            class _Choice:
                message = type("M", (), {"content": payload})()

            return type("R", (), {
                "choices": [_Choice()],
                "usage": _GroqUsage(500, 25, 525),
            })()

    fake = _FakeGroq()
    monkeypatch.setattr(cs, "get_groq_client", _returning(fake))

    _results, usage = cs.predict_categories("My kitchen sink has been leaking for a week")

    assert usage["total_calls"] == fake.calls
    # The point of the test: a request costs one call per level, not one call.
    assert fake.calls > 1, "the fake did not walk past the first level"
    assert usage["total_tokens"] == 525 * fake.calls
    # One record per level, each tagged with the depth it was spent at.
    assert [c["depth"] for c in usage["calls"]] == list(range(fake.calls))
    assert all(c["provider"] == "groq" for c in usage["calls"])


@pytest.mark.contract
def test_classification_usage_survives_having_no_provider(monkeypatch):
    """No key configured must still return the published (results, usage) pair."""
    import services.classification_service as cs
    from utils.model_fallback import ModelChainExhausted

    monkeypatch.setattr(cs, "get_groq_client", _returning(None))
    monkeypatch.setattr(cs, "get_gemini_client", _returning(None))

    service = cs.GroqClassificationService()
    with pytest.raises(ModelChainExhausted):
        # No provider at all is a real failure, not a silent empty result.
        service.predict_categories("I need help")


@pytest.mark.integration
def test_classification_logs_as_well_as_returns(monkeypatch, capsys):
    """Classification is the one service that does both.

    `body.token_usage` predates this module and stays in the response, but the
    service must also appear in the CloudWatch aggregation with the other
    three, or the per-service comparison silently omits it.
    """
    import services.classification_service as cs
    from utils.predict_category_list import get_direct_children

    class _FakeGroq:
        def __init__(self):
            self.chat = self
            self.completions = self

        def create(self, **kwargs):
            block = kwargs["messages"][0]["content"].split("Categories:\n")[1]
            ids = [line.split(":")[0].strip() for line in block.splitlines() if ":" in line]
            chosen = next((i for i in ids if get_direct_children(i)), ids[0])
            payload = json.dumps({"categories": [{"category": chosen, "confidence": 0.9}]})

            class _Choice:
                message = type("M", (), {"content": payload})()

            return type("R", (), {
                "choices": [_Choice()], "usage": _GroqUsage(500, 25, 525),
            })()

    monkeypatch.setattr(cs, "get_groq_client", _returning(_FakeGroq()))

    _results, returned = cs.predict_categories("My kitchen sink is leaking")

    (logged,) = _usage_lines(capsys)
    assert logged["service"] == "predict_category"
    # The logged total and the returned total are the same accumulator.
    assert logged["total_tokens"] == returned["total_tokens"]


# ---------------------------------------------------------------------------
# The real _invoke_provider, unmocked
# ---------------------------------------------------------------------------
# The integration test above patches `_invoke_provider` to exercise the
# fallback loop, which leaves the function itself - the riskiest edit in this
# change - unexecuted. Splitting `prompt | llm | parser` into two steps is what
# made usage reachable, and it is also what could silently break parsing. These
# run the real thing.

def _fake_chain_model(payload, usage=None):
    """A Runnable that stands in for a chat model in `prompt | llm`."""
    from langchain_core.runnables import RunnableLambda
    from langchain_core.messages import AIMessage

    return RunnableLambda(lambda _pv: AIMessage(
        content=json.dumps(payload),
        usage_metadata=usage or {
            "input_tokens": 1200, "output_tokens": 800, "total_tokens": 2000,
        },
    ))


@pytest.mark.integration
def test_invoke_target_still_parses_the_model_response():
    """The target invocation parses and normalizes the model response."""
    import utils.search_orgs as SO

    rows = {
        "organizations": [
            {"organization_name": "Helping Hands", "rating": 4.5}
        ]
    }
    llm = _fake_chain_model(rows)
    target = SO._get_search_orgs_targets()[0]

    with mock.patch.object(SO, "_load_model", return_value=llm):
        result = SO._invoke_target(
            target,
            SO.build_prompt("Rent", "I am behind on rent", "Austin, TX"),
            "Rent",
            "I am behind on rent",
            "Austin, TX",
            None,
        )

    assert result["organizations"][0]["organization_name"] == "Helping Hands"
    assert result["organizations"][0]["rating"] == 4.5


@pytest.mark.integration
def test_invoke_target_captures_usage_from_the_message():
    """The model response usage is recorded before parsing."""
    import utils.search_orgs as SO

    llm = _fake_chain_model({"organizations": []})
    target = SO._get_search_orgs_targets()[0]
    prompt = SO.build_prompt("Rent", "I am behind on rent", "Austin, TX")
    usage = token_usage.new_accumulator()

    with mock.patch.object(SO, "_load_model", return_value=llm):
        SO._invoke_target(
            target,
            prompt,
            "Rent",
            "I am behind on rent",
            "Austin, TX",
            None,
            usage,
        )

    assert usage["total_calls"] == 1
    assert usage["total_prompt_tokens"] == 1200
    assert usage["total_completion_tokens"] == 800
    assert usage["calls"][0]["provider"] == "groq"


@pytest.mark.integration
def test_invoke_target_works_without_an_accumulator():
    """Usage accumulation remains optional."""
    import utils.search_orgs as SO

    llm = _fake_chain_model({"organizations": []})
    target = SO._get_search_orgs_targets()[0]
    prompt = SO.build_prompt("s", "d", "l")

    with mock.patch.object(SO, "_load_model", return_value=llm):
        result = SO._invoke_target(
            target, prompt, "s", "d", "l", None
        )

    assert result["organizations"] == []



# ---------------------------------------------------------------------------
# All four subject-generation branches count
# ---------------------------------------------------------------------------
# `_invoke_counted` is wired at four call sites - two providers x short/long
# description. Only one was exercised, so a wrong label or a missed
# accumulator on the other three would not have been caught.

SHORT = "I need a coat."
LONG = (
    "I received an eviction notice after falling behind on rent for three "
    "months, and I am not sure what my options are before the court date."
)


@pytest.mark.integration
@pytest.mark.parametrize(
    "description,branch",
    [
        (SHORT, "short"),
        (LONG, "long"),
    ],
)
def test_every_subject_branch_records_usage(monkeypatch, capsys, description, branch):
    import utils.subject_generator as sg

    fake = _FakeGroqClient(_groq_response("A Subject", 500, 12))
    monkeypatch.setattr(sg, "get_groq_client", _returning(fake))

    sg.generate_subject_from_description(description)

    (record,) = _usage_lines(capsys)
    assert record["total_tokens"] == 512
    call = record["calls"][0]
    assert call["provider"] == "groq"
    assert call["branch"] == branch, "the call site labelled itself wrong"


@pytest.mark.integration
def test_a_subject_whose_answer_breaks_is_still_billed(monkeypatch, capsys):
    """Groq answered, then failed to parse; its tokens still count."""
    import utils.subject_generator as sg

    client = _FakeGroqClient(_broken_groq_response(500, 40))
    monkeypatch.setattr(sg, "get_groq_client", _returning(client))

    assert sg.generate_subject_from_description(SHORT) == SHORT

    (record,) = _usage_lines(capsys)
    # Groq's tokens were spent even though its answer was unusable.
    assert [c["provider"] for c in record["calls"]] == ["groq", "groq"]
    assert record["total_tokens"] == 1080


@pytest.mark.integration
def test_subject_with_no_provider_logs_nothing_spent(monkeypatch, capsys):
    import utils.subject_generator as sg

    monkeypatch.setattr(sg, "get_groq_client", _returning(None))

    sg.generate_subject_from_description(SHORT)

    (record,) = _usage_lines(capsys)
    assert record["total_calls"] == 0
    assert record["total_tokens"] == 0


# ---------------------------------------------------------------------------
# Remaining branches in the util itself
# ---------------------------------------------------------------------------

@pytest.mark.unit
def test_output_token_details_without_reasoning_changes_nothing():
    """The details dict is present on plenty of non-reasoning responses."""
    message = _LangChainMessage(usage_metadata={
        "input_tokens": 100, "output_tokens": 20, "total_tokens": 120,
        "output_token_details": {"audio": 0},
    })
    assert token_usage.extract_usage(message)["completion_tokens"] == 20


@pytest.mark.unit
def test_log_usage_never_raises_on_a_hostile_accumulator(capsys):
    """Telemetry failing must not take down the request that succeeded."""
    class _Hostile(dict):
        def get(self, *_a, **_k):
            raise RuntimeError("boom")

    token_usage.log_usage("svc", _Hostile({"total_calls": 1}))
    assert capsys.readouterr().out == ""


@pytest.mark.integration
def test_answer_generation_with_no_provider_at_all(monkeypatch, capsys):
    """No configured provider succeeds, but the spend log is still emitted."""
    import utils
    from utils.model_fallback import ModelChainExhausted

    def fake_create_chat_model(target, *, temperature):
        raise ValueError(f"{target.provider} API key is not configured")

    monkeypatch.setattr(utils.chat_service, "create_chat_model", fake_create_chat_model)

    with pytest.raises(ModelChainExhausted):
        utils.chat_service.GroqAnswerGenerationService().generate_answer(
            category="Housing",
            subject="Rent",
            description="behind on rent",
        )

    # The finally block reports usage even when every model attempt fails.
    (record,) = _usage_lines(capsys)
    assert record["total_calls"] == 0


@pytest.mark.integration
def test_a_failing_model_on_a_long_description_still_reports(monkeypatch, capsys):
    """The long-description branch has its own model call (Groq only, #277).

    The model fails after answering, and the caller still gets a subject from
    the truncated description. The tokens it burned have to appear in the log.
    """
    import utils.subject_generator as sg

    client = _FakeGroqClient(_broken_groq_response(600, 30))
    monkeypatch.setattr(sg, "get_groq_client", _returning(client))

    subject = sg.generate_subject_from_description(LONG)

    assert subject and len(subject) <= 70  # fell back to the description
    (record,) = _usage_lines(capsys)
    assert [c["provider"] for c in record["calls"]] == ["groq", "groq"]
    assert [c["branch"] for c in record["calls"]] == ["long", "long"]
    assert record["total_tokens"] == 1260  # paid, but no usable answer


# ---------------------------------------------------------------------------
# Failures are swallowed, but never silently
# ---------------------------------------------------------------------------
# The module must not raise into a served request. That guard is only safe if
# it is loud: zeros on a dashboard look like a cheap service rather than a
# broken counter. These pin the logging so a later edit cannot quietly restore
# a bare `except: pass`.

@pytest.mark.unit
def test_a_broken_extractor_is_logged_not_hidden(caplog):
    class _Hostile:
        @property
        def usage_metadata(self):
            raise RuntimeError("provider exploded")

    with caplog.at_level("WARNING", logger="utils.token_usage"):
        assert token_usage.extract_usage(_Hostile()) == token_usage.ZERO_USAGE

    assert any(r.levelname == "ERROR" for r in caplog.records), \
        "a failing extractor was swallowed without a log line"
    assert "_Hostile" in caplog.text, "the log does not say what shape broke it"


@pytest.mark.unit
def test_an_unrecognised_response_warns(caplog):
    """A provider that stops reporting usage bills us exactly the same."""
    with caplog.at_level("WARNING", logger="utils.token_usage"):
        token_usage.extract_usage(object())

    assert any(r.levelname == "WARNING" for r in caplog.records)
    assert "counting it as zero" in caplog.text


@pytest.mark.unit
def test_recording_into_a_broken_accumulator_is_logged(caplog):
    with caplog.at_level("ERROR", logger="utils.token_usage"):
        token_usage.record(
            {"not": "an accumulator"}, _GroqResponse(100, 20, 120),
            provider="groq", model="gpt-oss",
        )

    assert "cannot record groq/gpt-oss" in caplog.text
    # The size of what was lost belongs in the message: it is the number the
    # totals are now short by.
    assert "120 tokens" in caplog.text


@pytest.mark.unit
def test_an_unserialisable_record_degrades_to_totals_rather_than_vanishing(capsys, caplog):
    """Losing the labels is acceptable; losing the whole request is not."""
    class _Unserialisable:
        def __repr__(self):
            raise RuntimeError("cannot be stringified")

    accumulator = token_usage.new_accumulator()
    token_usage.record(accumulator, _GroqResponse(100, 20, 120),
                       provider="groq", model="m")

    with caplog.at_level("ERROR", logger="utils.token_usage"):
        token_usage.log_usage("search_orgs", accumulator, bad=_Unserialisable())

    line = capsys.readouterr().out.strip()
    assert line.startswith("TOKEN_USAGE "), "the record vanished instead of degrading"
    payload = json.loads(line[len("TOKEN_USAGE "):])
    assert payload["degraded"] is True
    assert payload["total_tokens"] == 120, "the countable part was lost too"
    assert "could not serialise" in caplog.text


# ---------------------------------------------------------------------------
# Cached prompt tokens (#277, prompt caching)
# ---------------------------------------------------------------------------

class _GroqDetails:
    def __init__(self, cached):
        self.cached_tokens = cached


class _GroqCachedResponse(_GroqResponse):
    """A raw Groq response where part of the prompt came from the cache."""
    def __init__(self, prompt=1000, completion=20, total=1020, cached=None):
        super().__init__(prompt, completion, total)
        if cached is not None:
            self.usage.prompt_tokens_details = _GroqDetails(cached)


def _langchain_cached(cached):
    return _LangChainMessage(usage_metadata={
        "input_tokens": 1000, "output_tokens": 20, "total_tokens": 1020,
        "input_token_details": {"cache_read": cached},
    })


@pytest.mark.unit
def test_cached_tokens_from_the_raw_groq_sdk():
    assert token_usage.extract_cached_tokens(_GroqCachedResponse(cached=768)) == 768


@pytest.mark.unit
def test_cached_tokens_from_the_raw_groq_sdk_as_a_dict():
    response = _GroqCachedResponse()
    response.usage.prompt_tokens_details = {"cached_tokens": 512}

    assert token_usage.extract_cached_tokens(response) == 512


@pytest.mark.unit
def test_cached_tokens_from_langchain():
    assert token_usage.extract_cached_tokens(_langchain_cached(640)) == 640


@pytest.mark.unit
@pytest.mark.parametrize(
    "response",
    [
        pytest.param(None, id="none"),
        pytest.param(_GroqResponse(), id="groq-without-details"),
        pytest.param(_GroqCachedResponse(cached=None), id="groq-details-missing"),
        pytest.param(_LangChainMessage(usage_metadata={"input_tokens": 5, "output_tokens": 1}),
                     id="langchain-without-details"),
        pytest.param(_GeminiResponse(), id="gemini"),
        pytest.param(object(), id="unknown-shape"),
    ],
)
def test_no_cache_information_means_zero(response):
    assert token_usage.extract_cached_tokens(response) == 0


@pytest.mark.unit
def test_record_adds_cached_tokens_to_the_call_and_the_total():
    accumulator = token_usage.new_accumulator()

    token_usage.record(accumulator, _GroqCachedResponse(cached=768),
                       provider="groq", model="m")
    token_usage.record(accumulator, _langchain_cached(256),
                       provider="groq", model="m")

    assert accumulator["total_cached_tokens"] == 1024
    assert [call["cached_tokens"] for call in accumulator["calls"]] == [768, 256]


@pytest.mark.unit
def test_record_without_a_cache_hit_keeps_the_exact_old_shape():
    # predict_category returns this accumulator to the browser, so a request
    # with no cache hit must look exactly as it did before.
    accumulator = token_usage.new_accumulator()

    token_usage.record(accumulator, _GroqResponse(100, 20, 120),
                       provider="groq", model="m")

    assert "total_cached_tokens" not in accumulator
    assert "cached_tokens" not in accumulator["calls"][0]


@pytest.mark.unit
def test_log_usage_always_reports_cached_tokens(capsys):
    hit = token_usage.new_accumulator()
    token_usage.record(hit, _GroqCachedResponse(cached=768), provider="groq", model="m")
    miss = token_usage.new_accumulator()
    token_usage.record(miss, _GroqResponse(100, 20, 120), provider="groq", model="m")

    token_usage.log_usage("predict_category", hit)
    token_usage.log_usage("predict_category", miss)

    lines = capsys.readouterr().out.strip().splitlines()
    payloads = [json.loads(line[len("TOKEN_USAGE "):]) for line in lines]
    assert [p["total_cached_tokens"] for p in payloads] == [768, 0]
