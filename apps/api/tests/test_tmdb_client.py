import httpx2
import pytest

from app.clients.tmdb import (
    TmdbClient,
    TmdbNotConfiguredError,
    TmdbNotFoundError,
    TmdbUnavailableError,
)
from tests.conftest import FakeTmdb

pytestmark = pytest.mark.anyio

SEARCH = "/3/search/multi"


def make_client(fake: FakeTmdb, token: str | None = "secret-token") -> TmdbClient:
    return TmdbClient(
        token,
        base_url="https://api.themoviedb.org/3",
        image_base_url="https://image.tmdb.org/t/p",
        max_retries=2,
        transport=httpx2.MockTransport(fake.handler),
    )


async def test_sends_bearer_token_and_params(fake_tmdb: FakeTmdb) -> None:
    fake_tmdb.add(SEARCH, {"results": []})
    client = make_client(fake_tmdb)

    await client.search_multi("Inception", "en-US")

    request = fake_tmdb.requests[0]
    assert request.headers["Authorization"] == "Bearer secret-token"
    assert request.url.params["query"] == "Inception"
    assert request.url.params["language"] == "en-US"
    assert request.url.params["include_adult"] == "false"


async def test_retries_server_errors_then_succeeds(fake_tmdb: FakeTmdb) -> None:
    fake_tmdb.add(SEARCH, status=503)
    fake_tmdb.add(SEARCH, status=429, headers={"Retry-After": "1"})
    fake_tmdb.add(SEARCH, {"results": [{"id": 1}]})

    result = await make_client(fake_tmdb).search_multi("x", "en-US")

    assert result == {"results": [{"id": 1}]}
    assert len(fake_tmdb.calls(SEARCH)) == 3


async def test_gives_up_after_max_retries(fake_tmdb: FakeTmdb) -> None:
    fake_tmdb.add(SEARCH, status=500)

    with pytest.raises(TmdbUnavailableError):
        await make_client(fake_tmdb).search_multi("x", "en-US")
    assert len(fake_tmdb.calls(SEARCH)) == 3  # first try + 2 retries


async def test_retries_network_errors(fake_tmdb: FakeTmdb) -> None:
    attempts = 0

    def flaky(request: httpx2.Request) -> httpx2.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx2.ConnectError("boom", request=request)
        return httpx2.Response(200, json={"ok": True})

    client = TmdbClient(
        "t",
        base_url="https://api.themoviedb.org/3",
        image_base_url="https://image.tmdb.org/t/p",
        transport=httpx2.MockTransport(flaky),
    )
    assert await client.search_multi("x", "en-US") == {"ok": True}
    assert attempts == 2


async def test_404_is_not_found_and_not_retried(fake_tmdb: FakeTmdb) -> None:
    with pytest.raises(TmdbNotFoundError):
        await make_client(fake_tmdb).details("movie", 999999, "en-US")
    assert len(fake_tmdb.requests) == 1


async def test_bad_credentials_are_not_retried(fake_tmdb: FakeTmdb) -> None:
    fake_tmdb.add(SEARCH, status=401)
    with pytest.raises(TmdbUnavailableError):
        await make_client(fake_tmdb).search_multi("x", "en-US")
    assert len(fake_tmdb.requests) == 1


async def test_missing_token_fails_without_calling_tmdb(fake_tmdb: FakeTmdb) -> None:
    with pytest.raises(TmdbNotConfiguredError):
        await make_client(fake_tmdb, token=None).search_multi("x", "en-US")
    assert fake_tmdb.requests == []


async def test_image_download_does_not_send_token(fake_tmdb: FakeTmdb) -> None:
    fake_tmdb.add("/t/p/w185/poster.jpg", content=b"img")
    data = await make_client(fake_tmdb).fetch_image("/poster.jpg", "w185")
    assert data == b"img"
    assert "Authorization" not in fake_tmdb.requests[0].headers


def test_image_url() -> None:
    client = make_client(FakeTmdb())
    assert client.image_url("/a.jpg", "w92") == "https://image.tmdb.org/t/p/w92/a.jpg"
    assert client.image_url(None, "w92") is None
