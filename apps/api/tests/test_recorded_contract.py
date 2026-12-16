"""Contract tests: real TMDB responses (tests/fixtures/recorded/) through our API.

These catch drift between our parsing and TMDB's actual response shapes. Re-record
with scripts/record_fixtures.py; values asserted here are from the recording date.
"""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import FakeTmdb

R = "recorded/"


@pytest.fixture
def recorded(fake_tmdb: FakeTmdb) -> FakeTmdb:
    f = fake_tmdb.add_fixture
    f("/3/search/multi", R + "search_inception_en-US.json", when={"language": "en-US"})
    f("/3/search/multi", R + "search_godfather_he-IL.json", when={"language": "he-IL"})
    f("/3/movie/27205", R + "movie_27205_en-US.json", when={"language": "en-US"})
    f("/3/movie/27205", R + "movie_27205_he-IL.json", when={"language": "he-IL"})
    f("/3/movie/27205/watch/providers", R + "movie_27205_providers.json")
    f("/3/tv/1399", R + "tv_1399_en-US.json", when={"language": "en-US"})
    f("/3/tv/1399/watch/providers", R + "tv_1399_providers.json")
    f("/3/watch/providers/regions", R + "regions_en-US.json", when={"language": "en-US"})
    f("/3/watch/providers/regions", R + "regions_he-IL.json", when={"language": "he-IL"})
    return fake_tmdb


def test_search_english(client: TestClient, recorded: FakeTmdb) -> None:
    results = client.get("/v1/search", params={"q": "Inception"}).json()["results"]
    assert results[0]["id"] == 27205
    assert results[0]["year"] == 2010
    assert all(r["media_type"] in ("movie", "tv") for r in results)
    assert len(results) <= 8


def test_search_hebrew(client: TestClient, recorded: FakeTmdb) -> None:
    first = client.get("/v1/search", params={"q": "הסנדק"}).json()["results"][0]
    assert (first["id"], first["title"], first["original_title"]) == (
        238,
        "הסנדק",
        "The Godfather",
    )


@pytest.mark.parametrize("country", ["IL", "US", "GB"])
def test_title_offers_parse_for_each_country(
    client: TestClient, recorded: FakeTmdb, country: str
) -> None:
    body = client.get("/v1/titles/movie/27205", params={"country": country}).json()
    availability = body["availability"]
    assert availability["has_offers"] is True
    for offers in availability["offers"].values():
        for offer in offers:
            assert offer["name"] == offer["name"].strip()
            assert offer["logo_url"].startswith("https://image.tmdb.org/t/p/w92/")
    assert country not in availability["available_in"]
    assert set(availability["available_in"]) <= {"IL", "US", "GB"}


def test_title_in_hebrew(client: TestClient, recorded: FakeTmdb) -> None:
    body = client.get("/v1/titles/movie/27205", params={"country": "IL", "lang": "he"}).json()
    assert body["title"] == "התחלה"
    assert body["overview"]  # TMDB has a Hebrew synopsis for this one
    assert body["runtime_minutes"] == 148


def test_tv_runtime_falls_back_to_last_episode(client: TestClient, recorded: FakeTmdb) -> None:
    body = client.get("/v1/titles/tv/1399", params={"country": "IL"}).json()
    assert body["number_of_seasons"] == 8
    assert body["runtime_minutes"] == 80  # episode_run_time is [] in the recording


def test_countries_localized(client: TestClient, recorded: FakeTmdb) -> None:
    names = [
        c["name"] for c in client.get("/v1/countries", params={"lang": "he"}).json()["countries"]
    ]
    assert names == ["ישראל", "ארצות הברית", "הממלכה המאוחדת"]
