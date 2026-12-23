"""All database reads and writes for the catalog."""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CatalogItem, CatalogSource, SyncRun

from .base import CatalogEntry, CatalogSourceError, KnownItem, SourceInfo

# If a sync returns fewer than this share of the items that were active before, the
# source is probably broken (layout change, partial outage): keep the old data.
MIN_KEEP_RATIO = 0.5
# ...but only once a source is big enough for the ratio to mean something.
MIN_ITEMS_FOR_RATIO = 20

# Changing any of these means the row may now be a different title: match again.
_MATCH_FIELDS = ("media_type", "title_he", "title_en", "year")
_OTHER_FIELDS = ("offer_type", "url", "price_minor", "currency", "extra")
# Set by a person through `python -m app.catalog review`: with a TMDB id it is shown,
# without one it is "not a title"; either way the matcher and syncs leave it alone.
MANUAL = "manual"
# Automatic matches below this score (or with no year to confirm them) are worth a look.
DOUBTFUL_BELOW = 0.95


@dataclass
class SyncCounts:
    fetched: int = 0
    created: int = 0
    updated: int = 0
    deactivated: int = 0


async def upsert_source(session: AsyncSession, info: SourceInfo) -> None:
    row = await session.get(CatalogSource, info.key)
    if row is None:
        row = CatalogSource(key=info.key)
        session.add(row)
    row.name_en = info.name_en
    row.name_he = info.name_he
    row.country = info.country
    row.website_url = info.website_url
    row.partial = info.partial
    row.estimated = info.estimated
    row.tmdb_provider_id = info.tmdb_provider_id


async def known_items(session: AsyncSession, source_key: str) -> dict[str, KnownItem]:
    rows = await session.execute(
        select(CatalogItem.external_id, CatalogItem.year, CatalogItem.price_minor).where(
            CatalogItem.source_key == source_key
        )
    )
    return {ext: KnownItem(year=year, price_minor=price) for ext, year, price in rows}


async def apply_sync(
    session: AsyncSession, source_key: str, entries: list[CatalogEntry], now: datetime
) -> SyncCounts:
    """Upsert what the source listed now; deactivate what it no longer lists."""
    by_id = {e.external_id: e for e in entries}  # a source may list a title twice
    existing = {
        row.external_id: row
        for row in (
            await session.scalars(select(CatalogItem).where(CatalogItem.source_key == source_key))
        )
    }
    previously_active = sum(1 for row in existing.values() if row.active)
    if previously_active >= MIN_ITEMS_FOR_RATIO and len(by_id) < previously_active * MIN_KEEP_RATIO:
        raise CatalogSourceError(
            f"{source_key} listed {len(by_id)} titles, down from {previously_active}; "
            "refusing to deactivate the rest (the source has probably changed)"
        )

    counts = SyncCounts(fetched=len(by_id))
    for external_id, entry in by_id.items():
        row = existing.get(external_id)
        if row is None:
            known = entry.tmdb_id is not None
            session.add(
                CatalogItem(
                    source_key=source_key,
                    external_id=external_id,
                    first_seen_at=now,
                    last_seen_at=now,
                    active=True,
                    match_status="matched" if known else "pending",
                    tmdb_id=entry.tmdb_id,
                    match_score=1.0 if known else None,
                    matched_at=now if known else None,
                    **{f: getattr(entry, f) for f in _MATCH_FIELDS + _OTHER_FIELDS},
                )
            )
            counts.created += 1
            continue

        changed = False
        # A person decided this row's match (`review`): syncs never undo that.
        manual = row.match_status == MANUAL
        for f in _MATCH_FIELDS:
            new = getattr(entry, f)
            # Keep a value we fetched earlier if this sync skipped it (e.g. year).
            if new is not None and new != getattr(row, f):
                setattr(row, f, new)
                changed = True
                if entry.tmdb_id is None and not manual:
                    row.match_status = "pending"
        for f in _OTHER_FIELDS:
            new = getattr(entry, f)
            if new is not None and new != getattr(row, f):
                setattr(row, f, new)
                changed = True
        if (
            entry.tmdb_id is not None
            and not manual
            and (row.tmdb_id != entry.tmdb_id or row.match_status != "matched")
        ):
            row.match_status, row.tmdb_id = "matched", entry.tmdb_id
            row.match_score, row.matched_at = 1.0, now
            changed = True
        if not row.active:
            row.active = True
            changed = True
        row.last_seen_at = now
        counts.updated += changed

    for external_id, row in existing.items():
        if row.active and external_id not in by_id:
            row.active = False
            counts.deactivated += 1
    return counts


async def items_to_match(
    session: AsyncSession, *, retry_unmatched: bool = False, limit: int | None = None
) -> list[CatalogItem]:
    statuses = ["pending", "unmatched"] if retry_unmatched else ["pending"]
    query = (
        select(CatalogItem)
        .where(CatalogItem.active.is_(True), CatalogItem.match_status.in_(statuses))
        .order_by(CatalogItem.id)
    )
    if limit:
        query = query.limit(limit)
    return list(await session.scalars(query))


async def doubtful_matches(
    session: AsyncSession, *, source_key: str | None = None, limit: int = 20
) -> list[CatalogItem]:
    """Automatic matches a person should check: no year to confirm them, or a low score."""
    query = select(CatalogItem).where(
        CatalogItem.active.is_(True),
        CatalogItem.match_status == "matched",
        # A match with no year scores at most 0.9, so this catches those too; sources
        # that know the TMDB id themselves (Disney+) store 1.0 and are left out.
        CatalogItem.match_score < DOUBTFUL_BELOW,
    )
    if source_key:
        query = query.where(CatalogItem.source_key == source_key)
    query = query.order_by(CatalogItem.match_score, CatalogItem.id).limit(limit)
    return list(await session.scalars(query))


async def close_calls(
    session: AsyncSession, accept_score: float, *, source_key: str | None = None, limit: int = 20
) -> list[CatalogItem]:
    """Unmatched items whose best candidate scored well but tied with another one."""
    query = select(CatalogItem).where(
        CatalogItem.active.is_(True),
        CatalogItem.match_status == "unmatched",
        CatalogItem.match_score >= accept_score,
    )
    if source_key:
        query = query.where(CatalogItem.source_key == source_key)
    query = query.order_by(CatalogItem.match_score.desc(), CatalogItem.id).limit(limit)
    return list(await session.scalars(query))


def set_manual(item: CatalogItem, tmdb_id: int | None, now: datetime) -> None:
    """A person's decision: this TMDB title, or (None) not a title we can show."""
    item.match_status, item.tmdb_id = MANUAL, tmdb_id
    item.match_score, item.matched_at = None, now


def clear_manual(item: CatalogItem) -> None:
    """Back to automatic matching (the next match run decides)."""
    item.match_status, item.tmdb_id = "pending", None
    item.match_score, item.matched_at = None, None


async def sources_for_country(session: AsyncSession, country: str) -> list[CatalogSource]:
    return list(
        await session.scalars(
            select(CatalogSource)
            .where(CatalogSource.country == country)
            .order_by(CatalogSource.estimated, CatalogSource.key)
        )
    )


async def offers_for_title(
    session: AsyncSession, media_type: str, tmdb_id: int, country: str
) -> list[tuple[CatalogItem, CatalogSource]]:
    return await offers_for_titles(session, [(media_type, tmdb_id)], country)


async def offers_for_titles(
    session: AsyncSession, titles: list[tuple[str, int]], country: str
) -> list[tuple[CatalogItem, CatalogSource]]:
    """Shown catalog rows for several (media type, TMDB id) pairs, in one query."""
    rows = await session.execute(
        select(CatalogItem, CatalogSource)
        .join(CatalogSource, CatalogSource.key == CatalogItem.source_key)
        .where(
            tuple_(CatalogItem.media_type, CatalogItem.tmdb_id).in_(titles),
            CatalogItem.active.is_(True),
            CatalogItem.match_status.in_(["matched", "manual"]),
            CatalogSource.country == country,
        )
        .order_by(CatalogSource.key)
    )
    return [(item, source) for item, source in rows]


async def countries_for_title(session: AsyncSession, media_type: str, tmdb_id: int) -> set[str]:
    rows = await session.scalars(
        select(CatalogSource.country)
        .join(CatalogItem, CatalogSource.key == CatalogItem.source_key)
        .where(
            CatalogItem.media_type == media_type,
            CatalogItem.tmdb_id == tmdb_id,
            CatalogItem.active.is_(True),
            CatalogItem.match_status.in_(["matched", "manual"]),
        )
        .distinct()
    )
    return set(rows)


async def last_runs(session: AsyncSession) -> dict[str, SyncRun]:
    """Each source's most recent sync run."""
    latest = (
        select(SyncRun.source_key, func.max(SyncRun.id).label("id"))
        .group_by(SyncRun.source_key)
        .subquery()
    )
    rows = await session.scalars(select(SyncRun).join(latest, SyncRun.id == latest.c.id))
    return {run.source_key: run for run in rows}


async def last_success(session: AsyncSession, source_keys: list[str]) -> dict[str, datetime]:
    """When each source last synced successfully (sources that never did are missing)."""
    rows = await session.execute(
        select(SyncRun.source_key, func.max(SyncRun.finished_at))
        .where(SyncRun.source_key.in_(source_keys), SyncRun.ok.is_(True))
        .group_by(SyncRun.source_key)
    )
    return {key: aware(when) for key, when in rows if when is not None}


def aware(when: datetime) -> datetime:
    # SQLite (tests) drops the time zone; Postgres keeps it. Stored values are UTC.
    return when if when.tzinfo else when.replace(tzinfo=UTC)


async def status_summary(session: AsyncSession) -> list[dict]:
    """Per source: active items and how many are matched (for the CLI)."""
    rows = await session.execute(
        select(
            CatalogItem.source_key,
            CatalogItem.match_status,
            func.count(),
        )
        .where(CatalogItem.active.is_(True))
        .group_by(CatalogItem.source_key, CatalogItem.match_status)
    )
    summary: dict[str, dict] = {}
    for key, status, count in rows:
        summary.setdefault(key, {"source": key})[status] = count
    return list(summary.values())
