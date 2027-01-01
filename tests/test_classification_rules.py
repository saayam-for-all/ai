"""Rules first for Predict Category (#376): a clear synonym match skips the model."""
import json

import pytest

import lambda_function
from services import classification_service as cs
from services.classification_service import GroqClassificationService
from services.search_categories import Plan, to_help_categories
from utils.predict_category_list import (
    get_direct_children,
    get_top_level_categories,
    help_categories,
)

_top = set(get_top_level_categories())
LEAVES = [c for c in help_categories if c not in _top and not get_direct_children(c)]
NESTED_LEAF = next(c for c in LEAVES if "." in c)
PARENT_OF_LEAF = NESTED_LEAF.rsplit(".", 1)[0]
LEAF = LEAVES[0]
OTHER_LEAF = next(c for c in LEAVES if c != LEAF and not c.startswith(LEAF))
TOP_PARENT = next(c for c in get_top_level_categories() if get_direct_children(c))
ELDERLY_LEAF = next(c for c in LEAVES if c.split(".")[0] == "6")
RESULT_KEYS = {"category_number", "category_name", "confidence", "hierarchy"}


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("the model chain was called")

    monkeypatch.setattr(cs, "run_model_chain", boom)
    monkeypatch.setattr(cs, "is_elderly_context", lambda text: False)
    monkeypatch.setenv("category_rules_enabled", "true")
    monkeypatch.setattr(
        GroqClassificationService,
        "_walk_taxonomy",
        lambda self, description, accumulator: (["from model"], accumulator),
    )


def stub_plan(monkeypatch, categories, scores=None, guessed=False):
    scores = scores or {c: 1.0 for c in categories}
    plan = Plan(categories=list(categories), scores=scores, words=[], guessed=guessed)
    monkeypatch.setattr(cs, "to_help_categories", lambda text: plan)


def run(description="I need help"):
    return GroqClassificationService().predict_categories(description)


def test_clear_match_skips_the_model(monkeypatch):
    stub_plan(monkeypatch, [LEAF])
    results, usage = run()
    assert [r["category_number"] for r in results] == [LEAF]
    assert set(results[0]) == RESULT_KEYS
    assert results[0]["category_name"] == help_categories[LEAF]
    assert 0.0 <= results[0]["confidence"] <= 1.0


def test_usage_keeps_its_shape_with_zero_calls(monkeypatch):
    stub_plan(monkeypatch, [LEAF])
    _, usage = run()
    assert usage["total_calls"] == 0
    assert usage["total_tokens"] == 0
    assert usage["calls"] == []


def test_parent_of_the_top_pick_is_not_a_rival(monkeypatch):
    stub_plan(monkeypatch, [NESTED_LEAF, PARENT_OF_LEAF])
    results, _ = run()
    assert results[0]["category_number"] == NESTED_LEAF


def test_wide_margin_over_a_rival_is_clear(monkeypatch):
    stub_plan(monkeypatch, [LEAF, OTHER_LEAF], {LEAF: 1.0, OTHER_LEAF: 0.5})
    results, _ = run()
    assert results[0]["category_number"] == LEAF


@pytest.mark.parametrize(
    "case",
    ["no_match", "parent", "close_rival", "low_score", "guessed", "general"],
)
def test_unclear_cases_fall_through_to_the_model(monkeypatch, case):
    if case == "no_match":
        stub_plan(monkeypatch, [])
    elif case == "parent":
        stub_plan(monkeypatch, [TOP_PARENT])
    elif case == "close_rival":
        stub_plan(monkeypatch, [LEAF, OTHER_LEAF], {LEAF: 1.0, OTHER_LEAF: 0.9})
    elif case == "low_score":
        stub_plan(monkeypatch, [LEAF], {LEAF: 0.5})
    elif case == "guessed":
        stub_plan(monkeypatch, [LEAF], guessed=True)
    else:
        stub_plan(monkeypatch, ["0.0.0.0.0"])
    results, _ = run()
    assert results == ["from model"]


def test_long_description_falls_through(monkeypatch):
    stub_plan(monkeypatch, [LEAF])
    results, _ = run("word " * 13)
    assert results == ["from model"]


def test_elderly_context_falls_through(monkeypatch):
    stub_plan(monkeypatch, [LEAF])
    monkeypatch.setattr(cs, "is_elderly_context", lambda text: True)
    results, _ = run()
    assert results == ["from model"]


def test_kill_switch_falls_through(monkeypatch):
    stub_plan(monkeypatch, [LEAF])
    monkeypatch.setenv("category_rules_enabled", "false")
    results, _ = run()
    assert results == ["from model"]


@pytest.mark.parametrize("bad", [None, "", "   ", 123, ["food"]])
def test_non_text_or_empty_description_falls_through(monkeypatch, bad):
    stub_plan(monkeypatch, [LEAF])
    results, _ = run(bad)
    assert results == ["from model"]


def test_usage_line_says_where_the_answer_came_from(monkeypatch, capsys):
    stub_plan(monkeypatch, [LEAF])
    run("some text")
    line = next(l for l in capsys.readouterr().out.splitlines() if l.startswith("TOKEN_USAGE"))
    assert json.loads(line[len("TOKEN_USAGE "):])["source"] == "rules"

    stub_plan(monkeypatch, [])
    run("some text")
    line = next(l for l in capsys.readouterr().out.splitlines() if l.startswith("TOKEN_USAGE"))
    assert json.loads(line[len("TOKEN_USAGE "):])["source"] == "model"


def test_usage_line_never_contains_the_description(monkeypatch, capsys):
    stub_plan(monkeypatch, [LEAF])
    run("my very private words")
    assert "private" not in capsys.readouterr().out


def test_handler_response_shape_is_unchanged(monkeypatch):
    stub_plan(monkeypatch, [LEAF])
    response = lambda_function.predict_category_handler({"description": "need help"}, None)
    assert response["statusCode"] == 200
    body = response["body"]
    assert set(body) == {"categories", "token_usage"}
    assert set(body["categories"][0]) == RESULT_KEYS
    assert body["token_usage"]["total_calls"] == 0


def test_plan_guessed_defaults_to_false():
    assert Plan().guessed is False
    plan = to_help_categories("zzzz qqqq")
    assert plan.guessed is False


def test_elderly_category_hit_goes_to_the_model(monkeypatch):
    stub_plan(monkeypatch, [ELDERLY_LEAF])
    results, _ = run()
    assert results == ["from model"]


def test_confidence_is_capped(monkeypatch):
    stub_plan(monkeypatch, [LEAF], {LEAF: 1.0})
    results, _ = run()
    assert results[0]["confidence"] == cs.rules_max_confidence


def test_exact_tie_between_unrelated_leaves_goes_to_the_model(monkeypatch):
    stub_plan(monkeypatch, [LEAF, OTHER_LEAF], {LEAF: 1.0, OTHER_LEAF: 1.0})
    results, _ = run()
    assert results == ["from model"]
@pytest.mark.parametrize("text", [
    "I want to kill myself",
    "my roommate is violent and I am scared",
    "I do not need food, I need a job",
    "I don’t need food",
    "厨房水管漏水" * 4,
])
def test_risky_or_long_text_goes_to_the_model(monkeypatch, text):
    stub_plan(monkeypatch, [LEAF])
    results, _ = run(text)
    assert results == ["from model"]


def test_rules_failure_falls_back_to_the_model(monkeypatch, caplog):
    def broken(text):
        raise ValueError("private detail")

    monkeypatch.setattr(cs, "to_help_categories", broken)
    results, _ = run()
    assert results == ["from model"]
    assert "ValueError" in caplog.text
    assert "private detail" not in caplog.text


def test_nested_parent_goes_to_the_model(monkeypatch):
    parent = next(
        c for c in help_categories
        if "." in c and not c.startswith("6") and get_direct_children(c)
    )
    stub_plan(monkeypatch, [parent])
    results, _ = run()
    assert results == ["from model"]


def test_real_typo_goes_to_the_model():
    service = GroqClassificationService()
    assert service._try_rules("medicine") is not None
    assert to_help_categories("medicne").guessed is True
    assert service._try_rules("medicne") is None