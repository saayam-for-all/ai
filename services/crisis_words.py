"""Crisis words for the navbar search (#273, design step 3).

A match puts the Emergency Contacts card on top of the results, and the search
still runs. The card's numbers come from the Emergency Contacts data, never
from AI, and search never contacts any service itself, because a false match
would send help where none is needed.

The phrases live in `config/crisis_words.json`, by language and kind:
self_harm, danger, medical and disaster. They are matched as whole words on
folded text (services/search_text.py), before any spelling fix, so the list
itself carries misspellings, romanized forms and both genders. Chinese matches
anywhere in the text. The file is read once, on the first search.

The list needs an expert review and a native speaker per language before
launch; the file's "review" field tracks that.
"""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Optional

from services.search_text import contains_phrase, fold

logger = logging.getLogger(__name__)

CRISIS_FILE = Path(__file__).resolve().parent.parent / "config" / "crisis_words.json"

_LOCK = threading.Lock()
_PHRASES: Optional[list[tuple[str, str]]] = None
_KINDS: tuple[str, ...] = ()


def _load() -> list[tuple[str, str]]:
    global _PHRASES, _KINDS
    if _PHRASES is None:
        with _LOCK:
            if _PHRASES is None:
                data = json.loads(CRISIS_FILE.read_text(encoding="utf-8"))
                kinds = tuple(data["kinds"])
                phrases = []
                seen = set()
                for by_kind in data["phrases"].values():
                    for kind, items in by_kind.items():
                        for phrase in items:
                            folded = fold(phrase)
                            if folded and (kind, folded) not in seen:
                                seen.add((kind, folded))
                                phrases.append((kind, folded))
                _KINDS = kinds
                _PHRASES = phrases
                logger.info("crisis phrases loaded: phrases=%d", len(phrases))
    return _PHRASES


def crisis_kinds(text: str) -> list[str]:
    """The crisis kinds `text` matches, in the file's order; empty when none."""
    phrases = _load()
    folded = fold(text)
    found = {kind for kind, phrase in phrases if contains_phrase(folded, phrase)}
    return [kind for kind in _KINDS if kind in found]
