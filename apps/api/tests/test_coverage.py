"""The "how complete is this?" data: checked, partial and unchecked services per country."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.core.countries import load_registry
from app.services.coverage import coverage_for
from tests.conftest import FakeTmdb


def registry():
    return load_registry(Settings(_env_file=None).countries_file)


def test_israel_levels() -> None:
    coverage = coverage_for(registry(), "IL", "en")
    assert [s.name for s in coverage.checked] == ["FreeTV", "Lev VOD", "Cinematheque VOD"]
    assert [s.name for s in coverage.partial] == ["Cellcom tv+", "Disney+"]
    names = [s.name for s in coverage.unchecked]
    assert names[:3] == ["yes", "Sting+", "HOT"] and "Kan" in names
    assert all(s.url and s.url.startswith("https://") for s in coverage.unchecked)


def test_names_follow_the_ui_language() -> None:
    he = coverage_for(registry(), "IL", "he")
    assert "רשת 13" in [s.name for s in he.unchecked]
    assert "סלקום tv+" in [s.name for s in he.partial]


def test_other_countries_have_no_lists() -> None:
    coverage = coverage_for(registry(), "US", "en")
    assert (coverage.checked, coverage.partial, coverage.unchecked) == ([], [], [])


def test_unchecked_services_are_config_only(tmp_path: Path) -> None:
    path = tmp_path / "countries.yaml"
    path.write_text(
        "default: US\ncountries:\n  - code: US\n    unchecked_services:\n"
        '      - { name_en: "Local TV", name_he: "Local TV", url: "https://local.example/" }\n',
        encoding="utf-8",
    )
    coverage = coverage_for(load_registry(path), "US", "en")
    assert [(s.name, s.url) for s in coverage.unchecked] == [("Local TV", "https://local.example/")]

    path.write_text(
        "default: US\ncountries:\n  - code: US\n    unchecked_services:\n"
        '      - { name_en: "X", name_he: "X", url: "http://insecure.example/" }\n',
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        load_registry(path)


def test_title_response_carries_coverage(client: TestClient, fake_tmdb: FakeTmdb) -> None:
    for lang in ("en-US", "he-IL"):
        fake_tmdb.add_fixture("/3/movie/27205", f"movie_27205_{lang}.json", when={"language": lang})
    fake_tmdb.add_fixture("/3/movie/27205/watch/providers", "movie_27205_providers.json")

    il = client.get("/v1/titles/movie/27205", params={"country": "IL", "lang": "he"}).json()
    coverage = il["availability"]["coverage"]
    assert coverage["unchecked"][0] == {"name": "yes", "url": "https://www.yes.co.il/"}
    assert len(coverage["checked"]) == 3 and len(coverage["partial"]) == 2

    gb = client.get("/v1/titles/movie/27205", params={"country": "GB"}).json()
    assert gb["availability"]["coverage"] == {"checked": [], "partial": [], "unchecked": []}
