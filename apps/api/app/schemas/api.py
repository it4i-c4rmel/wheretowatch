"""Public response models: the API contract the web app is generated from."""

from typing import Literal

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


class Offer(BaseModel):
    provider_id: int
    name: str
    logo_url: str | None = None
    display_priority: int


class OfferGroups(BaseModel):
    stream: list[Offer] = Field(default_factory=list, description="Included with a subscription")
    rent: list[Offer] = Field(default_factory=list)
    buy: list[Offer] = Field(default_factory=list)
    free: list[Offer] = Field(default_factory=list, description="Free, including ad-supported")


class Availability(BaseModel):
    country: str
    has_offers: bool
    offers: OfferGroups
    watch_page_url: str | None = Field(None, description="TMDB watch page for this country")
    available_in: list[str] = Field(
        default_factory=list,
        description="Other enabled countries where the title has at least one offer",
    )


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


# --- countries & geo ---------------------------------------------------------


class CountryOut(BaseModel):
    code: str
    name: str = Field(description="Country name in the requested language")
    english_name: str


class CountriesResponse(BaseModel):
    default: str
    countries: list[CountryOut]


class GeoResponse(BaseModel):
    detected: str | None = Field(description="Country from the CDN header, if any")
    country: str = Field(description="Country to preselect (always an enabled country)")
    is_supported: bool = Field(description="Whether the detected country is enabled")


# --- errors ------------------------------------------------------------------


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody
