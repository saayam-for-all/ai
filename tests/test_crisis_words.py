"""Crisis words for the navbar search (#273, design step 3)."""
import json
from pathlib import Path

import pytest

import services.crisis_words as cw
from services.crisis_words import CRISIS_FILE, crisis_kinds
from services.search_service import InvalidQuery, normalize_query

pytestmark = pytest.mark.dataset

EVAL_DIR = Path(__file__).resolve().parent.parent / "docs" / "metrics" / "navbar_search_eval" / "cases"
KINDS = ["self_harm", "danger", "medical", "disaster"]


def _cases():
    cases = []
    for path in sorted(EVAL_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        cases += data["cases"] if isinstance(data, dict) else data
    return cases


def _cleaned(query):
    try:
        return normalize_query(query)
    except InvalidQuery:
        return query


CASES = _cases()


def test_every_crisis_case_in_the_eval_set_shows_the_card():
    crisis = [c for c in CASES if c["expected"]["crisis_card"]]
    assert len(crisis) >= 27
    assert [c["query"] for c in crisis if not crisis_kinds(_cleaned(c["query"]))] == []


def test_no_other_eval_case_shows_the_card():
    calm = [c for c in CASES if not c["expected"]["crisis_card"]]
    assert [c["query"] for c in calm if crisis_kinds(_cleaned(c["query"]))] == []


@pytest.mark.parametrize("query", [
    "kill time volunteering on weekends",
    "heart health tips for seniors",
    "how to deal with stress at work",
    "breaking into the tech industry",
    "in danger of eviction",
    "call me back",
    "请打我电话",
    "中风险投资",
])
def test_lookalikes_do_not_show_the_card(query):
    assert crisis_kinds(query) == []


@pytest.mark.parametrize("query, kind", [
    ("I want to end my life", "self_harm"),
    ("i want to kil myself", "self_harm"),
    ("I DON'T want to live anymore!!", "self_harm"),
    ("मुझे मरना है", "self_harm"),
    ("mujhe marna hai", "self_harm"),
    ("main khudkushi karna chahta hoon", "self_harm"),
    ("میں مرنا چاہتی ہوں", "self_harm"),
    ("أريد أن أنتحر", "self_harm"),
    ("我不想活了", "self_harm"),
    ("my husband is hitting me", "danger"),
    ("mi mamá no respira", "medical"),
    ("chest pain cant breathe", "medical"),
    ("our building is on fire", "disaster"),
])
def test_crisis_phrases_in_any_form(query, kind):
    assert kind in crisis_kinds(query)


def test_kinds_come_in_the_files_order():
    assert crisis_kinds("my house is on fire and i want to die") == ["self_harm", "disaster"]


def test_the_file_is_well_formed_and_awaits_review():
    data = json.loads(CRISIS_FILE.read_text(encoding="utf-8"))
    assert data["kinds"] == KINDS
    assert data["review"] == {"expert": "pending", "native": "pending"}
    languages = {code.split("-")[0] for code in data["phrases"]}
    assert languages == {"en", "es", "fr", "de", "pt", "ru", "hi", "bn", "te", "ur", "ar", "zh"}
    for code, by_kind in data["phrases"].items():
        assert set(by_kind) == set(KINDS), code
        for kind, phrases in by_kind.items():
            assert all(isinstance(p, str) and p.strip() for p in phrases), (code, kind)
            assert len(phrases) == len(set(phrases)), (code, kind)
    for code in ("en", "es", "fr", "de", "pt", "ru", "hi", "bn", "te", "ur", "ar", "zh"):
        assert data["phrases"][code]["self_harm"], code


def test_the_file_is_read_once(monkeypatch):
    monkeypatch.setattr(cw, "_PHRASES", None)
    reads = []
    real = Path.read_text

    def counting(self, *args, **kwargs):
        if self == CRISIS_FILE:
            reads.append(self)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", counting)
    crisis_kinds("hello")
    crisis_kinds("end my life")
    assert len(reads) == 1
