"""Catalog command line. Run from apps/api (or inside the api container):

uv run python -m app.catalog sync all          # fetch every source, then match new titles
uv run python -m app.catalog sync freetv       # one source
uv run python -m app.catalog match --retry-unmatched
uv run python -m app.catalog status            # last run per source, item counts
uv run python -m app.catalog schedule          # nightly sync (the catalog-sync service)
uv run python -m app.catalog analytics         # analytics rollups + retention delete (also nightly)

Reviewing matches by hand (decisions are kept through every sync):
uv run python -m app.catalog review list [--ties] [--source freetv] [--limit 20]
uv run python -m app.catalog review show 123            # one item + TMDB candidates
uv run python -m app.catalog review ok 123 124          # the current match is right
uv run python -m app.catalog review set 123 45269       # link to this TMDB id instead
uv run python -m app.catalog review not-title 123       # never show it
uv run python -m app.catalog review clear 123           # back to automatic matching
"""

import argparse
import asyncio
import logging
import sys
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import async_sessionmaker

from app.analytics.rollup import run_maintenance
from app.clients.polite_http import PoliteHttp
from app.clients.tmdb import TmdbClient
from app.core.config import get_settings
from app.db.session import make_engine, make_sessionmaker

from . import repository, review
from .runner import match_pending, sync_source
from .scheduler import STALE_AFTER, parse_time, run_forever
from .sources import SOURCES

logger = logging.getLogger("app.catalog")


def _tmdb(settings) -> TmdbClient:
    return TmdbClient(
        token=settings.tmdb_token,
        base_url=settings.tmdb_base_url,
        image_base_url=settings.tmdb_image_base_url,
        timeout=settings.tmdb_timeout_seconds,
        max_retries=settings.tmdb_max_retries,
    )


async def run_sync(
    sessions: async_sessionmaker,
    tmdb: TmdbClient,
    keys: list[str],
    *,
    match: bool = True,
    retry_unmatched: bool = False,
) -> bool:
    """Sync the given sources one after another, then match new titles. True if all ok."""
    all_ok = True
    http = PoliteHttp()
    try:
        for key in keys:
            run = await sync_source(sessions, SOURCES[key], http, tmdb)
            all_ok &= bool(run.ok)
            logger.info(
                "%s: %s fetched=%d new=%d changed=%d gone=%d%s",
                key,
                "ok" if run.ok else "FAILED",
                run.fetched,
                run.created,
                run.updated,
                run.deactivated,
                f" error={run.error}" if run.error else "",
            )
    finally:
        await http.aclose()
    if match:
        stats = await match_pending(sessions, tmdb, retry_unmatched=retry_unmatched)
        logger.info(
            "matching: matched=%d unmatched=%d failed=%d",
            stats.matched,
            stats.unmatched,
            stats.failed,
        )
    return all_ok


async def print_status(sessions: async_sessionmaker) -> bool:
    """One line per source: last run, its result, item counts. True if all fresh and ok."""
    now = datetime.now(UTC)
    healthy = True
    async with sessions() as session:
        runs = await repository.last_runs(session)
        success = await repository.last_success(session, list(SOURCES))
        counts = {row["source"]: row for row in await repository.status_summary(session)}
    width = max(map(len, SOURCES))
    for key in SOURCES:
        run, ok_at = runs.get(key), success.get(key)
        stale = ok_at is None or now - ok_at > STALE_AFTER
        failed = run is not None and run.ok is False
        healthy &= not stale and not failed
        items = {k: v for k, v in counts.get(key, {}).items() if k != "source"}
        last = (
            "never"
            if run is None
            else f"{repository.aware(run.started_at):%Y-%m-%d %H:%M} UTC "
            + ("ok" if run.ok else "running" if run.ok is None else "FAILED")
        )
        flags = (" STALE" if stale else "") + (f"  error: {run.error}" if failed else "")
        print(f"{key:<{width}} last run: {last:<28} items: {items}{flags}")
    return healthy


def _add_review_parser(sub) -> None:
    rv = sub.add_parser("review", help="check the matcher's work and fix matches by hand")
    cmd = rv.add_subparsers(dest="review_command", required=True)
    ls = cmd.add_parser("list", help="doubtful matches (or close calls) with TMDB candidates")
    ls.add_argument("--ties", action="store_true", help="unmatched titles that tied instead")
    ls.add_argument("--source", choices=list(SOURCES))
    ls.add_argument("--limit", type=int, default=20)
    cmd.add_parser("show", help="one item and its TMDB candidates").add_argument("id", type=int)
    set_ = cmd.add_parser("set", help="link an item to a TMDB id by hand")
    set_.add_argument("id", type=int)
    set_.add_argument("tmdb_id", type=int)
    for name, text in (
        ("ok", "keep the current match for good"),
        ("not-title", "never show these items"),
        ("clear", "back to automatic matching"),
    ):
        cmd.add_parser(name, help=text).add_argument("ids", type=int, nargs="+")


async def run_review(args: argparse.Namespace, sessions: async_sessionmaker, tmdb) -> None:
    command = args.review_command
    if command == "list":
        await review.list_items(
            sessions, tmdb, print, ties=args.ties, source_key=args.source, limit=args.limit
        )
    elif command == "show":
        await review.show(sessions, tmdb, print, args.id)
    elif command == "set":
        await review.set_match(sessions, tmdb, print, args.id, args.tmdb_id)
    elif command == "ok":
        await review.confirm(sessions, print, args.ids)
    elif command == "not-title":
        await review.not_a_title(sessions, print, args.ids)
    else:
        await review.clear(sessions, print, args.ids)


async def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.catalog")
    sub = parser.add_subparsers(dest="command", required=True)
    sync = sub.add_parser("sync", help="fetch sources, then match new titles to TMDB")
    sync.add_argument("sources", nargs="+", help=f"'all' or any of: {', '.join(SOURCES)}")
    sync.add_argument("--no-match", action="store_true")
    match = sub.add_parser("match", help="match pending titles to TMDB")
    match.add_argument("--retry-unmatched", action="store_true")
    match.add_argument("--limit", type=int)
    sub.add_parser("status", help="last run per source; exit code 1 if any is stale or failed")
    sub.add_parser("schedule", help="sync all sources nightly (and now, if overdue)")
    sub.add_parser(
        "analytics", help="roll up analytics per day and delete raw events past retention"
    )
    _add_review_parser(sub)
    args = parser.parse_args(argv)

    if args.command == "sync":
        keys = list(SOURCES) if args.sources == ["all"] else args.sources
        unknown = [k for k in keys if k not in SOURCES]
        if unknown:
            parser.error(f"unknown source(s): {', '.join(unknown)}")

    settings = get_settings()
    engine = make_engine(settings.database_url)
    sessions = make_sessionmaker(engine)
    tmdb = _tmdb(settings)
    try:
        if args.command == "sync":
            ok = await run_sync(sessions, tmdb, keys, match=not args.no_match)
            return 0 if ok else 1
        if args.command == "match":
            stats = await match_pending(
                sessions, tmdb, retry_unmatched=args.retry_unmatched, limit=args.limit
            )
            print(f"matched={stats.matched} unmatched={stats.unmatched} failed={stats.failed}")
            return 0
        if args.command == "status":
            return 0 if await print_status(sessions) else 1
        if args.command == "analytics":
            result = await run_maintenance(
                sessions, datetime.now(UTC), settings.analytics_retention_days
            )
            print(
                f"rolled up {len(result.days_rolled_up)} day(s), deleted {result.deleted} event(s)"
            )
            return 0
        if args.command == "review":
            try:
                await run_review(args, sessions, tmdb)
            except review.ReviewError as exc:
                print(exc, file=sys.stderr)
                return 1
            return 0

        tz = ZoneInfo(settings.catalog_sync_timezone)
        at = parse_time(settings.catalog_sync_time)
        logger.info("catalog scheduler: nightly at %s %s", at.strftime("%H:%M"), tz.key)

        async def run_once(retry_unmatched: bool) -> None:
            await run_sync(sessions, tmdb, list(SOURCES), retry_unmatched=retry_unmatched)
            # The same nightly run keeps analytics tidy (rollups, then the retention delete).
            try:
                await run_maintenance(
                    sessions, datetime.now(UTC), settings.analytics_retention_days
                )
            except Exception:  # analytics must never stop the catalog scheduler
                logger.exception("analytics maintenance failed")

        await run_forever(run_once, sessions, list(SOURCES), at=at, tz=tz)
        return 0
    finally:
        await tmdb.aclose()
        await engine.dispose()


if __name__ == "__main__":
    # Titles are Hebrew; Windows consoles default to a code page that can't print them.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    sys.exit(asyncio.run(main(sys.argv[1:])))
