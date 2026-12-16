"""FastAPI dependencies: shared clients and validated query parameters."""

from typing import Annotated

from fastapi import Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.analytics.writer import EventWriter
from app.clients.tmdb import TmdbClient
from app.core.cache import Cache
from app.core.countries import CountryRegistry, get_country_registry
from app.core.i18n import DEFAULT_LOCALE, LOCALES


def get_tmdb(request: Request) -> TmdbClient:
    return request.app.state.tmdb


def get_cache(request: Request) -> Cache:
    return request.app.state.cache


def get_sessions(request: Request) -> async_sessionmaker | None:
    """Catalog database sessions, or None when no database is configured."""
    return getattr(request.app.state, "sessions", None)


def get_events(request: Request) -> EventWriter | None:
    """The analytics writer, or None when analytics are off or there is no database."""
    return getattr(request.app.state, "events", None)


def get_locale(
    lang: Annotated[str, Query(description=f"UI locale: {', '.join(LOCALES)}")] = DEFAULT_LOCALE,
) -> str:
    if lang not in LOCALES:
        raise HTTPException(422, f"Unsupported lang '{lang}'. Supported: {', '.join(LOCALES)}")
    return lang


def get_country(
    registry: Annotated[CountryRegistry, Depends(get_country_registry)],
    country: Annotated[str, Query(min_length=2, max_length=2, description="ISO 3166-1 alpha-2")],
) -> str:
    code = country.upper()
    if not registry.is_enabled(code):
        supported = ", ".join(registry.enabled_codes)
        raise HTTPException(422, f"Unsupported country '{country}'. Supported: {supported}")
    return code


TmdbDep = Annotated[TmdbClient, Depends(get_tmdb)]
CacheDep = Annotated[Cache, Depends(get_cache)]
SessionsDep = Annotated[async_sessionmaker | None, Depends(get_sessions)]
EventsDep = Annotated[EventWriter | None, Depends(get_events)]
RegistryDep = Annotated[CountryRegistry, Depends(get_country_registry)]
LocaleDep = Annotated[str, Depends(get_locale)]
CountryDep = Annotated[str, Depends(get_country)]
