import asyncio

import fakeredis
import pytest
from redis.exceptions import ConnectionError as RedisConnectionError

from app.core.cache import KEY_PREFIX, Cache

pytestmark = pytest.mark.anyio


class BrokenRedis:
    """Every command fails, like an unreachable Redis."""

    def __getattr__(self, name: str):
        async def fail(*args, **kwargs):
            raise RedisConnectionError("redis is down")

        return fail


async def test_get_or_set_computes_once_then_serves_cache() -> None:
    redis = fakeredis.FakeAsyncRedis()
    cache = Cache(redis)
    calls = 0

    async def factory() -> dict:
        nonlocal calls
        calls += 1
        return {"title": "הסנדק"}

    assert await cache.get_or_set("k", 60, factory) == {"title": "הסנדק"}
    assert await cache.get_or_set("k", 60, factory) == {"title": "הסנדק"}
    assert calls == 1
    assert 0 < await redis.ttl(KEY_PREFIX + "k") <= 60


async def test_concurrent_misses_call_upstream_once() -> None:
    cache = Cache(fakeredis.FakeAsyncRedis())
    calls = 0

    async def slow_factory() -> dict:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.1)
        return {"v": 1}

    results = await asyncio.gather(*(cache.get_or_set("k", 60, slow_factory) for _ in range(5)))
    assert results == [{"v": 1}] * 5
    assert calls == 1


async def test_factory_errors_are_not_cached() -> None:
    cache = Cache(fakeredis.FakeAsyncRedis())

    async def failing() -> dict:
        raise RuntimeError("upstream down")

    with pytest.raises(RuntimeError):
        await cache.get_or_set("k", 60, failing)
    assert await cache.get("k") is None
    assert await cache.get_or_set("k", 60, lambda: asyncio.sleep(0, {"v": 2})) == {"v": 2}


async def test_redis_down_fails_open() -> None:
    cache = Cache(BrokenRedis())  # type: ignore[arg-type]
    assert await cache.get_or_set("k", 60, lambda: asyncio.sleep(0, {"v": 3})) == {"v": 3}


async def test_no_redis_configured() -> None:
    cache = Cache(None)
    assert await cache.get_or_set("k", 60, lambda: asyncio.sleep(0, {"v": 4})) == {"v": 4}
