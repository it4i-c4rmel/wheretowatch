"""Preview card for a title: the picture shown when someone shares its link.

A 1200 x 630 JPEG with the poster, title, original title, year and our name. JPEG because
WhatsApp skips large previews, and a PNG of a poster easily gets too large. The words
around it ("where to watch") are in the page's own metadata, so the card has no UI text.
"""

import asyncio
import logging
from functools import cache
from io import BytesIO
from pathlib import Path

from bidi.algorithm import get_display  # the variant that also mirrors brackets
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from app.clients.tmdb import MediaType, TmdbClient, TmdbError
from app.core.cache import Cache
from app.core.i18n import LOCALES, clean_query, contains_hebrew
from app.services.common import parse_year
from app.services.titles import title_details

logger = logging.getLogger(__name__)

SIZE = (1200, 630)
_WIDTH, _HEIGHT = SIZE
_MARGIN = 60
_POSTER = (340, 510)
_GAP = 56
_POSTER_SIZE = "w500"
# The site's colors (globals.css).
_INK, _FG, _MUTED, _ACCENT = "#0b0b0f", "#f2efe9", "#a7a3b0", "#e9c46a"

_TITLE_SIZES = range(92, 47, -4)
_TITLE_LINES = 3
_ELLIPSIS = "\N{HORIZONTAL ELLIPSIS}"

_FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
# Tried in order for each character: every file covers one script only.
_FACES = (
    "fraunces-latin-500-normal.woff",
    "frank-ruhl-libre-hebrew-500-normal.woff",
    "fraunces-latin-ext-500-normal.woff",
)
_BRAND_ITALIC = "fraunces-latin-400-italic.woff"


async def title_card(
    tmdb: TmdbClient, cache: Cache, media_type: MediaType, tmdb_id: int, ui_locale: str
) -> tuple[bytes, bool]:
    """The card as JPEG bytes, and whether it is complete (False: the poster didn't load)."""
    details = await title_details(
        tmdb, cache, media_type, tmdb_id, LOCALES[ui_locale].tmdb_language
    )
    name, date = ("title", "release_date") if media_type == "movie" else ("name", "first_air_date")
    original = details.get(f"original_{name}") or ""
    poster_path = details.get("poster_path")
    poster = None
    if poster_path:
        try:
            poster = await tmdb.fetch_image(poster_path, _POSTER_SIZE)
        except TmdbError as exc:
            logger.warning("card without its poster %s: %s", poster_path, exc)
    card = await asyncio.to_thread(
        render_card,
        details.get(name) or original,
        original,
        parse_year(details.get(date)),
        poster,
        rtl=ui_locale == "he",
    )
    return card, poster is not None or not poster_path


def render_card(
    title: str, original_title: str, year: int | None, poster: bytes | None, *, rtl: bool
) -> bytes:
    art = _open(poster)
    canvas = _background(art)
    draw = ImageDraw.Draw(canvas)

    start = _MARGIN  # distance from the reading side to the text
    if art:
        x = _WIDTH - _MARGIN - _POSTER[0] if rtl else _MARGIN
        _paste_poster(canvas, art, (x, _MARGIN))
        start += _POSTER[0] + _GAP
    width = _WIDTH - start - _MARGIN

    def line(text: str, y: float, size: int, color: str, hebrew: bool) -> None:
        # The card's language picks the side; the text's own script picks its direction.
        x = _WIDTH - start - _measure(text, size) if rtl else start
        _draw_text(draw, (x, y), _visual(text, hebrew), size, color)

    lines, size = _fit_title(_printable(title), width)
    title_hebrew = contains_hebrew(title)
    original = _printable(original_title)
    if original == _printable(title):
        original = ""

    leading = round(size * 1.08)
    details = [(t, s) for t, s in ((original, 36), (str(year or ""), 34)) if t]
    block = len(lines) * leading + sum(s + 18 for _, s in details)
    # Centered in the space above our name.
    y = max(_MARGIN, (_HEIGHT - _MARGIN - 60 - block) / 2 + 10)
    for text in lines:
        line(text, y, size, _FG, title_hebrew)
        y += leading
    for text, small in details:
        y += 18
        line(_shorten(text, small, width), y, small, _MUTED, contains_hebrew(text))
        y += small

    _draw_brand(draw, start, rtl)
    out = BytesIO()
    canvas.save(out, "JPEG", quality=86, optimize=True, progressive=True)
    return out.getvalue()


# --- picture -------------------------------------------------------------------


def _open(poster: bytes | None) -> Image.Image | None:
    if not poster:
        return None
    try:
        with Image.open(BytesIO(poster)) as img:
            return img.convert("RGB")
    except (OSError, ValueError) as exc:
        logger.warning("unreadable poster image: %s", exc)
        return None


def _background(art: Image.Image | None) -> Image.Image:
    """The poster's own colors as a dark, soft glow (like the title page)."""
    canvas = Image.new("RGB", SIZE, _INK)
    if art is None:
        return canvas
    small = ImageOps.fit(art, (120, 63)).filter(ImageFilter.GaussianBlur(12))
    return Image.blend(small.resize(SIZE, Image.Resampling.BICUBIC), canvas, 0.68)


def _paste_poster(canvas: Image.Image, art: Image.Image, at: tuple[int, int]) -> None:
    fitted = ImageOps.fit(art, _POSTER, Image.Resampling.LANCZOS)
    scale = 4  # draw the mask large, then shrink it, for smooth corners
    mask = Image.new("L", (_POSTER[0] * scale, _POSTER[1] * scale))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, *mask.size), 24 * scale, fill=255)
    canvas.paste(fitted, at, mask.resize(_POSTER, Image.Resampling.LANCZOS))


def _draw_brand(draw: ImageDraw.ImageDraw, start: int, rtl: bool) -> None:
    """WhereToWatch, as in the site header: always left to right."""
    size = 36
    parts = (("Where", _FACES[0], _FG), ("To", _BRAND_ITALIC, _ACCENT), ("Watch", _FACES[0], _FG))
    total = sum(_font(face, size).getlength(text) for text, face, _ in parts)
    x = _WIDTH - start - total if rtl else start
    for text, face, color in parts:
        font = _font(face, size)
        draw.text((x, _HEIGHT - _MARGIN - 8), text, font=font, fill=color, anchor="ls")
        x += font.getlength(text)


# --- text ----------------------------------------------------------------------


@cache
def _font(face: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(_FONTS / face, size, layout_engine=ImageFont.Layout.BASIC)


@cache
def _face_for(char: str) -> str | None:
    """The first of our fonts that can draw the character."""
    for face in _FACES:
        font = _font(face, 40)
        if char.isspace() or bytes(font.getmask(char)) != bytes(font.getmask("\N{NULL}")):
            return face
    return None


def _printable(text: str) -> str:
    """The text without vowel points; empty if our fonts lack a letter (e.g. Japanese).

    The link's own title still names the film then: better than a row of empty boxes."""
    cleaned = clean_query(text)
    return cleaned if all(_face_for(c) for c in cleaned) else ""


def _runs(text: str) -> list[tuple[str, str]]:
    """Consecutive characters drawn with the same font."""
    runs: list[tuple[str, str]] = []
    for char in text:
        face = _face_for(char) or _FACES[0]
        if runs and (runs[-1][0] == face or char.isspace()):
            runs[-1] = (runs[-1][0], runs[-1][1] + char)
        else:
            runs.append((face, char))
    return runs


def _measure(text: str, size: int) -> float:
    return sum(_font(face, size).getlength(run) for face, run in _runs(text))


def _visual(text: str, hebrew: bool) -> str:
    """One line with its letters in the order they sit on the page, left to right."""
    return get_display(text, base_dir="R" if hebrew else "L")


def _draw_text(
    draw: ImageDraw.ImageDraw, at: tuple[float, float], visual: str, size: int, color: str
) -> None:
    x, top = at
    for face, run in _runs(visual):
        font = _font(face, size)
        draw.text((x, top + size * 0.86), run, font=font, fill=color, anchor="ls")
        x += font.getlength(run)


def _wrap(text: str, size: int, width: float) -> list[str]:
    lines: list[str] = []
    for word in text.split():
        joined = f"{lines[-1]} {word}" if lines else word
        if lines and _measure(joined, size) <= width:
            lines[-1] = joined
        else:
            lines.append(word)
    return lines


def _fit_title(text: str, width: float) -> tuple[list[str], int]:
    """The largest size at which the title fits in a few lines; else cut at the smallest."""
    lines: list[str] = []
    size = _TITLE_SIZES[0]
    for size in _TITLE_SIZES:
        lines = _wrap(text, size, width)
        if len(lines) <= _TITLE_LINES and all(_measure(x, size) <= width for x in lines):
            return lines, size
    kept, rest = lines[: _TITLE_LINES - 1], lines[_TITLE_LINES - 1 :]
    last = " ".join(rest)
    return [_shorten(x, size, width) for x in (*kept, last) if x], size


def _shorten(text: str, size: int, width: float) -> str:
    if _measure(text, size) <= width:
        return text
    while text and _measure(text + _ELLIPSIS, size) > width:
        text = text[:-1]
    return text.rstrip() + _ELLIPSIS
