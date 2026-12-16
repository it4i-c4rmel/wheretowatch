"""Batched, fire-and-forget writes of analytics events.

Requests only append rows to an in-memory queue (never awaiting the database). A
background task writes them in batches every couple of seconds, or sooner when a batch
fills up. If the database is down the batch is dropped and logged: analytics never
slows down or breaks a page. A full queue drops new events the same way.
"""

import asyncio
import contextlib
import logging
from collections import defaultdict, deque
from typing import Any

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db.models import Base

logger = logging.getLogger(__name__)

Row = tuple[type[Base], dict[str, Any]]


class EventWriter:
    def __init__(
        self,
        sessions: async_sessionmaker,
        *,
        batch_size: int = 200,
        interval_seconds: float = 2.0,
        max_queue: int = 10_000,
    ) -> None:
        self._sessions = sessions
        self._batch_size = batch_size
        self._interval = interval_seconds
        self._max_queue = max_queue
        self._queue: deque[Row] = deque()
        self._wake = asyncio.Event()
        self._lock = asyncio.Lock()
        self._task: asyncio.Task[None] | None = None
        self.dropped = 0

    @property
    def pending(self) -> int:
        return len(self._queue)

    def submit(self, rows: list[Row]) -> int:
        """Queue rows without waiting; returns how many were accepted."""
        room = self._max_queue - len(self._queue)
        accepted = rows[: max(room, 0)]
        if len(accepted) < len(rows):
            self.dropped += len(rows) - len(accepted)
            logger.warning("analytics queue full: dropped %d events", len(rows) - len(accepted))
        self._queue.extend(accepted)
        if len(self._queue) >= self._batch_size:
            self._wake.set()
        return len(accepted)

    async def flush(self) -> int:
        """Write everything queued now, batch by batch; returns rows written."""
        written = 0
        async with self._lock:
            while self._queue:
                count = min(self._batch_size, len(self._queue))
                batch = [self._queue.popleft() for _ in range(count)]
                by_table: dict[type[Base], list[dict[str, Any]]] = defaultdict(list)
                for model, values in batch:
                    by_table[model].append(values)
                try:
                    async with self._sessions() as session:
                        for model, values in by_table.items():
                            await session.execute(insert(model), values)
                        await session.commit()
                except Exception as exc:  # never let analytics take the writer down
                    self.dropped += count
                    logger.warning("analytics batch of %d dropped: %s", count, exc)
                else:
                    written += count
        return written

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name="analytics-writer")

    async def stop(self) -> None:
        """Stop the background task and write what's left."""
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        await self.flush()

    async def _run(self) -> None:
        while True:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), self._interval)
            self._wake.clear()
            await self.flush()
