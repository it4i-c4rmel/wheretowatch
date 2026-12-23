import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.catalog import repository as catalog
from app.clients.tmdb import MediaType, TmdbClient
from app.core.cache import TTL_TITLE, TTL_WATCH_PROVIDERS, Cache
from app.core.countries import CountryRegistry
from app.core.i18n import FALLBACK_TMDB_LANGUAGE, LOCALES
from app.db.models import CatalogItem, CatalogSource
from app.schemas.api import Availability, Offer, OfferGroups, Price, TitleResponse
from app.services.common import parse_year
from app.services.coverage import coverage_for
from app.services.palette import get_palette

logger = logging.getLogger(__name__)

# TMDB offer type -> our group. "ads" (free with ads) is shown under "free".
_OFFER_GROUPS = {"flatrate": "stream", "rent": "rent", "buy": "buy", "free": "free", "ads": "free"}
# Our own catalog's offers sort after TMDB's well-known services; estimates come last.
_CATALOG_PRIORITY = 500
_ESTIMATE_PRIORITY = 600


@dataclass
class CatalogOffers:
    """Offers from our own catalog sync for one title."""

    here: dict[str, list[Offer]] = field(default_factory=dict)  # group -> offers
    countries: set[str] = field(default_factory=set)  # countries with any catalog offer


async def get_title(
    tmdb: TmdbClient,
    cache: Cache,
    registry: CountryRegistry,
    media_type: MediaType,
    tmdb_id: int,
    ui_locale: str,
    country: str,
    *,
    sessions: async_sessionmaker | None = None,
) -> TitleResponse:
    language = LOCALES[ui_locale].tmdb_language

    details, providers, catalog_offers = await asyncio.gather(
        title_details(tmdb, cache, media_type, tmdb_id, language),
        watch_providers(tmdb, cache, media_type, tmdb_id),
        _catalog_offers(sessions, media_type, tmdb_id, country, ui_locale),
    )

    overview = details.get("overview") or ""
    if not overview and language != FALLBACK_TMDB_LANGUAGE:
        # No translation of the synopsis: show the English one rather than nothing.
        fallback = await title_details(tmdb, cache, media_type, tmdb_id, FALLBACK_TMDB_LANGUAGE)
        overview = fallback.get("overview") or ""

    palette = await get_palette(tmdb, cache, details.get("poster_path"))
    response = _build(
        tmdb,
        registry,
        media_type,
        language,
        country,
        details,
        providers,
        overview,
        palette,
        catalog_offers,
    )
    response.availability.coverage = coverage_for(registry, country, ui_locale)
    return response


async def title_details(
    tmdb: TmdbClient, cache: Cache, media_type: MediaType, tmdb_id: int, language: str
) -> dict[str, Any]:
    return await cache.get_or_set(
        f"t:{media_type}:{tmdb_id}:{language}",
        TTL_TITLE,
        lambda: tmdb.details(media_type, tmdb_id, language),
    )


async def watch_providers(
    tmdb: TmdbClient, cache: Cache, media_type: MediaType, tmdb_id: int
) -> dict[str, Any]:
    """TMDB's availability for a title, in every country."""
    return await cache.get_or_set(
        f"wp:{media_type}:{tmdb_id}",
        TTL_WATCH_PROVIDERS,
        lambda: tmdb.watch_providers(media_type, tmdb_id),
    )


async def _catalog_offers(
    sessions: async_sessionmaker | None,
    media_type: MediaType,
    tmdb_id: int,
    country: str,
    ui_locale: str,
) -> CatalogOffers:
    """Our catalog's offers for this title. Fails open: no database, no catalog offers."""
    result = CatalogOffers()
    if sessions is None:
        return result
    try:
        async with sessions() as session:
            rows = await catalog.offers_for_title(session, media_type, tmdb_id, country)
            result.countries = await catalog.countries_for_title(session, media_type, tmdb_id)
    except (SQLAlchemyError, OSError):
        logger.warning("catalog database unavailable; serving TMDB offers only", exc_info=True)
        return CatalogOffers()

    result.here = catalog_offer_groups(rows, ui_locale)
    return result


def catalog_offer_groups(
    rows: list[tuple[CatalogItem, CatalogSource]], ui_locale: str
) -> dict[str, list[Offer]]:
    """One title's catalog rows as offers, by group."""
    groups: dict[str, list[Offer]] = {}
    for item, source in rows:
        group = "free" if item.offer_type == "free" else item.offer_type
        offers = groups.setdefault(group, [])
        if any(o.key == f"catalog:{source.key}" for o in offers):
            continue  # a service listing one title twice (e.g. two seasons) shows once
        offers.append(
            Offer(
                key=f"catalog:{source.key}",
                source="catalog",
                provider_id=source.tmdb_provider_id,
                name=source.name_he if ui_locale == "he" else source.name_en,
                display_priority=_ESTIMATE_PRIORITY if source.estimated else _CATALOG_PRIORITY,
                url=item.url,
                price=(
                    Price(amount_minor=item.price_minor, currency=item.currency)
                    if item.price_minor and item.currency
                    else None
                ),
                partial=source.partial,
                estimated=source.estimated,
            )
        )
    return groups


def group_offers(
    tmdb: TmdbClient,
    country_data: dict[str, Any] | None,
    extra: dict[str, list[Offer]] | None = None,
) -> OfferGroups:
    groups: dict[str, dict[str, Offer]] = {"stream": {}, "rent": {}, "buy": {}, "free": {}}
    for tmdb_type, group in _OFFER_GROUPS.items():
        for p in (country_data or {}).get(tmdb_type, []):
            key = f"tmdb:{p['provider_id']}"
            groups[group].setdefault(
                key,
                Offer(
                    key=key,
                    source="tmdb",
                    provider_id=p["provider_id"],
                    name=p["provider_name"].strip(),
                    logo_url=tmdb.image_url(p.get("logo_path"), "w92"),
                    display_priority=p.get("display_priority", 999),
                ),
            )
    for group, offers in (extra or {}).items():
        for offer in offers:
            if offer.provider_id is not None and f"tmdb:{offer.provider_id}" in groups[group]:
                continue  # TMDB already lists this service here: its data wins
            groups[group].setdefault(offer.key, offer)
    return OfferGroups(
        **{
            name: sorted(o.values(), key=lambda x: (x.display_priority, x.name))
            for name, o in groups.items()
        }
    )


def _has_offers(groups: OfferGroups) -> bool:
    return any((groups.stream, groups.rent, groups.buy, groups.free))


def _build(
    tmdb: TmdbClient,
    registry: CountryRegistry,
    media_type: MediaType,
    language: str,
    country: str,
    details: dict[str, Any],
    providers: dict[str, Any],
    overview: str,
    palette: list[str],
    catalog_offers: CatalogOffers,
) -> TitleResponse:
    by_country: dict[str, Any] = providers.get("results", {})
    offers = group_offers(tmdb, by_country.get(country), catalog_offers.here)
    available_in = [
        code
        for code in registry.enabled_codes
        if code != country
        and (
            code in catalog_offers.countries
            or _has_offers(group_offers(tmdb, by_country.get(code)))
        )
    ]

    is_movie = media_type == "movie"
    original = (details.get("original_title") if is_movie else details.get("original_name")) or ""
    title = (details.get("title") if is_movie else details.get("name")) or original
    if is_movie:
        runtime = details.get("runtime") or None
    else:
        # episode_run_time is often empty now; fall back to the latest episode's runtime.
        run_times = details.get("episode_run_time") or []
        last_episode = details.get("last_episode_to_air") or {}
        runtime = run_times[0] if run_times else (last_episode.get("runtime") or None)

    return TitleResponse(
        id=details["id"],
        media_type=media_type,
        language=language,
        title=title,
        original_title=original or title,
        original_language=details.get("original_language"),
        overview=overview,
        tagline=details.get("tagline") or "",
        year=parse_year(details.get("release_date") if is_movie else details.get("first_air_date")),
        runtime_minutes=runtime,
        number_of_seasons=None if is_movie else details.get("number_of_seasons"),
        genres=[g["name"] for g in details.get("genres", [])],
        poster_url=tmdb.image_url(details.get("poster_path"), "w500"),
        backdrop_url=tmdb.image_url(details.get("backdrop_path"), "w1280"),
        palette=palette,
        availability=Availability(
            country=country,
            has_offers=_has_offers(offers),
            offers=offers,
            available_in=available_in,
        ),
    )
