"""Record real TMDB responses into tests/fixtures/recorded/ for contract tests.

Usage (from apps/api, with TMDB_API_READ_TOKEN set in the repo-root .env):

    uv run python scripts/record_fixtures.py

Responses are trimmed (enabled countries plus DE, a few regions) to keep files small.
Re-run whenever TMDB's response shape may have changed; review the diff before committing.
"""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

API_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(API_DIR))

from app.clients.tmdb import TmdbClient  # noqa: E402
from app.core.config import Settings  # noqa: E402

OUT = API_DIR / "tests" / "fixtures" / "recorded"
KEEP_COUNTRIES = {"IL", "US", "GB", "DE"}  # enabled ones plus one that is not

# "The Godfather" in Hebrew, spelled with named escapes (see CLAUDE.md).
GODFATHER_HE = (
    "\N{HEBREW LETTER HE}\N{HEBREW LETTER SAMEKH}\N{HEBREW LETTER NUN}"
    "\N{HEBREW LETTER DALET}\N{HEBREW LETTER QOF}"
)


def keep_countries(data: dict[str, Any]) -> dict[str, Any]:
    data["results"] = {k: v for k, v in data.get("results", {}).items() if k in KEEP_COUNTRIES}
    return data


def keep_regions(data: dict[str, Any]) -> dict[str, Any]:
    data["results"] = [r for r in data.get("results", []) if r["iso_3166_1"] in KEEP_COUNTRIES]
    return data


async def main() -> None:
    settings = Settings(_env_file=(API_DIR.parent.parent / ".env",))
    if not settings.tmdb_token:
        sys.exit("TMDB_API_READ_TOKEN is not set in .env")
    tmdb = TmdbClient(
        settings.tmdb_token,
        base_url=settings.tmdb_base_url,
        image_base_url=settings.tmdb_image_base_url,
    )
    recordings = {
        "search_inception_en-US.json": tmdb.search_multi("Inception", "en-US"),
        "search_godfather_he-IL.json": tmdb.search_multi(GODFATHER_HE, "he-IL"),
        "movie_27205_en-US.json": tmdb.details("movie", 27205, "en-US"),
        "movie_27205_he-IL.json": tmdb.details("movie", 27205, "he-IL"),
        "movie_27205_providers.json": tmdb.watch_providers("movie", 27205),
        "tv_1399_en-US.json": tmdb.details("tv", 1399, "en-US"),
        "tv_1399_providers.json": tmdb.watch_providers("tv", 1399),
        "regions_en-US.json": tmdb.watch_regions("en-US"),
        "regions_he-IL.json": tmdb.watch_regions("he-IL"),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        for name, call in recordings.items():
            data = await call
            if name.endswith("_providers.json"):
                data = keep_countries(data)
            elif name.startswith("regions_"):
                data = keep_regions(data)
            path = OUT / name
            path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
                newline="\n",
            )
            print(f"recorded {path.relative_to(API_DIR)}")
    finally:
        await tmdb.aclose()


if __name__ == "__main__":
    asyncio.run(main())
