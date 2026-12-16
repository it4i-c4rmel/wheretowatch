"""Links catalog items to TMDB titles.

Conservative by design: showing a service for the wrong film is worse than not
showing it, so anything uncertain is left `unmatched` (kept, not shown) rather than
guessed. Scores combine title similarity (Hebrew and English, localized and original
titles) with the release year.
"""

import asyncio
import logging
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

from app.clients.tmdb import TmdbClient, TmdbError
from app.core.i18n import contains_hebrew, query_key

from .base import MediaType

logger = logging.getLogger(__name__)

ACCEPT_SCORE = 0.86
# The best candidate must beat the runner-up by this much, or it's ambiguous.
MIN_MARGIN = 0.06
# A tie is settled by the one contender whose titles agree with both the source's
# Hebrew and its English name at least this closely (see `agrees_in_both`).
BOTH_LANGUAGES_SIMILARITY = 0.95
# TMDB's "Documentary" genre (the same id for films and series).
DOCUMENTARY_GENRE = 99


@dataclass(frozen=True)
class Candidate:
    tmdb_id: int
    titles: tuple[str, ...]
    year: int | None
    popularity: float
    genres: tuple[int, ...] = ()


@dataclass(frozen=True)
class MatchResult:
    tmdb_id: int | None
    score: float


def similarity(a: str, b: str) -> float:
    ka, kb = query_key(a), query_key(b)
    if not ka or not kb:
        return 0.0
    if ka == kb:
        return 1.0
    return SequenceMatcher(None, ka, kb).ratio()


def year_factor(ours: int | None, theirs: int | None, media_type: MediaType = "movie") -> float:
    """How well the source's year agrees with TMDB's release / first-air year."""
    if ours is None or theirs is None:
        return 0.9  # can't confirm: needs a near-exact title
    if media_type == "tv" and ours >= theirs:
        # Services often date a series by its latest season; it only has to have aired.
        return 1.0 if ours - theirs <= 15 else 0.8
    gap = abs(ours - theirs)
    if gap == 0:
        return 1.0
    if gap == 1:  # festival vs release year, or late listing
        return 0.96
    if gap == 2:  # Israeli releases often lag: passes only with an exact title
        return 0.88
    return 0.5


def score(
    names: list[str], year: int | None, candidate: Candidate, media_type: MediaType = "movie"
) -> float:
    title = max((similarity(n, t) for n in names for t in candidate.titles), default=0.0)
    return title * year_factor(year, candidate.year, media_type)


def agrees_in_both(names: list[str], candidate: Candidate) -> bool:
    """True when the source has a Hebrew and a non-Hebrew name and the candidate's
    titles match each of them. Two names agreeing is stronger evidence than either
    alone: a famous film has its Israeli release title on TMDB, while an obscure film
    of the same English name usually has no Hebrew title at all."""
    hebrew = next((n for n in names if contains_hebrew(n)), None)
    other = next((n for n in names if not contains_hebrew(n)), None)
    if hebrew is None or other is None:
        return False
    return all(
        max((similarity(name, t) for t in candidate.titles), default=0.0)
        >= BOTH_LANGUAGES_SIMILARITY
        for name in (hebrew, other)
    )


def wants_documentary(item: Any) -> bool:
    """A source marks a title it lists as a documentary (`extra["documentary"]`)."""
    extra = getattr(item, "extra", None)
    return bool(isinstance(extra, dict) and extra.get("documentary"))


def eligible(candidates: list[Candidate], documentary: bool = False) -> list[Candidate]:
    """A documentary may only become a TMDB documentary: small documentaries often share
    a name with a well-known feature film, and without a year nothing else tells them apart."""
    if not documentary:
        return candidates
    return [c for c in candidates if DOCUMENTARY_GENRE in c.genres]


def rank(
    names: list[str],
    year: int | None,
    candidates: list[Candidate],
    media_type: MediaType = "movie",
) -> list[tuple[float, Candidate]]:
    """Candidates with their scores, best first (popularity breaks exact ties)."""
    return sorted(
        ((score(names, year, c, media_type), c) for c in candidates),
        key=lambda pair: (pair[0], pair[1].popularity),
        reverse=True,
    )


def choose(
    names: list[str],
    year: int | None,
    candidates: list[Candidate],
    media_type: MediaType = "movie",
    *,
    documentary: bool = False,
) -> MatchResult:
    candidates = eligible(candidates, documentary)
    if not names or not candidates:
        return MatchResult(None, 0.0)
    ranked = rank(names, year, candidates, media_type)
    best_score, best = ranked[0]
    if best_score < ACCEPT_SCORE:
        return MatchResult(None, best_score)
    if len(ranked) > 1 and best_score - ranked[1][0] < MIN_MARGIN:
        # A tie (e.g. two films with the same name). Settle it only if exactly one
        # contender agrees with the source in both languages; otherwise leave it.
        contenders = [
            (s, c) for s, c in ranked if s >= ACCEPT_SCORE and best_score - s < MIN_MARGIN
        ]
        both = [(s, c) for s, c in contenders if agrees_in_both(names, c)]
        if len(both) == 1:
            return MatchResult(both[0][1].tmdb_id, both[0][0])
        return MatchResult(None, best_score)
    return MatchResult(best.tmdb_id, best_score)


def _year(value: Any) -> int | None:
    text = str(value or "")
    return int(text[:4]) if text[:4].isdigit() else None


def parse_candidates(media_type: MediaType, payload: dict[str, Any]) -> list[Candidate]:
    title_key, original_key, date_key = (
        ("title", "original_title", "release_date")
        if media_type == "movie"
        else ("name", "original_name", "first_air_date")
    )
    out = []
    for r in payload.get("results") or []:
        if not isinstance(r, dict) or not isinstance(r.get("id"), int):
            continue
        titles = tuple(t for t in (r.get(title_key), r.get(original_key)) if t)
        genres = r.get("genre_ids") or []
        out.append(
            Candidate(
                tmdb_id=r["id"],
                titles=titles,
                year=_year(r.get(date_key)),
                popularity=float(r.get("popularity") or 0),
                genres=tuple(g for g in genres if isinstance(g, int)),
            )
        )
    return out


async def search_candidates(
    tmdb: TmdbClient, media_type: MediaType, title_he: str | None, title_en: str | None
) -> list[Candidate]:
    """Search TMDB in each language we have a title in; merge results by TMDB id."""
    queries = []
    if title_en:
        queries.append((title_en, "he-IL" if contains_hebrew(title_en) else "en-US"))
    if title_he:
        queries.append((title_he, "he-IL"))

    candidates: dict[int, Candidate] = {}
    for query, language in queries:
        payload = await tmdb.search_titles(media_type, query, language)
        for candidate in parse_candidates(media_type, payload):
            known = candidates.get(candidate.tmdb_id)
            # Merge titles seen in different languages for the same TMDB id.
            titles = candidate.titles + (known.titles if known else ())
            candidates[candidate.tmdb_id] = Candidate(
                candidate.tmdb_id,
                tuple(dict.fromkeys(titles)),
                candidate.year,
                candidate.popularity,
                candidate.genres or (known.genres if known else ()),
            )
    return list(candidates.values())


async def find_match(
    tmdb: TmdbClient,
    media_type: MediaType,
    title_he: str | None,
    title_en: str | None,
    year: int | None,
    *,
    documentary: bool = False,
) -> MatchResult:
    """Search TMDB in each language we have a title in, then pick the best candidate."""
    candidates = await search_candidates(tmdb, media_type, title_he, title_en)
    names = [n for n in (title_he, title_en) if n]
    return choose(names, year, candidates, media_type, documentary=documentary)


async def match_many(
    tmdb: TmdbClient, items: list[Any], *, concurrency: int = 6
) -> list[tuple[Any, MatchResult | None]]:
    """Match items in parallel (bounded). A TMDB failure gives None for that item."""
    semaphore = asyncio.Semaphore(concurrency)

    async def one(item: Any) -> tuple[Any, MatchResult | None]:
        async with semaphore:
            try:
                result = await find_match(
                    tmdb,
                    item.media_type,
                    item.title_he,
                    item.title_en,
                    item.year,
                    documentary=wants_documentary(item),
                )
            except TmdbError:
                logger.warning("TMDB failed while matching %s", item.external_id, exc_info=True)
                return item, None
            return item, result

    return await asyncio.gather(*(one(item) for item in items))
