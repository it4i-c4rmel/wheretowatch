"""Draw the app icons and favicon into apps/web/public (run after changing the logo):

    uv run python scripts/render_icons.py

A cream "W" in the site's display font with the headline's gold dot, on the site's ink.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

API = Path(__file__).resolve().parent.parent
PUBLIC = API.parent / "web" / "public"
FONT = API / "app" / "assets" / "fonts" / "fraunces-latin-500-normal.woff"
INK, INK_TOP, FG, ACCENT = "#0b0b0f", "#24212a", "#f2efe9", "#e9c46a"
CANVAS = 2048  # drawn large, then shrunk: smooth edges at every size


def draw(mark: float, corner: float = 0.0) -> Image.Image:
    """The icon with its mark `mark` of the width wide; `corner` rounds the background."""
    shade = Image.linear_gradient("L").resize((CANVAS, CANVAS))
    icon = Image.composite(
        Image.new("RGB", shade.size, INK), Image.new("RGB", shade.size, INK_TOP), shade
    ).convert("RGBA")
    pen = ImageDraw.Draw(icon)

    # Letter + gap + dot, scaled together to the wanted width and centered.
    font = ImageFont.truetype(FONT, 1000)
    left, top, right, bottom = font.getbbox("W")
    dot, gap = 150, 10
    scale = mark * CANVAS / (right - left + gap + dot)
    font = ImageFont.truetype(FONT, round(1000 * scale))
    left, top, right, bottom = font.getbbox("W")
    dot, gap = dot * scale, gap * scale
    x = (CANVAS - (right - left + gap + dot)) / 2
    y = (CANVAS - (bottom - top)) / 2
    pen.text((x - left, y - top), "W", font=font, fill=FG)
    dot_x, dot_y = x + right - left + gap, y + bottom - top - dot
    pen.ellipse((dot_x, dot_y, dot_x + dot, dot_y + dot), fill=ACCENT)

    if corner:
        mask = Image.new("L", icon.size)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, *icon.size), corner * CANVAS, fill=255)
        icon.putalpha(mask)
    return icon


def save(icon: Image.Image, name: str, size: int) -> None:
    small = icon.resize((size, size), Image.Resampling.LANCZOS)
    small.save(PUBLIC / "icons" / name, optimize=True)


def main() -> None:
    (PUBLIC / "icons").mkdir(parents=True, exist_ok=True)
    rounded = draw(0.72, corner=0.22)
    save(rounded, "icon-192.png", 192)
    save(rounded, "icon-512.png", 512)
    # Android crops this one to its own shape: the mark stays in the middle 80%.
    save(draw(0.56), "maskable-512.png", 512)
    # iPhones round the corners themselves and need an opaque square.
    save(draw(0.68).convert("RGB"), "apple-touch-icon.png", 180)
    draw(0.86, corner=0.2).save(PUBLIC / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])


if __name__ == "__main__":
    main()
