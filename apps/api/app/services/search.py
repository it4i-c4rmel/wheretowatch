from typing import Any

from app.clients.tmdb import TmdbClient
from app.core.cache import TTL_SEARCH, Cache
from app.core.i18n import clean_query, query_key, search_language
from app.schemas.api import SearchItem, SearchResponse
from app.services.common import parse_year

MIN_QUERY_LENGTH = 2
MAX_RESULTS = 8


async def search_titles(
    tmdb: TmdbClient, cache: Cache, query: str, ui_locale: str, page: int = 1
) -> SearchResponse:
    cleaned = clean_query(query)
    language = search_language(cleaned, ui_locale)
    key = query_key(cleaned)

    if len(key) < MIN_QUERY_LENGTH:
        return SearchResponse(
            query=cleaned, language=language, page=page, total_pages=0, results=[]
        )

    raw = await cache.get_or_set(
        f"s:{language}:{page}:{key}",
        TTL_SEARCH,
        lambda: tmdb.search_multi(cleaned, language, page),
    )

    items = [
        _to_item(tmdb, r) for r in raw.get("results", []) if r.get("media_type") in ("movie", "tv")
    ]
    return SearchResponse(
        query=cleaned,
        language=language,
        page=raw.get("page", page),
        total_pages=raw.get("total_pages", 0),
        results=items[:MAX_RESULTS],
    )


def _to_item(tmdb: TmdbClient, r: dict[str, Any]) -> SearchItem:
    is_movie = r["media_type"] == "movie"
    original = (r.get("original_title") if is_movie else r.get("original_name")) or ""
    title = (r.get("title") if is_movie else r.get("name")) or original
    date = r.get("release_date") if is_movie else r.get("first_air_date")
    return SearchItem(
        id=r["id"],
        media_type=r["media_type"],
        title=title,
        original_title=original or title,
        original_language=r.get("original_language"),
        year=parse_year(date),
        poster_url=tmdb.image_url(r.get("poster_path"), "w92"),
    )
