"""GET /v1/services: the services a visitor can mark as theirs."""

from collections.abc import AsyncIterator, Iterator
from typing import Any

import fakeredis
import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import StaticPool

from app.catalog import repository
from app.catalog.base import SourceInfo
from app.core.config import Settings
from app.db.models import Base
from app.db.session import make_sessionmaker
from app.main import create_app
from tests.conftest import FakeTmdb


def provider(pid: int, name: str, priorities: dict[str, int]) -> dict[str, Any]:
    return {
        "provider_id": pid,
        "provider_name": name,
        "logo_path": f"/{pid}.png",
        "display_priority": 99,
        "display_priorities": priorities,
    }


@pytest.fixture
def providers(fake_tmdb: FakeTmdb) -> FakeTmdb:
    netflix = provider(8, "Netflix ", {"IL": 0, "US": 3})
    apple = provider(2, "Apple TV", {"IL": 3, "US": 8})
    disney = provider(337, "Disney Plus", {"US": 9})
    fake_tmdb.add(
        "/3/watch/providers/movie",
        {"results": [apple, netflix]},
        when={"watch_region": "IL"},
    )
    fake_tmdb.add("/3/watch/providers/tv", {"results": [netflix]}, when={"watch_region": "IL"})
    fake_tmdb.add(
        "/3/watch/providers/movie",
        {"results": [disney, apple, netflix]},
        when={"watch_region": "US"},
    )
    fake_tmdb.add("/3/watch/providers/tv", {"results": []}, when={"watch_region": "US"})
    return fake_tmdb


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(
        "sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = make_sessionmaker(engine)
    async with sessions() as session:
        for info in (
            SourceInfo("freetv", "FreeTV", "FreeTV", "IL", "https://www.freetv.tv/"),
            SourceInfo(
                "disney_plus",
                "Disney+",
                "Disney+",
                "IL",
                "https://www.disneyplus.com/",
                estimated=True,
                tmdb_provider_id=337,
            ),
            SourceInfo("elsewhere", "Elsewhere", "Elsewhere", "US", "https://example.com/"),
        ):
            await repository.upsert_source(session, info)
        await session.commit()
    yield engine
    await engine.dispose()


@pytest.fixture
def client(
    settings: Settings, providers: FakeTmdb, engine: AsyncEngine, anyio_backend: str
) -> Iterator[TestClient]:
    app = create_app(
        settings,
        tmdb_transport=httpx2.MockTransport(providers.handler),
        redis=fakeredis.FakeAsyncRedis(),
        db_engine=engine,
    )
    with TestClient(app) as test_client:
        yield test_client


def keys(body: dict[str, Any]) -> list[str]:
    return [s["key"] for s in body["services"]]


def test_catalog_services_first_then_tmdb_by_display_order(client: TestClient) -> None:
    body = client.get("/v1/services", params={"country": "il", "lang": "he"}).json()

    assert body["country"] == "IL"
    assert keys(body) == ["catalog:freetv", "catalog:disney_plus", "tmdb:8", "tmdb:2"]
    netflix = body["services"][2]
    assert netflix["name"] == "Netflix"  # trimmed, listed once across movie + tv
    assert netflix["logo_url"] == "https://image.tmdb.org/t/p/w92/8.png"
    assert body["services"][1]["estimated"] is True


def test_tmdb_listing_wins_over_a_catalog_estimate(client: TestClient) -> None:
    """In the US, TMDB knows Disney+ itself; our IL-only sources don't appear at all."""
    body = client.get("/v1/services", params={"country": "US"}).json()
    assert keys(body) == ["catalog:elsewhere", "tmdb:8", "tmdb:2", "tmdb:337"]


def test_unknown_country_is_rejected(client: TestClient) -> None:
    assert client.get("/v1/services", params={"country": "DE"}).status_code == 422


def test_services_listed_without_a_database(settings: Settings, providers: FakeTmdb) -> None:
    app = create_app(
        settings,
        tmdb_transport=httpx2.MockTransport(providers.handler),
        redis=fakeredis.FakeAsyncRedis(),
    )
    with TestClient(app) as test_client:
        body = test_client.get("/v1/services", params={"country": "IL"}).json()
    assert keys(body) == ["tmdb:8", "tmdb:2"]
