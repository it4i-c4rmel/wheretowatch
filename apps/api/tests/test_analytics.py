"""Analytics: privacy helpers, the batched writer and POST /v1/events (SQLite, no network)."""

from collections.abc import AsyncIterator, Iterator
from datetime import UTC, date, datetime
from typing import Any

import fakeredis
import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import StaticPool

from app.analytics import privacy
from app.analytics.writer import EventWriter
from app.core.cache import Cache
from app.core.config import Settings
from app.db.models import Base, CountryChange, SearchEvent, ServiceClick, TitleView
from app.db.session import make_sessionmaker
from app.main import create_app
from tests.conftest import FakeTmdb

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
PHONE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1"
)
DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/140.0 Safari/537.36"
)


def sqlite_engine() -> AsyncEngine:
    return create_async_engine(
        "sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    engine = sqlite_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


async def count(engine: AsyncEngine, model: type[Base]) -> int:
    async with make_sessionmaker(engine)() as session:
        return await session.scalar(select(func.count()).select_from(model)) or 0


async def all_rows(engine: AsyncEngine, model: type[Base]) -> list[Any]:
    async with make_sessionmaker(engine)() as session:
        return list(await session.scalars(select(model).order_by(model.id)))


# --- privacy helpers ------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "stored"),
    [
        ("Spider-Man", "spiderman"),
        ("  The   Godfather ", "the godfather"),
        ("הַסַּנְדָּק", "הסנדק"),  # niqqud stripped
        ("1917", "1917"),
        ("2001 a space odyssey", "2001 a space odyssey"),
        ("Fahrenheit 451", "fahrenheit 451"),
        ("dana@example.com", None),
        ("054-1234567", None),
        ("call 054 123 4567", None),
        ("123456789", None),  # an ID number
        ("x" * 101, None),
        ("!!!", None),
    ],
)
def test_storable_query(raw: str, stored: str | None) -> None:
    assert privacy.storable_query(raw) == stored


def test_device_type() -> None:
    assert privacy.device_type(PHONE_UA) == "mobile"
    assert privacy.device_type(DESKTOP_UA) == "desktop"
    assert privacy.device_type("Mozilla/5.0 (iPad; CPU OS 18_0 like Mac OS X)") == "tablet"
    assert privacy.device_type("Mozilla/5.0 (Linux; Android 14; SM-X710)") == "tablet"
    assert privacy.device_type("Mozilla/5.0 (Linux; Android 14; Pixel 8) Mobile") == "mobile"


def test_bots_and_opt_outs() -> None:
    assert privacy.is_bot("Googlebot/2.1 (+http://www.google.com/bot.html)")
    assert privacy.is_bot("Mozilla/5.0 HeadlessChrome/140.0")
    assert privacy.is_bot("python-httpx/0.28")
    assert privacy.is_bot("")
    assert not privacy.is_bot(PHONE_UA)
    assert privacy.opted_out({"sec-gpc": "1"})
    assert privacy.opted_out({"dnt": "1"})
    assert not privacy.opted_out({"dnt": "0"})


@pytest.mark.anyio
async def test_daily_salt_is_shared_per_day_and_differs_across_days() -> None:
    cache = Cache(fakeredis.FakeAsyncRedis())
    today = await privacy.daily_salt(cache, date(2026, 12, 16))
    assert today is not None and len(today) == 32
    assert await privacy.daily_salt(cache, date(2026, 12, 16)) == today
    assert await privacy.daily_salt(cache, date(2026, 12, 17)) != today
    assert await privacy.daily_salt(Cache(None), date(2026, 12, 16)) is None


def test_visitor_hash() -> None:
    a = privacy.visitor_hash("salt-1", "203.0.113.5", PHONE_UA)
    assert a is not None and len(a) == 16 and "203" not in a
    assert privacy.visitor_hash("salt-1", "203.0.113.5", PHONE_UA) == a
    assert privacy.visitor_hash("salt-2", "203.0.113.5", PHONE_UA) != a  # next day
    assert privacy.visitor_hash("salt-1", "203.0.113.6", PHONE_UA) != a
    assert privacy.visitor_hash(None, "203.0.113.5", PHONE_UA) is None
    assert privacy.visitor_hash("salt-1", None, PHONE_UA) is None


# --- writer ---------------------------------------------------------------------


def view(tmdb_id: int) -> tuple[type[Base], dict[str, Any]]:
    return (
        TitleView,
        {
            "occurred_at": NOW,
            "visitor_hash": "v",
            "ui_locale": "en",
            "country_code": "IL",
            "device": "mobile",
            "media_type": "movie",
            "tmdb_id": tmdb_id,
            "available": True,
            "offers_count": 2,
        },
    )


@pytest.mark.anyio
async def test_writer_writes_in_batches(engine: AsyncEngine) -> None:
    writer = EventWriter(make_sessionmaker(engine), batch_size=3)
    assert writer.submit([view(n) for n in range(1, 8)]) == 7
    assert await count(engine, TitleView) == 0  # nothing touches the database on submit

    assert await writer.flush() == 7
    assert writer.pending == 0
    assert [r.tmdb_id for r in await all_rows(engine, TitleView)] == list(range(1, 8))


@pytest.mark.anyio
async def test_writer_drops_when_the_queue_is_full(engine: AsyncEngine) -> None:
    writer = EventWriter(make_sessionmaker(engine), max_queue=2)
    assert writer.submit([view(1), view(2), view(3)]) == 2
    assert writer.dropped == 1
    await writer.flush()
    assert await count(engine, TitleView) == 2


@pytest.mark.anyio
async def test_writer_survives_a_database_outage() -> None:
    down = create_async_engine("postgresql+asyncpg://x:y@127.0.0.1:1/none")
    writer = EventWriter(make_sessionmaker(down))
    writer.submit([view(1)])
    assert await writer.flush() == 0  # no exception
    assert writer.dropped == 1 and writer.pending == 0
    await down.dispose()


@pytest.mark.anyio
async def test_writer_background_task_and_stop_flush(engine: AsyncEngine) -> None:
    writer = EventWriter(make_sessionmaker(engine), interval_seconds=60)
    writer.start()
    writer.submit([view(1)])
    await writer.stop()  # writes what's left
    assert await count(engine, TitleView) == 1


# --- POST /v1/events ------------------------------------------------------------


@pytest.fixture
def api(
    settings: Settings, fake_tmdb: FakeTmdb, engine: AsyncEngine, anyio_backend: str
) -> Iterator[TestClient]:
    app = create_app(
        settings,
        tmdb_transport=httpx2.MockTransport(fake_tmdb.handler),
        redis=fakeredis.FakeAsyncRedis(),
        db_engine=engine,
    )
    with TestClient(app, headers={"user-agent": PHONE_UA}) as client:
        yield client


def flush(client: TestClient) -> None:
    client.portal.call(client.app.state.events.flush)


BATCH: dict[str, Any] = {
    "lang": "he",
    "country": "il",
    "events": [
        {
            "type": "search",
            "query": "הסנדק",
            "result_count": 8,
            "chosen": {"media_type": "movie", "id": 238},
        },
        {"type": "search", "query": "054-1234567", "result_count": 0},
        {
            "type": "title_view",
            "title": {"media_type": "movie", "id": 238},
            "available": True,
            "offers_count": 3,
        },
        {"type": "country_change", "from_country": "us", "auto_detected": True},
        {
            "type": "service_click",
            "title": {"media_type": "movie", "id": 238},
            "offer_key": "catalog:lev_vod",
            "offer_type": "rent",
        },
    ],
}


@pytest.mark.anyio
async def test_events_are_recorded(api: TestClient, engine: AsyncEngine) -> None:
    response = api.post("/v1/events", json=BATCH)
    assert response.status_code == 204
    assert response.headers["cache-control"] == "no-store"
    flush(api)

    searches = await all_rows(engine, SearchEvent)
    assert [(s.query_norm, s.query_language, s.result_count) for s in searches] == [
        ("הסנדק", "he-IL", 8),
        (None, "he-IL", 0),  # a phone number is never stored (Hebrew UI: he-IL)
    ]
    assert (searches[0].chosen_media_type, searches[0].chosen_tmdb_id) == ("movie", 238)
    assert all((s.country_code, s.ui_locale, s.device) == ("IL", "he", "mobile") for s in searches)

    (title_view,) = await all_rows(engine, TitleView)
    assert (title_view.tmdb_id, title_view.available, title_view.offers_count) == (238, True, 3)
    (change,) = await all_rows(engine, CountryChange)
    assert (change.from_code, change.country_code, change.was_auto_detected) == ("US", "IL", True)
    (click,) = await all_rows(engine, ServiceClick)
    assert (click.offer_key, click.offer_type) == ("catalog:lev_vod", "rent")

    hashes = {s.visitor_hash for s in searches} | {title_view.visitor_hash}
    assert len(hashes) == 1 and None not in hashes  # one visitor, hashed


@pytest.mark.anyio
async def test_same_visitor_same_hash_other_browser_other_hash(
    api: TestClient, engine: AsyncEngine
) -> None:
    one = {"lang": "en", "country": "US", "events": [BATCH["events"][2]]}
    api.post("/v1/events", json=one)
    api.post("/v1/events", json=one)
    api.post("/v1/events", json=one, headers={"user-agent": DESKTOP_UA})
    flush(api)
    views = await all_rows(engine, TitleView)
    assert views[0].visitor_hash == views[1].visitor_hash != views[2].visitor_hash
    assert views[2].device == "desktop"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "headers",
    [
        {"sec-gpc": "1"},
        {"dnt": "1"},
        {"user-agent": "Googlebot/2.1 (+http://www.google.com/bot.html)"},
    ],
)
async def test_opted_out_and_bots_are_not_recorded(
    api: TestClient, engine: AsyncEngine, headers: dict[str, str]
) -> None:
    assert api.post("/v1/events", json=BATCH, headers=headers).status_code == 204
    flush(api)
    assert await count(engine, SearchEvent) == 0
    assert await count(engine, TitleView) == 0


@pytest.mark.parametrize(
    "change",
    [
        {"country": "FR"},
        {"lang": "fr"},
        {"events": []},
        {"events": [BATCH["events"][2]] * 21},
        {"events": [{"type": "country_change", "from_country": "FR", "auto_detected": False}]},
        {"events": [{**BATCH["events"][4], "offer_key": "https://evil.example"}]},
        {"events": [{"type": "unknown"}]},
    ],
)
def test_invalid_batches_are_rejected(api: TestClient, change: dict[str, Any]) -> None:
    assert api.post("/v1/events", json=BATCH | change).status_code == 422


def test_without_a_database_events_are_accepted_and_dropped(client: TestClient) -> None:
    assert client.app.state.events is None
    assert client.post("/v1/events", json=BATCH).status_code == 204
