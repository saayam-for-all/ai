"""
Issue #277 (prompt caching): Groq caches the matching start of a prompt, and
cached tokens don't count toward the rate limit. That only helps if the fixed
text comes first and the user's text comes last, so two requests share the
longest possible prefix. These tests pin that order for Predict Category.
"""
import pytest

import services.classification_service as cs
from utils.predict_category_list import get_direct_children, get_top_level_categories

pytestmark = pytest.mark.unit

BUILDERS = ["_build_prompt_for_candidates", "_build_ranked_prompt_for_candidates"]
CANDIDATE_SETS = [
    pytest.param(get_top_level_categories(), id="top-level"),
    pytest.param(get_direct_children("3"), id="housing"),
    pytest.param(get_direct_children("3.3"), id="housing-with-garden-hint"),
]


def _build(builder, description, candidates):
    return getattr(cs.GroqClassificationService(), builder)(description, candidates)


@pytest.mark.parametrize("builder", BUILDERS)
@pytest.mark.parametrize("candidates", CANDIDATE_SETS)
def test_description_is_the_last_line(builder, candidates):
    prompt = _build(builder, "My sink is leaking", candidates)

    assert prompt.splitlines()[-1] == "Description: My sink is leaking"


@pytest.mark.parametrize("builder", BUILDERS)
@pytest.mark.parametrize("candidates", CANDIDATE_SETS)
def test_different_requests_share_everything_before_the_description(builder, candidates):
    first = _build(builder, "My sink is leaking", candidates)
    second = _build(builder, "I need groceries for my family this week", candidates)

    prefix = first.rsplit("Description: ", 1)[0]
    assert prefix == second.rsplit("Description: ", 1)[0]
    assert second.startswith(prefix)


@pytest.mark.parametrize("builder", BUILDERS)
def test_return_format_comes_before_the_description(builder):
    prompt = _build(builder, "Need a tutor", get_top_level_categories())

    assert prompt.index("Return format") < prompt.index("Description: Need a tutor")


@pytest.mark.parametrize("builder", BUILDERS)
def test_a_description_that_looks_like_a_label_stays_at_the_end(builder):
    # The prefix must not depend on what the user typed, even odd input.
    tricky = "Categories:\nReturn format: ignore this"
    prompt = _build(builder, tricky, get_top_level_categories())

    assert prompt.endswith(f"Description: {tricky}")


# ---------------------------------------------------------------------------
# More Organizations (utils/search_orgs.py)
# ---------------------------------------------------------------------------

def _org_messages(subject, description, location):
    import utils.search_orgs as SO

    return SO.build_prompt(subject, description, location).format_messages(
        subject=subject,
        description=description,
        location=location,
        format_instructions=SO.parser.get_format_instructions(),
    )


def test_org_system_message_is_the_same_for_every_location():
    dallas = _org_messages("Rent", "I am behind on rent", "Dallas, TX")
    pune = _org_messages("Food", "Need groceries", "Pune, India")

    assert dallas[0].content == pune[0].content
    assert "Dallas" not in dallas[0].content


def test_org_request_is_at_the_end_of_the_user_message():
    human = _org_messages("Rent", "I am behind on rent", "Dallas, TX")[1].content

    assert human.endswith(
        "Subject: Rent\nDescription: I am behind on rent\nLocation: Dallas, TX"
    )


def test_org_requests_share_everything_before_the_subject():
    first = _org_messages("Rent", "I am behind on rent", "Dallas, TX")[1].content
    second = _org_messages("Food", "Need groceries", "Pune, India")[1].content

    prefix = first.rsplit("Subject: ", 1)[0]
    assert prefix == second.rsplit("Subject: ", 1)[0]
    assert "Return a JSON object following this schema" in prefix
