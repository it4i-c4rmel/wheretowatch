"""Ambient colors: the dominant colors of a poster, for the title page background."""

import asyncio
import logging
from io import BytesIO

from PIL import Image

from app.clients.tmdb import TmdbClient, TmdbError
from app.core.cache import TTL_PALETTE, Cache

logger = logging.getLogger(__name__)

PALETTE_SIZE = 3
_POSTER_SIZE = "w185"
_MIN_COLOR_DISTANCE = 48  # skip colors too close to one already picked


def extract_palette(image_bytes: bytes, count: int = PALETTE_SIZE) -> list[str]:
    """Return up to `count` distinct dominant colors as '#rrggbb', most frequent first."""
    with Image.open(BytesIO(image_bytes)) as img:
        rgb = img.convert("RGB")
    rgb.thumbnail((64, 64))
    quantized = rgb.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
    palette = quantized.getpalette() or []
    by_frequency = sorted(quantized.getcolors() or [], reverse=True)

    picked: list[tuple[int, int, int]] = []
    for _count, index in by_frequency:
        r, g, b = palette[index * 3 : index * 3 + 3]
        if any(_distance((r, g, b), c) < _MIN_COLOR_DISTANCE for c in picked):
            continue
        picked.append((r, g, b))
        if len(picked) == count:
            break
    return [f"#{r:02x}{g:02x}{b:02x}" for r, g, b in picked]


def _distance(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b, strict=True)) ** 0.5


async def get_palette(tmdb: TmdbClient, cache: Cache, poster_path: str | None) -> list[str]:
    """Best effort: an empty list if there is no poster or anything fails (not cached)."""
    if not poster_path:
        return []

    async def compute() -> list[str]:
        data = await tmdb.fetch_image(poster_path, _POSTER_SIZE)
        return await asyncio.to_thread(extract_palette, data)

    try:
        return await cache.get_or_set(f"pal:{poster_path}", TTL_PALETTE, compute)
    except (TmdbError, OSError, ValueError) as exc:
        logger.warning("palette extraction failed for %s: %s", poster_path, exc)
        return []
