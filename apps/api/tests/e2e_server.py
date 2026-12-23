"""The real API on made-up data, for the web app's browser tests (apps/web/e2e).

TMDB is replaced by the titles below, Redis by fakeredis, and Postgres by an in-memory
SQLite database seeded with a small Israeli catalog. Nothing here reaches the network, a
real database or the .env file. Run from apps/api (Playwright does it for you):

    uv run python -m tests.e2e_server --port 8100
"""

import argparse
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import fakeredis
import httpx2
import uvicorn
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import StaticPool

from app.catalog import repository
from app.catalog.base import CatalogEntry, SourceInfo
from app.core.config import Settings
from app.core.i18n import query_key
from app.db.models import Base, CatalogItem, TitleView
from app.db.session import make_sessionmaker
from app.main import create_app
from tests.conftest import make_image

NETFLIX = {"provider_id": 8, "provider_name": "Netflix", "display_priority": 0}
APPLE = {"provider_id": 2, "provider_name": "Apple TV Store", "display_priority": 3}
DISNEY = {"provider_id": 337, "provider_name": "Disney Plus", "display_priority": 9}


@dataclass
class Title:
    media_type: str
    id: int
    en: str
    he: str
    year: int
    providers: dict[str, Any] = field(default_factory=dict)  # country -> TMDB offers
    broken: bool = False  # TMDB answers its details with a server error


TITLES = [
    Title(
        "movie", 101, "Inception", "התחלה", 2010,
        {
            "IL": {"flatrate": [NETFLIX], "rent": [APPLE], "buy": [APPLE]},
            "US": {"flatrate": [DISNEY]},
        },
    ),
    # In Israel only our own catalog has it (see SOURCES).
    Title("movie", 102, "The Godfather", "הסנדק", 1972, {"US": {"rent": [APPLE]}}),
    Title("tv", 103, "Shtisel", "שטיסל", 2013, {c: {"flatrate": [NETFLIX]} for c in ("IL", "US")}),
    Title("movie", 104, "Sky High", "בית ספר לגיבורים", 2005),
    Title("movie", 105, "Broken Reel", "סליל שבור", 1999, broken=True),
]  # fmt: skip

FREETV = SourceInfo("freetv", "FreeTV", "FreeTV", "IL", "https://www.freetv.tv/")
LEV = SourceInfo("lev_vod", "Lev VOD", "לב בבית", "IL", "https://ticket.lev.co.il/")
DISNEY_ESTIMATE = SourceInfo(
    "disney_plus", "Disney+", "Disney+", "IL", "https://www.disneyplus.com/",
    estimated=True, tmdb_provider_id=337,
)  # fmt: skip
SOURCES = [
    (FREETV, 102, "stream", {"url": "https://www.freetv.tv/title/102"}),
    (LEV, 102, "rent", {"url": "https://ticket.lev.co.il/102", "price_minor": 1990}),
    (DISNEY_ESTIMATE, 104, "stream", {}),
]
TRENDING = (("movie", 101), ("movie", 102), ("tv", 103))


def fake_tmdb(request: httpx2.Request) -> httpx2.Response:
    if request.url.host == "image.tmdb.org":
        # Inception's poster is bright, the hard case for text over its colors.
        bright = request.url.path.endswith("/101.jpg")
        colors = [(250, 225, 90), (205, 240, 235)] if bright else [(150, 60, 40), (40, 70, 150)]
        return httpx2.Response(200, content=make_image(colors))
    parts = request.url.path.removeprefix("/3/").split("/")
    params = request.url.params
    hebrew = params.get("language") == "he-IL"
    match parts:
        case ["search", "multi"]:
            wanted = query_key(params["query"])
            found = [t for t in TITLES if wanted in t.en.lower() or wanted in t.he]
            results = [_summary(t, hebrew) for t in found]
            return httpx2.Response(200, json={"page": 1, "total_pages": 1, "results": results})
        case ["watch", "providers", "regions"]:
            names = {"IL": "ישראל", "US": "ארצות הברית", "GB": "בריטניה"}
            english = {"IL": "Israel", "US": "United States", "GB": "United Kingdom"}
            regions = [
                {"iso_3166_1": c, "english_name": n, "native_name": names[c] if hebrew else n}
                for c, n in english.items()
            ]
            return httpx2.Response(200, json={"results": regions})
        case ["watch", "providers", _]:
            return httpx2.Response(200, json={"results": [NETFLIX, APPLE, DISNEY]})
        case ["movie" | "tv" as media_type, tmdb_id, *rest]:
            title = next(
                (t for t in TITLES if (t.media_type, str(t.id)) == (media_type, tmdb_id)), None
            )
            if title and title.broken:
                return httpx2.Response(500, json={})
            if title and rest:
                return httpx2.Response(200, json={"id": title.id, "results": title.providers})
            if title:
                return httpx2.Response(200, json=_details(title, hebrew))
    return httpx2.Response(404, json={"status_message": "not found"})


def _summary(t: Title, hebrew: bool) -> dict[str, Any]:
    name, date = (
        ("title", "release_date") if t.media_type == "movie" else ("name", "first_air_date")
    )
    return {
        "id": t.id,
        "media_type": t.media_type,
        name: t.he if hebrew else t.en,
        f"original_{name}": t.en,
        "original_language": "en",
        date: f"{t.year}-01-01",
        "poster_path": f"/{t.id}.jpg",
    }


def _details(t: Title, hebrew: bool) -> dict[str, Any]:
    return _summary(t, hebrew) | {
        "tagline": "משפט קצר לבדיקה." if hebrew else "A tagline for testing.",
        "overview": " ".join(["תקציר לבדיקה." if hebrew else "A synopsis for testing."] * 12),
        "genres": [{"id": 18, "name": "דרמה" if hebrew else "Drama"}],
        "runtime": 148,
        "number_of_seasons": 3,
        "backdrop_path": "/backdrop.jpg" if t.id == 101 else None,
    }


async def seed(engine: AsyncEngine) -> None:
    now = datetime.now(UTC)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with make_sessionmaker(engine)() as session:
        for info, tmdb_id, offer_type, extra in SOURCES:
            await repository.upsert_source(session, info)
            currency = "ILS" if "price_minor" in extra else None
            entry = CatalogEntry(str(tmdb_id), "movie", offer_type, currency=currency, **extra)
            await repository.apply_sync(session, info.key, [entry], now)
        for item in await session.scalars(select(CatalogItem)):
            item.match_status, item.tmdb_id = "matched", int(item.external_id)
        # Enough different visitors for the home page's trending row, in Israel only.
        session.add_all(
            TitleView(
                occurred_at=now, visitor_hash=f"visitor-{n}", ui_locale="en", country_code="IL",
                device="desktop", media_type=media_type, tmdb_id=id_, available=True,
                offers_count=1,
            )
            for n in range(3)
            for media_type, id_ in TRENDING
        )  # fmt: skip
        await session.commit()


def build_app() -> FastAPI:
    engine = create_async_engine(
        "sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    settings = Settings(
        _env_file=None,
        app_env="test",
        tmdb_api_read_token="fake",
        tmdb_max_retries=0,
        rate_limit_per_minute=0,
        database_url="",
        analytics_enabled=False,
    )
    app = create_app(
        settings,
        tmdb_transport=httpx2.MockTransport(fake_tmdb),
        redis=fakeredis.FakeAsyncRedis(),
        db_engine=engine,
    )
    start = app.router.lifespan_context

    @asynccontextmanager
    async def seeded(app: FastAPI) -> AsyncIterator[None]:
        await seed(engine)
        async with start(app):
            yield
        await engine.dispose()

    app.router.lifespan_context = seeded
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8100)
    uvicorn.run(
        build_app(),
        host="127.0.0.1",
        port=parser.parse_args().port,
        log_level="warning",
        timeout_keep_alive=65,  # as in the Dockerfile
    )
