"""Remove IDs and contact details from text before it is sent to AI (issue #273).

The navbar search falls back to AI only when the deterministic search has no
good answer. The issue's rule for that step: Request IDs, SIDs, emails and
phone numbers are removed before any text is sent to AI. This module is that
step. Each one is replaced with a fixed placeholder, so the model still sees
that the person typed an ID or an email, but never its value.

The Request ID and SID patterns are imported from services/id_handling.py, so
the two places that recognise IDs cannot drift apart.

Scope is what the issue names and nothing more. Card numbers and passwords are
covered for session memory by services/memory_privacy.py; partial IDs (four or
more digits) are left alone, because a postal code or a year looks the same.
"""

from __future__ import annotations

import re

from services.id_handling import REQUEST_ID, SID

REQUEST_ID_PLACEHOLDER = "[REQUEST_ID]"
SID_PLACEHOLDER = "[SID]"
EMAIL_PLACEHOLDER = "[EMAIL]"
PHONE_PLACEHOLDER = "[PHONE]"

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")

# A phone number: an optional "+", then 7 to 15 digits, which may be split by
# spaces, dots, hyphens or brackets. Fifteen is the longest number E.164
# allows; seven keeps postal codes (5 or 6 digits) and years out.
_PHONE = re.compile(
    r"(?<![\w+])"
    r"\+?\(?\d(?:[\s().-]{0,2}\d){6,14}"
    r"(?!\w)"
)

# Text the phone pattern would also match but that is not a phone number.
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_DECIMAL = re.compile(r"\d+\.\d{1,2}")


def _replace_phone(match: re.Match) -> str:
    candidate = match.group(0)
    if _ISO_DATE.fullmatch(candidate) or _DECIMAL.fullmatch(candidate):
        return candidate
    return PHONE_PLACEHOLDER


def scrub_for_ai(text: str) -> str:
    """Return `text` with Request IDs, SIDs, emails and phone numbers replaced.

    IDs go first: they are made of digits and hyphens, so the phone pattern
    would otherwise take part of one. Emails go before phones for the same
    reason. Running this twice gives the same result as running it once.
    """
    if not isinstance(text, str):
        raise ValueError("Text to scrub must be a string")

    result = REQUEST_ID.sub(REQUEST_ID_PLACEHOLDER, text)
    result = SID.sub(SID_PLACEHOLDER, result)
    result = _EMAIL.sub(EMAIL_PLACEHOLDER, result)
    result = _PHONE.sub(_replace_phone, result)
    return result
