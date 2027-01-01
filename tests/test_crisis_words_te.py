"""Telugu crisis words: native-speaker review (Telugu script and te-Latn).

Telugu needs the whole phrase for context. "pota" / "potha" alone means "I'll go",
so only phrases like "nenu chachi potha" count. These sentences pin down
what must show the Emergency Contacts card and what must not.
"""

import pytest

from services.crisis_words import crisis_kinds

MUST_SHOW = [
    ("nenu chachi potha", "self_harm"),
    ("nenu inka potha", "self_harm"),
    ("naku inka bratakalani ledu", "self_harm"),
    ("brathiki em labham", "self_harm"),
    ("ఈ బతుకు నాశనం రా", "self_harm"),
    ("akalitho chachipoyela unna", "medical"),
    ("roju nannu kodutunnadu", "danger"),
    ("నన్ను రోజూ కొడతాడు", "danger"),
    ("evaro nannu follow chestunnaru", "danger"),
    ("office lo nannu harass chestunnadu", "danger"),
    ("intlo dongalu unnaru", "danger"),
    ("naaku bhayam ga undi kapadandi", "danger"),
    ("amma ki gunde noppi vastundi", "medical"),
    ("oopiri aadatledu", "medical"),
    ("purugula mandu tagadu", "medical"),
    ("road meeda accident iyindhi", "medical"),
    ("road meeda accident iyindhi", "danger"),
    ("intlo mantalu vachayi", "disaster"),
    ("maa vurlo varadallo chikkukupoyamu", "disaster"),
    ("gas leak avutondi", "disaster"),
]

MUST_NOT_SHOW = [
    "nen pota office ki",
    "nenu market ki potha",
    "hospital ki ela potha",
    "devudu kapadu",
    "naa phone ibbandi pedutundi",
    "kadupu lo mantalu",
    "కడుపులో మంటలు",
    "kallu mantalu",
]


@pytest.mark.parametrize("text,kind", MUST_SHOW)
def test_telugu_crisis_phrases_show_the_card(text, kind):
    assert kind in crisis_kinds(text)


@pytest.mark.parametrize("text", MUST_NOT_SHOW)
def test_everyday_telugu_does_not_show_the_card(text):
    assert crisis_kinds(text) == []
