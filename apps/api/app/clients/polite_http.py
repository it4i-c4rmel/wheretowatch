"""Polite HTTP client for catalog syncs (the only outbound HTTP besides TMDB).

Honest User-Agent, one request per host at a time with a minimum gap, robots.txt
respected, and a few retries for flaky networks.
"""

import asyncio
import logging
import time
from typing import Any
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx2

from app.catalog.base import CatalogSourceError

logger = logging.getLogger(__name__)

USER_AGENT = "WhereToWatch-catalog/0.1 (catalog sync; respects robots.txt)"


class RobotsDisallowedError(CatalogSourceError):
    pass


class PoliteHttp:
    def __init__(
        self,
        *,
        min_interval: float = 1.0,
        timeout: float = 20.0,
        retries: int = 2,
        transport: httpx2.AsyncBaseTransport | None = None,
        respect_robots: bool = True,
    ) -> None:
        self._client = httpx2.AsyncClient(
            headers={"User-Agent": USER_AGENT, "Accept": "application/json, text/html;q=0.9"},
            timeout=timeout,
            follow_redirects=True,
            transport=transport,
        )
        self._min_interval = min_interval
        self._retries = retries
        self._respect_robots = respect_robots
        self._last: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._robots: dict[str, RobotFileParser | None] = {}

    async def aclose(self) -> None:
        await self._client.aclose()

    async def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        response = await self.get(url, params)
        try:
            return response.json()
        except ValueError as exc:
            raise CatalogSourceError(f"{url} did not return JSON") from exc

    async def get(self, url: str, params: dict[str, Any] | None = None) -> httpx2.Response:
        host = urlsplit(url).netloc
        await self._check_robots(url)
        lock = self._locks.setdefault(host, asyncio.Lock())
        async with lock:
            for attempt in range(self._retries + 1):
                await self._wait_turn(host)
                try:
                    response = await self._client.get(url, params=params)
                except httpx2.TransportError:
                    if attempt == self._retries:
                        raise
                    continue
                if response.status_code >= 500 and attempt < self._retries:
                    continue
                response.raise_for_status()
                return response
        raise AssertionError("unreachable")

    async def _wait_turn(self, host: str) -> None:
        gap = self._min_interval - (time.monotonic() - self._last.get(host, 0.0))
        if gap > 0:
            await asyncio.sleep(gap)
        self._last[host] = time.monotonic()

    async def _check_robots(self, url: str) -> None:
        if not self._respect_robots:
            return
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            self._robots[origin] = await self._load_robots(origin)
        rules = self._robots[origin]
        if rules is not None and not rules.can_fetch(USER_AGENT, url):
            raise RobotsDisallowedError(f"robots.txt at {origin} disallows {url}")

    async def _load_robots(self, origin: str) -> RobotFileParser | None:
        try:
            response = await self._client.get(f"{origin}/robots.txt")
        except httpx2.TransportError:
            logger.warning("could not read %s/robots.txt; treating as allowed", origin)
            return None
        if response.status_code >= 400 or "html" in response.headers.get("content-type", ""):
            return None  # no robots.txt (some single-page apps answer with their HTML)
        parser = RobotFileParser()
        parser.parse(response.text.splitlines())
        return parser
