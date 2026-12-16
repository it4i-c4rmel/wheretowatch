import pytest

from app.core.i18n import clean_query, contains_hebrew, query_key, search_language


@pytest.mark.parametrize(
    ("text", "expected"),
    [("הסנדק", True), ("Inception", False), ("Spider-Man 2 ספיידרמן", True), ("1917", False)],
)
def test_contains_hebrew(text: str, expected: bool) -> None:
    assert contains_hebrew(text) is expected


def test_clean_query_collapses_whitespace_and_strips_niqqud() -> None:
    assert clean_query("  הַסַּנְדָּק   ") == "הסנדק"


def test_clean_query_maps_hebrew_geresh_to_ascii() -> None:
    assert clean_query("צ׳רנוביל") == "צ'רנוביל"


def test_clean_query_keeps_case_and_hyphens_for_tmdb() -> None:
    assert clean_query("Spider-Man") == "Spider-Man"


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Spider-Man", "spiderman"),
        ("ספיידר-מן", "ספיידרמן"),
        ("ספיידר־מן", "ספיידרמן"),  # Hebrew maqaf
        ("  The   GODFATHER ", "the godfather"),
        ("צ׳רנוביל", "צרנוביל"),
    ],
)
def test_query_key_groups_variants(a: str, b: str) -> None:
    assert query_key(a) == query_key(b)


@pytest.mark.parametrize(
    ("query", "ui_locale", "expected"),
    [
        ("הסנדק", "en", "he-IL"),  # Hebrew text wins over the UI locale
        ("Inception", "en", "en-US"),
        ("Inception", "he", "he-IL"),  # Latin text uses the UI locale
        ("Inception", "xx", "en-US"),  # unknown locale falls back to English
    ],
)
def test_search_language(query: str, ui_locale: str, expected: str) -> None:
    assert search_language(query, ui_locale) == expected
