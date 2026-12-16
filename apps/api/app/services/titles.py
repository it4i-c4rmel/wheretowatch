import asyncio
from typing import Any

from app.clients.tmdb import MediaType, TmdbClient
from app.core.cache import TTL_TITLE, TTL_WATCH_PROVIDERS, Cache
from app.core.countries import CountryRegistry
from app.core.i18n import FALLBACK_TMDB_LANGUAGE, LOCALES
from app.schemas.api import Availability, Offer, OfferGroups, TitleResponse
from app.services.common import parse_year
from app.services.palette import get_palette

# TMDB offer type -> our group. "ads" (free with ads) is shown under "free".
_OFFER_GROUPS = {"flatrate": "stream", "rent": "rent", "buy": "buy", "free": "free", "ads": "free"}


async def get_title(
    tmdb: TmdbClient,
    cache: Cache,
    registry: CountryRegistry,
    media_type: MediaType,
    tmdb_id: int,
    ui_locale: str,
    country: str,
) -> TitleResponse:
    language = LOCALES[ui_locale].tmdb_language

    details, providers = await asyncio.gather(
        _details(tmdb, cache, media_type, tmdb_id, language),
        cache.get_or_set(
            f"wp:{media_type}:{tmdb_id}",
            TTL_WATCH_PROVIDERS,
            lambda: tmdb.watch_providers(media_type, tmdb_id),
        ),
    )

    overview = details.get("overview") or ""
    if not overview and language != FALLBACK_TMDB_LANGUAGE:
        # No translation of the synopsis: show the English one rather than nothing.
        fallback = await _details(tmdb, cache, media_type, tmdb_id, FALLBACK_TMDB_LANGUAGE)
        overview = fallback.get("overview") or ""

    palette = await get_palette(tmdb, cache, details.get("poster_path"))
    return _build(
        tmdb, registry, media_type, language, country, details, providers, overview, palette
    )


async def _details(
    tmdb: TmdbClient, cache: Cache, media_type: MediaType, tmdb_id: int, language: str
) -> dict[str, Any]:
    return await cache.get_or_set(
        f"t:{media_type}:{tmdb_id}:{language}",
        TTL_TITLE,
        lambda: tmdb.details(media_type, tmdb_id, language),
    )


def group_offers(tmdb: TmdbClient, country_data: dict[str, Any] | None) -> OfferGroups:
    groups: dict[str, dict[int, Offer]] = {"stream": {}, "rent": {}, "buy": {}, "free": {}}
    for tmdb_type, group in _OFFER_GROUPS.items():
        for p in (country_data or {}).get(tmdb_type, []):
            groups[group].setdefault(
                p["provider_id"],
                Offer(
                    provider_id=p["provider_id"],
                    name=p["provider_name"].strip(),
                    logo_url=tmdb.image_url(p.get("logo_path"), "w92"),
                    display_priority=p.get("display_priority", 999),
                ),
            )
    return OfferGroups(
        **{name: sorted(o.values(), key=lambda x: x.display_priority) for name, o in groups.items()}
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
) -> TitleResponse:
    by_country: dict[str, Any] = providers.get("results", {})
    offers = group_offers(tmdb, by_country.get(country))
    available_in = [
        code
        for code in registry.enabled_codes
        if code != country and _has_offers(group_offers(tmdb, by_country.get(code)))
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
            watch_page_url=(by_country.get(country) or {}).get("link"),
            available_in=available_in,
        ),
    )
