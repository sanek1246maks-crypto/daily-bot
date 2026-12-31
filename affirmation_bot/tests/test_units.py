import json
import re
from pathlib import Path

import pytest

from aff import content
from aff.config import ConfigError, load
from aff.core import cut, parse_time
from aff.handlers import DRAW
from aff.tone import crisis, problem


@pytest.mark.parametrize("text", ["Я уверен в себе", "Я сегодня готова", "Я всё сделала", "Я не боялся", "Ты справилась",
                                  "Вселенная мне поможет", "Деньги притягиваются", "Я достоин любви"])
def test_bad_phrases(text):
    assert problem(text)


@pytest.mark.parametrize("text", ["Я выбираю спокойствие", "У меня получается", "Во мне есть сила",
                                  "Я делаю своё дело с любовью", "Мои дела идут в моём темпе"])
def test_good_phrases(text):
    assert not problem(text)


def test_library_is_clean():
    for a in content.AFFIRMATIONS:
        assert not problem(a["text"]), a
        assert len(a["text"]) <= 110
    for q in content.QUOTES:
        assert q["author"] and q["source"]
    assert len(content.AFFIRMATIONS) >= 90 and len(content.QUOTES) >= 40 and len(content.PRACTICES) >= 30
    raw = "".join(p.read_text(encoding="utf-8") for p in content.ROOT.glob("*.json"))
    assert not re.search(r"[<>—]", raw)
    json.loads((Path(content.ROOT) / "style.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("text,want", [
    ("Создай изображение дома у моря", "дома у моря"), ("нарисуй мне картинку: горы", "горы"),
    ("Сгенерируй картинку лес", "лес"), ("Нарисуй", ""), ("намалюй мені будинок", None),
    ("Нарисовала сегодня картину", None), ("Создай мне настроение", None), ("Нарисуйте дом", None), ("Нарисовать картину было мечтой", None)])
def test_draw_requests(text, want):
    m = DRAW.match(text)
    if text.startswith("намалюй"):
        assert m and "будинок" in m.group(1)
    else:
        assert (m.group(1).strip() if m else None) == want


def test_crisis():
    assert crisis("Не хочу жить") and crisis("думаю о суициде")
    assert not crisis("Хочу жить у моря") and not crisis("режу салат себе")


def test_time_and_cut():
    assert str(parse_time("7.30")) == "07:30:00" and str(parse_time("9")) == "09:00:00"
    assert parse_time("25:00") is None and parse_time("abc") is None and parse_time("²:00") is None
    assert cut("а  б", 5) == "а б" and len(cut("слово " * 50, 20)) <= 20


def test_config():
    for env in ({}, {"BOT_TOKEN": "x"}, {"BOT_TOKEN": "1:a", "OWNER_ID": "@me"},
                {"BOT_TOKEN": "1:a", "TIMEZONE": "Мордор"}):
        with pytest.raises(ConfigError):
            load(env)
    c = load({"BOT_TOKEN": " 1:a \n", "OWNER_ID": "5", "RAILWAY_ENVIRONMENT": "production"})
    assert c.bot_token == "1:a" and c.disk_warning
    c = load({"BOT_TOKEN": "1:a", "RAILWAY_ENVIRONMENT": "p", "RAILWAY_VOLUME_MOUNT_PATH": "/data"})
    assert str(c.data_dir) == "/data" and not c.disk_warning


def test_log_hides_secrets_and_messages():
    import logging

    from aff.config import Redact
    r = logging.LogRecord("x", 40, "", 0, "url /bot%s/getMe Content: {'text': 'личное'}", ("1:abc",), None)
    Redact(["1:abc"]).filter(r)
    assert "1:abc" not in r.getMessage() and "личное" not in r.getMessage()
