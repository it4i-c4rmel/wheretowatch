"""Catalog layer: sync rules, the TMDB matcher, source parsers and the title-API merge.

Uses an in-memory SQLite database; no network.
"""

import json
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import fakeredis
import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import StaticPool

from app.catalog import matcher, repository
from app.catalog.base import (
    CatalogEntry,
    CatalogSourceError,
    KnownItem,
    SourceInfo,
    SyncContext,
)
from app.catalog.runner import match_pending, sync_source
from app.catalog.sources import cellcom, cinematheque, disney_plus, freetv, lev
from app.clients.tmdb import TmdbClient
from app.core.config import Settings
from app.db.models import Base, CatalogItem, CatalogSource
from app.db.session import make_sessionmaker
from app.main import create_app
from tests.conftest import FIXTURES, FakeTmdb

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
INFO = SourceInfo("demo", "Demo", "Demo", "IL", "https://demo.example/")


def sqlite_engine() -> AsyncEngine:
    return create_async_engine(
        "sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    engine = sqlite_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


def entry(n: int, **kw: Any) -> CatalogEntry:
    defaults: dict[str, Any] = {
        "external_id": str(n),
        "media_type": "movie",
        "offer_type": "stream",
        "title_he": f"title {n}",
        "year": 2000 + n % 20,
        "url": f"https://demo.example/{n}",
    }
    return CatalogEntry(**(defaults | kw))


class ListSource:
    info = INFO

    def __init__(self, entries: list[CatalogEntry] | Exception) -> None:
        self.entries = entries
        self.known: dict[str, KnownItem] = {}

    async def fetch(self, ctx: SyncContext) -> list[CatalogEntry]:
        self.known = ctx.known
        if isinstance(self.entries, Exception):
            raise self.entries
        return self.entries


# --- sync rules ------------------------------------------------------------------


@pytest.mark.anyio
async def test_sync_creates_updates_and_deactivates(engine: AsyncEngine) -> None:
    sessions = make_sessionmaker(engine)
    run = await sync_source(sessions, ListSource([entry(1), entry(2), entry(3)]), http=None)
    assert (run.ok, run.created, run.fetched) == (True, 3, 3)

    async with sessions() as session:
        item = await session.scalar(select(CatalogItem).where(CatalogItem.external_id == "1"))
        item.match_status, item.tmdb_id = "matched", 42
        await session.commit()

    source = ListSource([entry(1, title_he="renamed"), entry(2)])
    run = await sync_source(sessions, source, http=None)

    assert (run.created, run.updated, run.deactivated) == (0, 1, 1)
    assert set(source.known) == {"1", "2", "3"}  # sources can skip work for known titles
    async with sessions() as session:
        rows = {r.external_id: r for r in await session.scalars(select(CatalogItem))}
    assert rows["1"].match_status == "pending"  # renamed: match again
    assert rows["3"].active is False
    assert rows["2"].match_status == "pending" and rows["2"].active


@pytest.mark.anyio
async def test_a_sync_that_lost_most_titles_changes_nothing(engine: AsyncEngine) -> None:
    sessions = make_sessionmaker(engine)
    await sync_source(sessions, ListSource([entry(n) for n in range(40)]), http=None)

    run = await sync_source(sessions, ListSource([entry(n) for n in range(5)]), http=None)

    assert run.ok is False and "refusing" in (run.error or "")
    async with sessions() as session:
        active = (await session.scalars(select(CatalogItem).where(CatalogItem.active))).all()
    assert len(active) == 40


@pytest.mark.anyio
async def test_a_failing_source_is_recorded_and_keeps_old_data(engine: AsyncEngine) -> None:
    sessions = make_sessionmaker(engine)
    await sync_source(sessions, ListSource([entry(1)]), http=None)

    run = await sync_source(sessions, ListSource(CatalogSourceError("layout changed")), http=None)

    assert run.ok is False and "layout changed" in (run.error or "")
    async with sessions() as session:
        assert (await session.scalar(select(CatalogItem))).active is True


@pytest.mark.anyio
async def test_a_value_the_source_skipped_is_kept(engine: AsyncEngine) -> None:
    sessions = make_sessionmaker(engine)
    async with sessions() as session:
        await repository.upsert_source(session, INFO)
        await repository.apply_sync(session, "demo", [entry(1, year=1999)], NOW)
        await session.commit()
        counts = await repository.apply_sync(session, "demo", [entry(1, year=None)], NOW)
        await session.commit()
        item = await session.scalar(select(CatalogItem))
    assert counts.updated == 0 and item.year == 1999


# --- matcher -----------------------------------------------------------------------


def cand(tmdb_id: int, *titles: str, year: int | None = None, pop: float = 1.0, genres=()):
    return matcher.Candidate(tmdb_id, titles, year, pop, tuple(genres))


def test_exact_title_and_year_match() -> None:
    result = matcher.choose(["הסנדק"], 1972, [cand(238, "הסנדק", "The Godfather", year=1972)])
    assert result.tmdb_id == 238 and result.score == 1.0


def test_same_title_different_years_is_resolved_by_the_year() -> None:
    films = [cand(1, "Dune", year=1984, pop=50), cand(2, "Dune", year=2021, pop=90)]
    assert matcher.choose(["Dune"], 1984, films).tmdb_id == 1


def test_same_title_without_a_year_is_ambiguous() -> None:
    films = [cand(1, "Dune", year=1984), cand(2, "Dune", year=2021)]
    assert matcher.choose(["Dune"], None, films).tmdb_id is None


def test_a_tie_is_settled_by_the_one_candidate_that_agrees_in_both_languages() -> None:
    # Lev lists "הארטיסט" / "THE ARTIST" (2011); TMDB also has an obscure "The Artist"
    # (2012) with no Hebrew title. The famous film matches both names.
    famous = cand(74643, "הארטיסט", "The Artist", year=2011, pop=20)
    obscure = cand(370425, "The Artist", year=2012)
    result = matcher.choose(["הארטיסט", "THE ARTIST"], 2011, [obscure, famous])
    assert result.tmdb_id == 74643
    # Even when the other film has the exact year and the agreeing one is a year off.
    amy = cand(1, "איימי", "Amy", year=2015)
    other_amy = cand(2, "Amy", year=2015, pop=50)
    assert matcher.choose(["איימי", "Amy"], 2015, [other_amy, amy]).tmdb_id == 1
    julieta = cand(3, "חולייטה", "Julieta", year=2016)
    julieta_2015 = cand(4, "Julieta", year=2015)
    assert matcher.choose(["חולייטה", "Julieta"], 2015, [julieta_2015, julieta]).tmdb_id == 3


def test_a_tie_stays_unmatched_without_two_languages_or_with_two_agreeing() -> None:
    # Hebrew only (Cinematheque): "התיקון" 2024 is *Redress* (TMDB 2025), not *The Fix*.
    fix = cand(931940, "התיקון", "The Fix", year=2024)
    redress = cand(1235294, "התיקון", "La réparation", year=2025)
    assert matcher.choose(["התיקון"], 2024, [fix, redress]).tmdb_id is None
    # Both candidates agree in both languages: still a tie.
    a = cand(1, "הצרפתי", "The French", year=2014)
    b = cand(2, "הצרפתי", "The French", year=2014)
    assert matcher.choose(["הצרפתי", "The French"], 2014, [a, b]).tmdb_id is None
    # The agreeing candidate must itself be a contender, not a weak match.
    strong = cand(5, "Love", year=2015)
    weak = cand(6, "אהבה", "Love", year=2009)  # five years off
    assert (
        matcher.choose(["אהבה", "Love"], 2015, [strong, cand(7, "Love", year=2015), weak]).tmdb_id
        is None
    )


def test_a_documentary_only_matches_a_tmdb_documentary() -> None:
    # Cellcom's docs rail: "שלוש עשרה" is a documentary about teenagers, not *13* (2010).
    thriller = cand(44982, "שלוש עשרה", "13", year=2010, genres=[53, 18])
    doc = cand(900, "שלוש עשרה", "Thirteen", year=2022, genres=[matcher.DOCUMENTARY_GENRE])
    assert matcher.choose(["שלוש עשרה"], None, [thriller]).tmdb_id == 44982  # no hint
    assert matcher.choose(["שלוש עשרה"], None, [thriller], documentary=True).tmdb_id is None
    assert matcher.choose(["שלוש עשרה"], None, [thriller, doc], documentary=True).tmdb_id == 900
    assert matcher.eligible([thriller, doc]) == [thriller, doc]


def test_candidates_carry_their_genres() -> None:
    payload = {
        "results": [{"id": 1, "title": "A", "genre_ids": [99, "x"]}, {"id": 2, "title": "B"}]
    }
    parsed = matcher.parse_candidates("movie", payload)
    assert [c.genres for c in parsed] == [(99,), ()]


def test_a_different_title_is_not_matched() -> None:
    result = matcher.choose(["Love Island - Adel"], 2024, [cand(5, "Love Island", year=2024)])
    assert result.tmdb_id is None


def test_a_series_dated_by_a_later_season_still_matches() -> None:
    shows = [cand(3, "Shtisel", year=2013)]
    assert matcher.choose(["Shtisel"], 2019, shows, "tv").tmdb_id == 3
    assert matcher.choose(["Shtisel"], 2010, shows, "tv").tmdb_id is None  # before it aired


def test_a_two_year_gap_needs_an_exact_title() -> None:
    assert matcher.choose(["Sybil"], 2017, [cand(4, "Sybil", year=2019)]).tmdb_id == 4
    assert matcher.choose(["Sybill"], 2017, [cand(4, "Sybil", year=2019)]).tmdb_id is None


def test_a_far_year_is_not_matched() -> None:
    assert matcher.choose(["Heat"], 2010, [cand(9, "Heat", year=1995)]).tmdb_id is None


@pytest.mark.anyio
async def test_find_match_searches_both_languages(fake_tmdb: FakeTmdb) -> None:
    fake_tmdb.add(
        "/3/search/movie",
        json_body={"results": [{"id": 7, "title": "Let It Rain", "release_date": "2024-02-01"}]},
        when={"language": "en-US"},
    )
    fake_tmdb.add(
        "/3/search/movie",
        json_body={"results": [{"id": 7, "title": "שירד גשם", "release_date": "2024-02-01"}]},
        when={"language": "he-IL"},
    )
    tmdb = TmdbClient(
        "t",
        base_url="https://api.themoviedb.org/3",
        image_base_url="https://image.tmdb.org/t/p",
        transport=httpx2.MockTransport(fake_tmdb.handler),
    )
    try:
        result = await matcher.find_match(tmdb, "movie", "שירד גשם", "Let It Rain", 2024)
    finally:
        await tmdb.aclose()
    assert result.tmdb_id == 7


# --- sources -----------------------------------------------------------------------


def test_freetv_items_become_entries() -> None:
    page = {
        "meta": {"totalCount": 3},
        "items": [
            {"id": 1, "type": "VOD", "title": "הסנדק", "year": 1972, "webUrl": "https://web.freetv.tv/movie,1/x,1"},
            {"id": 2, "type": "SERIAL", "title": "שטיסל - עונה 2", "webUrl": "https://web.freetv.tv/series,2/y,2"},
            {"id": 3, "type": "LIVE", "title": "channel"},
        ],
    }  # fmt: skip
    items, total = freetv.parse_page(page)
    entries = [e for e in map(freetv.to_entry, items) if e]

    assert total == 3
    assert [(e.external_id, e.media_type, e.title_he, e.year) for e in entries] == [
        ("1", "movie", "הסנדק", 1972),
        ("2", "tv", "שטיסל", None),
    ]
    assert entries[0].offer_type == "stream" and entries[0].url.startswith("https://web.freetv")


def test_freetv_rejects_an_unknown_shape() -> None:
    with pytest.raises(CatalogSourceError):
        freetv.parse_page({"data": []})


def test_lev_keeps_vod_titles_on_offer_now() -> None:
    now = datetime(2026, 12, 16, 12, 0, tzinfo=lev._TZ)
    day = timedelta(days=1)

    def row(pid: int, fid: int, start: datetime | None, end: datetime | None = None, **kw):
        fmt = "%Y-%m-%d %H:%M:%S"
        return {
            "id": pid,
            "featureId": fid,
            "venueTypeId": kw.pop("venue", 101),
            "featureName": kw.pop("he", "תן לגשם | VOD"),
            "featureAdditionalName": kw.pop("en", "Let It Rain"),
            "vodStartDateTime": start.strftime(fmt) if start else None,
            "vodEndDateTime": end.strftime(fmt) if end else None,
            "dateTime": kw.pop("dt", "2026-01-01 00:00:00"),
        }

    payload = {
        "presentations": [
            row(1, 10, now - day),  # on offer, open-ended
            row(2, 10, now - day, dt="2026-06-01 00:00:00"),  # same film, newer row wins
            row(3, 11, now + day),  # not yet
            row(4, 12, now - 2 * day, now - day),  # ended
            row(5, 13, None),  # never on sale
            row(6, 14, now - day, venue=1),  # a cinema screening, not VOD
        ]
    }
    rows = lev.parse_listing(payload, now)
    assert [(r["id"], r["featureId"]) for r in rows] == [(2, 10)]

    e = lev.to_entry(rows[0])
    assert (e.external_id, e.title_he, e.title_en, e.offer_type) == (
        "10",
        "תן לגשם",
        "Let It Rain",
        "rent",
    )
    assert e.url == "https://ticket.lev.co.il/feature/10"  # fmt: skip


def test_cinematheque_reads_rentable_vod_cards_once_each() -> None:
    html = (FIXTURES / "cinematheque_vod.html").read_text(encoding="utf-8")
    cards = cinematheque.parse_catalog(html)
    titles = [(c["title_he"], c["year"]) for c in cards]
    assert titles == [
        ("נינו", 2025),  # listed twice: once
        ("ג'ון וג'ון", 2025),  # entities decoded, marketing tail dropped
        ("המעורר רומן מכתבים בין סב לנכדו", 2024),  # heading cut: the slug is whole
        ("עשרה חודשים", 2023),  # cut, the slug is the main title
        ("לונאנה: יש יאק בכיתה", None),  # cut only in the marker; no year on the card
        ("במשפחות הכי טובות", 2024),  # year in the slug is not part of the title
    ]  # no screening (slug without "vod"), no retired film (no order link), no banner
    nino = cards[0]
    assert nino["external_id"] == "נינו-vod"
    assert nino["url"] == "https://www.cinema.co.il/event/%d7%a0%d7%99%d7%a0%d7%95-vod/"
    assert nino["order_url"] == "https://cintlv.pres.global/order/132926"
    assert (nino["country"], nino["runtime"]) == ("צרפת", 97)


def test_cinematheque_title_when_heading_and_slug_disagree() -> None:
    # Cut mid-word and the slug words differ: drop the broken word, keep the rest.
    lecture = cinematheque.title_from("הרצאת מבוא על פדריקו פלינ", ["הרצאת", "מבוא", "על", "פליני"])
    assert lecture == "הרצאת מבוא על פדריקו"
    # A full "| VOD" marker means the heading is whole, whatever the slug says.
    assert cinematheque.title_from("חלומות | VOD", ["חלומות", "נור"]) == "חלומות"


def test_cinematheque_metadata_line() -> None:
    assert cinematheque.parse_meta("ישראל/צרפת / 2025 / אורך:149") == (2025, "ישראל/צרפת", 149)
    assert cinematheque.parse_meta("ישראל/קנדה / 2025") == (2025, "ישראל/קנדה", None)
    assert cinematheque.parse_meta("/ אורך:96") == (None, None, 96)
    assert cinematheque.parse_meta("") == (None, None, None)


def test_cinematheque_rejects_a_page_without_cards() -> None:
    with pytest.raises(CatalogSourceError):
        cinematheque.parse_catalog("<html><body><p>Maintenance</p></body></html>")
    screening_only = (
        '<div class="slid"><h3><a href="https://www.cinema.co.il/event/x/">x</a></h3>'
        '<a href="https://cintlv.pres.global/order/1">order</a></div>'
    )
    with pytest.raises(CatalogSourceError):
        cinematheque.parse_catalog(screening_only)


class FakeCinemathequeHttp:
    def __init__(self, prices: dict[str, Any]) -> None:
        self.prices = prices
        self.price_requests: list[str] = []

    async def get(self, url: str, params: dict[str, Any] | None = None) -> httpx2.Response:
        assert url == cinematheque.CATALOG_URL
        html = (FIXTURES / "cinematheque_vod.html").read_text(encoding="utf-8")
        return httpx2.Response(200, text=html)

    async def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        order_id = url.rsplit("/", 1)[-1]
        self.price_requests.append(order_id)
        price = self.prices.get(order_id)
        if price is None:
            raise httpx2.HTTPError("not found")
        return {"presentation": {"priceLevels": [{"minPrice": price}, {"minPrice": None}]}}


@pytest.mark.anyio
async def test_cinematheque_prices_free_films_and_known_prices() -> None:
    http = FakeCinemathequeHttp({"132926": 19.9, "132718": 0, "130001": 24.9})
    known = {"עשרה-חודשים-vod": KnownItem(year=2023, price_minor=1990)}
    entries = await cinematheque.CinemathequeVod().fetch(SyncContext(http=http, known=known))
    by_id = {e.external_id: e for e in entries}

    nino = by_id["נינו-vod"]
    assert (nino.offer_type, nino.price_minor, nino.currency) == ("rent", 1990, "ILS")
    assert nino.media_type == "movie" and nino.url.startswith("https://www.cinema.co.il/event/")
    free = by_id["גון-וגון-vod"]  # priced at zero: given away, not a rental
    assert (free.offer_type, free.price_minor, free.currency) == ("free", None, None)
    assert by_id["המעורר-רומן-מכתבים-בין-סב-לנכדו-vod"].price_minor == 2490
    unpriced = by_id["במשפחות-הכי-טובות-2024-vod"]  # the API failed: still a rental
    assert (unpriced.offer_type, unpriced.price_minor) == ("rent", None)
    assert by_id["עשרה-חודשים-vod"].price_minor == 1990  # known: not asked again
    assert "130002" not in http.price_requests


def _cellcom_items() -> list[dict[str, Any]]:
    return json.loads((FIXTURES / "cellcom_tv_rail_items.json").read_text(encoding="utf-8"))


def test_cellcom_finds_every_rail_on_the_showcase_page() -> None:
    page = json.loads((FIXTURES / "cellcom_tv_page.json").read_text(encoding="utf-8"))
    assert cellcom.parse_categories(page) == [
        ("ASSETS_353923", "סרטים"),
        ("ASSETS_368019", "סדרות חדשות"),
        ("ASSETS_353949", "דוקו"),
    ]
    with pytest.raises(CatalogSourceError):
        cellcom.parse_categories({"name": "a page without rails", "categoryId": {"value": "x"}})


def test_cellcom_items_become_entries() -> None:
    entries = {e.title_he: e for e in map(cellcom.to_entry, _cellcom_items()) if e}

    piaf = entries["אדית פיאף - החיים בוורוד"]  # a dash inside the title stays
    assert (piaf.external_id, piaf.media_type, piaf.offer_type) == ("1097283", "movie", "stream")
    assert (piaf.year, piaf.url, piaf.price_minor) == (None, None, None)
    assert piaf.extra["dubbed"] is False and "מריון קוטיאר" in piaf.extra["description"]
    assert entries["בלואי"].media_type == "tv" and entries["רומן כפול"].media_type == "tv"
    minions = entries["המיניונים"]  # "- מדובב" (dubbed) is not part of the title
    assert minions.external_id == "4738804" and minions.extra["dubbed"] is True
    assert "ספיישל האלווין: פיניאס ופרב 6: ליל חליפות הקנדיס החיות" in entries  # trimmed
    assert cellcom.to_entry({**_cellcom_items()[0], "typeDescription": "Episode"}) is None
    assert cellcom.to_entry({**_cellcom_items()[0], "status": False}) is None


def test_cellcom_rejects_an_unknown_shape() -> None:
    with pytest.raises(CatalogSourceError):
        cellcom.parse_rail({"Header": {"ReturnCode": 0}})
    assert cellcom.parse_rail({"Body": {"listTv": None, "nextPageIndex": -1}}) == ([], True)


class FakeCellcomHttp:
    """Films over two pages (page 0 is only a preview), series and docs on one each."""

    def __init__(self) -> None:
        items = _cellcom_items()
        films = [i for i in items if i["typeDescription"] == "Movie"]
        series = [i for i in items if i["typeDescription"] == "Series"]
        self.rails = {
            ("ASSETS_353923", 0): (films[:1], 1),  # the preview: never read
            ("ASSETS_353923", 1): (films[:2], 2),
            ("ASSETS_353923", 2): (films[2:], -1),
            ("ASSETS_368019", 1): ([*series, films[0]], -1),  # a title in two rails
            ("ASSETS_353949", 1): (films[1:2], -1),  # also in the docs rail
        }
        self.requests: list[str] = []

    async def get(self, url: str, params: dict[str, Any] | None = None) -> httpx2.Response:
        raise AssertionError("Cellcom only reads JSON")

    async def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        self.requests.append(url)
        if url == cellcom.PAGE_URL:
            return json.loads((FIXTURES / "cellcom_tv_page.json").read_text(encoding="utf-8"))
        category, _, size, page = url.rsplit("/", 4)[1:]
        assert size == str(cellcom.PAGE_SIZE)
        items, next_page = self.rails[(category, int(page))]
        return {"Body": {"listTv": items, "totalCount": 9, "nextPageIndex": next_page}}


@pytest.mark.anyio
async def test_cellcom_reads_every_page_of_every_rail_once() -> None:
    http = FakeCellcomHttp()
    entries = await cellcom.CellcomTv().fetch(SyncContext(http=http))

    ids = [e.external_id for e in entries]
    assert sorted(ids) == sorted(str(i["id"]) for i in _cellcom_items())
    assert len(ids) == len(set(ids))  # the title in two rails is listed once
    assert not any(url.endswith("/0") for url in http.requests)  # no preview pages
    assert len(http.requests) == 5  # the page + films 1, 2 + series 1 + docs 1
    docs = [e.external_id for e in entries if e.extra.get("documentary")]
    assert docs == [str(_cellcom_items()[1]["id"])]  # listed in films too: still a doc
    assert cellcom.CellcomTv.info.partial and not cellcom.CellcomTv.info.estimated


# --- title API merge ------------------------------------------------------------


@pytest.fixture
def catalog_client(
    settings: Settings, fake_tmdb: FakeTmdb, engine: AsyncEngine, anyio_backend: str
) -> Iterator[tuple[TestClient, Any]]:
    for lang in ("en-US", "he-IL"):
        fake_tmdb.add_fixture("/3/movie/27205", f"movie_27205_{lang}.json", when={"language": lang})
    fake_tmdb.add_fixture("/3/movie/27205/watch/providers", "movie_27205_providers.json")
    app = create_app(
        settings,
        tmdb_transport=httpx2.MockTransport(fake_tmdb.handler),
        redis=fakeredis.FakeAsyncRedis(),
        db_engine=engine,
    )
    with TestClient(app) as client:
        yield client, make_sessionmaker(engine)


async def _seed(sessions: Any, *entries: CatalogEntry, tmdb_id: int = 27205) -> None:
    async with sessions() as session:
        await repository.upsert_source(session, INFO)
        await repository.apply_sync(session, "demo", list(entries), NOW)
        for item in await session.scalars(select(CatalogItem)):
            item.match_status, item.tmdb_id = "matched", tmdb_id
        await session.commit()


@pytest.mark.anyio
async def test_catalog_offers_join_the_title(catalog_client) -> None:
    client, sessions = catalog_client
    await _seed(sessions, entry(1, offer_type="rent", price_minor=1990, currency="ILS"))

    availability = client.get("/v1/titles/movie/27205", params={"country": "IL"}).json()[
        "availability"
    ]

    assert availability["has_offers"] is True
    (offer,) = availability["offers"]["rent"]
    assert offer["key"] == "catalog:demo" and offer["source"] == "catalog"
    assert offer["url"] == "https://demo.example/1"
    assert offer["price"] == {"amount_minor": 1990, "currency": "ILS"}
    assert offer["provider_id"] is None

    us = client.get("/v1/titles/movie/27205", params={"country": "US"}).json()["availability"]
    assert "IL" in us["available_in"]  # TMDB has nothing for IL; our catalog does
    assert all(o["source"] == "tmdb" for o in us["offers"]["rent"])


@pytest.mark.anyio
async def test_inactive_or_unmatched_items_are_not_shown(catalog_client) -> None:
    client, sessions = catalog_client
    await _seed(sessions, entry(1), entry(2))
    async with sessions() as session:
        rows = {r.external_id: r for r in await session.scalars(select(CatalogItem))}
        rows["1"].active = False
        rows["2"].match_status = "unmatched"
        await session.commit()

    availability = client.get("/v1/titles/movie/27205", params={"country": "IL"}).json()[
        "availability"
    ]
    assert availability["has_offers"] is False


def test_title_still_served_when_the_database_is_down(
    settings: Settings, fake_tmdb: FakeTmdb
) -> None:
    for lang in ("en-US", "he-IL"):
        fake_tmdb.add_fixture("/3/movie/27205", f"movie_27205_{lang}.json", when={"language": lang})
    fake_tmdb.add_fixture("/3/movie/27205/watch/providers", "movie_27205_providers.json")
    down = create_async_engine("postgresql+asyncpg://x:y@127.0.0.1:1/none")
    app = create_app(
        settings,
        tmdb_transport=httpx2.MockTransport(fake_tmdb.handler),
        redis=fakeredis.FakeAsyncRedis(),
        db_engine=down,
    )
    with TestClient(app) as client:
        response = client.get("/v1/titles/movie/27205", params={"country": "US"})
    assert response.status_code == 200
    assert response.json()["availability"]["has_offers"] is True


@pytest.mark.anyio
async def test_match_pending_marks_items(engine: AsyncEngine, fake_tmdb: FakeTmdb) -> None:
    sessions = make_sessionmaker(engine)
    async with sessions() as session:
        await repository.upsert_source(session, INFO)
        await repository.apply_sync(
            session,
            "demo",
            [entry(1, title_he="הסנדק", year=1972), entry(2, title_he="אין כזה", year=2001)],
            NOW,
        )
        await session.commit()
    fake_tmdb.add(
        "/3/search/movie",
        json_body={"results": [{"id": 238, "title": "הסנדק", "release_date": "1972-03-14"}]},
        when={"query": "הסנדק"},
    )
    fake_tmdb.add("/3/search/movie", {"results": []})
    tmdb = TmdbClient(
        "t",
        base_url="https://api.themoviedb.org/3",
        image_base_url="https://image.tmdb.org/t/p",
        transport=httpx2.MockTransport(fake_tmdb.handler),
    )
    try:
        stats = await match_pending(sessions, tmdb)
    finally:
        await tmdb.aclose()

    assert (stats.matched, stats.unmatched, stats.failed) == (1, 1, 0)
    async with sessions() as session:
        rows = {r.external_id: r for r in await session.scalars(select(CatalogItem))}
    assert (rows["1"].match_status, rows["1"].tmdb_id) == ("matched", 238)
    assert rows["2"].match_status == "unmatched"


@pytest.mark.anyio
async def test_match_pending_keeps_documentaries_to_documentaries(
    engine: AsyncEngine, fake_tmdb: FakeTmdb
) -> None:
    sessions = make_sessionmaker(engine)
    doc = entry(1, title_he="לימבו")
    doc.extra = {"documentary": True}
    async with sessions() as session:
        await repository.upsert_source(session, INFO)
        await repository.apply_sync(session, "demo", [doc, entry(2, title_he="לימבו")], NOW)
        await session.commit()
    # Only a feature film of that name exists: right for the film, wrong for the doc.
    fake_tmdb.add(
        "/3/search/movie",
        json_body={"results": [{"id": 554371, "title": "לימבו", "genre_ids": [18, 35]}]},
    )
    tmdb = _tmdb(fake_tmdb)
    try:
        stats = await match_pending(sessions, tmdb)
    finally:
        await tmdb.aclose()

    assert (stats.matched, stats.unmatched) == (1, 1)
    async with sessions() as session:
        rows = {r.external_id: r for r in await session.scalars(select(CatalogItem))}
    assert rows["1"].match_status == "unmatched"
    assert (rows["2"].match_status, rows["2"].tmdb_id) == ("matched", 554371)


# --- Disney+ estimate ---------------------------------------------------------------


def _tmdb(fake_tmdb: FakeTmdb) -> TmdbClient:
    return TmdbClient(
        "t",
        base_url="https://api.themoviedb.org/3",
        image_base_url="https://image.tmdb.org/t/p",
        transport=httpx2.MockTransport(fake_tmdb.handler),
    )


@pytest.mark.anyio
async def test_disney_estimate_keeps_titles_in_every_reference_country(
    engine: AsyncEngine, fake_tmdb: FakeTmdb
) -> None:
    everywhere = {"id": 10, "title": "Turning Red", "release_date": "2022-03-10"}
    local_original = {"id": 11, "title": "A Local Original", "release_date": "2023-01-01"}
    series = {"id": 20, "name": "Andor", "first_air_date": "2022-09-21"}
    for region in disney_plus.REFERENCE_REGIONS:
        movies = [everywhere] + ([local_original] if region == "DE" else [])
        fake_tmdb.add(
            "/3/discover/movie",
            {"results": movies, "total_pages": 1},
            when={"watch_region": region},
        )
        fake_tmdb.add(
            "/3/discover/tv",
            {"results": [series], "total_pages": 1},
            when={"watch_region": region},
        )

    sessions = make_sessionmaker(engine)
    tmdb = _tmdb(fake_tmdb)
    try:
        run = await sync_source(sessions, disney_plus.DisneyPlusEstimate(), http=None, tmdb=tmdb)
    finally:
        await tmdb.aclose()

    assert run.ok, run.error
    async with sessions() as session:
        rows = {r.external_id: r for r in await session.scalars(select(CatalogItem))}
    assert set(rows) == {"movie:10", "tv:20"}  # the DE-only title is left out
    assert (rows["movie:10"].match_status, rows["movie:10"].tmdb_id) == ("matched", 10)
    assert rows["movie:10"].url is None and rows["movie:10"].year == 2022
    params = fake_tmdb.calls("/3/discover/movie")[0].url.params
    assert params["with_watch_providers"] == "337"
    assert params["with_companies"].startswith("2|3|420")


@pytest.mark.anyio
async def test_disney_estimate_needs_tmdb(engine: AsyncEngine) -> None:
    run = await sync_source(make_sessionmaker(engine), disney_plus.DisneyPlusEstimate(), http=None)
    assert run.ok is False and "TMDB" in (run.error or "")


ESTIMATE = SourceInfo(
    "disney_plus", "Disney+", "Disney+", "IL", "https://www.disneyplus.com/",
    estimated=True, tmdb_provider_id=8,
)  # fmt: skip


async def _seed_estimate(sessions: Any, tmdb_id: int = 27205) -> None:
    async with sessions() as session:
        await repository.upsert_source(session, ESTIMATE)
        await repository.apply_sync(
            session,
            "disney_plus",
            [entry(1, external_id=f"movie:{tmdb_id}", tmdb_id=tmdb_id, url=None)],
            NOW,
        )
        await session.commit()


@pytest.mark.anyio
async def test_estimated_offers_are_labeled(catalog_client) -> None:
    client, sessions = catalog_client
    await _seed_estimate(sessions)

    il = client.get("/v1/titles/movie/27205", params={"country": "IL"}).json()["availability"]

    (offer,) = il["offers"]["stream"]
    assert offer["estimated"] is True and offer["source"] == "catalog"
    assert offer["key"] == "tmdb:8"  # the service's TMDB id, so "My services" recognizes it
    assert offer["url"] is None


@pytest.mark.anyio
async def test_tmdb_data_wins_over_an_estimate(catalog_client) -> None:
    client, sessions = catalog_client
    # Pretend the estimate is for TMDB provider 8 (Netflix in the fixture) and for the US.
    await _seed_estimate(sessions)
    async with sessions() as session:
        source = await session.get(CatalogSource, "disney_plus")
        source.country = "US"
        await session.commit()

    us = client.get("/v1/titles/movie/27205", params={"country": "US"}).json()["availability"]

    assert [o["key"] for o in us["offers"]["stream"]] == ["tmdb:8"]
