"""The streaming services a visitor can pick as "mine", per country."""

import asyncio
import logging
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.catalog import repository as catalog
from app.clients.tmdb import TmdbClient
from app.core.cache import TTL_PROVIDER_LIST, Cache
from app.core.i18n import LOCALES
from app.schemas.api import ServiceOut, ServicesResponse

logger = logging.getLogger(__name__)


async def list_services(
    tmdb: TmdbClient,
    cache: Cache,
    sessions: async_sessionmaker | None,
    country: str,
    ui_locale: str,
) -> ServicesResponse:
    language = LOCALES[ui_locale].tmdb_language
    movie, tv = await asyncio.gather(
        *(
            cache.get_or_set(
                f"providers:{media_type}:{country}:{language}",
                TTL_PROVIDER_LIST,
                lambda media_type=media_type: tmdb.provider_list(media_type, country, language),
            )
            for media_type in ("movie", "tv")
        )
    )
    ours = await _catalog_services(sessions, country, ui_locale)
    # A catalog service TMDB also knows (e.g. Disney+ elsewhere) is listed once, as TMDB's.
    tmdb_services = _tmdb_services(tmdb, country, movie, tv)
    tmdb_keys = {s.key for s in tmdb_services}
    ours = [s for s, provider_id in ours if f"tmdb:{provider_id}" not in tmdb_keys]
    return ServicesResponse(country=country, services=ours + tmdb_services)


def _tmdb_services(tmdb: TmdbClient, country: str, *payloads: dict[str, Any]) -> list[ServiceOut]:
    by_id: dict[int, dict[str, Any]] = {}
    for payload in payloads:
        for p in payload.get("results") or []:
            if isinstance(p, dict) and isinstance(p.get("provider_id"), int):
                by_id.setdefault(p["provider_id"], p)

    def priority(p: dict[str, Any]) -> tuple[int, str]:
        order = (p.get("display_priorities") or {}).get(country, p.get("display_priority", 999))
        return (order if isinstance(order, int) else 999, p.get("provider_name") or "")

    return [
        ServiceOut(
            key=f"tmdb:{p['provider_id']}",
            source="tmdb",
            name=(p.get("provider_name") or "").strip(),
            logo_url=tmdb.image_url(p.get("logo_path"), "w92"),
        )
        for p in sorted(by_id.values(), key=priority)
        if p.get("provider_name")
    ]


async def _catalog_services(
    sessions: async_sessionmaker | None, country: str, ui_locale: str
) -> list[tuple[ServiceOut, int | None]]:
    if sessions is None:
        return []
    try:
        async with sessions() as session:
            sources = await catalog.sources_for_country(session, country)
    except (SQLAlchemyError, OSError):
        logger.warning("catalog database unavailable; listing TMDB services only", exc_info=True)
        return []
    return [
        (
            ServiceOut(
                key=f"catalog:{s.key}",
                source="catalog",
                name=s.name_he if ui_locale == "he" else s.name_en,
                partial=s.partial,
                estimated=s.estimated,
            ),
            s.tmdb_provider_id,
        )
        for s in sources
    ]
