"""
Issue #277 (prompt caching): Groq caches the matching start of a prompt, and
cached tokens don't count toward the rate limit. That only helps if the fixed
text comes first and the user's text comes last, so two requests share the
longest possible prefix. These tests pin that order for More Organizations.

Predict Category is left as it was: Groq caches in 512-token blocks and its
fixed text was already past 512 tokens, so reordering it gained nothing in a
live check (1 hit in 8 calls with the new order, 2 in 8 with the old one).
"""
import pytest

pytestmark = pytest.mark.unit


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
