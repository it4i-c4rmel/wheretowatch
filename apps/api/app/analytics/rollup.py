"""Nightly analytics maintenance: daily rollups, then deletion of old raw events.

Days are UTC days (the visitor salt rotates on the same boundary). Rolling up a day
replaces its rows, so re-running is safe; every finished day that still has raw events
but no rollup is filled in, so a missed night catches up. Raw events older than the
retention period are deleted only after their days were rolled up.
"""

import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import case, delete, distinct, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db.models import (
    AnalyticsDaily,
    CountryChange,
    SearchDaily,
    SearchEvent,
    ServiceClick,
    TitleDaily,
    TitleView,
)

logger = logging.getLogger(__name__)

RAW_TABLES = (SearchEvent, TitleView, CountryChange, ServiceClick)


@dataclass
class MaintenanceResult:
    days_rolled_up: list[date]
    deleted: int


def _start(day: date) -> datetime:
    return datetime.combine(day, time(0), tzinfo=UTC)


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


async def days_to_roll_up(session: AsyncSession, today: date) -> list[date]:
    """Finished days with raw events and no rollup yet, plus yesterday (always rebuilt)."""
    firsts = [await session.scalar(select(func.min(m.occurred_at))) for m in RAW_TABLES]
    known = [_as_utc(f).date() for f in firsts if f is not None]
    yesterday = today - timedelta(days=1)
    if not known:
        return []
    done = set(await session.scalars(select(AnalyticsDaily.day)))
    days, day = [], min(known)
    while day <= yesterday:
        if day not in done or day == yesterday:
            days.append(day)
        day += timedelta(days=1)
    return days


def _in_day(column, day: date):
    return (column >= _start(day)) & (column < _start(day + timedelta(days=1)))


async def roll_up_day(session: AsyncSession, day: date) -> None:
    for model in (AnalyticsDaily, TitleDaily, SearchDaily):
        await session.execute(delete(model).where(model.day == day))

    async def count(model) -> int:
        return (
            await session.scalar(
                select(func.count()).select_from(model).where(_in_day(model.occurred_at, day))
            )
            or 0
        )

    hashes: set[str] = set()
    for model in RAW_TABLES:
        hashes.update(
            h
            for h in await session.scalars(
                select(model.visitor_hash).distinct().where(_in_day(model.occurred_at, day))
            )
            if h
        )
    zero = await session.scalar(
        select(func.count())
        .select_from(SearchEvent)
        .where(_in_day(SearchEvent.occurred_at, day), SearchEvent.result_count == 0)
    )
    session.add(
        AnalyticsDaily(
            day=day,
            visitors=len(hashes),
            searches=await count(SearchEvent),
            zero_result_searches=zero or 0,
            title_views=await count(TitleView),
            service_clicks=await count(ServiceClick),
            country_changes=await count(CountryChange),
        )
    )

    titles: dict[tuple[str, int, str], dict[str, int]] = defaultdict(
        lambda: {"views": 0, "clicks": 0, "visitors": 0}
    )
    for media_type, tmdb_id, country, views, visitors in await session.execute(
        select(
            TitleView.media_type,
            TitleView.tmdb_id,
            TitleView.country_code,
            func.count(),
            func.count(distinct(TitleView.visitor_hash)),
        )
        .where(_in_day(TitleView.occurred_at, day))
        .group_by(TitleView.media_type, TitleView.tmdb_id, TitleView.country_code)
    ):
        titles[(media_type, tmdb_id, country)].update(views=views, visitors=visitors)
    for media_type, tmdb_id, country, clicks in await session.execute(
        select(
            ServiceClick.media_type, ServiceClick.tmdb_id, ServiceClick.country_code, func.count()
        )
        .where(_in_day(ServiceClick.occurred_at, day))
        .group_by(ServiceClick.media_type, ServiceClick.tmdb_id, ServiceClick.country_code)
    ):
        titles[(media_type, tmdb_id, country)]["clicks"] = clicks
    if titles:
        await session.execute(
            insert(TitleDaily),
            [
                {"day": day, "media_type": m, "tmdb_id": i, "country_code": c, **counts}
                for (m, i, c), counts in titles.items()
            ],
        )

    searches = (
        await session.execute(
            select(
                SearchEvent.query_norm,
                SearchEvent.query_language,
                func.count(),
                func.sum(case((SearchEvent.result_count == 0, 1), else_=0)),
            )
            .where(_in_day(SearchEvent.occurred_at, day), SearchEvent.query_norm.is_not(None))
            .group_by(SearchEvent.query_norm, SearchEvent.query_language)
        )
    ).all()
    if searches:
        await session.execute(
            insert(SearchDaily),
            [
                {
                    "day": day,
                    "query_norm": q,
                    "query_language": lang,
                    "searches": n,
                    "zero_results": zero_n or 0,
                }
                for q, lang, n, zero_n in searches
            ],
        )


async def delete_old_events(session: AsyncSession, today: date, retention_days: int) -> int:
    """Delete raw events from before the retention window (whole UTC days)."""
    cutoff = _start(today - timedelta(days=retention_days))
    deleted = 0
    for model in RAW_TABLES:
        result = await session.execute(delete(model).where(model.occurred_at < cutoff))
        deleted += result.rowcount or 0
    return deleted


async def run_maintenance(
    sessions: async_sessionmaker, now: datetime, retention_days: int
) -> MaintenanceResult:
    today = _as_utc(now).date()
    async with sessions() as session:
        days = await days_to_roll_up(session, today)
        for day in days:
            await roll_up_day(session, day)
        await session.commit()
        deleted = await delete_old_events(session, today, retention_days)
        await session.commit()
    logger.info("analytics: rolled up %d day(s), deleted %d old event(s)", len(days), deleted)
    return MaintenanceResult(days, deleted)
