"""Registered catalog sources. Adding one: write a module with a class that has `info`
and `fetch()` (see base.Source), check the site's robots.txt and terms, add it here."""

from ..base import Source
from .cellcom import CellcomTv
from .cinematheque import CinemathequeVod
from .disney_plus import DisneyPlusEstimate
from .freetv import FreeTv
from .lev import LevVod

SOURCES: dict[str, Source] = {
    s.info.key: s
    for s in (FreeTv(), LevVod(), CinemathequeVod(), CellcomTv(), DisneyPlusEstimate())
}
