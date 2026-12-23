"""Database tables: the Israeli catalog (our own data, alongside TMDB's) and analytics.

Each row of `catalog_items` is one title as one source lists it. Sync jobs upsert rows
by (source, external_id), stamp `last_seen_at`, and mark rows that disappeared from
the source inactive. The matcher links rows to TMDB titles; the title API reads active,
matched rows for the requested country.
"""

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Values used in the text columns below (kept as plain strings for portability).
MEDIA_TYPES = ("movie", "tv")
OFFER_TYPES = ("stream", "free", "rent", "buy")
MATCH_STATUSES = ("pending", "matched", "unmatched", "manual")


class Base(DeclarativeBase):
    pass


class CatalogSource(Base):
    """A catalog we sync (FreeTV, Lev...). Metadata comes from the source's code."""

    __tablename__ = "catalog_sources"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    name_en: Mapped[str] = mapped_column(String(100))
    name_he: Mapped[str] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(2))
    website_url: Mapped[str] = mapped_column(String(300))
    # True when the source only exposes part of the service's catalog.
    partial: Mapped[bool] = mapped_column(Boolean, default=False)
    # Availability is inferred, not read from the service (shown as "likely").
    estimated: Mapped[bool] = mapped_column(Boolean, default=False)
    tmdb_provider_id: Mapped[int | None] = mapped_column(Integer)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_sync_ok: Mapped[bool | None] = mapped_column(Boolean)

    @property
    def offer_key(self) -> str:
        """The service's id in the API. One TMDB also knows uses TMDB's, so a visitor who
        has it (e.g. Disney+) is recognized whichever side an offer comes from."""
        if self.tmdb_provider_id is not None:
            return f"tmdb:{self.tmdb_provider_id}"
        return f"catalog:{self.key}"


class CatalogItem(Base):
    __tablename__ = "catalog_items"
    __table_args__ = (
        UniqueConstraint("source_key", "external_id", name="uq_catalog_item_source_ref"),
        Index("ix_catalog_items_tmdb", "media_type", "tmdb_id"),
        Index("ix_catalog_items_match_status", "match_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_key: Mapped[str] = mapped_column(ForeignKey("catalog_sources.key", ondelete="CASCADE"))
    external_id: Mapped[str] = mapped_column(String(100))
    media_type: Mapped[str] = mapped_column(String(10))
    offer_type: Mapped[str] = mapped_column(String(10))
    title_he: Mapped[str | None] = mapped_column(String(300))
    title_en: Mapped[str | None] = mapped_column(String(300))
    year: Mapped[int | None] = mapped_column(Integer)
    # The title's page on the platform itself (never a third-party site).
    url: Mapped[str | None] = mapped_column(String(500))
    price_minor: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str | None] = mapped_column(String(3))
    extra: Mapped[dict] = mapped_column(JSON, default=dict)

    active: Mapped[bool] = mapped_column(Boolean, default=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    match_status: Mapped[str] = mapped_column(String(10), default="pending")
    tmdb_id: Mapped[int | None] = mapped_column(Integer)
    match_score: Mapped[float | None] = mapped_column(Float)
    matched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SyncRun(Base):
    """One run of one source's sync, for monitoring and debugging."""

    __tablename__ = "sync_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_key: Mapped[str] = mapped_column(ForeignKey("catalog_sources.key", ondelete="CASCADE"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ok: Mapped[bool | None] = mapped_column(Boolean)
    fetched: Mapped[int] = mapped_column(Integer, default=0)
    created: Mapped[int] = mapped_column(Integer, default=0)
    updated: Mapped[int] = mapped_column(Integer, default=0)
    deactivated: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)


# --- analytics (anonymous usage events) -------------------------------------------
#
# Append-only, written in batches by app.analytics.writer. No IPs, no cookies: a
# visitor is a hash that changes every day (see app.analytics.privacy). Raw events
# are deleted after ANALYTICS_RETENTION_DAYS; daily rollups are kept.

# BIGINT in Postgres; SQLite (tests) only auto-increments a plain INTEGER key.
_EventId = BigInteger().with_variant(Integer, "sqlite")


class _Event:
    id: Mapped[int] = mapped_column(_EventId, primary_key=True, autoincrement=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Daily visitor hash: counts unique visitors per day, can't follow anyone across days.
    visitor_hash: Mapped[str | None] = mapped_column(String(16))
    ui_locale: Mapped[str] = mapped_column(String(5))
    country_code: Mapped[str] = mapped_column(String(2))
    device: Mapped[str] = mapped_column(String(10))  # mobile | tablet | desktop


class SearchEvent(_Event, Base):
    """One search: what was typed (cleaned, or null when it looked personal) and the outcome."""

    __tablename__ = "search_events"
    __table_args__ = (Index("ix_search_events_occurred", "occurred_at"),)

    query_norm: Mapped[str | None] = mapped_column(String(100))
    query_language: Mapped[str] = mapped_column(String(5))  # TMDB language searched, e.g. he-IL
    result_count: Mapped[int] = mapped_column(Integer)
    chosen_media_type: Mapped[str | None] = mapped_column(String(10))
    chosen_tmdb_id: Mapped[int | None] = mapped_column(Integer)


class TitleView(_Event, Base):
    __tablename__ = "title_views"
    __table_args__ = (
        Index("ix_title_views_occurred", "occurred_at"),
        Index("ix_title_views_title", "media_type", "tmdb_id", "occurred_at"),
    )

    media_type: Mapped[str] = mapped_column(String(10))
    tmdb_id: Mapped[int] = mapped_column(Integer)
    available: Mapped[bool] = mapped_column(Boolean)
    offers_count: Mapped[int] = mapped_column(Integer)


class CountryChange(_Event, Base):
    """The visitor picked another country (country_code is the new one)."""

    __tablename__ = "country_changes"
    __table_args__ = (Index("ix_country_changes_occurred", "occurred_at"),)

    from_code: Mapped[str | None] = mapped_column(String(2))
    was_auto_detected: Mapped[bool] = mapped_column(Boolean)


class ServiceClick(_Event, Base):
    """A click on a link to a service's own page (only catalog offers have links)."""

    __tablename__ = "service_clicks"
    __table_args__ = (
        Index("ix_service_clicks_occurred", "occurred_at"),
        Index("ix_service_clicks_title", "media_type", "tmdb_id", "occurred_at"),
    )

    media_type: Mapped[str] = mapped_column(String(10))
    tmdb_id: Mapped[int] = mapped_column(Integer)
    offer_key: Mapped[str] = mapped_column(String(60))
    offer_type: Mapped[str] = mapped_column(String(10))


# --- analytics rollups (kept after raw events are deleted) --------------------------
# One row per UTC day, rebuilt from raw events by app.analytics.rollup (idempotent).


class AnalyticsDaily(Base):
    __tablename__ = "analytics_daily"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    visitors: Mapped[int] = mapped_column(Integer)
    searches: Mapped[int] = mapped_column(Integer)
    zero_result_searches: Mapped[int] = mapped_column(Integer)
    title_views: Mapped[int] = mapped_column(Integer)
    service_clicks: Mapped[int] = mapped_column(Integer)
    country_changes: Mapped[int] = mapped_column(Integer)


class TitleDaily(Base):
    __tablename__ = "title_daily"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    media_type: Mapped[str] = mapped_column(String(10), primary_key=True)
    tmdb_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    country_code: Mapped[str] = mapped_column(String(2), primary_key=True)
    views: Mapped[int] = mapped_column(Integer)
    clicks: Mapped[int] = mapped_column(Integer)
    visitors: Mapped[int] = mapped_column(Integer)


class SearchDaily(Base):
    """Searches per normalized query (queries filtered out as personal aren't here)."""

    __tablename__ = "search_daily"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    query_norm: Mapped[str] = mapped_column(String(100), primary_key=True)
    query_language: Mapped[str] = mapped_column(String(5), primary_key=True)
    searches: Mapped[int] = mapped_column(Integer)
    zero_results: Mapped[int] = mapped_column(Integer)
