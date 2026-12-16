"""Help categories from what someone types in the navbar search (#273, step 5).

No AI: the words are compared with `config/category_synonyms/<language>.json`,
one file per language Saayam supports, each mapping help category IDs from
`utils/predict_category_list.py` to the terms people use for them.

How a query becomes help categories, following the design's pseudocode:

1. Fold the text (services/search_text.py), so accents, letter variants and
   punctuation don't matter.
2. Note whether it is a question: it ends with a question mark, starts with
   "¿", or has a question word from `config/question_words.json` (first, or
   anywhere for Hindi and Telugu). A question turns on the fallback later.
3. Drop stopwords ("for", "help", "de", ...) and apply the curated spelling
   fixes in the synonyms files ("grocries" to "groceries").
4. Compare word stems, so "clothes", "cloths" and "clothing" are one word.
5. Score each category by the best share of one of its terms' words found in
   the text, so "donate winter clothes" scores 1.0 on "donate clothes".
   A term in Chinese matches anywhere in the text, since Chinese has no spaces.
   A match on generic search verbs alone ("find") doesn't count.
6. Keep categories whose score reaches MIN_SCORE. Order by score. A tie goes
   to the category whose best terms explain more of the text, counting what
   its parent categories explain too; then to the one with more words of its
   own; then to the more specific category; then the ID, so the same text
   always gives the same order. So "ride to my doctor appointment" lands on
   Transportation (all three words) over Medical Consultation (two), "maths
   tuition" on Math rather than its parent Tutoring, and "all housing
   requests" on Housing, because Rental adds no word of its own.
7. Only when the text as typed names no category, guess typos and score
   again: a Latin-script word of 6 or more letters that no term uses becomes
   the one term word a single edit away that starts with the same letter
   ("medicne" to "medicine"). Not sooner, and no looser: the synonyms don't
   list every real word, so guessing on every search turns "ac not cooling"
   into cooking, and a looser guess turns "mother" into "other".

The files are read once, on the first search, not at import.
"""
from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Optional

from services.search_text import fold, has_cjk, is_latin_word

logger = logging.getLogger(__name__)

SYNONYMS_DIR = Path(__file__).resolve().parent.parent / "config" / "category_synonyms"
GENERAL_CATEGORY = "0.0.0.0.0"

# A category needs at least half of one term's words. A single shared word
# like "food" can still reach a one-word term in full.
MIN_SCORE = 0.5
# Typos are guessed only in words this long; see step 7 above.
GUESS_MIN_LETTERS = 6

# Question words per language: "lead" words count when they come first,
# "anywhere" words count wherever they appear. Languages without a list count
# as a question only with a question mark, until native speakers add theirs.
QUESTION_WORDS_FILE = Path(__file__).resolve().parent.parent / "config" / "question_words.json"
QUESTION_MARKS = ("?", "？", "؟")

# Words that say nothing about the help category. Removed from the text and
# from the terms before scoring, so "help with rent" and "rent" score the same.
STOPWORDS = frozenset(
    # English, as in services/search_ranking.py, plus a few more
    "a an and are at for from help i in is it me my need of on or please the "
    "to with im am can get some someone someones our we us your you".split()
    # Spanish and Portuguese
    + "de del la las el los un una unos unas y o para por con en mi mis "
    "necesito ayuda quiero da do das dos uma um e com minha meu preciso "
    "ajuda".split()
    # French
    + "le les des du un une et pour avec en au aux mon ma mes besoin aide "
    "j je".split()
    # German
    + "der die das den dem des ein eine einen einem und oder fuer mit im "
    "ich mein meine brauche hilfe bitte".split()
    # Single letters: elided articles ("d eau") and conjunctions ("y", "e")
    + list("abcdefghijklmnopqrstuvwxyz") + ["qu"]
)

# Generic search verbs. They stay in terms ("find roommate"), but a match on
# them alone says nothing, so "find user priya sharma" lands on no category.
WEAK_WORDS = frozenset("find finding looking look search searching want wanted".split())

_SUFFIXES = ("ies", "ing", "es", "ed", "s")


@dataclass(frozen=True)
class Plan:
    """What step 5 found: the categories, best first, and the cleaned words."""

    categories: list[str] = field(default_factory=list)
    scores: dict[str, float] = field(default_factory=dict)
    words: list[str] = field(default_factory=list)
    is_question: bool = False
    guessed: bool = False #true when step7 guessed a spelling #wrote for #issue376


@dataclass(frozen=True)
class _Term:
    category: str
    keys: frozenset          # stems of the term's content words
    cjk: Optional[str]       # the folded term without spaces, if it is Chinese


def _stem(word: str) -> str:
    """A light stem for Latin-script words: plural and verb endings only."""
    if not is_latin_word(word):
        return word
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            word = word[: -len(suffix)] + ("y" if suffix == "ies" else "")
            break
    if len(word) >= 5 and word.endswith("e"):
        word = word[:-1]
    return word


def _content(words: list[str]) -> list[str]:
    kept = [w for w in words if w not in STOPWORDS]
    return kept or words


class _Vocabulary:
    """Every term from the synonyms files, loaded once."""

    def __init__(self, directory: Path):
        self.terms: list[_Term] = []
        self.spelling: dict[str, str] = {}
        self.words: set[str] = set()
        self.stems: set[str] = set()
        seen = set()
        for path in sorted(directory.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            for wrong, right in (data.get("spelling") or {}).items():
                self.spelling.setdefault(fold(wrong), fold(right))
            for category, terms in (data.get("categories") or {}).items():
                if category == GENERAL_CATEGORY:
                    continue
                for term in terms:
                    folded = fold(term)
                    if not folded or (category, folded) in seen:
                        continue
                    seen.add((category, folded))
                    if has_cjk(folded):
                        self.terms.append(_Term(category, frozenset(), folded.replace(" ", "")))
                        continue
                    words = _content(folded.split())
                    self.words.update(folded.split())
                    keys = frozenset(_stem(w) for w in words)
                    self.stems.update(keys)
                    self.terms.append(_Term(category, keys, None))
        self._by_length: dict[int, list[str]] = {}
        for word in self.words:
            if is_latin_word(word):
                self._by_length.setdefault(len(word), []).append(word)
        for bucket in self._by_length.values():
            bucket.sort()

    def closest(self, word: str) -> Optional[str]:
        """The term word one edit from `word` that starts with the same letter.
        Two such words are not guessed between, unless they are forms of one
        word ("admission" and "admissions")."""
        found = set()
        for length in (len(word) - 1, len(word), len(word) + 1):
            for candidate in self._by_length.get(length, ()):
                if candidate[0] == word[0] and _edit_distance(word, candidate, 2) == 1:
                    found.add(candidate)
        if not found or len({_stem(c) for c in found}) > 1:
            return None
        return min(found)


def _edit_distance(a: str, b: str, limit: int) -> int:
    """Edits between a and b, counting a swap of neighbours as one; stops past limit."""
    if abs(len(a) - len(b)) >= limit:
        return limit
    previous2: list[int] = []
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i] + [0] * len(b)
        row_min = current[0]
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            current[j] = min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost)
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                current[j] = min(current[j], previous2[j - 2] + 1)
            row_min = min(row_min, current[j])
        if row_min >= limit:
            return limit
        previous2, previous = previous, current
    return min(previous[-1], limit)


_LOCK = threading.Lock()
_VOCABULARY: Optional[_Vocabulary] = None


def _vocabulary() -> _Vocabulary:
    global _VOCABULARY
    if _VOCABULARY is None:
        with _LOCK:
            if _VOCABULARY is None:
                _VOCABULARY = _Vocabulary(SYNONYMS_DIR)
                logger.info("search synonyms loaded: terms=%d", len(_VOCABULARY.terms))
    return _VOCABULARY


def _fix_spelling(word: str) -> str:
    """The curated fix from the synonyms files, if there is one."""
    return _vocabulary().spelling.get(word, word)


@lru_cache(maxsize=4096)
def _guess_spelling(word: str) -> str:
    """A guessed fix for a typo in a word no term uses (step 7)."""
    vocabulary = _vocabulary()
    if (len(word) < GUESS_MIN_LETTERS or not is_latin_word(word)
            or word in vocabulary.words or _stem(word) in vocabulary.stems):
        return word
    return vocabulary.closest(word) or word


@lru_cache(maxsize=1)
def _weak_stems() -> frozenset:
    return frozenset(_stem(w) for w in WEAK_WORDS)


def _depth(category: str) -> int:
    return category.count(".") + 1


@lru_cache(maxsize=1)
def question_words() -> tuple[frozenset, frozenset]:
    """The folded (lead, anywhere) question words of every language."""
    with open(QUESTION_WORDS_FILE, encoding="utf-8") as f:
        languages = json.load(f)["languages"]
    lead, anywhere = set(), set()
    for entry in languages.values():
        lead.update(fold(w) for w in entry.get("lead", []))
        anywhere.update(fold(w) for w in entry.get("anywhere", []))
    return frozenset(lead), frozenset(anywhere)


def is_question(text: str) -> bool:
    stripped = str(text).strip()
    if stripped.endswith(QUESTION_MARKS) or stripped.startswith("¿"):
        return True
    words = fold(stripped).split()
    if not words:
        return False
    lead, anywhere = question_words()
    return words[0] in lead or not anywhere.isdisjoint(words)


def _match(keys: set, joined: str) -> tuple[dict, dict]:
    """Each category's best share (step 5) and the words that earned it."""
    best: dict[str, float] = {}
    explained: dict[str, set] = {}
    for term in _vocabulary().terms:
        if term.cjk is not None:
            if term.cjk not in joined:
                continue
            share, found = 1.0, {term.cjk}
        else:
            found = term.keys & keys
            if not found or found <= _weak_stems():
                continue
            share = len(found) / len(term.keys)
        if share < MIN_SCORE:
            continue
        current = best.get(term.category, 0.0)
        if share > current:
            best[term.category] = share
            explained[term.category] = set(found)
        elif share == current:
            explained[term.category] |= found
    return best, explained


def to_help_categories(query: str) -> Plan:
    """Map the cleaned query onto help categories, best first. See the module docstring."""
    folded = fold(query)
    question = is_question(query)
    content = [w for w in folded.split() if w not in STOPWORDS]
    fixed = [_fix_spelling(w) for w in content]
    joined = folded.replace(" ", "")
    best, explained = _match({_stem(w) for w in fixed}, joined)
    guessed_used=False #wrote for #issue376
    if not best:
        guessed = [_guess_spelling(w) for w in fixed]
        if guessed != fixed:
            best, explained = _match({_stem(w) for w in guessed}, joined)
            if best:
                fixed = guessed
                guessed_used=True #wrote for #issue376

    def coverage(category: str) -> int:
        words = set(explained[category])
        parent = category
        while "." in parent:
            parent = parent.rsplit(".", 1)[0]
            words |= explained.get(parent, set())
        return len(words)

    ranked = sorted(
        best,
        key=lambda c: (-best[c], -coverage(c), -len(explained[c]), -_depth(c), c),
    )
    return Plan(
        categories=ranked,
        scores={c: round(best[c], 3) for c in ranked},
        words=fixed,
        is_question=question,
        guessed=guessed_used,#wrote for #issue376
    )

