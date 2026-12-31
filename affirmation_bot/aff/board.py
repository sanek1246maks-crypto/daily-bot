"""Карта желаний: одна картинка 3x3. Подписи рисует программа, поэтому в них нет ошибок."""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

FONTS = Path(__file__).resolve().parent.parent / "fonts"

# Порядок клеток: слева направо, сверху вниз.
CELLS = ("money", "work", "love", "home", "me", "family", "growth", "health", "travel")
NAMES = {
    "money": "Деньги", "work": "Дело", "love": "Любовь", "home": "Дом", "me": "Я",
    "family": "Семья и друзья", "growth": "Развитие", "health": "Здоровье", "travel": "Путешествия",
}
EMPTY = {
    "money": "#2F6B5A", "work": "#34568B", "love": "#A8475C", "home": "#A65E3A", "me": "#C99A2E",
    "family": "#7A4E8A", "growth": "#3F7D4E", "health": "#2E7D86", "travel": "#4A62A8",
}
BACK, INK = "#17213A", "#FFFFFF"
CELL, CAP, GAP, EDGE, TOP = 512, 60, 20, 48, 132
SIZE = (EDGE * 2 + CELL * 3 + GAP * 2, TOP + (CELL + CAP) * 3 + GAP * 2 + EDGE)

MAX_PIXELS = 50_000_000  # больше не открываем: такой файл распаковывается в гигабайты


class BadImage(Exception):
    pass


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


def normalize(raw: bytes, side: int = 2048) -> bytes:
    """Проверяет картинку, поворачивает по EXIF, уменьшает и убирает метаданные (в том числе место съёмки)."""
    try:
        with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as im:
            if im.size[0] * im.size[1] > MAX_PIXELS:
                raise BadImage("too big")
            im.draft("RGB", (side, side))  # JPEG сразу читается уменьшенным и не занимает память
            im.load()
            im = ImageOps.exif_transpose(im).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError,
            Image.DecompressionBombError) as e:
        raise BadImage(type(e).__name__) from None
    if max(im.size) / max(1, min(im.size)) > 10 or min(im.size) < 32:
        raise BadImage("size")
    im.thumbnail((side, side), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=90)
    return out.getvalue()


def _centered(d: ImageDraw.ImageDraw, box: tuple[int, int, int, int], text: str, font_name: str, size: int) -> None:
    x0, y0, x1, y1 = box
    font = _font(font_name, size)
    while d.textlength(text, font=font) > (x1 - x0) * 0.9 and size > 14:
        size -= 2
        font = _font(font_name, size)
    d.text(((x0 + x1) / 2, (y0 + y1) / 2), text, font=font, fill=INK, anchor="mm")


def render(paths: dict[str, Path], title: str = "Карта желаний") -> bytes:
    """paths: клетка -> файл. Пропавший или битый файл показывается как пустая клетка."""
    im = Image.new("RGB", SIZE, BACK)
    d = ImageDraw.Draw(im)
    _centered(d, (EDGE, 24, SIZE[0] - EDGE, TOP - 8), title, "Rubik_600SemiBold.ttf", 64)
    for i, cell in enumerate(CELLS):
        x = EDGE + (i % 3) * (CELL + GAP)
        y = TOP + (i // 3) * (CELL + CAP + GAP)
        tile = None
        if cell in paths:
            try:
                with Image.open(paths[cell]) as src:
                    tile = ImageOps.fit(src.convert("RGB"), (CELL, CELL), Image.Resampling.LANCZOS)
            except (OSError, ValueError):
                tile = None
        if tile:
            im.paste(tile, (x, y))
            _centered(d, (x, y + CELL, x + CELL, y + CELL + CAP), NAMES[cell], "Rubik_500Medium.ttf", 34)
        else:
            d.rectangle((x, y, x + CELL - 1, y + CELL + CAP - 1), fill=EMPTY[cell])
            _centered(d, (x, y, x + CELL, y + CELL + CAP), NAMES[cell], "Rubik_600SemiBold.ttf",
                      150 if cell == "me" else 54)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=88)
    return out.getvalue()
