"""Text folding shared by the navbar search's category and crisis checks (#273).

Both checks compare what a person types with word lists in Saayam's 12
languages, so both sides are folded the same way:

- Compatibility forms are unified first, so full-width "ｆｏｏｄ" is "food".
- Lowercase. An elided French or Portuguese word becomes its own word, so
  "d'eau" is "d eau"; other apostrophes are removed, so "don't" is "dont".
- Accents on Latin letters removed after German umlauts become two letters,
  so "fontanería" matches "fontaneria" and "möbel" matches "moebel". Marks on
  other scripts are kept: in Hindi, Bengali, Telugu or Russian they are part
  of the letter.
- Letters people type both ways become one: "ё" and "е"; the Hindi nukta is
  dropped and the chandrabindu becomes an anusvara ("हूँ" and "हूं"); Arabic
  alef forms become a plain alef, and the Arabic and Urdu forms of yeh, kaf
  and heh become one. Arabic short vowel marks and the joining stroke are
  dropped, since few people type them.
- Invisible format characters are dropped, and punctuation and symbols become
  spaces.

Words are then split on spaces. Chinese is written without spaces, so callers
match a term containing Chinese characters anywhere in the text.
"""
from __future__ import annotations

import re
import unicodedata

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
_OTHER_FOLDS = str.maketrans({
    "ё": "е",
    "\u093c": None,      # Devanagari nukta: ज़ and ज are typed interchangeably
    "\u0901": "\u0902",  # Devanagari chandrabindu typed as an anusvara
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
    "ي": "ی", "ى": "ی",  # Arabic yeh and alef maksura, Urdu yeh
    "ك": "ک",            # Arabic kaf, Urdu kaf
    "ه": "ہ", "ة": "ہ",  # Arabic heh and teh marbuta, Urdu heh goal
    "ـ": None,           # tatweel, the joining stroke
    "'": None, "’": None, "‘": None, "`": None, "´": None,
})
# l', d', j', qu' ... at the start of a word: the apostrophe splits two words.
_ELISION = re.compile(r"(?<![^\W\d_])(qu|[cdjlmnst])['’](?=[^\W\d_])")
# Arabic short vowels, shadda, sukun and the superscript alef.
_ARABIC_MARKS = {chr(c) for c in range(0x064B, 0x0653)} | {"\u0670"}


def _is_latin(ch: str) -> bool:
    return unicodedata.name(ch, "").startswith("LATIN")


def fold(text: str) -> str:
    """Return `text` folded as described in the module docstring."""
    text = unicodedata.normalize("NFKC", str(text)).lower()
    text = _ELISION.sub(r"\1 ", text)
    text = text.translate(_UMLAUTS).translate(_OTHER_FOLDS)

    out = []
    base_is_latin = False
    for ch in unicodedata.normalize("NFD", text):
        if unicodedata.combining(ch):
            if not base_is_latin and ch not in _ARABIC_MARKS:
                out.append(ch)
            continue
        category = unicodedata.category(ch)
        if category == "Cf":
            continue
        base_is_latin = _is_latin(ch)
        out.append(" " if category[0] in "PSZ" or category == "Cc" else ch)
    return " ".join(unicodedata.normalize("NFC", "".join(out)).split())


# The ideograph ranges has_cjk checks, as runs: Chinese, or anything else.
_CJK_RUNS = re.compile("[\u3400-\u4dbf\u4e00-\u9fff]+|[^\u3400-\u4dbf\u4e00-\u9fff]+")


def has_cjk(text: str) -> bool:
    """True if `text` has a CJK ideograph, so it can't be split into words."""
    return any("一" <= ch <= "鿿" or "㐀" <= ch <= "䶿" for ch in text)


def word_pieces(word: str) -> list[str]:
    """The pieces a folded word is matched by: the word itself, or, for
    Chinese, which has no spaces, its overlapping two-character pieces
    ("数学辅导" gives 数学, 学辅, 辅导), so a phrase matches wherever its
    characters appear together. Other text in the word stays whole."""
    if not has_cjk(word):
        return [word]
    pieces = []
    for run in _CJK_RUNS.findall(word):
        if has_cjk(run) and len(run) > 1:
            pieces.extend(run[i:i + 2] for i in range(len(run) - 1))
        else:
            pieces.append(run)
    return pieces


def is_latin_word(word: str) -> bool:
    """True if every letter in `word` is Latin, so spelling fixes may apply."""
    letters = [ch for ch in word if ch.isalpha()]
    return bool(letters) and all(_is_latin(ch) for ch in letters)


def contains_phrase(folded_text: str, folded_phrase: str) -> bool:
    """Whole-word phrase match, or a plain substring match for Chinese."""
    if not folded_phrase:
        return False
    if has_cjk(folded_phrase):
        return folded_phrase.replace(" ", "") in folded_text.replace(" ", "")
    return f" {folded_phrase} " in f" {folded_text} "
