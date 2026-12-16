"""Reviewing matches by hand: manual decisions, the review lists and commands."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import httpx2
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.catalog import repository, review
from app.catalog.base import CatalogEntry, SourceInfo
from app.catalog.runner import match_pending
from app.clients.tmdb import TmdbClient
from app.db.models import Base, CatalogItem
from app.db.session import make_sessionmaker
from tests.conftest import FakeTmdb

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
INFO = SourceInfo("demo", "Demo", "Demo", "IL", "https://demo.example/")


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(
        "sqlite+aiosqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest.fixture
def sessions(engine: AsyncEngine) -> async_sessionmaker:
    return make_sessionmaker(engine)


@pytest.fixture
async def tmdb(fake_tmdb: FakeTmdb) -> AsyncIterator[TmdbClient]:
    client = TmdbClient(
        "t",
        base_url="https://api.themoviedb.org/3",
        image_base_url="https://image.tmdb.org/t/p",
        transport=httpx2.MockTransport(fake_tmdb.handler),
    )
    yield client
    await client.aclose()


async def add_items(sessions: async_sessionmaker, *rows: dict[str, Any]) -> None:
    async with sessions() as session:
        await repository.upsert_source(session, INFO)
        for n, row in enumerate(rows, start=1):
            defaults: dict[str, Any] = {
                "id": n,
                "source_key": "demo",
                "external_id": str(n),
                "media_type": "movie",
                "offer_type": "stream",
                "title_he": f"title {n}",
                "year": 2024,
                "active": True,
                "first_seen_at": NOW,
                "last_seen_at": NOW,
                "match_status": "pending",
            }
            session.add(CatalogItem(**(defaults | row)))
        await session.commit()


async def get(sessions: async_sessionmaker, item_id: int) -> CatalogItem:
    async with sessions() as session:
        item = await session.get(CatalogItem, item_id)
        assert item is not None
        return item


def search_results(fake_tmdb: FakeTmdb, *results: dict[str, Any]) -> None:
    fake_tmdb.add("/3/search/movie", json_body={"results": list(results)})


class Lines(list[str]):
    def __call__(self, line: str) -> None:
        self.append(line)

    @property
    def text(self) -> str:
        return "\n".join(self)


# --- manual decisions survive syncs and matching ----------------------------------


@pytest.mark.anyio
async def test_a_sync_never_undoes_a_manual_decision(sessions: async_sessionmaker) -> None:
    await add_items(
        sessions,
        {"external_id": "a", "match_status": "manual", "tmdb_id": 7},
        {"external_id": "b", "match_status": "manual", "tmdb_id": None},
    )
    entries = [
        # The source renamed the title: an automatic match would be redone.
        CatalogEntry("a", "movie", "stream", title_he="renamed", year=2023),
        # A source that knows TMDB ids disagrees with the person: the person wins.
        CatalogEntry("b", "movie", "stream", title_he="title 2", tmdb_id=99),
    ]
    async with sessions() as session:
        await repository.apply_sync(session, "demo", entries, NOW)
        await session.commit()

    a, b = await get(sessions, 1), await get(sessions, 2)
    assert (a.match_status, a.tmdb_id, a.title_he) == ("manual", 7, "renamed")
    assert (b.match_status, b.tmdb_id) == ("manual", None)


@pytest.mark.anyio
async def test_the_matcher_skips_manual_items(
    sessions: async_sessionmaker, tmdb: TmdbClient, fake_tmdb: FakeTmdb
) -> None:
    await add_items(sessions, {"match_status": "manual", "tmdb_id": None, "match_score": None})
    search_results(fake_tmdb, {"id": 5, "title": "title 1", "release_date": "2024-01-01"})
    stats = await match_pending(sessions, tmdb, retry_unmatched=True)
    assert (stats.matched, stats.unmatched) == (0, 0)
    assert (await get(sessions, 1)).tmdb_id is None


@pytest.mark.anyio
async def test_manual_matches_are_shown_and_not_a_title_is_hidden(
    sessions: async_sessionmaker,
) -> None:
    await add_items(
        sessions,
        {"match_status": "manual", "tmdb_id": 7},
        {"match_status": "manual", "tmdb_id": None},
    )
    async with sessions() as session:
        offers = await repository.offers_for_title(session, "movie", 7, "IL")
    assert [item.id for item, _ in offers] == [1]


# --- what the review lists pick ------------------------------------------------------


@pytest.mark.anyio
async def test_review_lists_pick_doubtful_matches_and_close_calls(
    sessions: async_sessionmaker,
) -> None:
    await add_items(
        sessions,
        {"match_status": "matched", "tmdb_id": 1, "match_score": 1.0},  # sure
        {"match_status": "matched", "tmdb_id": 2, "match_score": 0.9, "year": None},  # no year
        {"match_status": "matched", "tmdb_id": 3, "match_score": 0.88},  # low score
        {"match_status": "matched", "tmdb_id": 4, "match_score": 0.88, "active": False},
        {"match_status": "manual", "tmdb_id": 5},  # already reviewed
        {"match_status": "unmatched", "match_score": 1.0},  # a tie
        {"match_status": "unmatched", "match_score": 0.4},  # nothing close
    )
    async with sessions() as session:
        doubtful = await repository.doubtful_matches(session)
        ties = await repository.close_calls(session, 0.86)
        limited = await repository.doubtful_matches(session, limit=1)
        other_source = await repository.doubtful_matches(session, source_key="freetv")
    assert [i.id for i in doubtful] == [3, 2]  # lowest score first
    assert [i.id for i in ties] == [6]
    assert [i.id for i in limited] == [3]
    assert other_source == []


@pytest.mark.anyio
async def test_review_list_shows_the_top_candidates(
    sessions: async_sessionmaker, tmdb: TmdbClient, fake_tmdb: FakeTmdb
) -> None:
    await add_items(
        sessions,
        {"title_he": "אהבה", "match_status": "unmatched", "match_score": 1.0},
    )
    search_results(
        fake_tmdb,
        {"id": 11, "title": "אהבה", "release_date": "2024-05-01", "popularity": 9},
        {"id": 12, "title": "אהבה", "release_date": "2024-02-01", "popularity": 3},
        {"id": 13, "title": "אהבה", "release_date": "2024-01-01", "popularity": 1},
    )
    out = Lines()
    assert await review.list_items(sessions, tmdb, out, ties=True) == 1
    assert out[0].startswith('#1 demo movie "אהבה" (2024)  [unmatched (best score 1.00)]')
    assert "movie/11" in out[1] and "movie/12" in out[2]
    assert "movie/13" not in out.text  # two candidates per item in the list


# --- commands ------------------------------------------------------------------------


@pytest.mark.anyio
async def test_set_checks_the_tmdb_id_then_stores_a_manual_match(
    sessions: async_sessionmaker, tmdb: TmdbClient, fake_tmdb: FakeTmdb
) -> None:
    await add_items(sessions, {"match_status": "unmatched", "match_score": 1.0})
    fake_tmdb.add(
        "/3/movie/45", json_body={"id": 45, "title": "Love", "release_date": "2024-08-30"}
    )
    out = Lines()

    with pytest.raises(review.ReviewError, match="no movie with id 46"):
        await review.set_match(sessions, tmdb, out, 1, 46)
    assert (await get(sessions, 1)).match_status == "unmatched"

    await review.set_match(sessions, tmdb, out, 1, 45)
    item = await get(sessions, 1)
    assert (item.match_status, item.tmdb_id) == ("manual", 45)
    assert out[-1].endswith("-> movie/45 Love (2024)")


@pytest.mark.anyio
async def test_ok_not_title_and_clear(sessions: async_sessionmaker) -> None:
    await add_items(
        sessions,
        {"match_status": "matched", "tmdb_id": 7, "match_score": 0.9},
        {"match_status": "matched", "tmdb_id": 8, "match_score": 0.9},
        {"match_status": "unmatched", "match_score": 0.5},
    )
    out = Lines()
    await review.confirm(sessions, out, [1])
    await review.not_a_title(sessions, out, [2])
    with pytest.raises(review.ReviewError, match="no match to confirm"):
        await review.confirm(sessions, out, [3])
    with pytest.raises(review.ReviewError, match="No catalog item #9"):
        await review.not_a_title(sessions, out, [9])

    one, two = await get(sessions, 1), await get(sessions, 2)
    assert (one.match_status, one.tmdb_id) == ("manual", 7)
    assert (two.match_status, two.tmdb_id) == ("manual", None)

    await review.clear(sessions, out, [1, 2])
    for item_id in (1, 2):
        item = await get(sessions, item_id)
        assert (item.match_status, item.tmdb_id) == ("pending", None)


@pytest.mark.anyio
async def test_show_lists_candidates_and_marks_the_current_match(
    sessions: async_sessionmaker, tmdb: TmdbClient, fake_tmdb: FakeTmdb
) -> None:
    await add_items(
        sessions,
        {
            "title_he": "חלומות",
            "match_status": "matched",
            "tmdb_id": 21,
            "match_score": 1.0,
            "url": "https://demo.example/dreams",
            "extra": {"country": "נורבגיה", "order_url": "https://tickets.example/1"},
        },
    )
    search_results(
        fake_tmdb,
        {"id": 20, "title": "חלומות", "release_date": "1990-01-01"},
        {"id": 21, "title": "חלומות", "original_title": "Drømmer", "release_date": "2024-01-01"},
    )
    out = Lines()
    await review.show(sessions, tmdb, out, 1)
    assert "page:    https://demo.example/dreams" in out.text
    assert "נורבגיה" in out.text and "tickets.example" not in out.text
    first, second = out[-2:]
    assert first.lstrip().startswith("* 1.00  movie/21 חלומות / Drømmer (2024)")
    assert "movie/20" in second and "*" not in second
