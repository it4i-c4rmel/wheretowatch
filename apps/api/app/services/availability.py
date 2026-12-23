"""Which services have each of several titles: the light lookup behind search results.

The API is never told which services a visitor has. It answers for every service, and
the browser compares the answer with the list saved on the device.
"""

import asyncio
import logging

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.catalog import repository as catalog
from app.clients.tmdb import MediaType, TmdbClient, TmdbError
from app.core.cache import Cache
from app.db.models import CatalogItem, CatalogSource
from app.schemas.api import AvailabilityBatchResponse, OfferGroups, TitleServiceOut, TitleServices
from app.services.titles import catalog_offer_groups, group_offers, watch_providers

logger = logging.getLogger(__name__)

TitleKey = tuple[MediaType, int]
# As many titles as a page of search suggestions.
MAX_TITLES = 8
# A service offering a title several ways is listed once, by the cheapest way to watch.
_BEST_FIRST = ("stream", "free", "rent", "buy")


async def titles_availability(
    tmdb: TmdbClient,
    cache: Cache,
    sessions: async_sessionmaker | None,
    titles: list[TitleKey],
    country: str,
    ui_locale: str,
) -> AvailabilityBatchResponse:
    """Titles TMDB can't answer for are left out: "unknown" must not read as "nowhere"."""
    rows, *providers = await asyncio.gather(
        _catalog_rows(sessions, titles, country),
        *(_country_providers(tmdb, cache, media_type, id_) for media_type, id_ in titles),
    )
    items = []
    for (media_type, tmdb_id), by_country in zip(titles, providers, strict=True):
        if by_country is None:
            continue
        own = [r for r in rows if (r[0].media_type, r[0].tmdb_id) == (media_type, tmdb_id)]
        groups = group_offers(tmdb, by_country.get(country), catalog_offer_groups(own, ui_locale))
        items.append(TitleServices(media_type=media_type, id=tmdb_id, services=_services(groups)))
    return AvailabilityBatchResponse(country=country, titles=items)


def _services(groups: OfferGroups) -> list[TitleServiceOut]:
    best: dict[str, TitleServiceOut] = {}
    for offer_type in _BEST_FIRST:
        for offer in getattr(groups, offer_type):
            best.setdefault(
                offer.key,
                TitleServiceOut(
                    key=offer.key,
                    name=offer.name,
                    offer_type=offer_type,
                    estimated=offer.estimated,
                ),
            )
    return list(best.values())


async def _country_providers(
    tmdb: TmdbClient, cache: Cache, media_type: MediaType, tmdb_id: int
) -> dict | None:
    try:
        return (await watch_providers(tmdb, cache, media_type, tmdb_id)).get("results") or {}
    except TmdbError:
        return None


async def _catalog_rows(
    sessions: async_sessionmaker | None, titles: list[TitleKey], country: str
) -> list[tuple[CatalogItem, CatalogSource]]:
    if sessions is None:
        return []
    try:
        async with sessions() as session:
            return await catalog.offers_for_titles(session, list(titles), country)
    except (SQLAlchemyError, OSError):
        logger.warning("catalog database unavailable; TMDB availability only", exc_info=True)
        return []
