"""Runs the catalog sync every night, and catches up after downtime.

A laptop running Docker is often off at night, so on start the scheduler checks when
each source last synced successfully: if any is older than `STALE_AFTER` (or never
synced), it syncs right away instead of waiting for the next night.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime, time, timedelta, tzinfo

from sqlalchemy.ext.asyncio import async_sessionmaker

from . import repository

logger = logging.getLogger(__name__)

# Comfortably under a day, so a run that drifted later still counts as fresh tonight.
STALE_AFTER = timedelta(hours=20)
# Retry earlier misses weekly: TMDB keeps gaining Hebrew titles and new releases.
RETRY_UNMATCHED_WEEKDAY = 5  # Saturday
CHECK_EVERY_SECONDS = 15 * 60

RunOnce = Callable[[bool], Awaitable[None]]  # argument: retry unmatched titles too


def parse_time(value: str) -> time:
    try:
        hours, minutes = (int(part) for part in value.strip().split(":"))
        return time(hours, minutes)
    except ValueError as exc:
        raise ValueError(f"expected HH:MM, got {value!r}") from exc


def next_run(now: datetime, at: time) -> datetime:
    """The next time the clock shows `at` in `now`'s time zone (strictly after now)."""
    candidate = now.replace(hour=at.hour, minute=at.minute, second=0, microsecond=0)
    if candidate <= now:
        candidate = (candidate + timedelta(days=1)).replace(hour=at.hour, minute=at.minute)
    return candidate


async def is_due(sessions: async_sessionmaker, source_keys: list[str], now: datetime) -> bool:
    """True if any source never synced successfully, or not within STALE_AFTER."""
    async with sessions() as session:
        last = await repository.last_success(session, source_keys)
    return any(key not in last or now - last[key] > STALE_AFTER for key in source_keys)


async def run_forever(
    run_once: RunOnce,
    sessions: async_sessionmaker,
    source_keys: list[str],
    *,
    at: time,
    tz: tzinfo,
    clock: Callable[[], datetime] | None = None,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    max_runs: int | None = None,
) -> None:
    """Catch up now if overdue, then sync every night at `at` (local time in `tz`).

    A source that fails waits for the next night (its run is recorded as failed).
    """
    now_fn = clock or (lambda: datetime.now(tz))
    runs = 0
    if await is_due(sessions, source_keys, now_fn()):
        await _run(run_once, now_fn(), "catch-up")
        runs += 1
    while max_runs is None or runs < max_runs:
        wake = next_run(now_fn(), at)
        logger.info("next catalog sync at %s", wake.isoformat())
        # Sleep in short steps against the wall clock: if the machine suspends past
        # `wake`, the run starts as soon as it resumes.
        while (remaining := (wake - now_fn()).total_seconds()) > 0:
            await sleep(min(remaining, CHECK_EVERY_SECONDS))
        await _run(run_once, now_fn(), "nightly")
        runs += 1


async def _run(run_once: RunOnce, now: datetime, reason: str) -> None:
    retry = now.weekday() == RETRY_UNMATCHED_WEEKDAY
    logger.info("%s catalog sync starting (retry unmatched: %s)", reason, retry)
    try:
        await run_once(retry)
    except Exception:  # never let one bad night stop the scheduler
        logger.exception("catalog sync crashed")
