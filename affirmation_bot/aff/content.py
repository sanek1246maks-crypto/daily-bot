"""Встроенная библиотека фраз: работает без интернета и без ИИ."""
from __future__ import annotations

import json
import random
from pathlib import Path

from .db import DB

ROOT = Path(__file__).resolve().parent.parent / "content"


def _load(name: str):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


AFFIRMATIONS: list[dict] = _load("affirmations.json")
QUOTES: list[dict] = _load("quotes.json")
PRACTICES: list[dict] = _load("practices.json")
STYLE: dict[str, list[str]] = _load("style.json")


async def pick(db: DB, kind: str, items: list[dict], day: str, n: int = 1,
               spheres: set[str] | None = None) -> list[dict]:
    """Берёт те, что ещё не показывались, а когда они кончились, самые давние.

    spheres: из одинаково свежих сначала идут фразы про эти сферы.
    """
    used = {r["text"]: r["day"] for r in await db.all("SELECT text, day FROM used_content WHERE kind=?", kind)}
    order = sorted(items, key=lambda x: (
        used.get(x["text"], ""), bool(spheres) and x["sphere"] not in spheres, random.random()))[:n]
    for x in order:
        await mark(db, kind, x["text"], day)
    return order


async def mark(db: DB, kind: str, text: str, day: str) -> None:
    await db.run("INSERT INTO used_content VALUES(?,?,?) "
                 "ON CONFLICT(kind,text) DO UPDATE SET day=excluded.day", kind, text, day)


def say(kind: str) -> str:
    return random.choice(STYLE[kind])
