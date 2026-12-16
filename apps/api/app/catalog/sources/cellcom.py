"""Cellcom tv+: the public showcase of what its subscribers can watch (partial).

Cellcom's "all the content, all the time" page (``SHOWCASE_URL``) shows rails of films
and series: "films", "new series", "Disney", "kids' series", "dubbed films", "docs",
"binge series". The page is a JavaScript app; its text comes from two public JSON APIs
that need no login or key:

- the content API (``contentepi.cellcom.co.il``) describes the page, including each
  rail's category id (``ASSETS_<n>``) and name, so new rails are picked up on their own;
- the catalog API (``digital-api.cellcom.co.il``) lists a rail's titles:
  ``TvContent/<category>/<notViewIds>/<pageSize>/<pageIndex>``. Page 0 is a 30-title
  preview; pages 1, 2, ... hold the whole rail, and ``nextPageIndex`` is -1 on the last.

cellcom.co.il's robots.txt allows these pages; neither API host serves a robots.txt
(404: no restrictions). Titles are Hebrew only, with no year, price or page of their
own (a title opens a pop-up on the showcase), so offers carry no link and the matcher
works from the Hebrew title alone. It's a showcase, not the whole catalog: ``partial``.
"""

import re
from typing import Any

from ..base import CatalogEntry, CatalogSourceError, SourceInfo, SyncContext

SHOWCASE_URL = "https://cellcom.co.il/production/Private/cellcomtv/content/"
PAGE_URL = "https://contentepi.cellcom.co.il/production/Private/cellcomtv/content/"
RAIL_URL = "https://digital-api.cellcom.co.il/api/TvContent/{category}/0/{size}/{page}"
PAGE_SIZE = 50
MAX_PAGES = 40  # the largest rail has ~320 titles today; a backstop against a loop
_CATEGORY = re.compile(r"^ASSETS_\d+$")
_MEDIA_TYPES = {"Movie": "movie", "Series": "tv"}
# "<title> - dubbed" ("MEDUBAV"): the Hebrew-dubbed version of a film.
_DUBBED = re.compile(
    r"\s*[-\N{EN DASH}]\s*\N{HEBREW LETTER MEM}\N{HEBREW LETTER DALET}\N{HEBREW LETTER VAV}"
    r"\N{HEBREW LETTER BET}\N{HEBREW LETTER BET}\s*$"
)
_DESCRIPTION_CHARS = 300
# The documentaries rail ("DOKU"). Its titles may only match TMDB documentaries: many
# are small films that share a name with a well-known feature (see matcher.eligible).
_DOCUMENTARY_RAIL = (
    "\N{HEBREW LETTER DALET}\N{HEBREW LETTER VAV}\N{HEBREW LETTER QOF}\N{HEBREW LETTER VAV}"
)


class CellcomTv:
    info = SourceInfo(
        key="cellcom_tv",
        name_en="Cellcom tv+",
        # "Cellcom tv+" in Hebrew: "SELKOM" + tv+
        name_he=(
            "\N{HEBREW LETTER SAMEKH}\N{HEBREW LETTER LAMED}\N{HEBREW LETTER QOF}"
            "\N{HEBREW LETTER VAV}\N{HEBREW LETTER FINAL MEM} tv+"
        ),
        country="IL",
        website_url=SHOWCASE_URL,
        partial=True,
    )

    async def fetch(self, ctx: SyncContext) -> list[CatalogEntry]:
        page = await ctx.http.get_json(PAGE_URL, {"expand": "*"})
        entries: dict[str, CatalogEntry] = {}
        for category, name in parse_categories(page):
            documentary = _DOCUMENTARY_RAIL in name
            for index in range(1, MAX_PAGES + 1):
                url = RAIL_URL.format(category=category, size=PAGE_SIZE, page=index)
                items, last = parse_rail(await ctx.http.get_json(url))
                for raw in items:
                    entry = to_entry(raw)
                    if entry is None:
                        continue
                    entry = entries.setdefault(entry.external_id, entry)
                    # A title in several rails is a documentary if any of them says so.
                    if documentary:
                        entry.extra["documentary"] = True
                if last or not items:
                    break
        if not entries:
            raise CatalogSourceError("Cellcom: no titles in any rail; the showcase changed")
        return list(entries.values())


def _value(node: dict[str, Any], key: str) -> Any:
    """Episerver wraps each property: ``{"value": ..., "propertyDataType": ...}``."""
    prop = node.get(key)
    return prop.get("value") if isinstance(prop, dict) else None


def parse_categories(page: Any) -> list[tuple[str, str]]:
    """Every rail on the showcase page as (category id, rail name), in page order."""
    found: dict[str, str] = {}

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            value = _value(node, "categoryId")
            if isinstance(value, str) and _CATEGORY.match(value) and value not in found:
                found[value] = str(_value(node, "categoryName") or node.get("name") or "")
            for child in node.values():
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(page)
    if not found:
        raise CatalogSourceError("Cellcom: no title rails on the showcase page; it changed")
    return list(found.items())


def parse_rail(payload: Any) -> tuple[list[Any], bool]:
    """(titles on this page, whether it's the last page)."""
    body = payload.get("Body") if isinstance(payload, dict) else None
    if not isinstance(body, dict):
        raise CatalogSourceError("Cellcom: no Body in the catalog response; the API changed")
    items = body.get("listTv") or []
    if not isinstance(items, list):
        raise CatalogSourceError("Cellcom: listTv is not a list; the API changed")
    return items, body.get("nextPageIndex") == -1


def to_entry(raw: Any) -> CatalogEntry | None:
    if not isinstance(raw, dict) or raw.get("status") is False:
        return None
    media_type = _MEDIA_TYPES.get(str(raw.get("typeDescription") or ""))
    name = " ".join(str(raw.get("name") or "").split())
    title = _DUBBED.sub("", name).strip()
    if media_type is None or not title or raw.get("id") is None:
        return None
    description = " ".join(str(raw.get("description") or "").split())
    return CatalogEntry(
        external_id=str(raw["id"]),
        media_type=media_type,  # type: ignore[arg-type]
        offer_type="stream",
        title_he=title,
        extra={
            "dubbed": title != name,
            # Kept for the review CLI: descriptions often name the cast.
            "description": description[:_DESCRIPTION_CHARS],
        },
    )
