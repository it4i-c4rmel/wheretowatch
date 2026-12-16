"""Tel Aviv Cinematheque VOD: arthouse films rented per title, with a price.

The catalog is one public page: ``/vod/`` renders every film on offer as a ``div.slid``
card (Hebrew title, "country / year / runtime", the film's page on cinema.co.il and an
order link to the ticketing system). The page also carries cinema screenings in the
same card shape; the film page's slug (``.../event/<title>-vod/``) tells VOD apart, and
a card without an order link isn't rentable today. cinema.co.il's robots.txt disallows
only ``/wp-admin``.

The price lives in the ticketing system's public JSON for the order (the same system
Lev uses), one request per film, so it is fetched only for films we have no price for
yet. Its host serves no robots.txt (404: no restrictions). A price of zero means the
Cinematheque gives the film away: that's a free offer, not a rental.

Cards carry no English title; the matcher works from the Hebrew title and the year.
Research credit: the Eifo project (github.com/barakbl/eifo, MIT).
"""

import logging
import re
from html import unescape
from html.parser import HTMLParser
from typing import Any
from urllib.parse import unquote, urlsplit

from ..base import CatalogEntry, CatalogSourceError, PoliteClient, SourceInfo, SyncContext

logger = logging.getLogger(__name__)

CATALOG_URL = "https://www.cinema.co.il/vod/"
# Order links use cintlv.pres.global, which redirects to this host for the API.
PRICE_URL = "https://cintlv.presglobal.store/api/presentations/{order_id}"
ORDER_HOST = "cintlv.pres.global"

# A VOD film page's slug: "<title>-vod", sometimes with WordPress's duplicate tail
# ("-vod-2", "-vod-<hebrew word>"). Screenings share the page but not the marker.
_VOD_WORD = re.compile(r"^vod$", re.IGNORECASE)
# The heading ends with "| VOD", sometimes with a marketing tail after it. The site cuts
# long headings, leaving "| VO", "| V", "|" or nothing: then the title itself may be cut.
_FULL_MARKER = re.compile(r"\s*\|\s*VOD\b.*$", re.IGNORECASE)
_CUT_MARKER = re.compile(r"\s*\|\s*(?:V|VO)?\s*$", re.IGNORECASE)
_TRAILING_YEAR = re.compile(r"\s+(?:19|20)\d{2}$")
_YEAR = re.compile(r"(?:^|/)\s*((?:19|20)\d{2})\s*(?:/|$)")
# "runtime:" ("ORECH:") in the card's metadata line.
_RUNTIME = re.compile(
    "\N{HEBREW LETTER ALEF}\N{HEBREW LETTER VAV}\N{HEBREW LETTER RESH}"
    r"\N{HEBREW LETTER FINAL KAF}\s*:\s*(\d+)"
)
_NOT_WORD = re.compile(r"[^\w\s]+")


class CinemathequeVod:
    info = SourceInfo(
        key="cinematheque_vod",
        name_en="Cinematheque VOD",
        # "Cinematheque VOD" in Hebrew: "SINEMATEK" + VOD
        name_he=(
            "\N{HEBREW LETTER SAMEKH}\N{HEBREW LETTER YOD}\N{HEBREW LETTER NUN}"
            "\N{HEBREW LETTER MEM}\N{HEBREW LETTER TET}\N{HEBREW LETTER QOF} VOD"
        ),
        country="IL",
        website_url=CATALOG_URL,
    )

    async def fetch(self, ctx: SyncContext) -> list[CatalogEntry]:
        response = await ctx.http.get(CATALOG_URL)
        cards = parse_catalog(response.text)
        entries = []
        for card in cards:
            stored = ctx.known.get(card["external_id"])
            price = stored.price_minor if stored and stored.price_minor else None
            if price is None:
                price = await _price(ctx.http, card["order_url"])
            entries.append(to_entry(card, price))
        return entries


class _CardParser(HTMLParser):
    """Collects each ``div.slid`` card's heading link, metadata line and order link."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.cards: list[dict[str, Any]] = []
        self._card: dict[str, Any] | None = None
        self._depth = 0  # open <div>s inside the current card
        self._in_h3 = self._in_heading_link = self._in_p = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = {k: v or "" for k, v in attrs}
        if tag == "div":
            if self._card is not None:
                self._depth += 1
            elif "slid" in attr.get("class", "").split():
                self._card = {"href": "", "heading": "", "meta": "", "order_url": ""}
                self._depth = 0
            return
        if self._card is None:
            return
        if tag == "h3":
            self._in_h3 = True
        elif tag == "a":
            href = attr.get("href", "").strip()
            if self._in_h3 and not self._card["href"]:
                self._card["href"], self._in_heading_link = href, True
            elif urlsplit(href).netloc == ORDER_HOST and not self._card["order_url"]:
                self._card["order_url"] = href
        elif tag == "p":
            self._in_p = True

    def handle_endtag(self, tag: str) -> None:
        if self._card is None:
            return
        if tag == "div":
            if self._depth == 0:
                self.cards.append(self._card)
                self._card = None
            else:
                self._depth -= 1
        elif tag == "h3":
            self._in_h3 = False
        elif tag == "a":
            self._in_heading_link = False
        elif tag == "p":
            self._in_p = False

    def handle_data(self, data: str) -> None:
        if self._card is None:
            return
        if self._in_heading_link:
            self._card["heading"] += data
        elif self._in_p and not self._card["meta"]:
            self._card["meta"] = " ".join(data.split())


def _slug(url: str) -> str:
    return unquote(urlsplit(url).path).strip("/").rsplit("/", 1)[-1]


def _slug_words(slug: str) -> list[str] | None:
    """The title's words in a VOD slug (everything before "vod"), or None if not VOD."""
    words = slug.split("-")
    for i, word in enumerate(words):
        if _VOD_WORD.match(word):
            return words[:i]
    return None


def _norm(text: str) -> str:
    return " ".join(_NOT_WORD.sub(" ", text).split())


def title_from(heading: str, slug_words: list[str]) -> str | None:
    """The film's title: the heading, or, when the site cut it, the slug's fuller words."""
    heading = " ".join(unescape(heading).split())
    shown = _FULL_MARKER.sub("", heading).strip()
    from_slug = _TRAILING_YEAR.sub("", " ".join(slug_words)).strip()
    if shown != heading or not shown:  # the full "| VOD" marker was there: not cut
        return shown or from_slug or None
    shown = _CUT_MARKER.sub("", shown).strip()
    a, b = _norm(shown), _norm(from_slug)
    if a == b:
        return shown  # cut only in the marker; the heading keeps the punctuation
    if b and (b.startswith(a) or a.startswith(b)):
        # Cut mid-title ("...between") or the slug is just the main title
        # ("Psychomagic" for "Psychomagic - a healing a[rt]"): the slug is whole.
        return from_slug
    words = shown.split()[:-1]  # drop the word the cut may have broken
    return " ".join(words).strip(" -\N{EN DASH}\N{EM DASH}:,") or from_slug or None


def parse_meta(meta: str) -> tuple[int | None, str | None, int | None]:
    """ "France / 2025 / runtime:97" -> (2025, "France", 97); any part may be missing."""
    runtime = _RUNTIME.search(meta)
    year = _YEAR.search(meta)
    country = meta[: year.start()].strip(" /") if year else None
    return (
        int(year.group(1)) if year else None,
        country or None,
        int(runtime.group(1)) if runtime else None,
    )


def parse_catalog(html: str) -> list[dict[str, Any]]:
    """VOD films on offer now, once each (a film appears in several rails of the page)."""
    parser = _CardParser()
    parser.feed(html)
    parser.close()
    if not parser.cards:
        raise CatalogSourceError("Cinematheque: no cards on the VOD page; the layout changed")
    films: dict[str, dict[str, Any]] = {}
    for card in parser.cards:
        slug = _slug(card["href"]) if card["href"] else ""
        words = _slug_words(slug)
        if words is None or not card["order_url"]:
            continue  # a banner, a cinema screening, or a film no longer for rent
        title = title_from(card["heading"], words)
        if not title or slug in films:
            continue
        year, country, runtime = parse_meta(card["meta"])
        films[slug] = {
            "external_id": slug,
            "title_he": title,
            "year": year,
            "url": card["href"],
            "order_url": card["order_url"],
            "country": country,
            "runtime": runtime,
        }
    if not films:
        raise CatalogSourceError("Cinematheque: no rentable VOD cards; the layout changed")
    return list(films.values())


def to_entry(card: dict[str, Any], price_minor: int | None) -> CatalogEntry:
    """A zero price is a film given away (free); an unknown price is still a rental."""
    free = price_minor == 0
    return CatalogEntry(
        external_id=card["external_id"],
        media_type="movie",
        offer_type="free" if free else "rent",
        title_he=card["title_he"],
        year=card["year"],
        url=card["url"],
        price_minor=None if free else price_minor,
        currency=None if free or price_minor is None else "ILS",
        extra={
            "order_url": card["order_url"],
            "country": card["country"],
            "runtime": card["runtime"],
        },
    )


async def _price(http: PoliteClient, order_url: str) -> int | None:
    """Cheapest price band for the order, in agorot; None if the ticketing API won't say."""
    order_id = order_url.rstrip("/").rsplit("/", 1)[-1]
    try:
        payload = await http.get_json(
            PRICE_URL.format(order_id=order_id), {"referralMiniSiteId": 0}
        )
        levels = payload["presentation"]["priceLevels"]
        prices = [float(p["minPrice"]) for p in levels if p.get("minPrice") is not None]
    except Exception:
        logger.info("Cinematheque: no price for order %s", order_id)
        return None
    return round(min(prices) * 100) if prices else None
