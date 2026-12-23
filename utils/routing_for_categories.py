# Routing helpers for category selection.

import re

STRONG_ELDERLY_TRIGGERS = (
    "elderly",
    "elder",
    "senior",
    "senior citizen",
    "senior living",
    "senior housing",
    "older adult",
    "older person",
    "older relative",
    "older family member",
    "retired",
    "retiree",
    "grandparent",
    "grandmother",
    "grandfather",
    "grandma",
    "grandpa",
    "grandson",
    "granddaughter",
    "retirement home",
    "retirement community",
    "senior center",
    "assisted living",
    "nursing home",
    "nursing facility",
    "care home",
    "long-term care",
    "long term care",
    "elder care",
    "eldercare",
    "geriatric",
    "aging",
    "ageing",
    "aging parent",
)

WEAK_ELDERLY_TRIGGERS = (
    "mom",
    "dad",
    "mother",
    "father",
    "parent",
    "aunt",
    "uncle",
    "relative",
    "family member",
)

ELDERLY_CONTEXT_CUES = (
    "caregiver",
    "caregiving",
    "daily help",
    "daily living",
    "activities of daily living",
    "adl",
    "medication",
    "pill",
    "reminder",
    "pharmacy",
    "appointment",
    "doctor",
    "clinic",
    "home visit",
    "mobility",
    "walker",
    "wheelchair",
    "fall",
    "falls",
    "falling",
    "hearing",
    "vision",
    "nursing",
    "home health",
    "home care",
    "in-home care",
    "in home care",
    "home aide",
    "care aide",
    "live-in care",
    "live in care",
    "companionship",
    "lonely",
    "meal prep",
    "meal preparation",
    "transport",
    "transportation",
    "ride",
    "rides",
    "errand",
    "errands",
)


def _whole_word_pattern(entries: tuple[str, ...]) -> re.Pattern:
    # Whole words only, so "managing" does not match "aging". The optional
    # "s" keeps plurals such as "parents" and "seniors".
    alternatives = "|".join(re.escape(entry) for entry in sorted(entries, key=len, reverse=True))
    return re.compile(rf"\b(?:{alternatives})s?\b")


_STRONG_TRIGGER_RE = _whole_word_pattern(STRONG_ELDERLY_TRIGGERS)
_WEAK_TRIGGER_RE = _whole_word_pattern(WEAK_ELDERLY_TRIGGERS)
_CONTEXT_CUE_RE = _whole_word_pattern(ELDERLY_CONTEXT_CUES)


def is_elderly_context(description: str) -> bool:
    text = description.lower()

    if _STRONG_TRIGGER_RE.search(text):
        return True

    if not _WEAK_TRIGGER_RE.search(text):
        return False

    return bool(_CONTEXT_CUE_RE.search(text))
