"""Дневник: записи, вечер, поиск, обзор недели."""
from __future__ import annotations

import logging
import secrets

from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, Message, ReactionTypeEmoji
from aiohttp import ClientError

from . import content
from .core import App, Flow, chunks, cut, esc, nice_day
from .daily import MOODS, STEPS, week_days, week_text
from .tone import crisis

log = logging.getLogger("aff.diary")
PAGE = 5
HEAVY = {"tired", "worry", "sad", "anger"}
HELP = ("Сохранено. Похоже, сейчас очень тяжело. С этим не нужно оставаться в одиночку.\n\n"
        "Позвони тому, кому доверяешь, прямо сейчас. Если есть опасность для жизни, звони 112, это экстренная "
        "служба. Бот может только сохранить слова, а живой человек может быть рядом.")


async def screen(app: App) -> None:
    await app.say("<b>Дневник</b>\n\nПисать можно в любой момент, просто сообщением в чат.",
                  [("Записать", "diary:write"), ("Последние записи", "diary:page:0")],
                  [("Найти", "diary:find"), ("Обзор недели", "diary:week")])


async def react(app: App, m: Message) -> None:
    """Тихое подтверждение, чтобы не перебивать."""
    try:
        await app.bot.set_message_reaction(app.owner, m.message_id, [ReactionTypeEmoji(emoji="✍")])
    except TelegramAPIError:
        await app.say("Сохранено.")


# --- свободное сообщение
async def heavy(app: App, m: Message, f: Flow | None) -> bool:
    """Слова о нежелании жить важнее любого вопроса, на который сейчас отвечает человек."""
    if not crisis(m.text) or (f and f.name == "find"):
        return False
    await app.save_diary(m, text=m.text)
    if f and f.name in ("diary", "week"):
        await app.db.end_flow()
    await app.say(HELP)
    return True


async def free_text(app: App, m: Message) -> None:
    rid, _ = await app.save_diary(m, text=m.text)
    await app.say("Сохранено в дневник.", [("Сделать целью", f"note:goal:{rid}"), ("Нарисовать", f"note:draw:{rid}")],
                  [("Удалить", f"note:del:{rid}")])


async def save_voice(app: App, m: Message, via: str) -> int:
    v = m.voice or m.audio or m.video_note
    rid, _ = await app.save_diary(m, "voice", m.caption or "", file_id=v.file_id, duration=v.duration, via=via)
    row = await app.db.one("SELECT path FROM diary WHERE id=?", rid)
    if not row["path"] and (v.file_size or 0) <= 20 * 1024 * 1024:
        ext = "mp4" if m.video_note else ("mp3" if m.audio else "ogg")
        try:  # запись уже в базе; файл нужен для выгрузки и на случай, если Telegram её удалит
            name = app.save_file(f"voice-{secrets.token_hex(8)}.{ext}", await app.download(v.file_id))
            await app.db.run("UPDATE diary SET path=? WHERE id=?", name, rid)
        except (TelegramAPIError, ClientError, OSError, TimeoutError) as e:
            log.warning("голосовое не скачано: %s", type(e).__name__)
    return rid


def length(sec: int | None) -> str:
    return f"{(sec or 0) // 60}:{(sec or 0) % 60:02d}"


async def on_voice(app: App, m: Message, f: Flow | None) -> None:
    rid = await save_voice(app, m, f.name if f else "free")
    if f and f.name in ("diary", "week"):
        return await after_entry(app, m, f)
    if f and f.name == "recite":
        from .goals import said_aloud
        return await said_aloud(app, f)
    if f:
        hint = ("Сюда подходит фото, пришли его." if f.name == "cell" and f.data["cell"] == "me" else
                "Здесь подойдёт фото или описание словами." if f.name == "cell" else
                "На вопрос выше ответь кнопкой." if f.name in ("goal_sphere", "tz", "consent", "hello", "first_goal")
                else "На вопрос выше нужен ответ текстом.")
        await app.say(f"Голосовое сохранено в дневник. {hint}")
        return
    await app.say(f"Голосовое на {length((m.voice or m.audio or m.video_note).duration)} сохранено в дневник.",
                  [("Послушать", f"note:play:{rid}"), ("Удалить", f"note:del:{rid}")])


# --- вечер и запись через меню
async def on_entry(app: App, m: Message, f: Flow) -> None:
    await app.save_diary(m, text=m.text, via=f.name)
    await after_entry(app, m, f)


async def after_entry(app: App, m: Message, f: Flow) -> None:
    if f.name == "week":
        await app.db.end_flow()
        await app.say("Сохранено. Хорошей недели.")
        return
    if f.data.get("asked"):  # второе и следующие сообщения того же вечера
        await react(app, m)
        return
    day = await app.day_of(m.date)
    mood = (await app.db.day(day))["mood"]
    if mood:  # чувство уже отмечено днём
        await app.db.set_flow(app.now(), "diary", {"day": day, "asked": True}, f.expires)
        if not await ask_step_status(app, day, mood):
            await react(app, m)
        return
    keys = list(MOODS)
    await app.ask("diary", "Сохранено. Какое чувство сегодня главное?",
                  *[[(MOODS[k], f"mood:{day}:{k}") for k in keys[i:i + 2]] for i in range(0, 8, 2)],
                  [("Пропустить", f"mood:{day}:-")],
                  data={"day": day, "asked": True}, expires=f.expires, cancel=False)


async def cb_diary_skip(app: App, cb: CallbackQuery, f: Flow, args: list[str]) -> None:
    await app.unbutton(cb)
    await app.db.end_flow()
    await app.say("Хорошо. Доброго вечера." if f.name == "diary" else "Хорошо.")


async def cb_mood(app: App, cb: CallbackQuery, args: list[str]) -> None:
    day, mood = args
    if mood in MOODS:
        await app.db.set_day(day, "mood", mood)
    await app.unbutton(cb)
    if not await ask_step_status(app, day, mood):
        await close_day(app, mood)


async def ask_step_status(app: App, day: str, mood: str) -> bool:
    d, hour = await app.db.day(day), (await app.local()).hour
    if not d["step"] or d["step_status"] or 4 <= hour < 18:  # днём спрашивать ещё рано
        return False
    await app.say(f"Шаг дня: «{esc(cut(d['step'], 500))}». Как с ним?",
                  [(STEPS[k], f"step:{day}:{k}:{mood}") for k in STEPS])
    return True


async def cb_step_status(app: App, cb: CallbackQuery, args: list[str]) -> None:
    day, status, mood = args
    if status in STEPS:
        await app.db.set_day(day, "step_status", status)
    await app.unbutton(cb)
    await close_day(app, mood)


async def close_day(app: App, mood: str) -> None:
    # Сценарий не закрываем: до 4:00 можно дописывать, бот тихо сохраняет.
    await app.say(content.say("heavy" if mood in HEAVY else "closings"))


# --- просмотр
def entry_text(e: dict) -> str:
    body = e["text"]
    if e["kind"] == "voice":
        body = f"[голосовая, {length(e['duration'])}] {body}".strip()
    return body


async def local_time(app: App, stamp: str) -> str:
    from datetime import datetime
    return (await app.local(datetime.fromisoformat(stamp))).strftime("%H:%M")


async def page(app: App, cb: CallbackQuery | None, n: int) -> None:
    total = (await app.db.one("SELECT COUNT(*) n FROM diary"))["n"]
    if not total:
        await app.say("Записей пока нет. Напиши что-нибудь, и это сохранится.")
        return
    pages = (total - 1) // PAGE + 1
    n = min(max(n, 0), pages - 1)
    rows = await app.db.all("SELECT * FROM diary ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?", PAGE, n * PAGE)
    await _list(app, cb, rows,
                ([("Раньше", f"diary:page:{n + 1}")] if n + 1 < pages else []) +
                ([("Позже", f"diary:page:{n - 1}")] if n else []))


async def _list(app: App, cb: CallbackQuery | None, rows: list[dict], nav: list) -> None:
    lines, last = [], None
    for i, e in enumerate(rows, 1):
        if e["day"] != last:
            last = e["day"]
            mood = (await app.db.day(last))["mood"]
            lines.append(f"<b>{nice_day(last)}</b>" + (f", {MOODS[mood].lower()}" if mood in MOODS else ""))
        lines.append(f"{i}. {await local_time(app, e['created_at'])}  {esc(cut(entry_text(e), 400))}")
    btn = [(str(i), f"note:open:{e['id']}") for i, e in enumerate(rows, 1)]
    text = "\n\n".join(lines)
    if cb:
        await app.show(cb, text, btn, nav)
    else:
        await app.say(text, btn, nav)


async def cb_week_list(app: App, cb: CallbackQuery, args: list[str]) -> None:
    days, n = week_days(args[0]), max(0, int(args[1]))
    rows = await app.db.all("SELECT * FROM diary WHERE day BETWEEN ? AND ? ORDER BY created_at, id", days[0], days[-1])
    part = rows[n * PAGE:(n + 1) * PAGE]
    if not part:
        return await app.stale()
    nav = ([("Раньше", f"week:{args[0]}:{n - 1}")] if n else []) + \
          ([("Позже", f"week:{args[0]}:{n + 1}")] if (n + 1) * PAGE < len(rows) else [])
    await _list(app, cb if n or _is_list(cb) else None, part, nav)


def _is_list(cb: CallbackQuery) -> bool:
    return bool(cb.message and (getattr(cb.message, "text", None) or "").split("\n\n", 2)[1:2]
                and cb.message.text.split("\n\n", 2)[1].startswith("1. "))


async def cb_diary(app: App, cb: CallbackQuery, args: list[str]) -> None:
    act = args[0]
    if act == "write":
        await app.ask("diary", "Пиши мысли и эмоции, можно несколькими сообщениями.",
                      data={"day": await app.day_of()})
    elif act == "page":
        # Первая страница приходит отдельным сообщением, листание меняет его на месте.
        await page(app, cb if _is_list(cb) else None, int(args[1]))
    elif act == "find":
        await app.ask("find", "Что найти? Напиши слово или его часть.")
    elif act == "week":
        day = await app.day_of()
        text, has = await week_text(app, day)
        await app.say(text, *([[("Перечитать неделю", f"week:{day}:0")]] if has else []))


async def cb_note(app: App, cb: CallbackQuery, args: list[str]) -> None:
    act = args[0]
    e = await app.db.one("SELECT * FROM diary WHERE id=?", int(args[1])) if args[1].isdigit() else None
    if not e:
        return await app.stale()
    rid = e["id"]
    if act == "open":
        head = f"<b>{nice_day(e['day'])}, {await local_time(app, e['created_at'])}</b>\n\n"
        text = entry_text(e)
        # Telegram принимает до 4096 знаков; длинную запись показываем частями.
        parts = chunks(text, 3500)
        rows = ([("Послушать", f"note:play:{rid}")] if e["kind"] == "voice" else [("Изменить", f"note:edit:{rid}")]) + \
            [("Удалить", f"note:del:{rid}")]
        for i, p in enumerate(parts):
            await app.say((head if i == 0 else "") + esc(p), *([rows] if i == len(parts) - 1 else []))
    elif act == "play":
        from aiogram.exceptions import TelegramBadRequest
        from aiogram.types import FSInputFile
        try:
            await app.bot.send_voice(app.owner, e["file_id"])
        except TelegramBadRequest:
            path = e["path"] and app.media / e["path"]
            if path and path.exists():
                await app.bot.send_document(app.owner, FSInputFile(path))
            else:
                await app.say("Файл этой записи не сохранился.")
    elif act == "goal":
        from .goals import create
        await app.unbutton(cb)
        await create(app, e["text"], e["tg_id"], diary_id=rid)
    elif act == "draw":
        if app.img.ready:
            await app.say(f"Для картинки текст этой записи уйдёт в сервис {app.img.where}. Отправить его как есть "
                          "или описать картинку отдельно?",
                          [("Отправить запись", f"note:draw2:{rid}"), ("Описать отдельно", "draw")],
                          [("Отмена", "drop")])
        else:
            from .pictures import start_draw
            await start_draw(app, e["text"])
    elif act == "draw2":
        from .pictures import start_draw
        await app.unbutton(cb)
        await start_draw(app, e["text"])
    elif act == "edit":
        await app.ask("note_edit", "Напиши запись заново.", data={"id": rid})
    elif act == "del":
        await app.say("Удалить запись навсегда?", [("Удалить", f"note:kill:{rid}"), ("Отмена", "drop")])
    elif act == "kill":
        await app.db.run("DELETE FROM diary WHERE id=?", rid)
        await app.db.run("DELETE FROM prompts")
        app.remove_file(e["path"])
        await app.show(cb, "Удалено из бота. Своё сообщение в чате Telegram можно удалить вручную. "
                       "Из ежедневных копий на сервере запись исчезнет через неделю.")


async def on_note_edit(app: App, m: Message, f: Flow) -> None:
    await app.db.end_flow()
    _, n = await app.db.run("UPDATE diary SET text=? WHERE id=?", m.text, f.data["id"])
    await (app.say("Запись изменена.") if n else app.stale())


async def on_edited(app: App, m: Message) -> None:
    """Правка своего сообщения в чате меняет и запись."""
    text = m.text or m.caption or ""
    e = await app.db.one("SELECT id, goal_id FROM diary WHERE tg_id=?", m.message_id)
    if e:
        await app.db.run("UPDATE diary SET text=? WHERE id=?", text, e["id"])
        await react(app, m)
    if (e and e["goal_id"]) or await app.db.one("SELECT 1 FROM goals WHERE tg_id=?", m.message_id):
        await app.say("Чтобы изменить цель, открой её карточку в разделе «Цели».")
    elif not e:
        await app.say("Правка в чате меняет только записи дневника. Ответы точки А правятся в разделе «Обо мне».")


# --- поиск
def norm(s: str) -> str:
    return s.casefold().replace("ё", "е")


async def on_find(app: App, m: Message, f: Flow) -> None:
    await app.db.end_flow()
    q = norm(" ".join(m.text.split()))
    if len(q) > 60:  # так не ищут: скорее всего, это уже новая мысль
        return await free_text(app, m)
    if len(q) < 2:
        await app.ask("find", "Нужно хотя бы две буквы. Напиши ещё раз.")
        return
    hits = []  # поиск внутри SQLite не понимает кириллицу в разном регистре, поэтому сравниваем здесь
    for e in await app.db.all("SELECT * FROM diary ORDER BY created_at DESC, id DESC"):
        if q in norm(" ".join(e["text"].split())):
            hits.append((nice_day(e["day"]), e["text"], f"note:open:{e['id']}"))
    for g in await app.db.all("SELECT * FROM goals ORDER BY id DESC"):
        if any(q in norm(" ".join((g[k] or "").split())) for k in ("text", "phrase", "plan")):
            hits.append(("Цель", g["text"], f"goal:open:{g['id']}"))
    import json
    for p in await app.db.all("SELECT * FROM point_a ORDER BY id DESC"):
        for a in json.loads(p["answers"]).values():
            if a and q in norm(" ".join(a.split())):
                hits.append(("Точка А", a, f"me:ver:{p['id']}"))
    for i in await app.db.all("SELECT id, prompt FROM images ORDER BY id DESC"):
        if q in norm(" ".join(i["prompt"].split())):
            hits.append(("Картинка", i["prompt"], f"img:show:{i['id']}"))
    if not hits:
        await app.ask("find", "Ничего не нашлось. Попробуй часть слова, например «дом» вместо «домик». "
                      "В голосовых поиск не ищет.")
        return
    shown = hits[:8]
    lines = [f"Нашлось: {len(hits)}" + (f", показаны последние {len(shown)}" if len(hits) > len(shown) else "")]
    for i, (where, text, _) in enumerate(shown, 1):
        flat = " ".join(text.split())
        at = max(0, norm(flat).find(q) - 40)
        lines.append(f"{i}. <b>{where}</b>  {'…' if at else ''}{esc(cut(flat[at:], 200))}")
    lines.append("В голосовых поиск не ищет.")
    btn = [(str(i), d) for i, (_, _, d) in enumerate(shown, 1)]
    await app.say("\n\n".join(lines), btn[:4], btn[4:], [("Искать ещё", "diary:find")])
