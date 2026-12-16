"""Catalog command line. Run from apps/api (or inside the api container):

uv run python -m app.catalog sync all          # fetch every source, then match new titles
uv run python -m app.catalog sync freetv       # one source
uv run python -m app.catalog match --retry-unmatched
uv run python -m app.catalog status
"""

import argparse
import asyncio
import logging
import sys

from app.clients.polite_http import PoliteHttp
from app.clients.tmdb import TmdbClient
from app.core.config import get_settings
from app.db.session import make_engine, make_sessionmaker

from . import repository
from .runner import match_pending, sync_source
from .sources import SOURCES


def _tmdb(settings) -> TmdbClient:
    return TmdbClient(
        token=settings.tmdb_token,
        base_url=settings.tmdb_base_url,
        image_base_url=settings.tmdb_image_base_url,
        timeout=settings.tmdb_timeout_seconds,
        max_retries=settings.tmdb_max_retries,
    )


async def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.catalog")
    sub = parser.add_subparsers(dest="command", required=True)
    sync = sub.add_parser("sync", help="fetch sources, then match new titles to TMDB")
    sync.add_argument("sources", nargs="+", help=f"'all' or any of: {', '.join(SOURCES)}")
    sync.add_argument("--no-match", action="store_true")
    match = sub.add_parser("match", help="match pending titles to TMDB")
    match.add_argument("--retry-unmatched", action="store_true")
    match.add_argument("--limit", type=int)
    sub.add_parser("status", help="items per source and match state")
    args = parser.parse_args(argv)

    settings = get_settings()
    engine = make_engine(settings.database_url)
    sessions = make_sessionmaker(engine)
    tmdb = _tmdb(settings)
    exit_code = 0
    try:
        if args.command == "sync":
            keys = list(SOURCES) if args.sources == ["all"] else args.sources
            unknown = [k for k in keys if k not in SOURCES]
            if unknown:
                parser.error(f"unknown source(s): {', '.join(unknown)}")
            http = PoliteHttp()
            try:
                for key in keys:
                    run = await sync_source(sessions, SOURCES[key], http, tmdb)
                    print(
                        f"{key}: {'ok' if run.ok else 'FAILED'} fetched={run.fetched} "
                        f"new={run.created} changed={run.updated} gone={run.deactivated}"
                        + (f" error={run.error}" if run.error else "")
                    )
                    exit_code |= 0 if run.ok else 1
            finally:
                await http.aclose()
        if args.command == "match" or (args.command == "sync" and not args.no_match):
            stats = await match_pending(
                sessions,
                tmdb,
                retry_unmatched=getattr(args, "retry_unmatched", False),
                limit=getattr(args, "limit", None),
            )
            print(f"matched={stats.matched} unmatched={stats.unmatched} failed={stats.failed}")
        if args.command == "status":
            async with sessions() as session:
                for row in await repository.status_summary(session):
                    print(row)
    finally:
        await tmdb.aclose()
        await engine.dispose()
    return exit_code


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    sys.exit(asyncio.run(main(sys.argv[1:])))
