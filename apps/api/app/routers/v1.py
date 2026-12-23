from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response

from app.clients.tmdb import MediaType
from app.core.deps import (
    AdminDep,
    CacheDep,
    CountryDep,
    EventsDep,
    LocaleDep,
    OptionalCountryDep,
    RegistryDep,
    SessionsDep,
    TmdbDep,
)
from app.core.errors import ApiError
from app.schemas.api import (
    AvailabilityBatchResponse,
    CountriesResponse,
    ErrorResponse,
    EventsRequest,
    GeoResponse,
    PublicTrendingResponse,
    SearchResponse,
    SearchStatsResponse,
    ServicesResponse,
    TitleResponse,
    TrendingResponse,
)
from app.services.availability import MAX_TITLES, TitleKey, titles_availability
from app.services.card import title_card
from app.services.countries import list_countries, resolve_geo
from app.services.events import record_events
from app.services.providers import list_services
from app.services.search import search_titles
from app.services.stats import public_trending, search_stats, trending
from app.services.titles import get_title

router = APIRouter(prefix="/v1")

_UPSTREAM_ERRORS: dict[int | str, dict] = {
    503: {"model": ErrorResponse, "description": "Data provider unavailable"},
    429: {"model": ErrorResponse, "description": "Rate limited"},
}


@router.get("/search", response_model=SearchResponse, tags=["search"], responses=_UPSTREAM_ERRORS)
async def search(
    response: Response,
    tmdb: TmdbDep,
    cache: CacheDep,
    lang: LocaleDep,
    q: Annotated[str, Query(max_length=100, description="Movie or TV show name")],
    page: Annotated[int, Query(ge=1, le=20)] = 1,
) -> SearchResponse:
    """Autocomplete: movies and TV shows matching `q` (Hebrew text is searched in Hebrew)."""
    response.headers["Cache-Control"] = "public, max-age=300"
    return await search_titles(tmdb, cache, q, lang, page)


@router.get(
    "/titles/{media_type}/{tmdb_id}",
    response_model=TitleResponse,
    tags=["titles"],
    responses={404: {"model": ErrorResponse, "description": "Unknown title"}, **_UPSTREAM_ERRORS},
)
async def title(
    response: Response,
    tmdb: TmdbDep,
    cache: CacheDep,
    registry: RegistryDep,
    lang: LocaleDep,
    country: CountryDep,
    sessions: SessionsDep,
    media_type: MediaType,
    tmdb_id: Annotated[int, Path(ge=1)],
) -> TitleResponse:
    """Title details plus where to stream, rent or buy it in `country`."""
    response.headers["Cache-Control"] = "public, max-age=600"
    return await get_title(
        tmdb, cache, registry, media_type, tmdb_id, lang, country, sessions=sessions
    )


@router.get(
    "/titles/{media_type}/{tmdb_id}/card.jpg",
    tags=["titles"],
    response_class=Response,
    responses={
        200: {"content": {"image/jpeg": {}}, "description": "1200 x 630 JPEG"},
        404: {"model": ErrorResponse, "description": "Unknown title"},
        **_UPSTREAM_ERRORS,
    },
)
async def card(
    tmdb: TmdbDep,
    cache: CacheDep,
    lang: LocaleDep,
    media_type: MediaType,
    tmdb_id: Annotated[int, Path(ge=1)],
) -> Response:
    """The picture shown when someone shares the title's page (Open Graph image)."""
    image, complete = await title_card(tmdb, cache, media_type, tmdb_id, lang)
    keep = "public, max-age=604800" if complete else "no-store"
    return Response(image, media_type="image/jpeg", headers={"Cache-Control": keep})


def _title_keys(
    titles: Annotated[
        str,
        Query(
            max_length=200,
            pattern=r"^(movie|tv):[1-9]\d{0,8}(,(movie|tv):[1-9]\d{0,8})*$",
            description=f"Up to {MAX_TITLES} titles, e.g. `movie:27205,tv:1399`",
        ),
    ],
) -> list[TitleKey]:
    keys: dict[TitleKey, None] = {}
    for part in titles.split(","):
        media_type, _, tmdb_id = part.partition(":")
        keys[("movie" if media_type == "movie" else "tv", int(tmdb_id))] = None
    if len(keys) > MAX_TITLES:
        raise HTTPException(422, f"At most {MAX_TITLES} titles per request")
    return list(keys)


@router.get("/availability", response_model=AvailabilityBatchResponse, tags=["titles"])
async def availability(
    response: Response,
    tmdb: TmdbDep,
    cache: CacheDep,
    sessions: SessionsDep,
    lang: LocaleDep,
    country: CountryDep,
    titles: Annotated[list[TitleKey], Depends(_title_keys)],
) -> AvailabilityBatchResponse:
    """Which services have each title in `country` (for marking search results)."""
    result = await titles_availability(tmdb, cache, sessions, titles, country, lang)
    complete = len(result.titles) == len(titles)
    response.headers["Cache-Control"] = "public, max-age=600" if complete else "no-store"
    return result


@router.get("/countries", response_model=CountriesResponse, tags=["countries"])
async def countries(
    response: Response, tmdb: TmdbDep, cache: CacheDep, registry: RegistryDep, lang: LocaleDep
) -> CountriesResponse:
    """Countries offered in the selector, with names in `lang`."""
    response.headers["Cache-Control"] = "public, max-age=3600"
    return await list_countries(tmdb, cache, registry, lang)


@router.get(
    "/services", response_model=ServicesResponse, tags=["countries"], responses=_UPSTREAM_ERRORS
)
async def services(
    response: Response,
    tmdb: TmdbDep,
    cache: CacheDep,
    sessions: SessionsDep,
    lang: LocaleDep,
    country: CountryDep,
) -> ServicesResponse:
    """Streaming services in `country` that a visitor can mark as theirs."""
    response.headers["Cache-Control"] = "public, max-age=3600"
    return await list_services(tmdb, cache, sessions, country, lang)


@router.get("/geo", response_model=GeoResponse, tags=["countries"])
async def geo(
    request: Request, response: Response, registry: RegistryDep, lang: LocaleDep
) -> GeoResponse:
    """The visitor's country from CDN headers, resolved to an enabled country."""
    response.headers["Cache-Control"] = "private, no-store"
    return resolve_geo(request.headers, registry, lang)


@router.post("/events", status_code=204, tags=["analytics"])
async def events(
    request: Request, body: EventsRequest, registry: RegistryDep, writer: EventsDep, cache: CacheDep
) -> Response:
    """Anonymous usage events. Always 204 for a valid batch: events from bots and from
    browsers sending Global Privacy Control / Do Not Track are dropped without a word."""
    await record_events(
        body,
        registry,
        writer,
        cache,
        headers=request.headers,
        client_ip=request.client.host if request.client else None,
    )
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.get("/trending", response_model=PublicTrendingResponse, tags=["analytics"])
async def trending_titles(
    response: Response,
    tmdb: TmdbDep,
    cache: CacheDep,
    sessions: SessionsDep,
    lang: LocaleDep,
    country: CountryDep,
    limit: Annotated[int, Query(ge=1, le=20)] = 12,
) -> PublicTrendingResponse:
    """Titles trending in `country` (anonymous totals only), for the home page."""
    response.headers["Cache-Control"] = "public, max-age=300"
    return await public_trending(sessions, tmdb, cache, country, lang, limit)


_ADMIN_ERRORS: dict[int | str, dict] = {
    401: {"model": ErrorResponse, "description": "Missing or wrong X-Admin-Key"},
    503: {"model": ErrorResponse, "description": "No analytics database"},
}


def _stats_sessions(sessions):
    if sessions is None:
        raise ApiError(503, "stats_unavailable", "Analytics data is not available.")
    return sessions


@router.get(
    "/stats/trending",
    response_model=TrendingResponse,
    tags=["analytics"],
    dependencies=[AdminDep],
    responses=_ADMIN_ERRORS,
)
async def stats_trending(
    response: Response,
    tmdb: TmdbDep,
    cache: CacheDep,
    sessions: SessionsDep,
    lang: LocaleDep,
    country: OptionalCountryDep,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> TrendingResponse:
    """Admin only: titles trending over the last 72 hours (views + 3 x service clicks)."""
    response.headers["Cache-Control"] = "private, no-store"
    return await trending(_stats_sessions(sessions), tmdb, cache, country, lang, limit)


@router.get(
    "/stats/searches",
    response_model=SearchStatsResponse,
    tags=["analytics"],
    dependencies=[AdminDep],
    responses=_ADMIN_ERRORS,
)
async def stats_searches(
    response: Response,
    sessions: SessionsDep,
    days: Annotated[int, Query(ge=1, le=90)] = 7,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> SearchStatsResponse:
    """Admin only: most searched queries, and queries that found nothing (data gaps)."""
    response.headers["Cache-Control"] = "private, no-store"
    return await search_stats(_stats_sessions(sessions), days, limit)
