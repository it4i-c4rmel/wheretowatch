"""Lev cinemas' rental library ("Lev at home"), from its ticketing system's JSON API.

The listing (one request) has every presentation the chain sells; the VOD ones are at
the virtual "VOD" venue and carry Hebrew and English names and an on-sale window.
Year and price need one request each per film, so they are fetched only for films we
haven't stored them for yet. Research credit: the Eifo project (github.com/barakbl/eifo).
"""

import logging
import re
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from app.core.i18n import contains_hebrew

from ..base import CatalogEntry, CatalogSourceError, PoliteClient, SourceInfo, SyncContext

logger = logging.getLogger(__name__)

API = "https://ticket.lev.co.il/api"
LISTING_URL = f"{API}/presentations"
FEATURE_URL = API + "/vod/features/{feature_id}"
PRICE_URL = API + "/presentations/{presentation_id}"
PAGE_URL = "https://ticket.lev.co.il/feature/{feature_id}"
VOD_VENUE_TYPE_ID = 101
_TZ = ZoneInfo("Asia/Jerusalem")
_VOD_MARKER = re.compile(r"\s*\|?\s*\bVOD\b.*$", re.IGNORECASE)


class LevVod:
    info = SourceInfo(
        key="lev_vod",
        name_en="Lev VOD",
        # "Lev at home"
        name_he=(
            "\N{HEBREW LETTER LAMED}\N{HEBREW LETTER BET} "
            "\N{HEBREW LETTER BET}\N{HEBREW LETTER BET}\N{HEBREW LETTER YOD}\N{HEBREW LETTER TAV}"
        ),
        country="IL",
        website_url="https://ticket.lev.co.il/",
    )

    async def fetch(self, ctx: SyncContext) -> list[CatalogEntry]:
        http, known = ctx.http, ctx.known
        rows = parse_listing(await http.get_json(LISTING_URL), now=datetime.now(_TZ))
        entries = []
        for row in rows:
            entry = to_entry(row)
            if entry is None:
                continue
            stored = known.get(entry.external_id)
            entry.year = stored.year if stored and stored.year else await _year(http, entry)
            if stored and stored.price_minor:
                entry.price_minor = stored.price_minor
            else:
                entry.price_minor = await _price(http, row["id"])
            entries.append(entry)
        return entries


def _timestamp(value: Any) -> datetime | None:
    text = str(value or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=_TZ)
        except ValueError:
            continue
    return None


def on_offer(row: dict[str, Any], now: datetime) -> bool:
    """Rentable now: inside its VOD window. No start date means never put on sale."""
    start = _timestamp(row.get("vodStartDateTime"))
    if start is None or start > now:
        return False
    end = _timestamp(row.get("vodEndDateTime"))
    return end is None or end >= now


def parse_listing(payload: Any, now: datetime) -> list[dict[str, Any]]:
    """VOD rows on offer now, one per film (the newest presentation wins)."""
    rows = payload.get("presentations") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise CatalogSourceError("Lev: no 'presentations' in the listing; the API changed")
    vod = [r for r in rows if isinstance(r, dict) and r.get("venueTypeId") == VOD_VENUE_TYPE_ID]
    if not vod:
        raise CatalogSourceError("Lev: no VOD rows in the listing; the API changed")
    newest: dict[Any, dict[str, Any]] = {}
    for row in vod:
        if not on_offer(row, now) or row.get("featureId") is None or row.get("id") is None:
            continue
        current = newest.get(row["featureId"])
        if current is None or str(row.get("dateTime")) > str(current.get("dateTime")):
            newest[row["featureId"]] = row
    return list(newest.values())


def _clean(value: Any) -> str | None:
    text = _VOD_MARKER.sub("", str(value or "")).strip()
    return text or None


def to_entry(row: dict[str, Any]) -> CatalogEntry | None:
    names = [
        n for n in (_clean(row.get("featureName")), _clean(row.get("featureAdditionalName"))) if n
    ]
    if not names:
        return None
    hebrew = next((n for n in names if contains_hebrew(n)), None)
    english = next((n for n in names if not contains_hebrew(n)), None)
    feature_id = row["featureId"]
    return CatalogEntry(
        external_id=str(feature_id),
        media_type="movie",
        offer_type="rent",
        title_he=hebrew,
        title_en=english,
        url=PAGE_URL.format(feature_id=feature_id),
        currency="ILS",
    )


async def _year(http: PoliteClient, entry: CatalogEntry) -> int | None:
    try:
        payload = await http.get_json(FEATURE_URL.format(feature_id=entry.external_id))
        year = payload["feature"]["releaseYear"]
        return int(year) if year else None
    except Exception:  # a film without its own record is still on offer
        logger.info("Lev: no year for feature %s", entry.external_id)
        return None


async def _price(http: PoliteClient, presentation_id: Any) -> int | None:
    """Cheapest price band, in agorot."""
    try:
        payload = await http.get_json(
            PRICE_URL.format(presentation_id=presentation_id), {"referralMiniSiteId": 0}
        )
        levels = payload["presentation"]["priceLevels"]
        prices = [float(p["minPrice"]) for p in levels if p.get("minPrice") is not None]
    except Exception:
        logger.info("Lev: no price for presentation %s", presentation_id)
        return None
    return round(min(prices) * 100) if prices else None
