"""Database tables for the Israeli catalog (our own data, alongside TMDB's).

Each row of `catalog_items` is one title as one source lists it. Sync jobs upsert rows
by (source, external_id), stamp `last_seen_at`, and mark rows that disappeared from
the source inactive. The matcher links rows to TMDB titles; the title API reads active,
matched rows for the requested country.
"""

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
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
