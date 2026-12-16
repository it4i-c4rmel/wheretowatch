"""Disney+ in Israel: an ESTIMATE, not a read of Disney's catalog.

Disney+ has streamed in Israel since June 2022, but TMDB/JustWatch don't cover it there
and Disney's robots.txt disallows crawlers, so we can't read the Israeli catalog. What
we can do is infer it from TMDB data: Disney's own productions are on Disney+ almost
everywhere it operates. A title counts as "likely on Disney+ in Israel" when

  * it is made by a Disney company, or is a Disney+ / Disney Channel / Nat Geo series, and
  * TMDB lists it on Disney+ (subscription) in every one of the reference countries.

Requiring every reference country drops local originals and regionally licensed titles,
the ones most likely to differ in Israel. Offers from this source are labeled "likely"
in the UI, and if TMDB ever lists Disney+ for a title in Israel, TMDB's data wins.
"""

import logging
from typing import Any

from app.clients.tmdb import TmdbClient

from ..base import CatalogEntry, CatalogSourceError, MediaType, SourceInfo, SyncContext

logger = logging.getLogger(__name__)

DISNEY_PLUS_PROVIDER_ID = 337
# Same EMEA catalog family; Poland launched on the same day as Israel (2022-06-14).
REFERENCE_REGIONS = ("GB", "DE", "FR", "ES", "PL")
# TMDB company ids: Walt Disney Pictures, Pixar, Marvel Studios, Lucasfilm, Walt Disney
# Animation Studios, National Geographic, Disney Television Animation, Walt Disney
# Television, Marvel Animation.
DISNEY_COMPANIES = (2, 3, 420, 1, 6125, 7521, 3475, 670, 13252)
# TMDB network ids: Disney+, Disney Channel, Disney Junior, Disney XD, National Geographic.
DISNEY_NETWORKS = (2739, 54, 281, 44, 43)
MAX_PAGES = 100  # TMDB caps discover at 500; we see ~30 pages per query today


class DisneyPlusEstimate:
    info = SourceInfo(
        key="disney_plus",
        name_en="Disney+",
        name_he="Disney+",
        country="IL",
        website_url="https://www.disneyplus.com/",
        estimated=True,
        tmdb_provider_id=DISNEY_PLUS_PROVIDER_ID,
    )

    async def fetch(self, ctx: SyncContext) -> list[CatalogEntry]:
        if ctx.tmdb is None:
            raise CatalogSourceError("the Disney+ estimate needs a TMDB client")
        found_in: dict[tuple[MediaType, int], set[str]] = {}
        titles: dict[tuple[MediaType, int], dict[str, Any]] = {}
        for region in REFERENCE_REGIONS:
            for media_type, filters in _QUERIES:
                for raw in await _discover_all(ctx.tmdb, media_type, region, filters):
                    key = (media_type, raw["id"])
                    found_in.setdefault(key, set()).add(region)
                    titles.setdefault(key, raw)

        everywhere = [
            k for k, regions in found_in.items() if len(regions) == len(REFERENCE_REGIONS)
        ]
        logger.info(
            "Disney+ estimate: %d titles in all %d reference countries (%d in any)",
            len(everywhere),
            len(REFERENCE_REGIONS),
            len(found_in),
        )
        return [
            to_entry(media_type, titles[(media_type, tmdb_id)])
            for media_type, tmdb_id in everywhere
        ]


_QUERIES: tuple[tuple[MediaType, dict[str, str]], ...] = (
    ("movie", {"with_companies": "|".join(map(str, DISNEY_COMPANIES))}),
    ("tv", {"with_companies": "|".join(map(str, DISNEY_COMPANIES))}),
    ("tv", {"with_networks": "|".join(map(str, DISNEY_NETWORKS))}),
)


async def _discover_all(
    tmdb: TmdbClient, media_type: MediaType, region: str, filters: dict[str, str]
) -> list[dict[str, Any]]:
    params = {
        "watch_region": region,
        "with_watch_providers": str(DISNEY_PLUS_PROVIDER_ID),
        "with_watch_monetization_types": "flatrate",
        "include_adult": "false",
        "language": "en-US",
        **filters,
    }
    results: list[dict[str, Any]] = []
    for page in range(1, MAX_PAGES + 1):
        payload = await tmdb.discover(media_type, params | {"page": page})
        batch = payload.get("results")
        if not isinstance(batch, list):
            raise CatalogSourceError("TMDB discover: no results list")
        results.extend(r for r in batch if isinstance(r, dict) and isinstance(r.get("id"), int))
        if page >= int(payload.get("total_pages") or 0):
            break
    return results


def to_entry(media_type: MediaType, raw: dict[str, Any]) -> CatalogEntry:
    title = raw.get("title") if media_type == "movie" else raw.get("name")
    date = str(
        raw.get("release_date") if media_type == "movie" else raw.get("first_air_date") or ""
    )
    return CatalogEntry(
        external_id=f"{media_type}:{raw['id']}",
        media_type=media_type,
        offer_type="stream",
        title_en=title or None,
        year=int(date[:4]) if date[:4].isdigit() else None,
        url=None,  # we don't know the title's page on Disney+, and won't guess one
        tmdb_id=raw["id"],
        extra={"basis": "tmdb-reference-regions", "regions": list(REFERENCE_REGIONS)},
    )
