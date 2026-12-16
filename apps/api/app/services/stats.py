"""Admin-only views of the analytics: trending titles and search demand.

Both read raw events (kept ANALYTICS_RETENTION_DAYS), so today's activity is included.
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import case, distinct, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.clients.tmdb import TmdbClient
from app.core.cache import TTL_TRENDING, Cache
from app.core.i18n import LOCALES
from app.db.models import SearchEvent, ServiceClick, TitleView
from app.schemas.api import (
    PublicTrendingItem,
    PublicTrendingResponse,
    QueryCount,
    SearchStatsResponse,
    TrendingItem,
    TrendingResponse,
)
from app.services.common import parse_year
from app.services.titles import title_details

logger = logging.getLogger(__name__)

WINDOW_HOURS = 72
CLICK_WEIGHT = 3
# Weight of an event by age: the last 24 h count fully, the 24 h before half, then a quarter.
DECAY = (1.0, 0.5, 0.25)


# A title must have been viewed by this many different visitors (daily hashes) before the
# public row shows it: no single visitor's viewing appears on the home page, and a couple
# of curious clicks don't make a trend.
PUBLIC_MIN_VISITORS = 3
PUBLIC_POSTER_SIZE = "w342"

Scores = dict[
    tuple[str, int], list[float]
]  # (type, id) -> [score, views 24h, clicks 24h, visitors]


async def _scores(sessions: async_sessionmaker, country: str | None, now: datetime) -> Scores:
    day1, day2, start = (now - timedelta(hours=h) for h in (24, 48, WINDOW_HOURS))
    scores: Scores = {}
    async with sessions() as session:
        for model, weight in ((TitleView, 1), (ServiceClick, CLICK_WEIGHT)):
            at = model.occurred_at
            decayed = case((at >= day1, DECAY[0]), (at >= day2, DECAY[1]), else_=DECAY[2])
            recent = case((at >= day1, 1), else_=0)
            query = (
                select(
                    model.media_type,
                    model.tmdb_id,
                    func.sum(decayed),
                    func.sum(recent),
                    func.count(distinct(model.visitor_hash)),
                )
                .where(at >= start, at <= now)
                .group_by(model.media_type, model.tmdb_id)
            )
            if country:
                query = query.where(model.country_code == country)
            for media_type, tmdb_id, score, last_day, visitors in await session.execute(query):
                entry = scores.setdefault((media_type, tmdb_id), [0.0, 0, 0, 0])
                entry[0] += weight * float(score or 0)
                entry[1 if model is TitleView else 2] += int(last_day or 0)
                if model is TitleView:
                    entry[3] = int(visitors or 0)
    return scores


def _top(scores: Scores, limit: int, min_visitors: int = 0) -> list[tuple[tuple[str, int], list]]:
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1][0], kv[0]))
    return [kv for kv in ranked if kv[1][3] >= min_visitors][:limit]


async def _details(
    tmdb: TmdbClient, cache: Cache, keys: list[tuple[str, int]], ui_locale: str
) -> list[dict]:
    """TMDB details (cached) per title; an empty dict where TMDB failed."""
    language = LOCALES[ui_locale].tmdb_language
    found = await asyncio.gather(
        *(title_details(tmdb, cache, m, i, language) for m, i in keys), return_exceptions=True
    )
    return [info if isinstance(info, dict) else {} for info in found]


def _name(media_type: str, info: dict) -> str | None:
    return (info.get("title") if media_type == "movie" else info.get("name")) or None


async def trending(
    sessions: async_sessionmaker,
    tmdb: TmdbClient,
    cache: Cache,
    country: str | None,
    ui_locale: str,
    limit: int,
    now: datetime | None = None,
) -> TrendingResponse:
    """Admin view: every title with activity, with its scores."""
    now = now or datetime.now(UTC)
    top = _top(await _scores(sessions, country, now), limit)
    details = await _details(tmdb, cache, [key for key, _ in top], ui_locale)
    items = [
        TrendingItem(
            media_type=media_type,
            id=tmdb_id,
            title=_name(media_type, info),
            poster_url=tmdb.image_url(info.get("poster_path"), "w92"),
            score=round(score, 2),
            views_24h=views,
            clicks_24h=clicks,
        )
        for ((media_type, tmdb_id), (score, views, clicks, _)), info in zip(
            top, details, strict=True
        )
    ]
    return TrendingResponse(
        country=country, generated_at=now, window_hours=WINDOW_HOURS, items=items
    )


async def public_trending(
    sessions: async_sessionmaker | None,
    tmdb: TmdbClient,
    cache: Cache,
    country: str,
    ui_locale: str,
    limit: int,
) -> PublicTrendingResponse:
    """The home page's row: titles seen by enough visitors, cached for a few minutes.

    Fails open: without a database, or when it errors, the row is simply empty."""

    async def build() -> dict:
        assert sessions is not None
        top = _top(await _scores(sessions, country, datetime.now(UTC)), limit, PUBLIC_MIN_VISITORS)
        details = await _details(tmdb, cache, [key for key, _ in top], ui_locale)
        items = [
            PublicTrendingItem(
                media_type=media_type,
                id=tmdb_id,
                title=name,
                year=parse_year(
                    info.get("release_date")
                    if media_type == "movie"
                    else info.get("first_air_date")
                ),
                poster_url=tmdb.image_url(info.get("poster_path"), PUBLIC_POSTER_SIZE),
            )
            for ((media_type, tmdb_id), _), info in zip(top, details, strict=True)
            if (name := _name(media_type, info))  # TMDB failed: leave it out
        ]
        return PublicTrendingResponse(country=country, items=items).model_dump(mode="json")

    if sessions is None:
        return PublicTrendingResponse(country=country, items=[])
    language = LOCALES[ui_locale].tmdb_language
    try:
        data = await cache.get_or_set(f"trend:{country}:{language}:{limit}", TTL_TRENDING, build)
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("trending unavailable: %s", exc)
        return PublicTrendingResponse(country=country, items=[])
    return PublicTrendingResponse.model_validate(data)


async def search_stats(
    sessions: async_sessionmaker, days: int, limit: int, now: datetime | None = None
) -> SearchStatsResponse:
    now = now or datetime.now(UTC)
    since = now - timedelta(days=days)
    zero = func.sum(case((SearchEvent.result_count == 0, 1), else_=0))
    recent = SearchEvent.occurred_at >= since
    async with sessions() as session:
        total, zero_total = (await session.execute(select(func.count(), zero).where(recent))).one()
        grouped = (
            select(SearchEvent.query_norm, SearchEvent.query_language, func.count(), zero)
            .where(recent, SearchEvent.query_norm.is_not(None))
            .group_by(SearchEvent.query_norm, SearchEvent.query_language)
        )
        top = (await session.execute(grouped.order_by(func.count().desc()).limit(limit))).all()
        missing = (
            await session.execute(
                grouped.having(zero > 0).order_by(zero.desc(), func.count().desc()).limit(limit)
            )
        ).all()

    def rows(result) -> list[QueryCount]:
        return [
            QueryCount(query=q, language=lang, searches=n, zero_results=int(z or 0))
            for q, lang, n, z in result
        ]

    return SearchStatsResponse(
        days=days,
        searches=total or 0,
        zero_result_searches=int(zero_total or 0),
        top=rows(top),
        zero_result=rows(missing),
    )
