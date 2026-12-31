"""Общее состояние бота и помощники для экранов."""
from __future__ import annotations

import asyncio
import json
import logging
import shutil
from datetime import date, datetime, time, timedelta, timezone
from html import escape as esc
from pathlib import Path
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import (BufferedInputFile, CallbackQuery, FSInputFile, InlineKeyboardButton,
                           InlineKeyboardMarkup, InputMediaPhoto, KeyboardButton, Message,
                           ReplyKeyboardMarkup)

from . import board, content
from .ai import AIError, TextAI
from .config import Config
from .db import DB, Flow, iso
from .images import ImageAI

log = logging.getLogger("aff")

MENU = ("Настрой на день", "Цели", "Карта желаний", "Дневник", "Обо мне", "Настройки")
MENU_KB = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text=a), KeyboardButton(text=b)] for a, b in zip(MENU[::2], MENU[1::2])],
    resize_keyboard=True, is_persistent=True)

DAY_ENDS = 4  # запись в 1:30 ночи относится к прошедшему дню
MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа",
          "сентября", "октября", "ноября", "декабря")
MAX_ACTIVE = 5


def kb(*rows) -> InlineKeyboardMarkup:
    """Строки из пар (подпись, данные)."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in rows if row])


def nice_day(day: str | date) -> str:
    d = date.fromisoformat(day) if isinstance(day, str) else day
    return f"{d.day} {MONTHS[d.month - 1]}"


def size(text: str) -> int:
    """Длина так, как её считает Telegram: эмодзи занимает две единицы."""
    return len(text.encode("utf-16-le")) // 2


def chunks(text: str, n: int) -> list[str]:
    out, part, used = [], [], 0
    for ch in text:
        w = 2 if ord(ch) > 0xFFFF else 1
        if used + w > n:
            out.append("".join(part))
            part, used = [], 0
        part.append(ch)
        used += w
    return out + ["".join(part)]


def cut(text: str, n: int) -> str:
    text = " ".join(text.split())
    return text if size(text) <= n else chunks(text, n - 1)[0].rstrip() + "…"


def parse_time(text: str) -> time | None:
    t = text.strip().replace(".", ":").replace("-", ":").replace(" ", ":")
    h, _, m = t.partition(":")
    if not (t.isascii() and h.isdigit() and len(h) <= 2 and (m == "" or (m.isdigit() and len(m) == 2))):
        return None
    h, m = int(h), int(m or 0)
    return time(h, m) if h < 24 and m < 60 else None


class App:
    def __init__(self, cfg: Config, bot: Bot, clock=None):
        self.cfg, self.bot = cfg, bot
        self.db = DB(cfg.data_dir / "affirmation.db")
        self.ai, self.img = TextAI(cfg), ImageAI(cfg)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.media = cfg.data_dir / "media"
        self.backups = cfg.data_dir / "backups"
        self.tasks: set[asyncio.Task] = set()
        self.morning_lock = asyncio.Lock()
        self.start_scheduler = lambda: None

    @property
    def owner(self) -> int:
        return self.cfg.owner_id

    async def open(self) -> None:
        self.media.mkdir(parents=True, exist_ok=True)
        self.cfg.data_dir.chmod(0o700)
        self.drop_exports()  # архив мог остаться, если бота остановили во время выгрузки
        await self.db.open()

    def drop_exports(self) -> None:
        for p in self.cfg.data_dir.glob("export-*"):
            shutil.rmtree(p, ignore_errors=True)

    async def stop_tasks(self) -> None:
        tasks = list(self.tasks)
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def close(self) -> None:
        await self.stop_tasks()
        await self.ai.close()
        await self.db.close()

    def spawn(self, coro) -> asyncio.Task:
        t = asyncio.create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self._done)
        return t

    def _done(self, t: asyncio.Task) -> None:
        self.tasks.discard(t)
        if not t.cancelled() and t.exception():
            log.error("фоновая задача: %s", type(t.exception()).__name__, exc_info=t.exception())

    # --- время
    def now(self) -> datetime:
        return self.clock()

    async def tz(self) -> ZoneInfo:
        return ZoneInfo(await self.db.get("tz", self.cfg.timezone))

    async def local(self, at: datetime | None = None) -> datetime:
        return (at or self.now()).astimezone(await self.tz())

    async def today(self) -> str:
        """Календарная дата владельца: по ней считаются лимиты."""
        return (await self.local()).date().isoformat()

    async def day_of(self, at: datetime | None = None) -> str:
        # Сдвиг по настенным часам, чтобы перевод времени не менял границу дня.
        wall = (await self.local(at)).replace(tzinfo=None)
        return (wall - timedelta(hours=DAY_ENDS)).date().isoformat()

    async def day_end(self) -> datetime:
        """Момент, когда закончится текущий день (ближайшие 4:00)."""
        d = date.fromisoformat(await self.day_of()) + timedelta(days=1)
        return datetime.combine(d, time(DAY_ENDS), await self.tz()).astimezone(timezone.utc)

    # --- сценарии
    async def flow(self) -> Flow | None:
        return await self.db.flow(self.now())

    async def ask(self, name: str, text: str, *rows, data: dict | None = None,
                  expires: datetime | None = None, cancel: bool = True) -> Message:
        """Задаёт вопрос. Кнопки с данными вида «:имя» привязываются к этому вопросу."""
        fid = await self.db.set_flow(self.now(), name, data, expires)
        rows = [[(t, f"f:{fid}{d}" if d.startswith(":") else d) for t, d in row] for row in rows if row]
        if cancel:
            rows.append([("Отмена", f"f:{fid}:cancel")])
        try:
            return await self.say(text, *rows)
        except BaseException:
            await self.db.run("DELETE FROM flow WHERE id=?", fid)  # вопрос не дошёл, ответа на него не будет
            raise

    # --- отправка
    async def say(self, text: str, *rows, menu: bool = False) -> Message:
        markup = MENU_KB if menu else (kb(*rows) if rows else None)
        return await self.bot.send_message(self.owner, text, reply_markup=markup)

    async def photo(self, data: bytes | Path, caption: str = "", *rows, name: str = "image.jpg") -> Message:
        f = BufferedInputFile(data, name) if isinstance(data, bytes) else FSInputFile(data)
        return await self.bot.send_photo(self.owner, f, caption=caption or None,
                                         reply_markup=kb(*rows) if rows else None)

    async def show(self, cb: CallbackQuery, text: str, *rows) -> None:
        """Меняет экран на месте, а если нельзя (картинка, старое сообщение), присылает новый."""
        if isinstance(cb.message, Message) and cb.message.text:
            try:
                await cb.message.edit_text(text, reply_markup=kb(*rows) if rows else None)
                return
            except TelegramBadRequest as e:
                if "not modified" in str(e):
                    return
        await self.say(text, *rows)

    async def show_photo(self, cb: CallbackQuery | None, path: Path, caption: str, *rows) -> None:
        if cb and isinstance(cb.message, Message) and cb.message.photo:
            try:
                await cb.message.edit_media(InputMediaPhoto(media=FSInputFile(path), caption=caption),
                                            reply_markup=kb(*rows))
                return
            except TelegramBadRequest as e:
                if "not modified" in str(e):
                    return
        await self.photo(path, caption, *rows)

    async def unbutton(self, cb: CallbackQuery) -> None:
        """Убирает кнопки под использованным вопросом."""
        if isinstance(cb.message, Message):
            try:
                await cb.message.edit_reply_markup(reply_markup=None)
            except TelegramAPIError:
                pass

    async def stale(self) -> None:
        if await self.db.get("onboarded") != "1":  # меню ещё не работает: повторяем вопрос знакомства
            from .profile import start
            return await start(self)
        await self.say("Эта кнопка устарела. Вот меню.", menu=True)

    # --- файлы
    async def download(self, file_id: str) -> bytes:
        buf = await self.bot.download(file_id, timeout=60)
        return buf.read()

    def save_file(self, name: str, data: bytes) -> str:
        path = self.media / name
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)
        return name

    def remove_file(self, name: str | None) -> None:
        if name:
            (self.media / name).unlink(missing_ok=True)

    # --- карта
    async def board_paths(self) -> dict[str, Path]:
        rows = await self.db.all("SELECT b.cell, i.path FROM board b JOIN images i ON i.id=b.image_id")
        return {r["cell"]: self.media / r["path"] for r in rows if (self.media / r["path"]).exists()}

    async def board_image(self) -> bytes:
        return await asyncio.to_thread(board.render, await self.board_paths())

    # --- утренний набор: один на дату
    async def ai_allowed(self) -> bool:
        if not self.ai.ready or await self.db.get("ai_texts", "0") != "1":
            return False
        return await self.db.used("text", await self.today()) < self.cfg.texts_per_day

    async def ai_call(self, call, patient: bool = False):
        """Запрос к текстовой модели. Каждая попытка считается в дневной лимит.

        patient: можно подождать и повторить, человек сейчас не ждёт ответа.
        """
        for last in ((False, True) if patient else (True,)):
            await self.db.count("text", await self.today())
            try:
                return await call()
            except AIError as e:
                if last or not e.temporary or not await self.ai_allowed():
                    raise
                await asyncio.sleep(1)

    async def morning_set(self, day: str, patient: bool = False) -> dict:
        async with self.morning_lock:
            saved = (await self.db.day(day))["morning"]
            if saved:
                return json.loads(saved)
            goals = await self.db.all("SELECT text, phrase, sphere FROM goals WHERE status='active' ORDER BY id")
            phrases: list[str] = []
            if goals and await self.ai_allowed():
                pa = await self.db.one("SELECT answers FROM point_a ORDER BY id DESC LIMIT 1")
                recent = [r["text"] for r in await self.db.all(
                    "SELECT text FROM used_content WHERE kind='ai' ORDER BY day DESC, rowid DESC LIMIT 15")]
                try:
                    phrases = await self.ai_call(lambda: self.ai.affirmations(
                        [g["text"] for g in goals],
                        [a for a in json.loads(pa["answers"]).values() if a] if pa else [], recent), patient)
                    for p in phrases:
                        await content.mark(self.db, "ai", p, day)
                except AIError:
                    pass
            if len(phrases) < 3:
                spheres = {g["sphere"] for g in goals if g["sphere"]} | {"any"}
                phrases += [a["text"] for a in await content.pick(
                    self.db, "affirmation", content.AFFIRMATIONS, day, 3 - len(phrases), spheres)]
            quote = (await content.pick(self.db, "quote", content.QUOTES, day))[0]
            practice = (await content.pick(self.db, "practice", content.PRACTICES, day))[0]
            result = {"hello": content.say("greetings"), "phrases": phrases,
                      "quote": quote, "practice": practice}
            await self.db.set_day(day, "morning", json.dumps(result, ensure_ascii=False))
            return result

    async def send_morning(self, day: str, late: bool = False) -> None:
        s = await self.morning_set(day)
        q, p = s["quote"], s["practice"]
        hello = "Сегодня чуть позже. " + s["hello"] if late else s["hello"]
        text = (f"<b>{esc(hello)}</b>\n\n" + "\n\n".join(esc(t) for t in s["phrases"]) +
                f"\n\n<i>«{esc(q['text'].strip('«»'))}»</i>\n{esc(q['author'])}, {esc(q['source'])}"
                f"\n\n<b>{esc(p['by'])}.</b> {esc(p['text'])}")
        active = await self.db.one("SELECT COUNT(*) n FROM goals WHERE status='active'")
        rows = [[("Проговорить цели", "recite")]] if active["n"] else [[("Записать цель", "goal:new")]]
        # Каждый день показываем одну клетку карты по кругу.
        cells = {c: p for c, p in (await self.board_paths()).items() if c != "me"}
        if cells and size(text) < 1000:
            order = [c for c in board.CELLS if c in cells]
            cell = order[date.fromisoformat(day).toordinal() % len(order)]
            try:
                await self.photo(cells[cell], text, *rows)
                return
            except TelegramBadRequest:
                pass  # картинка не прошла, но настрой важнее
        await self.say(text, *rows)

    # --- планировщик пользуется этим же
    async def save_diary(self, m: Message, kind: str = "text", text: str = "", **extra) -> tuple[int, str]:
        day = await self.day_of(m.date)
        old = await self.db.one("SELECT id, day FROM diary WHERE tg_id=? AND kind=? AND text=? AND created_at=?",
                                m.message_id, kind, text, iso(m.date))
        if old:  # Telegram прислал то же сообщение ещё раз после перезапуска
            return old["id"], old["day"]
        # У нового бота номера сообщений начинаются заново: старая запись остаётся, но теряет свой номер.
        await self.db.run("UPDATE diary SET tg_id=NULL WHERE tg_id=?", m.message_id)
        rid, _ = await self.db.run(
            "INSERT INTO diary(tg_id,day,created_at,kind,text,file_id,duration,via) VALUES(?,?,?,?,?,?,?,?)",
            m.message_id, day, iso(m.date), kind, text,
            extra.get("file_id"), extra.get("duration"), extra.get("via", "free"))
        return rid, day
