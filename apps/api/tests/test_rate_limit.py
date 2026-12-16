import fakeredis
import httpx2
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.conftest import FakeTmdb


def _client(limit: int, fake_tmdb: FakeTmdb) -> TestClient:
    settings = Settings(_env_file=None, tmdb_api_read_token="t", rate_limit_per_minute=limit)
    app = create_app(
        settings,
        tmdb_transport=httpx2.MockTransport(fake_tmdb.handler),
        redis=fakeredis.FakeAsyncRedis(),
    )
    return TestClient(app)


def test_requests_over_the_limit_get_429(fake_tmdb: FakeTmdb) -> None:
    with _client(3, fake_tmdb) as client:
        statuses = [client.get("/v1/geo").status_code for _ in range(4)]
        limited = client.get("/v1/geo")

    assert statuses == [200, 200, 200, 429]
    assert limited.json()["error"]["code"] == "rate_limited"
    assert 0 < int(limited.headers["Retry-After"]) <= 60


def test_remaining_header(fake_tmdb: FakeTmdb) -> None:
    with _client(5, fake_tmdb) as client:
        response = client.get("/v1/geo")
    assert response.headers["X-RateLimit-Remaining"] == "4"


def test_health_is_not_limited(fake_tmdb: FakeTmdb) -> None:
    with _client(1, fake_tmdb) as client:
        assert all(client.get("/health").status_code == 200 for _ in range(5))
