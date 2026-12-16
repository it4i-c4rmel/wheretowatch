import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from app.analytics.writer import EventWriter
from app.clients.tmdb import TmdbClient
from app.core.cache import Cache
from app.core.config import Settings, get_settings
from app.core.countries import get_country_registry
from app.core.errors import register_error_handlers
from app.core.rate_limit import install_rate_limit
from app.db.session import make_engine, make_sessionmaker
from app.routers import health, v1

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    tmdb_transport: httpx2.AsyncBaseTransport | None = None,
    redis: Redis | None = None,
    db_engine: AsyncEngine | None = None,
) -> FastAPI:
    """Build the app. Tests pass a fake TMDB transport, a fake Redis and (optionally)
    a SQLite engine. With no engine and no DATABASE_URL, catalog offers are skipped."""
    settings = settings or get_settings()
    get_country_registry()  # fail fast on a broken countries.yaml

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        tmdb = TmdbClient(
            settings.tmdb_token,
            base_url=settings.tmdb_base_url,
            image_base_url=settings.tmdb_image_base_url,
            timeout=settings.tmdb_timeout_seconds,
            max_retries=settings.tmdb_max_retries,
            transport=tmdb_transport,
        )
        client = redis if redis is not None else Redis.from_url(settings.redis_url)
        if not settings.tmdb_token:
            logger.warning("TMDB_API_READ_TOKEN is not set: data endpoints will return 503")

        engine = db_engine
        if engine is None and settings.database_url:
            engine = make_engine(settings.database_url)

        app.state.tmdb = tmdb
        app.state.cache = Cache(client)
        app.state.sessions = make_sessionmaker(engine) if engine is not None else None
        # Analytics events are queued in memory and written in the background.
        events = None
        if app.state.sessions is not None and settings.analytics_enabled:
            events = EventWriter(app.state.sessions)
            events.start()
        app.state.events = events
        try:
            yield
        finally:
            if events is not None:
                await events.stop()
            await tmdb.aclose()
            if redis is None:
                await client.aclose()
            if engine is not None and db_engine is None:
                await engine.dispose()

    app = FastAPI(
        title="WhereToWatch API",
        version=settings.app_version,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        lifespan=lifespan,
    )

    app.state.settings = settings
    install_rate_limit(app, settings.rate_limit_per_minute)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    register_error_handlers(app)

    app.include_router(health.router)
    app.include_router(v1.router)
    return app


app = create_app()
