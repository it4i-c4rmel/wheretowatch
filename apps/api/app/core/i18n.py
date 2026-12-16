"""Locale registry and query text helpers (Hebrew detection and normalization)."""

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Locale:
    code: str
    tmdb_language: str
    direction: Literal["ltr", "rtl"]


# Adding a UI language: add an entry here (and its messages file in the web app).
LOCALES: dict[str, Locale] = {
    "en": Locale(code="en", tmdb_language="en-US", direction="ltr"),
    "he": Locale(code="he", tmdb_language="he-IL", direction="rtl"),
}
DEFAULT_LOCALE = "en"
FALLBACK_TMDB_LANGUAGE = "en-US"

# Non-ASCII characters are written as named escapes so they stay readable and reviewable.
_HEBREW_LETTERS = re.compile("[\N{HEBREW LETTER ALEF}-\N{HEBREW LETTER TAV}]")
# Niqqud and cantillation marks (vowel points), but not Hebrew punctuation such as maqaf.
_HEBREW_MARKS = re.compile(
    "["
    "\N{HEBREW ACCENT ETNAHTA}-\N{HEBREW POINT METEG}"  # U+0591-U+05BD
    "\N{HEBREW POINT RAFE}"
    "\N{HEBREW POINT SHIN DOT}\N{HEBREW POINT SIN DOT}"
    "\N{HEBREW MARK UPPER DOT}\N{HEBREW MARK LOWER DOT}"
    "\N{HEBREW POINT QAMATS QATAN}"
    "]"
)
_WHITESPACE = re.compile(r"\s+")
# Hebrew geresh/gershayim and typographic quotes -> ASCII equivalents.
_QUOTE_MAP = str.maketrans(
    {
        "\N{HEBREW PUNCTUATION GERESH}": "'",
        "\N{HEBREW PUNCTUATION GERSHAYIM}": '"',
        "\N{LEFT SINGLE QUOTATION MARK}": "'",
        "\N{RIGHT SINGLE QUOTATION MARK}": "'",
        "\N{LEFT DOUBLE QUOTATION MARK}": '"',
        "\N{RIGHT DOUBLE QUOTATION MARK}": '"',
    }
)
# Characters dropped when building a grouping key: hyphens, maqaf, quotes, punctuation.
_KEY_PUNCTUATION = re.compile(
    "[-"
    "\N{HEBREW PUNCTUATION MAQAF}"
    "\N{HYPHEN}-\N{HORIZONTAL BAR}"  # U+2010-U+2015: hyphens and dashes
    "'\".,:;!?(){}"
    r"\[\]"
    "]"
)


def contains_hebrew(text: str) -> bool:
    return bool(_HEBREW_LETTERS.search(text))


def clean_query(text: str) -> str:
    """Tidy a user query before sending it to TMDB (keeps case and punctuation)."""
    text = unicodedata.normalize("NFKC", text)
    text = _HEBREW_MARKS.sub("", text)
    text = text.translate(_QUOTE_MAP)
    return _WHITESPACE.sub(" ", text).strip()


def query_key(text: str) -> str:
    """Grouping key for cache and analytics: 'Spider-Man' and 'spiderman' map together."""
    text = clean_query(text).casefold()
    text = _KEY_PUNCTUATION.sub("", text)
    return _WHITESPACE.sub(" ", text).strip()


def search_language(query: str, ui_locale: str) -> str:
    """Hebrew text searches in Hebrew; anything else uses the UI locale's language."""
    if contains_hebrew(query):
        return LOCALES["he"].tmdb_language
    return LOCALES.get(ui_locale, LOCALES[DEFAULT_LOCALE]).tmdb_language
