"""GET /v1/availability: which services have each search result."""

from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime
from typing import Any

import fakeredis
import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import StaticPool

from app.catalog import repository
from app.catalog.base import CatalogEntry, SourceInfo
from app.core.config import Settings
from app.db.models import Base, CatalogItem
from app.db.session import make_sessionmaker
from app.main import create_app
from tests.conftest import FakeTmdb

NOW = datetime(2026, 12, 23, tzinfo=UTC)
NETFLIX = {"provider_id": 8, "provider_name": "Netflix ", "display_priority": 0}
APPLE = {"provider_id": 2, "provider_name": "Apple TV", "display_priority": 3}
DISNEY = {"provider_id": 337, "provider_name": "Disney Plus", "display_priority": 9}


def providers_path(media_type: str, tmdb_id: int) -> str:
    return f"/3/{media_type}/{tmdb_id}/watch/providers"


@pytest.fixture
def tmdb(fake_tmdb: FakeTmdb) -> FakeTmdb:
    fake_tmdb.add(
        providers_path("movie", 1),
        {"results": {"IL": {"buy": [APPLE], "rent": [APPLE], "flatrate": [NETFLIX]}, "US": {}}},
    )
    # Same id as the movie above: ids are only unique per media type.
    fake_tmdb.add(providers_path("tv", 1), {"results": {"US": {"flatrate": [NETFLIX]}}})
    fake_tmdb.add(providers_path("movie", 2), {"results": {"IL": {"flatrate": [DISNEY]}}})
    return fake_tmdb


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(
        "sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with make_sessionmaker(engine)() as session:
        lev = SourceInfo("lev_vod", "Lev VOD", "לב VOD", "IL", "https://ticket.lev.co.il/")
        disney = SourceInfo(
            "disney_plus",
            "Disney+",
            "Disney+",
            "IL",
            "https://www.disneyplus.com/",
            estimated=True,
            tmdb_provider_id=337,
        )
        for info, offer_type, ids in ((lev, "rent", (1,)), (disney, "stream", (1, 2))):
            await repository.upsert_source(session, info)
            entries = [CatalogEntry(str(i), "movie", offer_type, title_en=f"Film {i}") for i in ids]
            await repository.apply_sync(session, info.key, entries, NOW)
        for item in await session.scalars(select(CatalogItem)):
            item.match_status, item.tmdb_id = "matched", int(item.external_id)
        await session.commit()
    yield engine
    await engine.dispose()


@pytest.fixture
def client(
    settings: Settings, tmdb: FakeTmdb, engine: AsyncEngine, anyio_backend: str
) -> Iterator[TestClient]:
    app = create_app(
        settings,
        tmdb_transport=httpx2.MockTransport(tmdb.handler),
        redis=fakeredis.FakeAsyncRedis(),
        db_engine=engine,
    )
    with TestClient(app) as test_client:
        yield test_client


def ask(client: TestClient, titles: str, country: str = "IL", lang: str = "en") -> httpx2.Response:
    return client.get(
        "/v1/availability", params={"titles": titles, "country": country, "lang": lang}
    )


def by_title(body: dict[str, Any]) -> dict[str, list[tuple[str, str]]]:
    return {
        f"{t['media_type']}:{t['id']}": [(s["key"], s["offer_type"]) for s in t["services"]]
        for t in body["titles"]
    }


def test_each_title_lists_its_services_once_by_the_cheapest_way(client: TestClient) -> None:
    response = ask(client, "movie:1,tv:1,movie:2")

    assert response.status_code == 200
    assert by_title(response.json()) == {
        "movie:1": [
            ("tmdb:8", "stream"),
            ("catalog:disney_plus", "stream"),
            ("tmdb:2", "rent"),  # also for sale: listed once
            ("catalog:lev_vod", "rent"),
        ],
        "tv:1": [],  # known, but nowhere in Israel; the movie's offers don't leak in
        "movie:2": [("tmdb:337", "stream")],  # TMDB's data wins over the estimate
    }
    services = response.json()["titles"][0]["services"]
    assert [s["name"] for s in services] == ["Netflix", "Disney+", "Apple TV", "Lev VOD"]
    assert [s["estimated"] for s in services] == [False, True, False, False]
    assert "JustWatch" in response.json()["attribution"]
    assert "max-age" in response.headers["Cache-Control"]


def test_country_and_language(client: TestClient) -> None:
    assert by_title(ask(client, "movie:1,tv:1", country="US").json()) == {
        "movie:1": [],
        "tv:1": [("tmdb:8", "stream")],
    }
    services = ask(client, "movie:1", lang="he").json()["titles"][0]["services"]
    assert services[-1]["name"] == "לב VOD"


def test_a_title_tmdb_cannot_answer_for_is_left_out(client: TestClient) -> None:
    response = ask(client, "movie:1,movie:999")
    assert list(by_title(response.json())) == ["movie:1"]
    assert response.headers["Cache-Control"] == "no-store"  # so the gap isn't remembered


def test_repeated_titles_and_calls_reach_tmdb_once(client: TestClient, tmdb: FakeTmdb) -> None:
    assert len(ask(client, "movie:1,movie:1").json()["titles"]) == 1
    ask(client, "movie:1", country="US")
    assert len(tmdb.calls(providers_path("movie", 1))) == 1


@pytest.mark.parametrize(
    "titles",
    [
        "",
        "movie",
        "movie:0",
        "person:5",
        "movie:1,",
        "movie:1;tv:2",
        ",".join(f"tv:{i}" for i in range(1, 10)),  # one too many
    ],
)
def test_malformed_lists_are_rejected(client: TestClient, titles: str) -> None:
    assert ask(client, titles).status_code == 422


def test_unknown_country_is_rejected(client: TestClient) -> None:
    assert ask(client, "movie:1", country="FR").status_code == 422


def test_works_while_the_database_is_down(settings: Settings, tmdb: FakeTmdb) -> None:
    app = create_app(
        settings,
        tmdb_transport=httpx2.MockTransport(tmdb.handler),
        redis=fakeredis.FakeAsyncRedis(),
        db_engine=create_async_engine("postgresql+asyncpg://x:y@127.0.0.1:1/none"),
    )
    with TestClient(app) as test_client:
        body = ask(test_client, "movie:1").json()
    assert by_title(body) == {"movie:1": [("tmdb:8", "stream"), ("tmdb:2", "rent")]}
