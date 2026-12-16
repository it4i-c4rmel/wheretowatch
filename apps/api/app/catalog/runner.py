"""Runs a source's sync and the TMDB matching, recording each run."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.clients.tmdb import TmdbClient
from app.db.models import CatalogSource, SyncRun

from . import repository
from .base import PoliteClient, Source, SyncContext
from .matcher import match_many

logger = logging.getLogger(__name__)

MATCH_BATCH = 100


def utcnow() -> datetime:
    return datetime.now(UTC)


async def sync_source(
    sessions: async_sessionmaker,
    source: Source,
    http: PoliteClient,
    tmdb: TmdbClient | None = None,
) -> SyncRun:
    """Fetch one source and store what it lists. Never raises for source failures:
    the run is recorded with ok=False and the previous data stays as it was."""
    key = source.info.key
    async with sessions() as session:
        await repository.upsert_source(session, source.info)
        run = SyncRun(source_key=key, started_at=utcnow())
        session.add(run)
        await session.commit()
        known = await repository.known_items(session, key)

    try:
        entries = await source.fetch(SyncContext(http=http, tmdb=tmdb, known=known))
        async with sessions() as session:
            counts = await repository.apply_sync(session, key, entries, utcnow())
            run = await session.merge(run)
            run.fetched, run.created = counts.fetched, counts.created
            run.updated, run.deactivated = counts.updated, counts.deactivated
            run.ok = True
            await _finish(session, run, key)
    except Exception as exc:  # any failure: record it, keep the old catalog
        logger.exception("sync of %s failed", key)
        async with sessions() as session:
            run = await session.merge(run)
            run.ok = False
            run.error = f"{type(exc).__name__}: {exc}"[:2000]
            await _finish(session, run, key)
    return run


async def _finish(session, run: SyncRun, key: str) -> None:
    run.finished_at = utcnow()
    source_row = await session.get(CatalogSource, key)
    if source_row is not None:
        source_row.last_sync_at = run.finished_at
        source_row.last_sync_ok = run.ok
    await session.commit()


@dataclass
class MatchStats:
    matched: int = 0
    unmatched: int = 0
    failed: int = 0


async def match_pending(
    sessions: async_sessionmaker,
    tmdb: TmdbClient,
    *,
    retry_unmatched: bool = False,
    limit: int | None = None,
    concurrency: int = 6,
) -> MatchStats:
    """Match items that are new or changed (and optionally earlier misses) to TMDB."""
    stats = MatchStats()
    async with sessions() as session:
        items = await repository.items_to_match(
            session, retry_unmatched=retry_unmatched, limit=limit
        )
        for start in range(0, len(items), MATCH_BATCH):
            batch = items[start : start + MATCH_BATCH]
            for item, result in await match_many(tmdb, batch, concurrency=concurrency):
                if result is None:
                    stats.failed += 1  # TMDB error: stays pending, retried next run
                    continue
                item.match_score = round(result.score, 3)
                item.matched_at = utcnow()
                if result.tmdb_id is None:
                    item.match_status, item.tmdb_id = "unmatched", None
                    stats.unmatched += 1
                else:
                    item.match_status, item.tmdb_id = "matched", result.tmdb_id
                    stats.matched += 1
            await session.commit()
            logger.info("matched %d/%d", min(start + MATCH_BATCH, len(items)), len(items))
    return stats
