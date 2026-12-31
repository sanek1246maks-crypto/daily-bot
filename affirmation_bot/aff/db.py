"""SQLite: всё, что помнит бот, лежит в одном файле на постоянном диске."""
from __future__ import annotations

import asyncio
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS flow(
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, data TEXT NOT NULL,
  touched TEXT NOT NULL, expires TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS point_a(
  id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, answers TEXT NOT NULL DEFAULT '{}');
CREATE TABLE IF NOT EXISTS goals(
  id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, tg_id INTEGER,
  text TEXT NOT NULL, phrase TEXT NOT NULL, plan TEXT, sphere TEXT,
  status TEXT NOT NULL DEFAULT 'active', image_id INTEGER, done_at TEXT);
CREATE TABLE IF NOT EXISTS images(
  id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, tg_id INTEGER UNIQUE,
  source TEXT NOT NULL, prompt TEXT NOT NULL DEFAULT '', path TEXT NOT NULL,
  sphere TEXT, goal_id INTEGER);
CREATE TABLE IF NOT EXISTS board(cell TEXT PRIMARY KEY, image_id INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS diary(
  id INTEGER PRIMARY KEY AUTOINCREMENT, tg_id INTEGER UNIQUE, day TEXT NOT NULL,
  created_at TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'text', text TEXT NOT NULL DEFAULT '',
  file_id TEXT, path TEXT, duration INTEGER, goal_id INTEGER, via TEXT NOT NULL DEFAULT 'free');
CREATE TABLE IF NOT EXISTS days(
  day TEXT PRIMARY KEY, mood TEXT, step TEXT, step_status TEXT,
  recited INTEGER NOT NULL DEFAULT 0, morning TEXT);
CREATE TABLE IF NOT EXISTS sent(
  kind TEXT NOT NULL, day TEXT NOT NULL, status TEXT NOT NULL, at TEXT NOT NULL,
  PRIMARY KEY(kind, day));
CREATE TABLE IF NOT EXISTS usage(
  day TEXT NOT NULL, kind TEXT NOT NULL, n INTEGER NOT NULL, PRIMARY KEY(day, kind));
CREATE TABLE IF NOT EXISTS used_content(
  kind TEXT NOT NULL, text TEXT NOT NULL, day TEXT NOT NULL, PRIMARY KEY(kind, text));
CREATE TABLE IF NOT EXISTS drawing(
  id INTEGER PRIMARY KEY CHECK(id = 1), created_at TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS prompts(id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS seen(id INTEGER PRIMARY KEY AUTOINCREMENT, update_id INTEGER UNIQUE NOT NULL);
CREATE INDEX IF NOT EXISTS diary_day ON diary(day);
"""
TABLES = ("settings", "flow", "point_a", "goals", "images", "board", "diary", "days",
          "sent", "used_content", "drawing", "prompts", "seen")  # usage остаётся: там только счётчики трат


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Flow:
    id: int
    name: str
    data: dict
    touched: datetime
    expires: datetime


class DB:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.c: aiosqlite.Connection | None = None
        self.lock = asyncio.Lock()  # одно соединение: чужая ошибка не должна откатить нашу запись

    async def open(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.c = await aiosqlite.connect(self.path)
        self.c.row_factory = sqlite3.Row
        for p in ("journal_mode=WAL", "synchronous=FULL", "secure_delete=ON", "busy_timeout=5000"):
            await self.c.execute(f"PRAGMA {p}")
        await self.c.executescript(SCHEMA)
        async with self.c.execute("PRAGMA table_info(diary)") as cur:
            if "via" not in {r["name"] for r in await cur.fetchall()}:  # база от самой первой сборки
                await self.c.execute("ALTER TABLE diary ADD COLUMN via TEXT NOT NULL DEFAULT 'free'")
        await self.c.commit()

    async def close(self) -> None:
        if self.c:
            await self.c.close()
            self.c = None

    # --- общие запросы
    async def all(self, sql: str, *a) -> list[dict]:
        # Чтение тоже под замком: VACUUM не работает, пока открыт другой запрос.
        async with self.lock, self.c.execute(sql, a) as cur:
            return [dict(r) for r in await cur.fetchall()]

    async def one(self, sql: str, *a) -> dict | None:
        rows = await self.all(sql, *a)
        return rows[0] if rows else None

    async def run(self, sql: str, *a) -> tuple[int, int]:
        """Выполняет запись и сразу сохраняет. Возвращает (id новой строки, число изменённых)."""
        async with self.lock:
            try:
                cur = await self.c.execute(sql, a)
                res = (cur.lastrowid or 0, cur.rowcount)
                await cur.close()
                await self.c.commit()
                return res
            except BaseException:
                await self.c.rollback()
                raise

    # --- настройки
    async def get(self, key: str, default: str = "") -> str:
        r = await self.one("SELECT value FROM settings WHERE key=?", key)
        return r["value"] if r else default

    async def set(self, key: str, value: str) -> None:
        await self.run("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                       key, value)

    # --- текущий сценарий, переживает перезапуск
    async def flow(self, now: datetime) -> Flow | None:
        r = await self.one("SELECT * FROM flow ORDER BY id DESC LIMIT 1")
        if not r:
            return None
        f = Flow(r["id"], r["name"], json.loads(r["data"]),
                 datetime.fromisoformat(r["touched"]), datetime.fromisoformat(r["expires"]))
        return f if f.expires > now else None

    async def set_flow(self, now: datetime, name: str, data: dict | None = None,
                       expires: datetime | None = None) -> int:
        # AUTOINCREMENT: номер всегда новый, поэтому кнопки прошлых шагов перестают действовать.
        new, _ = await self.run("INSERT INTO flow(name,data,touched,expires) VALUES(?,?,?,?)", name,
                                json.dumps(data or {}, ensure_ascii=False), iso(now),
                                iso(expires or now + timedelta(minutes=30)))
        await self.run("DELETE FROM flow WHERE id<?", new)
        return new

    async def end_flow(self) -> None:
        await self.run("DELETE FROM flow")

    # --- дни
    async def day(self, day: str) -> dict:
        return await self.one("SELECT * FROM days WHERE day=?", day) or {
            "day": day, "mood": None, "step": None, "step_status": None, "recited": 0, "morning": None}

    async def set_day(self, day: str, field: str, value) -> None:
        assert field in ("mood", "step", "step_status", "recited", "morning")
        await self.run(f"INSERT INTO days(day,{field}) VALUES(?,?) "
                       f"ON CONFLICT(day) DO UPDATE SET {field}=excluded.{field}", day, value)

    # --- обработанные обновления: после обрыва Telegram присылает их ещё раз
    async def is_seen(self, update_id: int) -> bool:
        return bool(await self.one("SELECT 1 FROM seen WHERE update_id=?", update_id))

    async def mark_seen(self, update_id: int) -> None:
        rid, _ = await self.run("INSERT OR IGNORE INTO seen(update_id) VALUES(?)", update_id)
        await self.run("DELETE FROM seen WHERE id<?", rid - 300)

    # --- лимиты
    async def used(self, kind: str, prefix: str) -> int:
        r = await self.one("SELECT COALESCE(SUM(n),0) n FROM usage WHERE kind=? AND substr(day,1,?)=?",
                           kind, len(prefix), prefix)
        return r["n"]

    async def count(self, kind: str, day: str) -> None:
        await self.run("INSERT INTO usage VALUES(?,?,1) ON CONFLICT(day,kind) DO UPDATE SET n=n+1", day, kind)

    # --- копии и полное удаление
    async def backup(self, target: Path) -> None:
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(".tmp")
        tmp.unlink(missing_ok=True)
        async with self.lock:
            await self.c.execute("VACUUM INTO ?", (str(tmp),))
        tmp.replace(target)

    async def wipe(self) -> None:
        async with self.lock:
            try:
                for t in TABLES:
                    await self.c.execute(f"DELETE FROM {t}")
                await self.c.commit()
            except BaseException:
                await self.c.rollback()
                raise
            await self.c.execute("VACUUM")
            async with self.c.execute("PRAGMA wal_checkpoint(TRUNCATE)") as cur:
                await cur.fetchall()
