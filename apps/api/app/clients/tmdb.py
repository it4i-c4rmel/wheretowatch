"""TMDB API v3 client. The only module that makes requests to TMDB."""

import asyncio
import logging
from typing import Any, Literal

import httpx2

logger = logging.getLogger(__name__)

MediaType = Literal["movie", "tv"]

_RETRY_STATUSES = {429, 500, 502, 503, 504}
_MAX_RETRY_AFTER_SECONDS = 2.0
_sleep = asyncio.sleep  # indirection so tests can skip real waits


class TmdbError(Exception):
    """TMDB could not answer the request."""


class TmdbNotConfiguredError(TmdbError):
    """No TMDB token is set."""


class TmdbNotFoundError(TmdbError):
    """TMDB has no such title."""


class TmdbUnavailableError(TmdbError):
    """TMDB is down, rate limiting us, or rejecting our credentials."""


class TmdbClient:
    def __init__(
        self,
        token: str | None,
        *,
        base_url: str,
        image_base_url: str,
        timeout: float = 5.0,
        max_retries: int = 2,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._token = token
        self._image_base_url = image_base_url.rstrip("/")
        self._max_retries = max_retries
        self._http = httpx2.AsyncClient(
            base_url=base_url.rstrip("/") + "/",
            timeout=timeout,
            transport=transport,
            headers={"Accept": "application/json"},
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    # --- endpoints -----------------------------------------------------------

    async def search_multi(self, query: str, language: str, page: int = 1) -> dict[str, Any]:
        return await self._get(
            "search/multi",
            {"query": query, "language": language, "page": page, "include_adult": "false"},
        )

    async def search_titles(
        self, media_type: MediaType, query: str, language: str
    ) -> dict[str, Any]:
        """Search one media type (used by the catalog matcher)."""
        return await self._get(
            f"search/{media_type}",
            {"query": query, "language": language, "include_adult": "false"},
        )

    async def discover(self, media_type: MediaType, params: dict[str, Any]) -> dict[str, Any]:
        """Filtered title lists (e.g. by watch provider, region and company)."""
        return await self._get(f"discover/{media_type}", params)

    async def details(self, media_type: MediaType, tmdb_id: int, language: str) -> dict[str, Any]:
        return await self._get(f"{media_type}/{tmdb_id}", {"language": language})

    async def watch_providers(self, media_type: MediaType, tmdb_id: int) -> dict[str, Any]:
        """Availability for every country in one call (data from JustWatch)."""
        return await self._get(f"{media_type}/{tmdb_id}/watch/providers", {})

    async def provider_list(
        self, media_type: MediaType, region: str, language: str
    ) -> dict[str, Any]:
        """Every watch provider TMDB knows in `region`, with per-country display order."""
        return await self._get(
            f"watch/providers/{media_type}", {"watch_region": region, "language": language}
        )

    async def watch_regions(self, language: str) -> dict[str, Any]:
        """Countries TMDB has availability data for, with names in `language`."""
        return await self._get("watch/providers/regions", {"language": language})

    async def fetch_image(self, path: str, size: str) -> bytes:
        """Download an image (e.g. a poster) from TMDB's image CDN."""
        url = f"{self._image_base_url}/{size}{path}"
        try:
            response = await self._http.get(url)
        except httpx2.HTTPError as exc:
            raise TmdbUnavailableError(f"image download failed: {exc}") from exc
        if response.status_code != 200:
            raise TmdbUnavailableError(f"image download returned {response.status_code}")
        return response.content

    def image_url(self, path: str | None, size: str) -> str | None:
        return f"{self._image_base_url}/{size}{path}" if path else None

    # --- transport -----------------------------------------------------------

    async def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        if not self._token:
            raise TmdbNotConfiguredError("TMDB_API_READ_TOKEN is not set")

        headers = {"Authorization": f"Bearer {self._token}"}
        attempt = 0
        while True:
            try:
                response = await self._http.get(path, params=params, headers=headers)
            except httpx2.TransportError as exc:
                if attempt < self._max_retries:
                    attempt += 1
                    await _sleep(self._backoff(attempt))
                    continue
                raise TmdbUnavailableError(f"TMDB request failed: {exc}") from exc

            status = response.status_code
            if status == 200:
                return response.json()
            if status == 404:
                raise TmdbNotFoundError(path)
            if status in _RETRY_STATUSES and attempt < self._max_retries:
                attempt += 1
                await _sleep(self._retry_delay(response, attempt))
                continue
            if status in (401, 403):
                logger.error("TMDB rejected our credentials (%s)", status)
            raise TmdbUnavailableError(f"TMDB returned {status} for {path}")

    @staticmethod
    def _backoff(attempt: int) -> float:
        return 0.25 * (2 ** (attempt - 1))

    def _retry_delay(self, response: httpx2.Response, attempt: int) -> float:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                return min(float(retry_after), _MAX_RETRY_AFTER_SECONDS)
            except ValueError:
                pass
        return self._backoff(attempt)
