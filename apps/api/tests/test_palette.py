from app.services.palette import extract_palette
from tests.conftest import make_image

RED, BLUE, NEAR_RED = (200, 30, 30), (20, 40, 200), (205, 32, 28)


def _rgb(hex_color: str) -> tuple[int, int, int]:
    return tuple(int(hex_color[i : i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]


def _close(a: tuple[int, int, int], b: tuple[int, int, int], tolerance: int = 12) -> bool:
    return all(abs(x - y) <= tolerance for x, y in zip(a, b, strict=True))


def test_dominant_color_comes_first() -> None:
    # Two red stripes and one blue: red dominates.
    palette = extract_palette(make_image([RED, RED, BLUE]))
    assert _close(_rgb(palette[0]), RED)
    assert any(_close(_rgb(c), BLUE) for c in palette)


def test_near_duplicate_colors_collapse() -> None:
    palette = extract_palette(make_image([RED, NEAR_RED, BLUE]))
    assert len(palette) == 2


def test_hex_format() -> None:
    for color in extract_palette(make_image([RED, BLUE])):
        assert len(color) == 7 and color.startswith("#")
        int(color[1:], 16)
