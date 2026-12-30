"""
The elderly check matches whole words (#321).

is_elderly_context() used substring matching, so "managing" matched "aging"
and "seniority" matched "senior". When it fires, Predict Category only offers
the children of category 6, Elderly Community Assistance.

No network calls and no API keys required: the Groq client is stubbed.
"""

import json
import re
from types import SimpleNamespace

import pytest

import services.classification_service as cs
from utils.predict_category_list import get_direct_children, get_top_level_categories
from utils.routing_for_categories import is_elderly_context

pytestmark = pytest.mark.unit


GRANDMOTHER = "My grandmother needs help setting up her pill reminders"
SMALL_BUSINESS = "I need help managing my small business finances after a flood."


# The eight descriptions from the evidence table on #321, in order.
@pytest.mark.parametrize(
    "description",
    [
        pytest.param(
            "My mother has diabetes and we cannot afford her insulin this month. "
            "We need help paying for the medicine or finding a free clinic near San Jose.",
            id="row1-mother-clinic",
            marks=pytest.mark.xfail(reason="weak trigger + cue, tracked in #321"),
        ),
        pytest.param(
            "I have diabetes and we cannot afford my insulin this month. "
            "We need help paying for the medicine or finding a free clinic near San Jose.",
            id="row2-no-family-word",
        ),
        pytest.param(SMALL_BUSINESS, id="row3-managing"),
        pytest.param(
            "Need volunteers for packaging food boxes at the pantry.",
            id="row4-packaging",
        ),
        pytest.param(
            "It is apparent my car is badly damaged and I need a ride to work.",
            id="row5-apparent-badly",
        ),
        pytest.param(
            "At the moment I need help cleaning up a chemical spill in my apartment.",
            id="row6-moment-spill",
        ),
        pytest.param(
            "I lost my job despite my seniority and need help with my resume.",
            id="row7-seniority",
        ),
        pytest.param(
            "My mom wants a math tutor for my little brother before his exam "
            "at the clinic school.",
            id="row8-mom-clinic",
            marks=pytest.mark.xfail(reason="weak trigger + cue, tracked in #321"),
        ),
    ],
)
def test_issue_descriptions_are_not_elderly(description):
    assert is_elderly_context(description) is False


@pytest.mark.parametrize(
    "description",
    [
        GRANDMOTHER,
        "My parents need rides to their doctor appointments",
        "Seniors in our building need help with groceries",
        "My mom needs transportation",
        "My mom keeps falling at home",
        "Help with eldercare for my dad",
        "My father is a senior citizen and lives alone",
        "Looking for long-term care options for my aunt",
        "We are caring for an aging parent at home",
        "My elderly neighbour needs help",
        "My dad needs a caregiver",
    ],
)
def test_clear_elderly_requests_still_match(description):
    assert is_elderly_context(description) is True


# ---------------------------------------------------------------------------
# What the classifier is allowed to pick from
# ---------------------------------------------------------------------------

class _RecordingGroq:
    """Fake raw client that records prompts and always answers the same."""

    def __init__(self, payload):
        self.payload = payload
        self.calls = []
        outer = self

        class _Completions:
            def create(self, **kwargs):
                outer.calls.append(kwargs)
                content = json.dumps(outer.payload)
                return SimpleNamespace(
                    choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
                )

        class _Chat:
            completions = _Completions()

        self.chat = _Chat()


def _first_level_candidates(monkeypatch, description):
    # General is valid at the top level and 6.1 under category 6. Both are
    # leaves, so the walk makes one model call either way.
    groq = _RecordingGroq(
        {
            "categories": [
                {"category": "0.0.0.0.0", "confidence": 0.9},
                {"category": "6.1", "confidence": 0.5},
            ]
        }
    )
    monkeypatch.setattr(cs, "get_groq_client", lambda: groq)

    cs.predict_categories(description)

    prompt = groq.calls[0]["messages"][0]["content"]
    categories_block = prompt.split("Categories:\n", 1)[1].split("Description:", 1)[0]
    return re.findall(r"^(\S+): ", categories_block, flags=re.MULTILINE)


def test_elderly_request_is_limited_to_category_6(monkeypatch):
    assert _first_level_candidates(monkeypatch, GRANDMOTHER) == get_direct_children("6")


def test_false_positive_is_not_forced_into_category_6(monkeypatch):
    assert _first_level_candidates(monkeypatch, SMALL_BUSINESS) == get_top_level_categories()
