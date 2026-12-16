"""Analytics: privacy helpers, the batched writer and POST /v1/events (SQLite, no network)."""

from collections.abc import AsyncIterator, Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any

import fakeredis
import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import StaticPool

from app.analytics import privacy, rollup
from app.analytics.writer import EventWriter
from app.core.cache import Cache
from app.core.config import Settings
from app.db.models import (
    AnalyticsDaily,
    Base,
    CountryChange,
    SearchDaily,
    SearchEvent,
    ServiceClick,
    TitleDaily,
    TitleView,
)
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


# --- rollups and retention ---------------------------------------------------------


def ev(model: type[Base], at: datetime, visitor: str | None = "v1", **values: Any) -> Any:
    common = {"ui_locale": "en", "country_code": "IL", "device": "mobile"}
    return model(occurred_at=at, visitor_hash=visitor, **(common | values))


def tv(at: datetime, tmdb_id: int = 238, visitor: str | None = "v1", country: str = "IL") -> Any:
    return ev(
        TitleView,
        at,
        visitor,
        media_type="movie",
        tmdb_id=tmdb_id,
        available=True,
        offers_count=1,
        country_code=country,
    )


def click(at: datetime, tmdb_id: int = 238, country: str = "IL") -> Any:
    return ev(
        ServiceClick,
        at,
        media_type="movie",
        tmdb_id=tmdb_id,
        offer_key="catalog:lev_vod",
        offer_type="rent",
        country_code=country,
    )


def srch(at: datetime, query: str | None, results: int, visitor: str = "v1") -> Any:
    return ev(
        SearchEvent, at, visitor, query_norm=query, query_language="en-US", result_count=results
    )


async def seed(engine: AsyncEngine, *rows: Any) -> None:
    async with make_sessionmaker(engine)() as session:
        session.add_all(rows)
        await session.commit()


D1 = datetime(2026, 12, 14, 10, 0, tzinfo=UTC)
D2 = datetime(2026, 12, 15, 23, 59, tzinfo=UTC)


@pytest.mark.anyio
async def test_rollup_per_day_title_and_query(engine: AsyncEngine) -> None:
    await seed(
        engine,
        tv(D1, visitor="a"),
        tv(D1, visitor="a"),
        tv(D1, visitor="b"),
        click(D1),
        srch(D1, "godfather", 8, "a"),
        srch(D1, "zzqx", 0, "c"),
        srch(D1, "zzqx", 0, "c"),
        srch(D1, None, 0, "c"),  # filtered as personal: counted, never listed
        tv(D2, tmdb_id=550, visitor="d", country="US"),
        tv(NOW, visitor="e"),  # today: not finished, not rolled up
    )
    result = await rollup.run_maintenance(make_sessionmaker(engine), NOW, 90)
    assert result.days_rolled_up == [D1.date(), D2.date()] and result.deleted == 0

    daily = {r.day: r for r in await all_rows_by(engine, AnalyticsDaily)}
    d1 = daily[D1.date()]
    assert (d1.visitors, d1.searches, d1.zero_result_searches) == (4, 4, 3)  # v1, a, b, c
    assert (d1.title_views, d1.service_clicks, d1.country_changes) == (3, 1, 0)
    assert daily[D2.date()].title_views == 1

    titles = {(r.day, r.tmdb_id, r.country_code): r for r in await all_rows_by(engine, TitleDaily)}
    godfather = titles[(D1.date(), 238, "IL")]
    assert (godfather.views, godfather.clicks, godfather.visitors) == (3, 1, 2)
    assert titles[(D2.date(), 550, "US")].views == 1

    queries = {(r.day, r.query_norm): r for r in await all_rows_by(engine, SearchDaily)}
    assert set(queries) == {(D1.date(), "godfather"), (D1.date(), "zzqx")}
    assert (queries[(D1.date(), "zzqx")].searches, queries[(D1.date(), "zzqx")].zero_results) == (
        2,
        2,
    )


@pytest.mark.anyio
async def test_rollup_is_repeatable_and_catches_up(engine: AsyncEngine) -> None:
    sessions = make_sessionmaker(engine)
    await seed(engine, tv(D1), tv(D2))
    first = await rollup.run_maintenance(sessions, NOW, 90)
    await seed(engine, tv(D2))  # a late event for yesterday
    again = await rollup.run_maintenance(sessions, NOW, 90)
    assert first.days_rolled_up == [D1.date(), D2.date()]
    assert again.days_rolled_up == [D2.date()]  # yesterday is always rebuilt, D1 is done
    daily = {r.day: r.title_views for r in await all_rows_by(engine, AnalyticsDaily)}
    assert daily == {D1.date(): 1, D2.date(): 2}


@pytest.mark.anyio
async def test_old_raw_events_are_deleted_after_their_rollup(engine: AsyncEngine) -> None:
    old = NOW - timedelta(days=91)
    await seed(engine, tv(old), srch(old, "old", 1), tv(NOW - timedelta(days=89)))
    result = await rollup.run_maintenance(make_sessionmaker(engine), NOW, 90)
    assert result.deleted == 2
    assert await count(engine, TitleView) == 1
    daily = {r.day: r for r in await all_rows_by(engine, AnalyticsDaily)}
    assert daily[old.date()].title_views == 1  # the rollup outlives the raw events


async def all_rows_by(engine: AsyncEngine, model: type[Base]) -> list[Any]:
    async with make_sessionmaker(engine)() as session:
        return list(await session.scalars(select(model)))


# --- stats endpoints ---------------------------------------------------------------

ADMIN = {"x-admin-key": "test-admin-key"}


@pytest.fixture
def stats_api(
    settings: Settings, fake_tmdb: FakeTmdb, engine: AsyncEngine, anyio_backend: str
) -> Iterator[TestClient]:
    fake_tmdb.add_fixture("/3/movie/27205", "movie_27205_en-US.json")
    fake_tmdb.add("/3/movie/550", status=500, json_body={})  # TMDB fails for this one
    app = create_app(
        settings.model_copy(update={"analytics_admin_key": SecretStr("test-admin-key")}),
        tmdb_transport=httpx2.MockTransport(fake_tmdb.handler),
        redis=fakeredis.FakeAsyncRedis(),
        db_engine=engine,
    )
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize("headers", [{}, {"x-admin-key": "wrong"}])
def test_stats_need_the_admin_key(stats_api: TestClient, headers: dict[str, str]) -> None:
    for path in ("/v1/stats/trending", "/v1/stats/searches"):
        response = stats_api.get(path, headers=headers)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthorized"


def test_stats_are_closed_when_no_key_is_configured(client: TestClient) -> None:
    response = client.get("/v1/stats/trending", headers={"x-admin-key": ""})
    assert response.status_code == 401


@pytest.mark.anyio
async def test_trending_weighs_clicks_and_recency(
    stats_api: TestClient, engine: AsyncEngine
) -> None:
    now = datetime.now(UTC)
    hours = lambda h: now - timedelta(hours=h)  # noqa: E731
    await seed(
        engine,
        # 27205: 2 recent views + 1 recent click = 5
        tv(hours(1), 27205),
        tv(hours(2), 27205),
        click(hours(3), 27205),
        # 550: 4 views a day ago (x0.5) + 1 two days ago (x0.25) = 2.25
        *[tv(hours(30), 550) for _ in range(4)],
        tv(hours(60), 550),
        # 238: 9 views in the US, and one too old to count
        *[tv(hours(1), 238, country="US") for _ in range(9)],
        tv(hours(80), 27205),
    )

    il = stats_api.get("/v1/stats/trending", params={"country": "il"}, headers=ADMIN).json()
    assert il["country"] == "IL" and il["window_hours"] == 72
    assert [(i["id"], i["score"], i["views_24h"], i["clicks_24h"]) for i in il["items"]] == [
        (27205, 5.0, 2, 1),
        (550, 2.25, 0, 0),
    ]
    assert il["items"][0]["title"] == "Inception"
    assert il["items"][1]["title"] is None  # TMDB failed: still listed

    everywhere = stats_api.get("/v1/stats/trending", params={"limit": 1}, headers=ADMIN).json()
    assert [i["id"] for i in everywhere["items"]] == [238]

    bad = stats_api.get("/v1/stats/trending", params={"country": "FR"}, headers=ADMIN)
    assert bad.status_code == 422


@pytest.mark.anyio
async def test_search_stats_show_demand_and_gaps(
    stats_api: TestClient, engine: AsyncEngine
) -> None:
    now = datetime.now(UTC)
    await seed(
        engine,
        *[srch(now, "inception", 5) for _ in range(3)],
        *[srch(now, "shtisel s4", 0) for _ in range(2)],
        srch(now, None, 0),
        srch(now - timedelta(days=10), "old news", 0),
    )
    body = stats_api.get("/v1/stats/searches", headers=ADMIN).json()
    assert (body["days"], body["searches"], body["zero_result_searches"]) == (7, 6, 3)
    assert [(q["query"], q["searches"]) for q in body["top"]] == [
        ("inception", 3),
        ("shtisel s4", 2),
    ]
    assert [(q["query"], q["zero_results"]) for q in body["zero_result"]] == [("shtisel s4", 2)]


def test_stats_without_a_database(settings: Settings, fake_tmdb: FakeTmdb) -> None:
    app = create_app(
        settings.model_copy(update={"analytics_admin_key": SecretStr("k")}),
        tmdb_transport=httpx2.MockTransport(fake_tmdb.handler),
        redis=fakeredis.FakeAsyncRedis(),
    )
    with TestClient(app) as client:
        response = client.get("/v1/stats/searches", headers={"x-admin-key": "k"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "stats_unavailable"


# --- public trending row -----------------------------------------------------------


@pytest.mark.anyio
async def test_public_trending_needs_enough_visitors(
    stats_api: TestClient, engine: AsyncEngine, fake_tmdb: FakeTmdb
) -> None:
    fake_tmdb.add("/3/movie/238", {"id": 238, "title": "The Godfather", "poster_path": "/g.jpg"})
    now = datetime.now(UTC) - timedelta(minutes=5)
    await seed(
        engine,
        # 27205: three different visitors -> shown, with year and a w342 poster
        *[tv(now, 27205, visitor=v) for v in ("a", "b", "c")],
        # 238: many views, but one visitor -> never on the public row
        *[tv(now, 238, visitor="solo") for _ in range(10)],
        # 550: three visitors but TMDB fails -> left out
        *[tv(now, 550, visitor=v) for v in ("a", "b", "c")],
        # 27205 in the US doesn't count for IL
        *[tv(now, 27205, visitor=v, country="US") for v in ("x", "y", "z")],
    )

    response = stats_api.get("/v1/trending", params={"country": "IL"})  # no admin key needed
    assert response.status_code == 200
    assert response.headers["cache-control"] == "public, max-age=300"
    body = response.json()
    assert body["country"] == "IL"
    (item,) = body["items"]
    assert (item["id"], item["title"], item["year"]) == (27205, "Inception", 2010)
    assert item["poster_url"].endswith(".jpg") and "/w342/" in item["poster_url"]
    assert "score" not in item  # no numbers in public

    # Admin stats still see every title.
    admin = stats_api.get("/v1/stats/trending", params={"country": "IL"}, headers=ADMIN).json()
    assert {i["id"] for i in admin["items"]} == {27205, 238, 550}

    # Cached: a new view doesn't change the row until the cache expires.
    await seed(engine, *[tv(now, 238, visitor=v) for v in ("p", "q")])
    assert len(stats_api.get("/v1/trending", params={"country": "IL"}).json()["items"]) == 1


def test_public_trending_is_empty_without_a_database(client: TestClient) -> None:
    response = client.get("/v1/trending", params={"country": "IL", "lang": "he"})
    assert response.status_code == 200
    assert response.json() == {"country": "IL", "items": []}


def test_public_trending_fails_open_when_the_database_is_down(
    settings: Settings, fake_tmdb: FakeTmdb
) -> None:
    down = create_async_engine("postgresql+asyncpg://x:y@127.0.0.1:1/none")
    app = create_app(
        settings,
        tmdb_transport=httpx2.MockTransport(fake_tmdb.handler),
        redis=fakeredis.FakeAsyncRedis(),
        db_engine=down,
    )
    with TestClient(app) as client:
        response = client.get("/v1/trending", params={"country": "IL"})
    assert response.status_code == 200 and response.json()["items"] == []


def test_public_trending_validates_country(client: TestClient) -> None:
    assert client.get("/v1/trending", params={"country": "FR"}).status_code == 422
    assert client.get("/v1/trending").status_code == 422
