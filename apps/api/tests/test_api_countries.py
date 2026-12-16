import fakeredis
import httpx2
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.conftest import FakeTmdb

REGIONS = "/3/watch/providers/regions"


def test_countries_in_english(client: TestClient, fake_tmdb: FakeTmdb) -> None:
    fake_tmdb.add_fixture(REGIONS, "regions_en-US.json")

    body = client.get("/v1/countries").json()

    assert body["default"] == "US"
    assert [c["code"] for c in body["countries"]] == ["IL", "US", "GB"]  # DE not enabled
    assert body["countries"][2] == {
        "code": "GB",
        "name": "United Kingdom",
        "english_name": "United Kingdom",
    }


def test_countries_in_hebrew(client: TestClient, fake_tmdb: FakeTmdb) -> None:
    fake_tmdb.add_fixture(REGIONS, "regions_he-IL.json")

    body = client.get("/v1/countries", params={"lang": "he"}).json()

    assert fake_tmdb.requests[0].url.params["language"] == "he-IL"
    assert [c["name"] for c in body["countries"]] == ["ישראל", "ארצות הברית", "הממלכה המאוחדת"]


def test_countries_still_served_when_tmdb_is_down(client: TestClient, fake_tmdb: FakeTmdb) -> None:
    fake_tmdb.add(REGIONS, status=503)

    response = client.get("/v1/countries")

    assert response.status_code == 200
    assert [c["code"] for c in response.json()["countries"]] == ["IL", "US", "GB"]


def test_country_unknown_to_tmdb_is_dropped(client: TestClient, fake_tmdb: FakeTmdb) -> None:
    fake_tmdb.add(REGIONS, {"results": [{"iso_3166_1": "US", "english_name": "United States"}]})
    codes = [c["code"] for c in client.get("/v1/countries").json()["countries"]]
    assert codes == ["US"]


def test_geo_detected_and_enabled(client: TestClient) -> None:
    body = client.get("/v1/geo", headers={"CF-IPCountry": "gb"}).json()
    assert body == {"detected": "GB", "country": "GB", "is_supported": True}


def test_geo_unsupported_country_falls_back(client: TestClient) -> None:
    assert client.get("/v1/geo", headers={"x-vercel-ip-country": "FR"}).json() == {
        "detected": "FR",
        "country": "US",
        "is_supported": False,
    }
    assert (
        client.get("/v1/geo", params={"lang": "he"}, headers={"CF-IPCountry": "FR"}).json()[
            "country"
        ]
        == "IL"
    )


def test_geo_without_headers(client: TestClient) -> None:
    response = client.get("/v1/geo", headers={"CF-IPCountry": "XX"})
    assert response.json() == {"detected": None, "country": "US", "is_supported": False}
    assert response.headers["Cache-Control"] == "private, no-store"


def test_missing_token_returns_503(fake_tmdb: FakeTmdb) -> None:
    settings = Settings(_env_file=None, tmdb_api_read_token=None, rate_limit_per_minute=0)
    app = create_app(
        settings,
        tmdb_transport=httpx2.MockTransport(fake_tmdb.handler),
        redis=fakeredis.FakeAsyncRedis(),
    )
    with TestClient(app) as client:
        response = client.get("/v1/search", params={"q": "Inception"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "provider_not_configured"
    assert fake_tmdb.requests == []
