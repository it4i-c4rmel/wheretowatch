import json
from collections.abc import Iterator
from io import BytesIO
from pathlib import Path
from typing import Any

import fakeredis
import httpx2
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import app.clients.tmdb as tmdb_module
from app.core.config import Settings
from app.main import create_app

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def make_image(colors: list[tuple[int, int, int]], size: int = 60) -> bytes:
    """A PNG made of vertical stripes, one per color, equal widths."""
    img = Image.new("RGB", (size, size))
    stripe = size // len(colors)
    for i, color in enumerate(colors):
        img.paste(color, (i * stripe, 0, (i + 1) * stripe, size))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class FakeTmdb:
    """Stands in for TMDB over a mock transport: serves canned responses, records requests.

    Routes are keyed by URL path (e.g. "/3/search/multi") plus optional query params
    that must match (`when`). A route given several responses serves them in order,
    then keeps repeating the last one. Unknown routes get TMDB's 404.
    """

    def __init__(self) -> None:
        self.requests: list[httpx2.Request] = []
        self._routes: list[tuple[str, dict[str, str], list[httpx2.Response]]] = []

    def add(
        self,
        path: str,
        json_body: Any = None,
        *,
        status: int = 200,
        content: bytes | None = None,
        headers: dict[str, str] | None = None,
        when: dict[str, str] | None = None,
    ) -> None:
        if content is not None:
            response = httpx2.Response(status, content=content, headers=headers)
        else:
            response = httpx2.Response(status, json=json_body, headers=headers)
        match = when or {}
        for route_path, route_match, queue in self._routes:
            if route_path == path and route_match == match:
                queue.append(response)
                return
        self._routes.append((path, match, [response]))

    def add_fixture(self, path: str, fixture: str, *, when: dict[str, str] | None = None) -> None:
        self.add(path, load_fixture(fixture), when=when)

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        for path, match, queue in self._routes:
            if path == request.url.path and all(
                request.url.params.get(k) == v for k, v in match.items()
            ):
                return queue.pop(0) if len(queue) > 1 else queue[0]
        return httpx2.Response(404, json={"status_message": "not found"})

    def calls(self, path: str) -> list[httpx2.Request]:
        return [r for r in self.requests if r.url.path == path]


@pytest.fixture(autouse=True)
def no_retry_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    async def instant(_: float) -> None:
        return None

    monkeypatch.setattr(tmdb_module, "_sleep", instant)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        tmdb_api_read_token="test-token",
        rate_limit_per_minute=0,
        database_url="",  # catalog tests pass their own SQLite engine
    )


@pytest.fixture
def fake_tmdb() -> FakeTmdb:
    return FakeTmdb()


@pytest.fixture
def redis() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis()


@pytest.fixture
def client(
    settings: Settings, fake_tmdb: FakeTmdb, redis: fakeredis.FakeAsyncRedis
) -> Iterator[TestClient]:
    app = create_app(settings, tmdb_transport=httpx2.MockTransport(fake_tmdb.handler), redis=redis)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
