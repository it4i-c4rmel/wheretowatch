"""Nightly catalog scheduler: when it runs, catch-up after downtime, resilience."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.catalog import scheduler
from app.catalog.base import SourceInfo
from app.catalog.repository import upsert_source
from app.db.models import Base, SyncRun
from app.db.session import make_sessionmaker

TZ = ZoneInfo("Asia/Jerusalem")
AT = time(4, 30)
KEYS = ["a", "b"]


def local(*args: int) -> datetime:
    return datetime(*args, tzinfo=TZ)


@pytest.fixture
async def sessions() -> AsyncIterator[async_sessionmaker]:
    engine: AsyncEngine = create_async_engine(
        "sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = make_sessionmaker(engine)
    async with sessions() as session:
        for key in KEYS:
            await upsert_source(session, SourceInfo(key, key, key, "IL", "https://x.test/"))
        await session.commit()
    yield sessions
    await engine.dispose()


async def record(sessions: async_sessionmaker, key: str, finished: datetime, ok: bool) -> None:
    async with sessions() as session:
        session.add(SyncRun(source_key=key, started_at=finished, finished_at=finished, ok=ok))
        await session.commit()


def test_parse_time() -> None:
    assert scheduler.parse_time(" 04:30 ") == time(4, 30)
    with pytest.raises(ValueError):
        scheduler.parse_time("4.30")


def test_next_run_is_tonight_or_tomorrow() -> None:
    assert scheduler.next_run(local(2026, 12, 16, 1, 0), AT) == local(2026, 12, 16, 4, 30)
    assert scheduler.next_run(local(2026, 12, 16, 4, 30), AT) == local(2026, 12, 17, 4, 30)
    assert scheduler.next_run(local(2026, 12, 16, 23, 0), AT) == local(2026, 12, 17, 4, 30)


def test_next_run_keeps_local_time_across_daylight_saving() -> None:
    # Israel moves its clocks forward early on Friday 2026-03-27.
    wake = scheduler.next_run(local(2026, 3, 26, 22, 0), AT)
    assert (wake.hour, wake.minute) == (4, 30)
    assert wake.utcoffset() == timedelta(hours=3)


@pytest.mark.anyio
async def test_due_until_every_source_synced_recently(sessions: async_sessionmaker) -> None:
    now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
    assert await scheduler.is_due(sessions, KEYS, now)  # never synced

    await record(sessions, "a", now - timedelta(hours=2), ok=True)
    assert await scheduler.is_due(sessions, KEYS, now)  # "b" never synced

    await record(sessions, "b", now - timedelta(hours=3), ok=True)
    assert not await scheduler.is_due(sessions, KEYS, now)

    await record(sessions, "b", now - timedelta(hours=1), ok=False)  # a later failure
    assert not await scheduler.is_due(sessions, KEYS, now)  # last success still fresh
    assert await scheduler.is_due(sessions, KEYS, now + timedelta(hours=19))


class FakeTime:
    def __init__(self, start: datetime) -> None:
        self.now = start
        self.slept: list[float] = []

    def clock(self) -> datetime:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += timedelta(seconds=seconds)


@pytest.mark.anyio
async def test_catches_up_on_start_then_runs_nightly(sessions: async_sessionmaker) -> None:
    fake = FakeTime(local(2026, 12, 18, 21, 0))  # a Friday evening, never synced
    calls: list[tuple[datetime, bool]] = []

    async def run_once(retry: bool) -> None:
        calls.append((fake.now, retry))
        fake.now += timedelta(minutes=5)

    await scheduler.run_forever(
        run_once, sessions, KEYS, at=AT, tz=TZ, clock=fake.clock, sleep=fake.sleep, max_runs=3
    )

    assert calls == [
        (local(2026, 12, 18, 21, 0), False),  # catch-up right away
        (local(2026, 12, 19, 4, 30), True),  # Saturday night: also retry unmatched
        (local(2026, 12, 20, 4, 30), False),
    ]
    assert max(fake.slept) <= scheduler.CHECK_EVERY_SECONDS  # short steps, wall clock


@pytest.mark.anyio
async def test_no_catch_up_when_fresh_and_a_crash_does_not_stop_it(
    sessions: async_sessionmaker,
) -> None:
    fake = FakeTime(local(2026, 12, 16, 10, 0))
    for key in KEYS:
        await record(sessions, key, fake.now.astimezone(UTC) - timedelta(hours=5), ok=True)
    calls: list[datetime] = []

    async def run_once(retry: bool) -> None:
        calls.append(fake.now)
        if len(calls) == 1:
            raise RuntimeError("source exploded")

    await scheduler.run_forever(
        run_once, sessions, KEYS, at=AT, tz=TZ, clock=fake.clock, sleep=fake.sleep, max_runs=2
    )

    assert calls == [local(2026, 12, 17, 4, 30), local(2026, 12, 18, 4, 30)]
