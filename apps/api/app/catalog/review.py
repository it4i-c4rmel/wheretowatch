"""Reviewing the matcher's work by hand (`python -m app.catalog review ...`).

The matcher leaves anything uncertain unmatched and accepts only confident matches, but
a title with no year can still land on the wrong film, and two films with the same name
and year end in a tie it can't settle. These commands list those cases with TMDB's
candidates, and let a person decide: a decision is stored as `match_status = manual`,
which the matcher and the nightly syncs never change.
"""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.clients.tmdb import TmdbClient, TmdbNotFoundError
from app.db.models import CatalogItem

from . import matcher, repository

Write = Callable[[str], None]
SHOWN_CANDIDATES = 8


class ReviewError(Exception):
    """A command that can't be carried out (unknown item, unknown TMDB id...)."""


def _names(item: CatalogItem) -> list[str]:
    return [n for n in (item.title_he, item.title_en) if n]


def describe_item(item: CatalogItem) -> str:
    year = item.year if item.year else "no year"
    names = " / ".join(f'"{n}"' for n in _names(item)) or "(no title)"
    return f"#{item.id} {item.source_key} {item.media_type} {names} ({year})"


def describe_candidate(candidate: matcher.Candidate, media_type: str) -> str:
    titles = " / ".join(candidate.titles[:3]) or "(no title)"
    return f"{media_type}/{candidate.tmdb_id} {titles} ({candidate.year or '?'})"


def describe_status(item: CatalogItem) -> str:
    if item.match_status == repository.MANUAL:
        target = f"{item.media_type}/{item.tmdb_id}" if item.tmdb_id else "not a title"
        return f"manual: {target}"
    if item.match_status == "matched":
        return f"matched {item.media_type}/{item.tmdb_id} (score {item.match_score:.2f})"
    score = f" (best score {item.match_score:.2f})" if item.match_score is not None else ""
    return f"{item.match_status}{score}"


async def _ranked(tmdb: TmdbClient, item: CatalogItem) -> list[tuple[float, matcher.Candidate]]:
    candidates = await matcher.search_candidates(
        tmdb, item.media_type, item.title_he, item.title_en
    )
    candidates = matcher.eligible(candidates, matcher.wants_documentary(item))
    return matcher.rank(_names(item), item.year, candidates, item.media_type)


async def list_items(
    sessions: async_sessionmaker,
    tmdb: TmdbClient,
    write: Write,
    *,
    ties: bool = False,
    source_key: str | None = None,
    limit: int = 20,
) -> int:
    """Doubtful matches (or, with `ties`, close calls) with their top two candidates."""
    async with sessions() as session:
        if ties:
            items = await repository.close_calls(
                session, matcher.ACCEPT_SCORE, source_key=source_key, limit=limit
            )
        else:
            items = await repository.doubtful_matches(session, source_key=source_key, limit=limit)
    if not items:
        write("Nothing to review.")
        return 0
    for item in items:
        write(f"{describe_item(item)}  [{describe_status(item)}]")
        for item_score, candidate in (await _ranked(tmdb, item))[:2]:
            mark = "*" if candidate.tmdb_id == item.tmdb_id else " "
            write(f"   {mark} {item_score:.2f}  {describe_candidate(candidate, item.media_type)}")
    write("")
    write("* = current match.  Next: review show <id> | ok <id>... | set <id> <tmdb id>")
    write("                          | not-title <id>... | clear <id>...")
    return len(items)


async def _item(session, item_id: int) -> CatalogItem:
    item = await session.get(CatalogItem, item_id)
    if item is None:
        raise ReviewError(f"No catalog item #{item_id}.")
    return item


async def show(sessions: async_sessionmaker, tmdb: TmdbClient, write: Write, item_id: int) -> None:
    """One item, what we know about it, and TMDB's best candidates."""
    async with sessions() as session:
        item = await _item(session, item_id)
    write(describe_item(item))
    write(f"  status:  {describe_status(item)}{'' if item.active else ' (no longer listed)'}")
    if item.url:
        write(f"  page:    {item.url}")
    extra = {k: v for k, v in (item.extra or {}).items() if v and k != "order_url"}
    if extra:
        write(f"  details: {extra}")
    ranked = await _ranked(tmdb, item)
    if not ranked:
        write("  TMDB has no candidates for these titles.")
        return
    write("  candidates (score, best first):")
    for item_score, candidate in ranked[:SHOWN_CANDIDATES]:
        mark = "*" if candidate.tmdb_id == item.tmdb_id else " "
        write(f"   {mark} {item_score:.2f}  {describe_candidate(candidate, item.media_type)}")


async def set_match(
    sessions: async_sessionmaker, tmdb: TmdbClient, write: Write, item_id: int, tmdb_id: int
) -> None:
    """Link an item to a TMDB title by hand (checked against TMDB first)."""
    async with sessions() as session:
        item = await _item(session, item_id)
        try:
            details = await tmdb.details(item.media_type, tmdb_id, "en-US")
        except TmdbNotFoundError:
            raise ReviewError(f"TMDB has no {item.media_type} with id {tmdb_id}.") from None
        repository.set_manual(item, tmdb_id, datetime.now(UTC))
        await session.commit()
        title = details.get("title") or details.get("name") or "?"
        date = details.get("release_date") or details.get("first_air_date") or ""
        write(f"{describe_item(item)} -> {item.media_type}/{tmdb_id} {title} ({date[:4] or '?'})")


async def confirm(sessions: async_sessionmaker, write: Write, item_ids: Sequence[int]) -> None:
    """Keep the current automatic match for good (it leaves the review list)."""
    async with sessions() as session:
        items = [await _item(session, i) for i in item_ids]
        for item in items:
            if item.tmdb_id is None:
                raise ReviewError(f"#{item.id} has no match to confirm; use `set`.")
        for item in items:
            repository.set_manual(item, item.tmdb_id, datetime.now(UTC))
            write(f"{describe_item(item)} -> kept {item.media_type}/{item.tmdb_id}")
        await session.commit()


async def not_a_title(sessions: async_sessionmaker, write: Write, item_ids: Sequence[int]) -> None:
    """Never show this item (a clip, a lecture, a wrong match with no right one)."""
    async with sessions() as session:
        items = [await _item(session, i) for i in item_ids]
        for item in items:
            repository.set_manual(item, None, datetime.now(UTC))
            write(f"{describe_item(item)} -> not a title (hidden)")
        await session.commit()


async def clear(sessions: async_sessionmaker, write: Write, item_ids: Sequence[int]) -> None:
    """Undo a decision: the matcher decides again on its next run."""
    async with sessions() as session:
        items = [await _item(session, i) for i in item_ids]
        for item in items:
            repository.clear_manual(item)
            write(f"{describe_item(item)} -> automatic again (matched on the next run)")
        await session.commit()
