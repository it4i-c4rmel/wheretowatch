"""The preview card shown when a title's link is shared."""

from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageChops

from app.services import card
from tests.conftest import FakeTmdb, make_image

RED = make_image([(200, 30, 30)])


def draw(title: str = "Inception", original: str = "", poster: bytes | None = RED, **kw):
    data = card.render_card(title, original, 2010, poster, rtl=kw.get("rtl", False))
    image = Image.open(BytesIO(data))
    assert (image.format, image.size) == ("JPEG", (1200, 630))
    return data, image.convert("RGB")


def is_red(image: Image.Image, x: int) -> bool:
    r, g, b = image.getpixel((x, 315))
    return r > 150 and g < 80 and b < 80


def ink(image: Image.Image, box: tuple[int, int, int, int]) -> bool:
    """Whether the area has bright text on it."""
    return image.crop(box).convert("L").getextrema()[1] > 200


def test_the_poster_sits_on_the_reading_side() -> None:
    _, english = draw()
    _, hebrew = draw("התחלה", rtl=True)
    assert is_red(english, 200) and not is_red(english, 1000)
    assert is_red(hebrew, 1000) and not is_red(hebrew, 200)


def test_a_card_without_a_poster_still_names_the_title() -> None:
    for poster in (None, b"not an image"):
        _, image = draw(poster=poster)
        assert ink(image, (60, 100, 600, 450))


def test_small_enough_for_whatsapp() -> None:
    noise = BytesIO()
    Image.effect_noise((500, 750), 90).convert("RGB").save(noise, "PNG")  # the worst poster
    data, _ = draw("A very long title " * 6, "Another one " * 9, noise.getvalue())
    assert len(data) < 300_000


@pytest.mark.parametrize(
    ("text", "seen"),
    [
        ("התחלה", "הלחתה"),
        ("רוקי 4", "4 יקור"),
        ("Monsters, Inc.", "Monsters, Inc."),  # also on a Hebrew card: the dot stays last
        ("ספיידרמן (2002)", "(2002) ןמרדייפס"),
    ],
)
def test_letters_are_placed_in_reading_order(text: str, seen: str) -> None:
    assert card._visual(text, card.contains_hebrew(text)) == seen


def test_each_script_uses_a_font_that_has_it() -> None:
    assert [run for _, run in card._runs("Rocky רוקי")] == ["Rocky ", "רוקי"]
    assert card._face_for("ō") and card._face_for("é") and card._face_for("₪") is not None


def test_text_our_fonts_lack_is_left_out_rather_than_drawn_as_boxes() -> None:
    assert card._printable("千と千尋の神隠し") == ""
    assert card._printable("שָׁלוֹם") == "שלום"  # vowel points dropped
    _, with_original = draw("Spirited Away", "千と千尋の神隠し")
    _, without = draw("Spirited Away", "")
    assert ImageChops.difference(with_original, without).getbbox() is None


def test_long_titles_shrink_then_get_cut() -> None:
    short, big = card._fit_title("Up", 600)
    assert (short, big) == (["Up"], card._TITLE_SIZES[0])
    lines, size = card._fit_title("Supercalifragilistic " * 12, 600)
    assert size == card._TITLE_SIZES[-1] and len(lines) == 3 and lines[-1].endswith("…")
    assert all(card._measure(x, size) <= 600 for x in lines)


# --- GET /v1/titles/{type}/{id}/card.jpg -----------------------------------------


@pytest.fixture
def inception(fake_tmdb: FakeTmdb) -> FakeTmdb:
    for lang in ("en-US", "he-IL"):
        fake_tmdb.add_fixture("/3/movie/27205", f"movie_27205_{lang}.json", when={"language": lang})
    return fake_tmdb


def test_card_endpoint(client: TestClient, inception: FakeTmdb) -> None:
    inception.add("/t/p/w500/inception.jpg", content=RED)
    english = client.get("/v1/titles/movie/27205/card.jpg")
    hebrew = client.get("/v1/titles/movie/27205/card.jpg", params={"lang": "he"})

    assert english.headers["content-type"] == "image/jpeg"
    assert "max-age" in english.headers["Cache-Control"]
    assert is_red(Image.open(BytesIO(english.content)), 200)
    assert is_red(Image.open(BytesIO(hebrew.content)), 1000)


def test_a_card_missing_its_poster_is_not_kept(client: TestClient, inception: FakeTmdb) -> None:
    response = client.get("/v1/titles/movie/27205/card.jpg")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"


def test_card_for_an_unknown_title_or_language(client: TestClient) -> None:
    assert client.get("/v1/titles/movie/9/card.jpg").status_code == 404
    assert client.get("/v1/titles/movie/9/card.jpg", params={"lang": "fr"}).status_code == 422
