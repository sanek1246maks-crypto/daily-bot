import asyncio
import contextlib
import os
import signal
import sys
from pathlib import Path

import pytest_asyncio

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parent.parent)]

import main  # noqa: E402
from fake import OWNER, TOKEN, Fake, User  # noqa: E402

from aff.config import load  # noqa: E402


class World:
    """Бот целиком: настоящий запуск main.run против поддельных серверов."""

    def __init__(self, fake: Fake, data: Path):
        self.f, self.u, self.data, self.task = fake, User(fake), data, None
        self.env: dict[str, str] = {}

    def config(self):
        u = self.f.url
        return load({"BOT_TOKEN": TOKEN, "OWNER_ID": str(OWNER), "DATA_DIR": str(self.data), "TELEGRAM_API": u,
                     "ANTHROPIC_API": u, "GEMINI_API": u, "ANTHROPIC_API_KEY": "sk-test", "GEMINI_API_KEY": "g-test",
                     **self.env})

    async def start(self):
        polls = self.f.polls
        self.task = asyncio.create_task(main.run(self.config(), self.f.clock, period=0.02))
        self.f.bot_task = self.task
        await self.wait(lambda: self.f.polls > polls or self.task.done())  # до опроса SIGTERM убил бы сам тест
        await self.beat()
        assert not self.task.done(), self.task

    async def stop(self):
        if self.task:
            assert not self.task.done()
            os.kill(os.getpid(), signal.SIGTERM)  # так же бота останавливает хостинг
            await asyncio.wait_for(self.task, 5)
            self.task = self.f.bot_task = None

    async def restart(self):
        await self.stop()
        await self.start()

    async def setup(self, ai: bool = True):
        """Быстро пройти знакомство."""
        u = self.u
        await u.text("/start")
        await u.press("Начать")
        await u.press("Пропустить")
        await u.press("Да, верно")
        await u.press("Можно" if ai else "Нет, без ИИ")
        await u.press("Закончить")
        await u.press("Позже")

    def sql(self, q: str, *a):
        import sqlite3
        with contextlib.closing(sqlite3.connect(self.data / "affirmation.db")) as c:
            return c.execute(q, a).fetchall()

    async def wait(self, cond, timeout=10):
        end = asyncio.get_running_loop().time() + timeout
        while not cond():
            assert asyncio.get_running_loop().time() < end, "не дождались"
            await asyncio.sleep(0.01)

    async def beat(self, n=8):
        """Дать планировщику сработать несколько раз."""
        await asyncio.sleep(0.03 * n)


@pytest_asyncio.fixture
async def w(tmp_path):
    f = Fake()
    await f.start()
    world = World(f, tmp_path / "data")
    await world.start()
    yield world
    await world.stop()
    await f.stop()
    bad = [c for m, c in f.calls if m.startswith("BAD") and "not modified" not in c["error"]
           and not c.get("expected")]
    assert not bad, bad
