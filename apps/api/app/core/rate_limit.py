"""Fixed-window rate limit per client on /v1/*, stored in Redis. Fails open."""

import hashlib
import logging
import time
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from redis.exceptions import RedisError

from app.core.cache import KEY_PREFIX, Cache
from app.core.errors import error_response

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60
LIMITED_PREFIX = "/v1/"


def _client_key(request: Request) -> str:
    # The IP is only hashed into a short-lived counter key; it is never stored as-is.
    # Behind a proxy, uvicorn's --proxy-headers (FORWARDED_ALLOW_IPS) sets request.client.
    ip = request.client.host if request.client else "unknown"
    return hashlib.sha256(ip.encode()).hexdigest()[:16]


def install_rate_limit(app: FastAPI, limit_per_minute: int) -> None:
    if limit_per_minute <= 0:
        return

    @app.middleware("http")
    async def rate_limit(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if not request.url.path.startswith(LIMITED_PREFIX):
            return await call_next(request)

        cache: Cache = request.app.state.cache
        redis = cache.redis
        if redis is None:
            return await call_next(request)

        window = int(time.time() // WINDOW_SECONDS)
        key = f"{KEY_PREFIX}rl:{_client_key(request)}:{window}"
        try:
            count = await redis.incr(key)
            if count == 1:
                await redis.expire(key, WINDOW_SECONDS)
        except RedisError as exc:
            logger.warning("rate limiter unavailable: %s", exc)
            return await call_next(request)

        if count > limit_per_minute:
            retry_after = WINDOW_SECONDS - int(time.time() % WINDOW_SECONDS)
            return error_response(
                429,
                "rate_limited",
                "Too many requests. Please slow down.",
                headers={"Retry-After": str(retry_after)},
            )

        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit_per_minute)
        response.headers["X-RateLimit-Remaining"] = str(max(0, limit_per_minute - count))
        return response
