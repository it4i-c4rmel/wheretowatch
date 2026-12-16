from fastapi.testclient import TestClient

from tests.conftest import FakeTmdb

SEARCH = "/3/search/multi"


def test_english_search_returns_movies_and_tv_only(client: TestClient, fake_tmdb: FakeTmdb) -> None:
    fake_tmdb.add_fixture(SEARCH, "search_inception_en.json")

    response = client.get("/v1/search", params={"q": "Inception"})

    assert response.status_code == 200
    body = response.json()
    assert body["language"] == "en-US"
    assert [(r["id"], r["media_type"]) for r in body["results"]] == [
        (27205, "movie"),
        (64122, "tv"),
    ]
    movie = body["results"][0]
    assert movie["title"] == "Inception"
    assert movie["year"] == 2010
    assert movie["poster_url"] == "https://image.tmdb.org/t/p/w92/inception.jpg"
    tv = body["results"][1]
    assert tv["year"] is None and tv["poster_url"] is None
    assert fake_tmdb.requests[0].url.params["language"] == "en-US"
    assert response.headers["Cache-Control"] == "public, max-age=300"


def test_hebrew_query_searches_in_hebrew(client: TestClient, fake_tmdb: FakeTmdb) -> None:
    fake_tmdb.add_fixture(SEARCH, "search_godfather_he.json")

    body = client.get("/v1/search", params={"q": "הסנדק", "lang": "en"}).json()

    assert body["language"] == "he-IL"
    assert fake_tmdb.requests[0].url.params["language"] == "he-IL"
    item = body["results"][0]
    assert (item["title"], item["original_title"], item["year"]) == ("הסנדק", "The Godfather", 1972)


def test_hebrew_ui_searches_latin_text_in_hebrew(client: TestClient, fake_tmdb: FakeTmdb) -> None:
    fake_tmdb.add_fixture(SEARCH, "search_inception_en.json")
    client.get("/v1/search", params={"q": "Inception", "lang": "he"})
    assert fake_tmdb.requests[0].url.params["language"] == "he-IL"


def test_niqqud_is_stripped_before_searching(client: TestClient, fake_tmdb: FakeTmdb) -> None:
    fake_tmdb.add_fixture(SEARCH, "search_godfather_he.json")
    client.get("/v1/search", params={"q": "הַסַּנְדָּק"})
    assert fake_tmdb.requests[0].url.params["query"] == "הסנדק"


def test_results_are_cached_across_query_variants(client: TestClient, fake_tmdb: FakeTmdb) -> None:
    fake_tmdb.add_fixture(SEARCH, "search_inception_en.json")

    first = client.get("/v1/search", params={"q": "Inception"}).json()
    second = client.get("/v1/search", params={"q": "  INCEPTION "}).json()

    assert first["results"] == second["results"]
    assert len(fake_tmdb.calls(SEARCH)) == 1


def test_too_short_query_skips_tmdb(client: TestClient, fake_tmdb: FakeTmdb) -> None:
    body = client.get("/v1/search", params={"q": " a "}).json()
    assert body["results"] == []
    assert fake_tmdb.requests == []


def test_unknown_lang_is_rejected(client: TestClient) -> None:
    assert client.get("/v1/search", params={"q": "x", "lang": "fr"}).status_code == 422


def test_missing_query_is_rejected(client: TestClient) -> None:
    assert client.get("/v1/search").status_code == 422
