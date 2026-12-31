"""Вход для всех сообщений: проверка владельца и разбор, что с чем делать."""
from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import sqlite3
import sys

from aiogram import BaseMiddleware, Dispatcher, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, ErrorEvent, Message, Update

from . import diary, goals, pictures, profile
from .core import MENU, App

log = logging.getLogger("aff.handlers")

HELP = """<b>Что умеет бот</b>

Каждое утро присылает аффирмации, цитату и практику дня. Вечером спрашивает, как прошёл день, и сохраняет мысли и эмоции.

<b>Можно просто написать</b>
«Нарисуй дом у моря»: картинка для карты желаний
«Цель: выучить испанский»: новая цель
Всё остальное сохранится в дневник.

<b>Куда уходят данные</b>
Цели и точка А: в ИИ-сервис для текстов, если это включено в настройках. Описание картинки: в сервис картинок, когда ты просишь нарисовать. Запись дневника отправляется, только если нажать под ней «Нарисовать» или «Сделать целью». Имя, фото и голосовые никуда не отправляются.

/start  меню
/cancel  прервать вопрос

Бот не заменяет врача или психолога. Если есть опасность для жизни, звони 112."""

# «Создай изображение ...», «нарисуй ...»: прямая просьба, подтверждать её не нужно.
DRAW = re.compile(
    r"^\s*(?:пожалуйста,?\s+)?(?:(?:нарисуй|намалюй)(?:\s+мне)?(?:\s+(?:картинку|изображение|картину|зображення))?|"
    r"(?:создай|сделай|сгенерируй|генерируй|створи|згенеруй|зроби)(?:\s+мне|\s+мені)?\s+"
    r"(?:картинку|изображение|картину|фото|зображення))(?![а-яёіїєґ])[\s:,.\-—]*(.*)$", re.I | re.S)
GOAL = re.compile(r"^\s*(?:моя\s+)?(?:цель|ціль)\s*:\s*(.+)$", re.I | re.S)

BOARD = re.compile(r"^\s*(?:(?:покажи|создай|сделай|открой|собери)(?:\s+мне)?\s+)?(?:мою\s+)?карт[ау]\s+желаний[\s.!]*$", re.I)

TEXT_FLOWS = {
    "goal_text": goals.on_goal_text, "goal_phrase": goals.on_goal_phrase, "goal_edit": goals.on_goal_edit,
    "step": goals.on_step, "draw_text": pictures.on_draw_text, "cell": pictures.on_cell,
    "diary": diary.on_entry, "week": diary.on_entry, "find": diary.on_find, "note_edit": diary.on_note_edit,
    "name": profile.on_name, "tz_time": profile.on_tz_time, "point": profile.on_point,
    "time": profile.on_time, "wipe": profile.on_wipe,
}
BUTTON_FLOWS = {
    "goal_phrase": goals.cb_goal_phrase, "goal_sphere": goals.cb_goal_sphere, "recite": goals.cb_recite,
    "step": goals.cb_step, "diary": diary.cb_diary_skip, "week": diary.cb_diary_skip,
    "hello": profile.cb_hello, "name": profile.cb_name, "tz": profile.cb_tz, "consent": profile.cb_consent,
    "point": profile.cb_point, "first_goal": profile.cb_first_goal,
}


async def cb_draw(app: App, cb: CallbackQuery, args: list[str]) -> None:
    await pictures.ask_prompt(app)


async def cb_recite_start(app: App, cb: CallbackQuery, args: list[str]) -> None:
    await goals.recite(app)


BUTTONS = {
    "goal": goals.cb_goal, "recite": cb_recite_start, "draw": cb_draw, "img": pictures.cb_img, "cell": pictures.cb_cell,
    "fill": pictures.cb_fill, "clear": pictures.cb_clear, "gal": pictures.cb_gallery, "drop": pictures.cb_drop,
    "boardfile": pictures.cb_boardfile, "retry": pictures.cb_retry, "diary": diary.cb_diary,
    "note": diary.cb_note, "mood": diary.cb_mood, "step": diary.cb_step_status, "week": diary.cb_week_list,
    "me": profile.cb_me, "set": profile.cb_set,
}


class OwnerOnly(BaseMiddleware):
    """Единственная дверь: дальше проходит только владелец в личном чате. Чужим ответа нет."""

    async def __call__(self, handler, event: Update, data):
        app: App = data["app"]
        obj = event.message or event.edited_message or event.callback_query
        user = getattr(obj, "from_user", None)
        message = obj.message if isinstance(obj, CallbackQuery) else obj
        chat = getattr(message, "chat", None)
        if not user or not chat or chat.type != "private":
            return None
        if app.owner is None:  # первый запуск: подсказываем номер, данных ещё нет
            if event.message and (event.message.text or "").startswith("/start"):
                await app.bot.send_message(
                    chat.id, f"Бот ещё не привязан к владельцу. Твой номер: <code>{user.id}</code>\n\n"
                    "Если это твой бот, впиши этот номер в переменную OWNER_ID на сервере и перезапусти его.")
            return None
        if user.id != app.owner or chat.id != app.owner:
            return None
        if await app.db.is_seen(event.update_id):
            return None
        try:
            return await handler(event, data)
        finally:
            # Если бота остановили на полпути, отметки нет, и после запуска он доделает начатое.
            if not isinstance(sys.exc_info()[1], asyncio.CancelledError):
                with contextlib.suppress(sqlite3.Error):
                    await app.db.mark_seen(event.update_id)


router = Router()


@router.message(CommandStart())
async def cmd_start(m: Message, app: App) -> None:
    await app.db.end_flow()
    await profile.start(app)


@router.message(Command("cancel"))
async def cmd_cancel(m: Message, app: App) -> None:
    await cancel(app)


@router.message(Command("help"))
async def cmd_help(m: Message, app: App) -> None:
    await app.say(HELP)


async def cancel(app: App) -> None:
    await app.db.end_flow()
    if await app.db.get("onboarded") != "1":
        await app.say("Продолжить знакомство можно в любой момент: /start")
        return
    await app.say("Хорошо, отменено.", menu=True)


async def menu(app: App, item: str) -> None:
    await app.db.end_flow()
    if item == MENU[0]:
        await app.bot.send_chat_action(app.owner, "typing")
        await app.send_morning(await app.day_of())
    elif item == MENU[1]:
        await goals.screen(app)
    elif item == MENU[2]:
        await pictures.screen(app)
    elif item == MENU[3]:
        await diary.screen(app)
    elif item == MENU[4]:
        await profile.about(app)
    else:
        await profile.settings(app)


@router.message(F.text)
async def on_text(m: Message, app: App) -> None:
    ready = await app.db.get("onboarded") == "1"
    if m.text in MENU:
        return await (menu(app, m.text) if ready else profile.start(app))
    flow = await app.db.flow(m.date)
    if await diary.heavy(app, m, flow):
        return
    draw, goal, show_board = DRAW.match(m.text), GOAL.match(m.text), BOARD.match(m.text)
    # Во время дневника прямые просьбы работают как обычно: он открыт до 4:00 утра.
    direct = ready and (draw or goal or show_board) and flow and flow.name in ("diary", "week")
    if flow and not direct and flow.name in TEXT_FLOWS and not (m.text.startswith("/") and len(m.text) < 30):
        return await TEXT_FLOWS[flow.name](app, m, flow)
    if m.text.startswith("/") and " " not in m.text and len(m.text) < 30:
        return await cmd_help(m, app)
    if (draw or goal or show_board) and not direct:
        await app.db.end_flow()
    if show_board:
        return await pictures.screen(app)
    if draw:
        text = draw.group(1).strip()
        return await (pictures.start_draw(app, text) if text else pictures.ask_prompt(app))
    if goal:
        return await goals.create(app, goal.group(1), m.message_id)
    if flow and flow.name in BUTTON_FLOWS:  # на экране вопрос с кнопками, но написан текст
        await app.save_diary(m, text=m.text, via=flow.name)
        await app.say("Сохранено в дневник. А на вопрос выше ответь кнопкой, когда захочешь.")
        return
    await diary.free_text(app, m)


@router.message(F.voice | F.audio | F.video_note)
async def on_voice(m: Message, app: App) -> None:
    await diary.on_voice(app, m, await app.db.flow(m.date))


@router.message(F.photo | F.document.mime_type.startswith("image/"))
async def on_photo(m: Message, app: App) -> None:
    await pictures.on_photo(app, m, await app.db.flow(m.date))


@router.message()
async def on_other(m: Message, app: App) -> None:
    if m.pinned_message or m.new_chat_title or m.message_auto_delete_timer_changed:
        return
    if m.caption:  # подпись к файлу сохраняем, чтобы слова не пропали
        await app.save_diary(m, text=m.caption)
        await app.say("Подпись сохранена в дневник. Сам файл бот хранить не умеет: подойдут текст, голосовое или фото.")
        return
    await app.say("Такое пока не сохраняется. Можно прислать текст, голосовое или фото.")


@router.edited_message()
async def on_edited(m: Message, app: App) -> None:
    await diary.on_edited(app, m)


@router.callback_query()
async def on_button(cb: CallbackQuery, app: App) -> None:
    try:
        await cb.answer()
    except TelegramAPIError:
        pass  # нажатие старше 15 минут: действие всё равно выполняем
    name, *args = (cb.data or "").split(":")
    if name == "f":
        flow = await app.flow()
        if not flow or not args or str(flow.id) != args[0]:
            await app.unbutton(cb)
            return await app.stale()
        if args[1] == "cancel":
            await app.unbutton(cb)
            return await cancel(app)
        if flow.name in BUTTON_FLOWS:
            return await BUTTON_FLOWS[flow.name](app, cb, flow, args[1:])
        return await app.stale()
    if name not in BUTTONS:
        return await app.stale()
    try:
        await BUTTONS[name](app, cb, args)
    except (IndexError, ValueError):
        await app.stale()


@router.errors()
async def on_error(event: ErrorEvent, app: App) -> bool:
    e = event.exception
    log.error("обработчик: %s", type(e).__name__, exc_info=e)
    m = event.update.message
    try:
        saved = m and await app.db.one(
            "SELECT 1 FROM diary WHERE tg_id=? UNION SELECT 1 FROM goals WHERE tg_id=?", m.message_id, m.message_id)
    except sqlite3.Error:
        saved = None
    text = ("Сохранено. Ответ задержался из-за сбоя связи, повторять не нужно." if saved else
            "Не получилось сохранить. Скопируй текст и пришли ещё раз." if isinstance(e, (sqlite3.Error, OSError))
            else "Что-то пошло не так. Попробуй ещё раз или нажми /start.")
    try:
        await app.say(text)
    except TelegramAPIError:
        pass
    return True


def dispatcher(app: App) -> Dispatcher:
    router._parent_router = None  # второй запуск в одном процессе (тесты) собирает диспетчер заново
    dp = Dispatcher()
    dp["app"] = app
    dp.update.outer_middleware(OwnerOnly())
    dp.include_router(router)
    return dp
