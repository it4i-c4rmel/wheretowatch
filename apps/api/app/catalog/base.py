"""What a catalog source is, and what it hands to the sync runner."""

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import httpx2

MediaType = Literal["movie", "tv"]
OfferType = Literal["stream", "free", "rent", "buy"]


@dataclass(frozen=True)
class SourceInfo:
    key: str
    name_en: str
    name_he: str
    country: str
    website_url: str
    # True when the source can only see part of the service's catalog.
    partial: bool = False


@dataclass
class CatalogEntry:
    """One title as a source lists it. `external_id` is stable within the source."""

    external_id: str
    media_type: MediaType
    offer_type: OfferType
    title_he: str | None = None
    title_en: str | None = None
    year: int | None = None
    url: str | None = None
    price_minor: int | None = None
    currency: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class KnownItem:
    """What we already stored for an item, so sources can skip per-title requests."""

    year: int | None
    price_minor: int | None


class CatalogSourceError(RuntimeError):
    """The source answered in a shape we don't recognize (it probably changed)."""


class Source(Protocol):
    info: SourceInfo

    async def fetch(
        self, http: "PoliteClient", known: dict[str, KnownItem]
    ) -> list[CatalogEntry]: ...


class PoliteClient(Protocol):
    """HTTP client that identifies itself and spaces out requests per host."""

    async def get(self, url: str, params: dict[str, Any] | None = None) -> httpx2.Response: ...

    async def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any: ...
