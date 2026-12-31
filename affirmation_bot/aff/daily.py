"""Расписание: утро, вечер, обзор недели, ежедневная копия базы.

Что уже отправлено, записано в базе, поэтому перезапуск не даёт ни пропусков, ни повторов.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone

from aiogram.exceptions import TelegramForbiddenError

from . import content
from .core import App, parse_time
from .db import iso

log = logging.getLogger("aff.daily")

DEFAULTS = {"morning": "09:00", "evening": "21:00", "weekly": "18:00"}
CATCH_UP = timedelta(hours=3)
PREPARE = timedelta(minutes=15)
WAIT_FLOW = timedelta(minutes=30)
MOODS = {"joy": "Радость", "calm": "Спокойствие", "thanks": "Благодарность", "interest": "Интерес",
         "tired": "Усталость", "worry": "Тревога", "sad": "Грусть", "anger": "Злость"}
STEPS = {"yes": "Получилось", "part": "Частично", "no": "Не сегодня"}


async def due_at(app: App, kind: str, day: date) -> datetime | None:
    """Когда событие должно случиться в этот день, в UTC. None, если выключено."""
    raw = await app.db.get(kind, DEFAULTS[kind])
    t = parse_time(raw) if raw != "off" else None
    if t is None or (kind == "weekly" and day.weekday() != 6):
        return None
    return datetime.combine(day, t, await app.tz()).astimezone(timezone.utc)


async def skip_passed(app: App, kinds=tuple(DEFAULTS)) -> None:
    """После знакомства или смены времени: то, что сегодня уже прошло, не досылаем."""
    now = app.now()
    today = (await app.local()).date()
    for kind in kinds:
        for day in (today - timedelta(days=1), today):
            due = await due_at(app, kind, day)
            if due and due <= now:
                await app.db.run("INSERT OR IGNORE INTO sent VALUES(?,?,?,?)", kind, day.isoformat(),
                                 "skipped", iso(now))


class Scheduler:
    def __init__(self, app: App):
        self.app = app
        self.retry: dict[str, datetime] = {}
        self.beat = app.now()

    async def loop(self, period: float = 20) -> None:
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.error("расписание: %s", type(e).__name__, exc_info=e)
            await asyncio.sleep(period)

    async def tick(self) -> None:
        app, now = self.app, self.app.now()
        if now >= self.beat:
            await app.db.set("alive", iso(now))
            self.beat = now + timedelta(minutes=5)
        await self.safe_backup(now)
        if await app.db.get("onboarded") != "1":
            return
        today = (await app.local()).date()
        for kind in DEFAULTS:
            for day in (today - timedelta(days=1), today):
                due = await due_at(app, kind, day)
                if due:
                    await self.one(kind, day.isoformat(), due, now)

    async def one(self, kind: str, day: str, due: datetime, now: datetime) -> None:
        app, late = self.app, now - due
        if late < timedelta(0) and not (kind == "morning" and late >= -PREPARE):
            return
        if late > CATCH_UP or self.retry.get(kind, now) > now:
            return
        if await app.db.one("SELECT 1 FROM sent WHERE kind=? AND day=?", kind, day):
            return
        if kind == "morning":
            await app.morning_set(day, patient=True)  # заранее, чтобы в 9:00 не ждать модель
            if late < timedelta(0):
                return
        flow = await app.flow()
        if flow and late < WAIT_FLOW and now - flow.touched < WAIT_FLOW:
            return  # человек сейчас отвечает на другой вопрос
        status = "sent"
        if kind == "evening" and await self.already_wrote(day):
            status = "skipped"
        # Сначала занимаем место: даже двойной запуск не отправит второе сообщение.
        _, took = await app.db.run("INSERT OR IGNORE INTO sent VALUES(?,?,?,?)", kind, day, status, iso(now))
        if not took or status == "skipped":
            return
        try:
            await getattr(self, kind)(day, late > timedelta(minutes=5))
        except TelegramForbiddenError:
            log.warning("%s: бот остановлен в Telegram", kind)
        except Exception as e:
            await app.db.run("DELETE FROM sent WHERE kind=? AND day=?", kind, day)
            self.retry[kind] = now + timedelta(minutes=1)
            log.warning("%s: не отправлено, повтор через минуту: %s", kind, type(e).__name__)

    async def already_wrote(self, day: str) -> bool:
        tz = await self.app.tz()
        six = datetime.combine(date.fromisoformat(day), parse_time("18:00"), tz)
        return bool(await self.app.db.one(
            "SELECT 1 FROM diary WHERE day=? AND via='diary' AND created_at>=?", day, iso(six)))

    async def morning(self, day: str, late: bool) -> None:
        await self.app.send_morning(day, late)

    async def evening(self, day: str, late: bool) -> None:
        await ask_evening(self.app, day)

    async def weekly(self, day: str, late: bool) -> None:
        await send_week(self.app, day)

    async def safe_backup(self, now: datetime) -> None:
        """Сбой копии (например, кончилось место) не должен мешать утренним сообщениям."""
        if self.retry.get("backup", now) > now:
            return
        try:
            await self.backup()
        except Exception as e:
            self.retry["backup"] = now + timedelta(hours=1)
            log.error("копия базы не сделана: %s", type(e).__name__, exc_info=e)

    async def backup(self) -> None:
        app = self.app
        name = f"affirmation-{app.now().date().isoformat()}.db"
        if (app.backups / name).exists():
            return
        await app.db.backup(app.backups / name)
        for old in sorted(app.backups.glob("affirmation-*.db"))[:-7]:
            old.unlink(missing_ok=True)


async def ask_evening(app: App, day: str) -> None:
    await app.ask("diary", content.say("evening"),
                  [("Не сегодня", ":skip")], data={"day": day}, expires=await app.day_end(), cancel=False)


async def send_week(app: App, day: str) -> None:
    text, any_entries = await week_text(app, day)
    rows = [[("Перечитать неделю", f"week:{day}:0")]] if any_entries else []
    if any_entries:
        text += "\n\nЧто возьмём в следующую неделю?"
    else:
        text += "\n\nХочешь написать пару слов сейчас?"
    await app.ask("week", text, *rows, [("Не сейчас", ":skip")], data={"day": day}, cancel=False)


def week_days(day: str) -> list[str]:
    end = date.fromisoformat(day)
    return [(end - timedelta(days=i)).isoformat() for i in range(6, -1, -1)]


def times(n: int, one: str, few: str, many: str) -> str:
    if n % 10 == 1 and n % 100 != 11:
        return f"{n} {one}"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return f"{n} {few}"
    return f"{n} {many}"


async def week_text(app: App, day: str) -> tuple[str, bool]:
    """Итоги недели считаются здесь, на сервере: в ИИ ничего не уходит."""
    days = week_days(day)
    entries = await app.db.all("SELECT day FROM diary WHERE day BETWEEN ? AND ?", days[0], days[-1])
    marks = await app.db.all("SELECT * FROM days WHERE day BETWEEN ? AND ?", days[0], days[-1])
    if not entries:
        return "На этой неделе записей не было. Так бывает.", False
    n = len({e["day"] for e in entries})
    lines = ["<b>Твоя неделя</b>", "",
             f"Записи в дневнике: {times(n, 'день', 'дня', 'дней')} из 7"]
    moods: dict[str, int] = {}
    for m in marks:
        if m["mood"]:
            moods[m["mood"]] = moods.get(m["mood"], 0) + 1
    if moods:
        lines.append("Чувства: " + ", ".join(
            f"{MOODS[k].lower()} {v}" for k, v in sorted(moods.items(), key=lambda x: -x[1]) if k in MOODS))
    steps = [m["step_status"] for m in marks if m["step"]]
    if steps:
        lines.append("Шаги дня: " + ", ".join(
            f"{STEPS[k].lower()} {steps.count(k)}" for k in STEPS if steps.count(k)) if any(steps)
            else f"Шаги дня: записано {len(steps)}")
    recited = sum(1 for m in marks if m["recited"])
    lines.append(f"Цели вслух: {times(recited, 'день', 'дня', 'дней')}")
    return "\n".join(lines), True
