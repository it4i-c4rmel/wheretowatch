"""Public response models: the API contract the web app is generated from."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

MediaTypeOut = Literal["movie", "tv"]

ATTRIBUTION = "Streaming availability data provided by JustWatch via TMDB."


# --- search ------------------------------------------------------------------


class SearchItem(BaseModel):
    id: int
    media_type: MediaTypeOut
    title: str = Field(description="Title in the search language, falling back to the original")
    original_title: str
    original_language: str | None = None
    year: int | None = None
    poster_url: str | None = Field(None, description="Small poster (w92) for autocomplete rows")


class SearchResponse(BaseModel):
    query: str
    language: str = Field(description="TMDB language used for the search, e.g. he-IL")
    page: int
    total_pages: int
    results: list[SearchItem]


# --- titles ------------------------------------------------------------------


class Price(BaseModel):
    amount_minor: int = Field(description="In the currency's minor unit (agorot, cents)")
    currency: str


class Offer(BaseModel):
    key: str = Field(
        description="The service's stable id: 'tmdb:<provider_id>', or 'catalog:<source>' "
        "for a service TMDB doesn't know"
    )
    source: Literal["tmdb", "catalog"] = Field(
        description="tmdb: JustWatch data via TMDB; catalog: our own sync of the service"
    )
    provider_id: int | None = Field(None, description="The service's TMDB provider id, if any")
    name: str
    logo_url: str | None = None
    display_priority: int
    url: str | None = Field(None, description="The title on the service itself, when known")
    price: Price | None = None
    partial: bool = Field(False, description="The service's catalog is only partly known")
    estimated: bool = Field(
        False, description="Inferred, not confirmed by the service (shown as 'likely')"
    )


class OfferGroups(BaseModel):
    stream: list[Offer] = Field(default_factory=list, description="Included with a subscription")
    rent: list[Offer] = Field(default_factory=list)
    buy: list[Offer] = Field(default_factory=list)
    free: list[Offer] = Field(default_factory=list, description="Free, including ad-supported")


class CoverageService(BaseModel):
    name: str
    url: str | None = Field(None, description="The service's own website")


class Coverage(BaseModel):
    """How much we know about services in the country, so visitors know what to check.

    Every service TMDB/JustWatch tracks counts as checked too (not listed here)."""

    checked: list[CoverageService] = Field(
        default_factory=list, description="Our own full catalog syncs (synced nightly)"
    )
    partial: list[CoverageService] = Field(
        default_factory=list,
        description="Services we see only part of, or estimate: missing here may still be there",
    )
    unchecked: list[CoverageService] = Field(
        default_factory=list, description="Services we can't see at all: check them directly"
    )


class Availability(BaseModel):
    country: str
    has_offers: bool
    offers: OfferGroups
    available_in: list[str] = Field(
        default_factory=list,
        description="Other enabled countries where the title has at least one offer",
    )
    coverage: Coverage = Field(default_factory=Coverage)


class TitleResponse(BaseModel):
    id: int
    media_type: MediaTypeOut
    language: str
    title: str
    original_title: str
    original_language: str | None = None
    overview: str = ""
    tagline: str = ""
    year: int | None = None
    runtime_minutes: int | None = None
    number_of_seasons: int | None = None
    genres: list[str] = Field(default_factory=list)
    poster_url: str | None = None
    backdrop_url: str | None = None
    palette: list[str] = Field(
        default_factory=list, description="Dominant poster colors as hex, most frequent first"
    )
    availability: Availability
    attribution: str = ATTRIBUTION


class TitleServiceOut(BaseModel):
    key: str = Field(description="Same key as `Offer.key`")
    name: str
    offer_type: Literal["stream", "free", "rent", "buy"] = Field(
        description="The cheapest way to watch it there: stream, then free, rent, buy"
    )
    estimated: bool = False


class TitleServices(BaseModel):
    media_type: MediaTypeOut
    id: int
    services: list[TitleServiceOut]


class AvailabilityBatchResponse(BaseModel):
    country: str
    titles: list[TitleServices] = Field(
        description="In the order asked; a title we couldn't look up right now is left out"
    )
    attribution: str = ATTRIBUTION


# --- countries & geo ---------------------------------------------------------


class CountryOut(BaseModel):
    code: str
    name: str = Field(description="Country name in the requested language")
    english_name: str


class CountriesResponse(BaseModel):
    default: str
    countries: list[CountryOut]


class ServiceOut(BaseModel):
    key: str = Field(description="Same key as `Offer.key`: 'tmdb:<id>' or 'catalog:<source>'")
    source: Literal["tmdb", "catalog"]
    name: str
    logo_url: str | None = None
    partial: bool = False
    estimated: bool = False


class ServicesResponse(BaseModel):
    country: str
    services: list[ServiceOut] = Field(
        description="Our own catalog's services first, then TMDB's in its display order"
    )


class GeoResponse(BaseModel):
    detected: str | None = Field(description="Country from the CDN header, if any")
    country: str = Field(description="Country to preselect (always an enabled country)")
    is_supported: bool = Field(description="Whether the detected country is enabled")


# --- analytics events (request bodies) --------------------------------------


class TitleRef(BaseModel):
    media_type: MediaTypeOut
    id: int = Field(ge=1)


class SearchEventIn(BaseModel):
    """A finished search: sent when the visitor picks a result or leaves the search box."""

    type: Literal["search"]
    query: str = Field(max_length=200)
    result_count: int = Field(ge=0, le=1000)
    chosen: TitleRef | None = None


class TitleViewEventIn(BaseModel):
    type: Literal["title_view"]
    title: TitleRef
    available: bool = Field(description="The title has offers in the event's country")
    offers_count: int = Field(ge=0, le=500)


class CountryChangeEventIn(BaseModel):
    """The visitor picked a country; the batch's `country` is the new one."""

    type: Literal["country_change"]
    from_country: str | None = Field(None, min_length=2, max_length=2)
    auto_detected: bool = Field(description="The previous country was detected, not chosen")


class ServiceClickEventIn(BaseModel):
    """A click on a link to the service's own page for a title."""

    type: Literal["service_click"]
    title: TitleRef
    offer_key: str = Field(max_length=60, pattern=r"^(tmdb|catalog):[a-z0-9_]+$")
    offer_type: Literal["stream", "rent", "buy", "free"]


EventIn = Annotated[
    SearchEventIn | TitleViewEventIn | CountryChangeEventIn | ServiceClickEventIn,
    Field(discriminator="type"),
]


class EventsRequest(BaseModel):
    """Anonymous usage events from the web app (sent with navigator.sendBeacon)."""

    lang: str = Field(description="UI locale")
    country: str = Field(min_length=2, max_length=2, description="Country shown to the visitor")
    events: list[EventIn] = Field(min_length=1, max_length=20)


# --- stats (admin only) ------------------------------------------------------


class TrendingItem(BaseModel):
    media_type: MediaTypeOut
    id: int
    title: str | None = Field(None, description="In the requested language; null if TMDB failed")
    poster_url: str | None = None
    score: float = Field(description="Views + 3 x clicks; the last 24 h count 1, then 0.5, 0.25")
    views_24h: int
    clicks_24h: int


class TrendingResponse(BaseModel):
    country: str | None = Field(description="Country filter, or null for all countries")
    generated_at: datetime
    window_hours: int
    items: list[TrendingItem]


class PublicTrendingItem(BaseModel):
    media_type: MediaTypeOut
    id: int
    title: str
    year: int | None = None
    poster_url: str | None = Field(None, description="Poster (w342) for the home page row")


class PublicTrendingResponse(BaseModel):
    country: str
    items: list[PublicTrendingItem] = Field(
        description="Most viewed titles in the country lately (views + 3 x service clicks "
        "over 72 h), each seen by at least 3 different visitors; empty when there isn't enough"
    )


class QueryCount(BaseModel):
    query: str = Field(description="Normalized query text")
    language: str = Field(description="TMDB language searched, e.g. he-IL")
    searches: int
    zero_results: int


class SearchStatsResponse(BaseModel):
    days: int
    searches: int
    zero_result_searches: int
    top: list[QueryCount] = Field(description="Most searched queries")
    zero_result: list[QueryCount] = Field(
        description="Queries that most often found nothing: titles people want that TMDB lacks"
    )


# --- errors ------------------------------------------------------------------


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody
