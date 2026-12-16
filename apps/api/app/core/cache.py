"""JSON cache on Redis that fails open: if Redis is down, callers just get uncached data."""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

KEY_PREFIX = "wtw:v1:"  # bump to invalidate everything after a format change

# Time-to-live values (seconds), see PLAN.md "Caching strategy".
TTL_SEARCH = 24 * 3600
TTL_TITLE = 7 * 24 * 3600
TTL_WATCH_PROVIDERS = 6 * 3600
TTL_REGIONS = 7 * 24 * 3600
TTL_PROVIDER_LIST = 24 * 3600
TTL_PALETTE = 30 * 24 * 3600
TTL_TRENDING = 10 * 60

_LOCK_TTL_SECONDS = 10
_LOCK_WAIT_SECONDS = 3.0
_LOCK_POLL_SECONDS = 0.05


class Cache:
    def __init__(self, redis: Redis | None) -> None:
        self._redis = redis

    @property
    def redis(self) -> Redis | None:
        return self._redis

    async def get(self, key: str) -> Any | None:
        if self._redis is None:
            return None
        try:
            raw = await self._redis.get(KEY_PREFIX + key)
        except RedisError as exc:
            logger.warning("cache get failed for %s: %s", key, exc)
            return None
        return None if raw is None else json.loads(raw)

    async def set(self, key: str, value: Any, ttl: int) -> None:
        if self._redis is None:
            return
        try:
            await self._redis.set(KEY_PREFIX + key, json.dumps(value, ensure_ascii=False), ex=ttl)
        except RedisError as exc:
            logger.warning("cache set failed for %s: %s", key, exc)

    async def get_or_set(self, key: str, ttl: int, factory: Callable[[], Awaitable[Any]]) -> Any:
        """Return the cached value, or compute it once and cache it.

        A short Redis lock stops concurrent misses for the same key from all calling
        upstream at once (cache stampede). Waiters give up after a few seconds and
        compute the value themselves, so a stuck lock never blocks a request for long.
        """
        cached = await self.get(key)
        if cached is not None:
            return cached

        lock_key = f"{KEY_PREFIX}lock:{key}"
        got_lock = await self._try_lock(lock_key)
        if not got_lock:
            waited = 0.0
            while waited < _LOCK_WAIT_SECONDS:
                await asyncio.sleep(_LOCK_POLL_SECONDS)
                waited += _LOCK_POLL_SECONDS
                cached = await self.get(key)
                if cached is not None:
                    return cached
        try:
            value = await factory()
            await self.set(key, value, ttl)
            return value
        finally:
            if got_lock:
                await self._unlock(lock_key)

    async def _try_lock(self, lock_key: str) -> bool:
        if self._redis is None:
            return True  # no shared cache: nothing to coordinate
        try:
            return bool(await self._redis.set(lock_key, "1", nx=True, ex=_LOCK_TTL_SECONDS))
        except RedisError:
            return True

    async def _unlock(self, lock_key: str) -> None:
        if self._redis is None:
            return
        try:
            await self._redis.delete(lock_key)
        except RedisError:
            pass
