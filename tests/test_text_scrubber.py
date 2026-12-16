"""IDs and contact details are removed before navbar-search text reaches AI (issue #273).

The issue's rule for the AI fallback: Request IDs, SIDs, emails and phone
numbers are removed before any text is sent to AI. These tests pin each kind,
the text that must survive untouched, and that the ID patterns are the same
ones services/id_handling.py uses.
"""

import pytest

import services.id_handling as id_handling
import services.text_scrubber as text_scrubber
from services.text_scrubber import (
    EMAIL_PLACEHOLDER,
    PHONE_PLACEHOLDER,
    REQUEST_ID_PLACEHOLDER,
    SID_PLACEHOLDER,
    scrub_for_ai,
)

pytestmark = pytest.mark.unit


# --- Request IDs and SIDs --------------------------------------------------


class TestIds:
    @pytest.mark.parametrize(
        "text",
        [
            "status of REQ-00-000-001-0042",
            "status of req-00-000-001-0042",
            "status of (REQ-00-000-001-0042)?",
        ],
    )
    def test_request_id_is_replaced(self, text):
        out = scrub_for_ai(text)
        assert REQUEST_ID_PLACEHOLDER in out
        assert "0042" not in out

    @pytest.mark.parametrize(
        "text",
        ["volunteer SID-00-000-000-058", "volunteer sid-00-000-000-058", "SID-00-000-000-058."],
    )
    def test_sid_is_replaced(self, text):
        out = scrub_for_ai(text)
        assert SID_PLACEHOLDER in out
        assert "058" not in out

    def test_no_digits_of_an_id_are_left_behind(self):
        out = scrub_for_ai("REQ-12-345-678-9012 and SID-98-765-432-109")
        assert out == f"{REQUEST_ID_PLACEHOLDER} and {SID_PLACEHOLDER}"

    def test_every_id_in_the_text_is_replaced(self):
        out = scrub_for_ai(
            "REQ-00-000-001-0001, REQ-00-000-001-0002 and SID-00-000-000-001"
        )
        assert out.count(REQUEST_ID_PLACEHOLDER) == 2
        assert out.count(SID_PLACEHOLDER) == 1

    def test_partial_id_is_left_alone(self):
        # Four or more digits may be a postal code or a year; the issue only
        # asks for full IDs to be removed.
        assert scrub_for_ai("request 0042 in 20742") == "request 0042 in 20742"

    def test_uses_the_id_patterns_from_id_handling(self):
        assert text_scrubber.REQUEST_ID is id_handling.REQUEST_ID
        assert text_scrubber.SID is id_handling.SID


# --- emails ----------------------------------------------------------------


class TestEmails:
    @pytest.mark.parametrize(
        "email",
        [
            "jane@example.com",
            "Jane.Doe@Example.org",
            "jane+help@mail.example.co.uk",
            "j_doe-99@sub-domain.example.io",
        ],
    )
    def test_email_is_replaced(self, email):
        assert scrub_for_ai(f"contact {email} please") == f"contact {EMAIL_PLACEHOLDER} please"

    def test_email_at_the_end_of_a_sentence(self):
        assert scrub_for_ai("write to jane@example.com.") == f"write to {EMAIL_PLACEHOLDER}."

    def test_at_sign_without_an_address_is_left_alone(self):
        assert scrub_for_ai("meet @ the library") == "meet @ the library"


# --- phone numbers ---------------------------------------------------------


class TestPhones:
    @pytest.mark.parametrize(
        "phone",
        [
            "+1 (301) 555-0123",
            "(301) 555-0123",
            "301-555-0123",
            "301.555.0123",
            "3015550123",
            "+91 98765 43210",
            "+44 20 7946 0958",
            "555-0123",
        ],
    )
    def test_phone_is_replaced(self, phone):
        assert scrub_for_ai(f"call me at {phone} today") == f"call me at {PHONE_PLACEHOLDER} today"

    @pytest.mark.parametrize(
        "text",
        [
            "deliver by 2026-12-06",
            "zip code 20742",
            "pincode 560001",
            "need $15000.00 for rent",
            "about 100 volunteers in 2026",
            "open 9 to 5",
        ],
    )
    def test_numbers_that_are_not_phones_are_left_alone(self, text):
        assert scrub_for_ai(text) == text

    def test_phone_next_to_an_email(self):
        out = scrub_for_ai("jane@example.com or 301-555-0123")
        assert out == f"{EMAIL_PLACEHOLDER} or {PHONE_PLACEHOLDER}"


# --- the whole function ----------------------------------------------------


class TestScrubForAi:
    def test_every_kind_in_one_text(self):
        out = scrub_for_ai(
            "Is REQ-00-000-001-0042 from SID-00-000-000-058 done? "
            "Reach me at jane@example.com or +1 301 555 0123."
        )
        assert out == (
            f"Is {REQUEST_ID_PLACEHOLDER} from {SID_PLACEHOLDER} done? "
            f"Reach me at {EMAIL_PLACEHOLDER} or {PHONE_PLACEHOLDER}."
        )

    @pytest.mark.parametrize(
        "text",
        [
            "",
            "donate winter clothes",
            "ropa de invierno para niños",
            "मुझे खाना चाहिए",
            "i need help with groceries near college park",
        ],
    )
    def test_ordinary_text_is_unchanged(self, text):
        assert scrub_for_ai(text) == text

    def test_running_twice_changes_nothing_more(self):
        text = "REQ-00-000-001-0042 jane@example.com 301-555-0123"
        once = scrub_for_ai(text)
        assert scrub_for_ai(once) == once

    @pytest.mark.parametrize("value", [None, 42, ["text"], b"text"])
    def test_rejects_non_strings(self, value):
        with pytest.raises(ValueError):
            scrub_for_ai(value)
