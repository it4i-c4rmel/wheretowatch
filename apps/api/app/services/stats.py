"""Admin-only views of the analytics: trending titles and search demand.

Both read raw events (kept ANALYTICS_RETENTION_DAYS), so today's activity is included.
"""

import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.clients.tmdb import TmdbClient, TmdbError
from app.core.cache import Cache
from app.core.i18n import LOCALES
from app.db.models import SearchEvent, ServiceClick, TitleView
from app.schemas.api import (
    QueryCount,
    SearchStatsResponse,
    TrendingItem,
    TrendingResponse,
)
from app.services.titles import title_details

WINDOW_HOURS = 72
CLICK_WEIGHT = 3
# Weight of an event by age: the last 24 h count fully, the 24 h before half, then a quarter.
DECAY = (1.0, 0.5, 0.25)


async def trending(
    sessions: async_sessionmaker,
    tmdb: TmdbClient,
    cache: Cache,
    country: str | None,
    ui_locale: str,
    limit: int,
    now: datetime | None = None,
) -> TrendingResponse:
    now = now or datetime.now(UTC)
    day1, day2, start = (now - timedelta(hours=h) for h in (24, 48, WINDOW_HOURS))
    scores: dict[tuple[str, int], list[float]] = {}  # (type, id) -> [score, views, clicks]
    async with sessions() as session:
        for model, weight in ((TitleView, 1), (ServiceClick, CLICK_WEIGHT)):
            at = model.occurred_at
            decayed = case((at >= day1, DECAY[0]), (at >= day2, DECAY[1]), else_=DECAY[2])
            recent = case((at >= day1, 1), else_=0)
            query = (
                select(model.media_type, model.tmdb_id, func.sum(decayed), func.sum(recent))
                .where(at >= start, at <= now)
                .group_by(model.media_type, model.tmdb_id)
            )
            if country:
                query = query.where(model.country_code == country)
            for media_type, tmdb_id, score, last_day in await session.execute(query):
                entry = scores.setdefault((media_type, tmdb_id), [0.0, 0, 0])
                entry[0] += weight * float(score or 0)
                entry[1 if model is TitleView else 2] += int(last_day or 0)

    top = sorted(scores.items(), key=lambda kv: (-kv[1][0], kv[0]))[:limit]
    language = LOCALES[ui_locale].tmdb_language
    details = await asyncio.gather(
        *(title_details(tmdb, cache, m, i, language) for (m, i), _ in top), return_exceptions=True
    )
    items = []
    for ((media_type, tmdb_id), (score, views, clicks)), info in zip(top, details, strict=True):
        if isinstance(info, TmdbError) or not isinstance(info, dict):
            info = {}
        name = info.get("title") if media_type == "movie" else info.get("name")
        items.append(
            TrendingItem(
                media_type=media_type,
                id=tmdb_id,
                title=name or None,
                poster_url=tmdb.image_url(info.get("poster_path"), "w92"),
                score=round(score, 2),
                views_24h=views,
                clicks_24h=clicks,
            )
        )
    return TrendingResponse(
        country=country, generated_at=now, window_hours=WINDOW_HOURS, items=items
    )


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
