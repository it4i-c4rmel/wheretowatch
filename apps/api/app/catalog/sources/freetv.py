"""FreeTV (Israeli streaming service): its web app's public product API.

One paginated endpoint lists the whole VOD catalog, films and series, with a Hebrew
title, usually a year, and a link to the title on FreeTV. No login or key; no
robots.txt rules. Research credit: the Eifo project (github.com/barakbl/eifo).
"""

import re
from typing import Any

from ..base import CatalogEntry, CatalogSourceError, KnownItem, PoliteClient, SourceInfo

URL = "https://web.freetv.tv/api/products/vods"
PAGE_SIZE = 100
MAX_PAGES = 200  # ~6,000 titles today; a backstop against a runaway loop
_MEDIA_TYPES = {"VOD": "movie", "SERIAL": "tv"}
# "<name> - season 2" in Hebrew: keep the series name only.
_SEASON_SUFFIX = re.compile(
    r"\s*[-\N{EN DASH}]\s*\N{HEBREW LETTER AYIN}\N{HEBREW LETTER VAV}\N{HEBREW LETTER NUN}"
    r"\N{HEBREW LETTER HE}\s*\d+\s*$"
)


class FreeTv:
    info = SourceInfo(
        key="freetv",
        name_en="FreeTV",
        name_he="FreeTV",
        country="IL",
        website_url="https://www.freetv.tv/",
    )

    async def fetch(self, http: PoliteClient, known: dict[str, KnownItem]) -> list[CatalogEntry]:
        entries: list[CatalogEntry] = []
        seen = 0
        for _ in range(MAX_PAGES):
            payload = await http.get_json(
                URL,
                {"platform": "BROWSER", "firstResult": seen, "maxResults": PAGE_SIZE},
            )
            items, total = parse_page(payload)
            if not items:
                break
            entries.extend(e for e in map(to_entry, items) if e is not None)
            seen += len(items)
            if seen >= total:
                break
        if not entries:
            raise CatalogSourceError("FreeTV returned no usable titles")
        return entries


def parse_page(payload: Any) -> tuple[list[Any], int]:
    if not isinstance(payload, dict):
        raise CatalogSourceError("FreeTV: expected a JSON object")
    items, meta = payload.get("items"), payload.get("meta")
    if not isinstance(items, list) or not isinstance(meta, dict):
        raise CatalogSourceError("FreeTV: no items/meta in the response; the API changed")
    total = meta.get("totalCount")
    if not isinstance(total, int):
        raise CatalogSourceError("FreeTV: no totalCount in the response")
    return items, total


def to_entry(raw: Any) -> CatalogEntry | None:
    if not isinstance(raw, dict):
        return None
    media_type = _MEDIA_TYPES.get(str(raw.get("type") or ""))
    title = _SEASON_SUFFIX.sub("", str(raw.get("title") or "")).strip()
    url = str(raw.get("webUrl") or "").strip()
    if media_type is None or not title or raw.get("id") is None:
        return None
    year = raw.get("year")
    return CatalogEntry(
        external_id=str(raw["id"]),
        media_type=media_type,  # type: ignore[arg-type]
        offer_type="stream",
        title_he=title,
        year=year if isinstance(year, int) and 1900 < year < 2100 else None,
        url=url if url.startswith("https://") else None,
    )
