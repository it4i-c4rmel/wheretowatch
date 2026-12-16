import pytest
from fastapi.testclient import TestClient

from tests.conftest import FakeTmdb, make_image

MOVIE = "/3/movie/27205"
MOVIE_PROVIDERS = "/3/movie/27205/watch/providers"
POSTER = "/t/p/w185/inception.jpg"


@pytest.fixture
def inception(fake_tmdb: FakeTmdb) -> FakeTmdb:
    for lang in ("en-US", "he-IL"):
        fake_tmdb.add_fixture(MOVIE, f"movie_27205_{lang}.json", when={"language": lang})
    fake_tmdb.add_fixture(MOVIE_PROVIDERS, "movie_27205_providers.json")
    fake_tmdb.add(POSTER, content=make_image([(200, 30, 30), (200, 30, 30), (20, 40, 200)]))
    return fake_tmdb


def test_us_offers_are_grouped_and_sorted(client: TestClient, inception: FakeTmdb) -> None:
    response = client.get("/v1/titles/movie/27205", params={"country": "US"})

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Inception"
    assert (body["year"], body["runtime_minutes"]) == (2010, 148)
    assert body["genres"] == ["Action", "Science Fiction"]
    assert body["poster_url"] == "https://image.tmdb.org/t/p/w500/inception.jpg"
    availability = body["availability"]
    offers = availability["offers"]
    assert [o["name"] for o in offers["stream"]] == ["Netflix"]
    assert [o["name"] for o in offers["rent"]] == ["Amazon Video", "Apple TV"]  # by priority
    assert [o["name"] for o in offers["buy"]] == ["Apple TV"]
    assert [o["name"] for o in offers["free"]] == ["Tubi TV", "Pluto TV"]  # ads merged, no dupes
    assert availability["has_offers"] is True
    assert offers["stream"][0]["key"] == "tmdb:8"
    assert offers["stream"][0]["source"] == "tmdb"
    assert offers["stream"][0]["url"] is None  # no links to TMDB's watch page
    assert "watch_page_url" not in availability
    assert availability["available_in"] == ["GB"]  # DE has offers but isn't enabled
    assert "JustWatch" in body["attribution"]


def test_country_without_offers(client: TestClient, inception: FakeTmdb) -> None:

    availability = client.get("/v1/titles/movie/27205", params={"country": "il"}).json()[
        "availability"
    ]

    assert availability["country"] == "IL"
    assert availability["has_offers"] is False
    assert availability["offers"] == {"stream": [], "rent": [], "buy": [], "free": []}
    assert availability["available_in"] == ["US", "GB"]


def test_hebrew_title_falls_back_to_english_overview(
    client: TestClient, inception: FakeTmdb
) -> None:

    body = client.get("/v1/titles/movie/27205", params={"country": "IL", "lang": "he"}).json()

    assert body["language"] == "he-IL"
    assert body["title"] == "התחלה"
    assert body["original_title"] == "Inception"
    assert body["genres"] == ["אקשן", "מדע בדיוני"]
    assert body["overview"].startswith("Cobb")


def test_palette_from_poster(client: TestClient, inception: FakeTmdb) -> None:
    palette = client.get("/v1/titles/movie/27205", params={"country": "US"}).json()["palette"]
    assert len(palette) == 2
    assert palette[0].startswith("#c")  # red (0xc8) dominates


def test_switching_country_reuses_cached_tmdb_data(client: TestClient, inception: FakeTmdb) -> None:
    for country in ("US", "GB", "IL"):
        assert client.get("/v1/titles/movie/27205", params={"country": country}).status_code == 200
    assert len(inception.calls(MOVIE_PROVIDERS)) == 1
    assert len(inception.calls(MOVIE)) == 1
    assert len(inception.calls(POSTER)) == 1


def test_tv_show(client: TestClient, fake_tmdb: FakeTmdb) -> None:
    fake_tmdb.add_fixture("/3/tv/1399", "tv_1399_en-US.json")
    fake_tmdb.add_fixture("/3/tv/1399/watch/providers", "tv_1399_providers.json")

    body = client.get("/v1/titles/tv/1399", params={"country": "IL"}).json()

    assert body["media_type"] == "tv"
    assert (body["title"], body["year"], body["runtime_minutes"]) == ("Game of Thrones", 2011, 60)
    assert body["number_of_seasons"] == 8
    assert body["palette"] == []  # no poster
    assert [o["name"] for o in body["availability"]["offers"]["stream"]] == ["Max"]


@pytest.mark.parametrize("country", ["DE", "FR", "XX"])
def test_country_outside_registry_is_rejected(client: TestClient, country: str) -> None:
    response = client.get("/v1/titles/movie/27205", params={"country": country})
    assert response.status_code == 422
    assert "Supported: IL, US, GB" in response.json()["detail"]


def test_country_is_required(client: TestClient) -> None:
    assert client.get("/v1/titles/movie/27205").status_code == 422


def test_bad_media_type_is_rejected(client: TestClient) -> None:
    assert client.get("/v1/titles/person/1", params={"country": "US"}).status_code == 422


def test_unknown_title_is_404(client: TestClient) -> None:
    response = client.get("/v1/titles/movie/999999", params={"country": "US"})
    assert response.status_code == 404
    assert response.json() == {
        "error": {"code": "title_not_found", "message": "No such movie or TV show."}
    }
