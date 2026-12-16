import logging

from starlette.datastructures import Headers

from app.clients.tmdb import TmdbClient, TmdbError
from app.core.cache import TTL_REGIONS, Cache
from app.core.countries import CountryRegistry
from app.core.i18n import LOCALES
from app.schemas.api import CountriesResponse, CountryOut, GeoResponse

logger = logging.getLogger(__name__)

# Country headers set by CDNs/hosts in front of the app, most specific first.
GEO_HEADERS = ("cf-ipcountry", "x-vercel-ip-country", "cloudfront-viewer-country")
_UNKNOWN_CODES = {"XX", "T1"}  # Cloudflare: unknown / Tor


async def list_countries(
    tmdb: TmdbClient, cache: Cache, registry: CountryRegistry, ui_locale: str
) -> CountriesResponse:
    """Enabled countries with localized names, limited to regions TMDB has data for."""
    language = LOCALES[ui_locale].tmdb_language
    regions: dict[str, dict[str, str]] | None
    try:
        raw = await cache.get_or_set(
            f"regions:{language}", TTL_REGIONS, lambda: tmdb.watch_regions(language)
        )
        regions = {r["iso_3166_1"]: r for r in raw.get("results", [])}
    except TmdbError as exc:
        # Still serve the registry; names fall back to codes until TMDB is back.
        logger.warning("could not load TMDB regions: %s", exc)
        regions = None

    countries: list[CountryOut] = []
    for code in registry.enabled_codes:
        if regions is None:
            countries.append(CountryOut(code=code, name=code, english_name=code))
            continue
        region = regions.get(code)
        if region is None:
            logger.warning("country %s is enabled but TMDB has no availability data for it", code)
            continue
        english = region.get("english_name") or code
        countries.append(
            CountryOut(code=code, name=region.get("native_name") or english, english_name=english)
        )
    return CountriesResponse(default=registry.default, countries=countries)


def detect_country(headers: Headers) -> str | None:
    for name in GEO_HEADERS:
        value = (headers.get(name) or "").strip().upper()
        if len(value) == 2 and value.isalpha() and value not in _UNKNOWN_CODES:
            return value
    return None


def resolve_geo(headers: Headers, registry: CountryRegistry, ui_locale: str) -> GeoResponse:
    detected = detect_country(headers)
    return GeoResponse(
        detected=detected,
        country=registry.resolve_default(detected, ui_locale),
        is_supported=bool(detected and registry.is_enabled(detected)),
    )
