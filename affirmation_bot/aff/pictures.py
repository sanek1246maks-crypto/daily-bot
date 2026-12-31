"""Картинки и карта желаний."""
from __future__ import annotations

import asyncio
import json
import logging
import secrets

from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import CallbackQuery, Message

from . import board
from .core import App, Flow, cut, esc
from .db import iso
from .images import ImageAccess, ImageBlocked, ImageError

log = logging.getLogger("aff.pictures")
MAX_PROMPT = 500
TRIES = 2  # неудачные попытки тоже могут стоить денег, поэтому их не больше двух лимитов


# --- рисование
async def left_today(app: App) -> int:
    now, day, month = await app.today(), app.cfg.images_per_day, app.cfg.images_per_month
    return max(0, min(day - await app.db.used("image", now), month - await app.db.used("image", now[:7]),
                      day * TRIES - await app.db.used("image_try", now),
                      month * TRIES - await app.db.used("image_try", now[:7])))


async def start_draw(app: App, prompt: str, sphere: str | None = None, goal_id: int | None = None) -> bool:
    """Начинает рисовать. False, если не вышло: причина уже объяснена."""
    prompt = " ".join(prompt.split())
    if not app.img.ready:
        await app.say("Рисование пока не подключено: на сервере нет ключа сервиса картинок. "
                      "Можно прислать своё фото и поставить его на карту.")
        return False
    if len(prompt) > MAX_PROMPT:
        await app.ask("draw_text", f"Для картинки нужно до {MAX_PROMPT} знаков. Опиши одной-двумя фразами, "
                      "что должно быть видно.", data={"sphere": sphere, "goal_id": goal_id})
        return False
    if not await left_today(app):
        m = (await app.today())[:7]
        month = (await app.db.used("image", m) >= app.cfg.images_per_month
                 or await app.db.used("image_try", m) >= app.cfg.images_per_month * TRIES)
        await app.say("Лимит картинок на {} исчерпан, это защита от лишних трат. {}".format(
            "этот месяц" if month else "сегодня",
            "Лимит меняется в настройках сервера." if month else "Завтра можно рисовать снова."))
        return False
    job = json.dumps({"prompt": prompt, "sphere": sphere, "goal_id": goal_id}, ensure_ascii=False)
    # Одна строка в таблице: второе нажатие не запустит вторую платную картинку.
    _, took = await app.db.run("INSERT OR IGNORE INTO drawing VALUES(1,?,?)", iso(app.now()), job)
    if not took:
        await app.say("Одна картинка уже рисуется. Дождись её, пожалуйста.")
        return False
    try:
        await app.say("Рисую. Обычно это занимает до минуты.")
    except BaseException:
        await app.db.run("DELETE FROM drawing")
        raise
    app.spawn(_draw(app, prompt, sphere, goal_id))
    return True


async def _draw(app: App, prompt: str, sphere: str | None, goal_id: int | None) -> None:
    pid = await save_prompt(app, prompt, sphere, goal_id)
    fail, sorry = None, ("Картинка не получилась: сервис не отвечает. Описание сохранено.",
                         [("Попробовать ещё раз", f"retry:{pid}:same"), ("Изменить описание", f"retry:{pid}:edit")])
    try:
        await app.db.count("image_try", await app.today())
        raw = await app.img.draw(prompt)
        await app.db.count("image", await app.today())  # картинка уже оплачена
        data = await asyncio.to_thread(board.normalize, raw)
        name = app.save_file(f"ai-{secrets.token_hex(8)}.jpg", data)
        iid, _ = await app.db.run(
            "INSERT INTO images(created_at,source,prompt,path,sphere,goal_id) VALUES(?,?,?,?,?,?)",
            iso(app.now()), "ai", prompt, name, sphere, goal_id)
        if goal_id:
            await app.db.run("UPDATE goals SET image_id=? WHERE id=?", iid, goal_id)
    except ImageBlocked:
        fail = ("Сервис не берётся рисовать такое описание. Попробуй сказать иначе.",
                [("Изменить описание", f"retry:{pid}:edit")])
    except ImageAccess:
        fail = ("Картинки сейчас недоступны: проблема с ключом или балансом сервиса. Описание сохранено, "
                "остальное работает.", [("Попробовать ещё раз", f"retry:{pid}:same")])
    except (ImageError, board.BadImage):
        fail = sorry
    except Exception as e:  # например, кончилось место на диске: рисование не должно остаться занятым
        log.error("картинка: %s", type(e).__name__, exc_info=e)
        fail = ("Картинка не сохранилась: ошибка на сервере. Описание сохранено.", sorry[1])
    if fail:
        await app.db.run("DELETE FROM drawing")
        await app.say(fail[0], fail[1])
        return
    await app.db.run("DELETE FROM drawing")
    await app.db.run("DELETE FROM prompts WHERE data=(SELECT data FROM prompts WHERE id=?)", pid)  # и прежние попытки
    rows = ([("На карту", f"img:put:{iid}"), ("Ещё вариант", f"img:again:{iid}")],
            [("Изменить описание", f"img:edit:{iid}"), ("Удалить", f"img:del:{iid}")])
    left = await left_today(app)
    for pause in (0.5, 3, 10, None):  # картинка уже оплачена: пробуем доставить несколько раз
        try:
            await app.photo(data, f"Готово. Осталось картинок на сегодня: {left}", *rows)
            return
        except TelegramAPIError as e:
            log.warning("картинка не отправлена: %s", type(e).__name__)
            if pause is None or isinstance(e, TelegramBadRequest):
                break
            await asyncio.sleep(pause)
    await app.say("Картинка готова, но Telegram её не принял. Она лежит во «Всех картинках» в разделе "
                  "«Карта желаний».", *rows)


async def save_prompt(app: App, prompt: str, sphere: str | None, goal_id: int | None) -> int:
    pid, _ = await app.db.run("INSERT INTO prompts(data) VALUES(?)", json.dumps(
        {"prompt": prompt, "sphere": sphere, "goal_id": goal_id}, ensure_ascii=False))
    await app.db.run("DELETE FROM prompts WHERE id<?", pid - 30)
    return pid


async def resume_drawing(app: App) -> None:
    """После перезапуска: сообщаем о прерванной картинке, сами второй раз не платим."""
    job = await app.db.one("SELECT data FROM drawing")
    if job:
        pid = await save_prompt(app, **json.loads(job["data"]))
        await app.db.run("DELETE FROM drawing")
        await app.say("Бот перезапускался, картинка не дорисована.", [("Попробовать ещё раз", f"retry:{pid}:same")])


async def cb_retry(app: App, cb: CallbackQuery, args: list[str]) -> None:
    row = await app.db.one("SELECT data FROM prompts WHERE id=?", int(args[0]))
    if not row:
        return await app.stale()
    p = json.loads(row["data"])
    if args[1] == "same":
        if await start_draw(app, p["prompt"], p["sphere"], p["goal_id"]):
            await app.unbutton(cb)
    else:
        await ask_prompt(app, p["prompt"], p["sphere"], p["goal_id"])


async def ask_prompt(app: App, old: str = "", sphere: str | None = None, goal_id: int | None = None) -> None:
    text = "Опиши, что должно быть на картинке, одной-двумя фразами."
    if old:
        text += f"\n\nСейчас так: <code>{esc(old)}</code>"
    await app.ask("draw_text", text, data={"sphere": sphere, "goal_id": goal_id})


async def on_draw_text(app: App, m: Message, f: Flow) -> None:
    await app.db.end_flow()
    await start_draw(app, m.text, f.data.get("sphere"), f.data.get("goal_id"))


# --- свои фото
async def save_photo(app: App, m: Message, sphere: str | None = None) -> int | None:
    old = await app.db.one("SELECT id FROM images WHERE tg_id=? AND created_at=? AND prompt=?",
                           m.message_id, iso(m.date), m.caption or "")
    if old:
        return old["id"]
    src = m.photo[-1] if m.photo else m.document
    if (src.file_size or 0) > 20 * 1024 * 1024:
        await app.say("Это фото больше 20 МБ, Telegram не даёт боту его скачать. Пришли поменьше.")
        return None
    try:
        data = await asyncio.to_thread(board.normalize, await app.download(src.file_id))
    except board.BadImage:
        await app.say("Не получилось открыть это как фото. Подойдёт картинка JPG или PNG, до 50 мегапикселей.")
        return None
    name = app.save_file(f"my-{secrets.token_hex(8)}.jpg", data)
    await app.db.run("UPDATE images SET tg_id=NULL WHERE tg_id=?", m.message_id)
    iid, _ = await app.db.run(
        "INSERT INTO images(created_at,tg_id,source,prompt,path,sphere) VALUES(?,?,?,?,?,?)",
        iso(m.date), m.message_id, "photo", m.caption or "", name, sphere)
    return iid


async def on_photo(app: App, m: Message, f: Flow | None) -> None:
    cell = f.data["cell"] if f and f.name == "cell" else None
    iid = await save_photo(app, m)
    if not iid:
        return
    if cell:
        await app.db.end_flow()
        await put(app, iid, cell)
    else:
        note = "Фото сохранено."
        if m.caption and f and f.name in ("diary", "week"):  # вечером подпись это тоже запись о дне
            await app.save_diary(m, text=m.caption, via=f.name)
            note = "Фото сохранено, а подпись есть и в дневнике."
        await app.say(note, [("На карту", f"img:put:{iid}"), ("Удалить", f"img:del:{iid}")])


# --- карта
async def screen(app: App, note: str = "") -> None:
    paths = await app.board_paths()
    n = len([c for c in paths if c != "me"])
    text = note or (f"Карта желаний, заполнено {n} из 8." if paths else
                    "Это твоя карта желаний. Нажми на клетку, чтобы добавить картинку. "
                    "Начать можно с одной-двух важных сфер.")
    btn = [(board.NAMES[c] if c in paths else f"+ {board.NAMES[c]}", f"cell:{c}") for c in board.CELLS]
    await app.photo(await app.board_image(), text, *[btn[i:i + 3] for i in (0, 3, 6)],
                    [("Все картинки", "gal:0"), ("Скачать файлом", "boardfile")], name="karta.jpg")


async def cb_boardfile(app: App, cb: CallbackQuery, args: list[str]) -> None:
    from aiogram.types import BufferedInputFile
    await app.bot.send_document(app.owner, BufferedInputFile(await app.board_image(), "karta-zhelaniy.jpg"))


async def cb_cell(app: App, cb: CallbackQuery, args: list[str]) -> None:
    cell = args[0]
    if cell not in board.CELLS:
        return await app.stale()
    row = await app.db.one("SELECT i.* FROM board b JOIN images i ON i.id=b.image_id WHERE b.cell=?", cell)
    if row and (app.media / row["path"]).exists():
        await app.photo(app.media / row["path"], board.NAMES[cell],
                        [("Заменить", f"fill:{cell}"), ("Убрать с карты", f"clear:{cell}:{row['id']}")])
    else:
        await ask_cell(app, cell)


async def ask_cell(app: App, cell: str) -> None:
    text = ("Пришли своё фото, оно встанет в центр карты. В сервис картинок оно не отправляется."
            if cell == "me" else
            f"{board.NAMES[cell]}. Опиши, что нарисовать, или пришли своё фото." if app.img.ready else
            f"{board.NAMES[cell]}. Рисование пока не подключено, поэтому пришли своё фото, и оно встанет на карту.")
    await app.ask("cell", text, data={"cell": cell})


async def on_cell(app: App, m: Message, f: Flow) -> None:
    if f.data["cell"] == "me":
        await app.say("В центр карты подходит только фото. Пришли его или нажми «Отмена».")
        return
    if not app.img.ready:
        return await ask_cell(app, f.data["cell"])
    await app.db.end_flow()
    await start_draw(app, m.text, f.data["cell"])


async def cb_fill(app: App, cb: CallbackQuery, args: list[str]) -> None:
    await (ask_cell(app, args[0]) if args[0] in board.CELLS else app.stale())


async def cb_clear(app: App, cb: CallbackQuery, args: list[str]) -> None:
    _, n = await app.db.run("DELETE FROM board WHERE cell=? AND image_id=?", args[0], int(args[1]))
    await app.unbutton(cb)
    if not n:  # кнопка осталась под прежней картинкой, в клетке уже другая
        return await app.stale()
    await screen(app, "Убрано с карты. Картинка осталась во «Всех картинках».")


async def put(app: App, iid: int, cell: str) -> None:
    await app.db.run("DELETE FROM board WHERE image_id=?", iid)  # картинка стоит только в одной клетке
    await app.db.run("INSERT INTO board VALUES(?,?) ON CONFLICT(cell) DO UPDATE SET image_id=excluded.image_id",
                     cell, iid)
    await screen(app)


async def cb_img(app: App, cb: CallbackQuery, args: list[str]) -> None:
    act = args[0]
    row = await app.db.one("SELECT * FROM images WHERE id=?", int(args[1])) if args[1].isdigit() else None
    if not row:
        return await app.stale()
    iid = row["id"]
    if act == "put":
        goal = row["goal_id"] and await app.db.one("SELECT sphere FROM goals WHERE id=?", row["goal_id"])
        sphere = goal["sphere"] if goal else row["sphere"]
        if sphere:
            return await place(app, cb, iid, sphere)
        cells = [c for c in board.CELLS if c != "me" or row["source"] == "photo"]
        btn = [(board.NAMES[c], f"img:cell:{iid}:{c}") for c in cells]
        await app.say("В какую клетку поставить?", *[btn[i:i + 3] for i in range(0, len(btn), 3)])
    elif act == "cell" and args[2] in board.CELLS:
        await place(app, cb, iid, args[2])
    elif act == "force" and args[2] in board.CELLS:
        await app.unbutton(cb)
        await put(app, iid, args[2])
    elif act == "show":
        path = app.media / row["path"]
        if path.exists():
            await app.photo(path, esc(cut(row["prompt"], 500)),
                            [("На карту", f"img:put:{iid}"), ("Удалить", f"img:del:{iid}")])
        else:
            await app.say("Файл не найден на сервере.")
    elif act == "again":
        await start_draw(app, row["prompt"], row["sphere"], row["goal_id"])
    elif act == "edit":
        await ask_prompt(app, row["prompt"], row["sphere"], row["goal_id"])
    elif act == "del":
        await app.say("Удалить картинку навсегда?", [("Удалить", f"img:kill:{iid}"), ("Отмена", "drop")])
    elif act == "kill":
        await app.db.run("DELETE FROM board WHERE image_id=?", iid)
        await app.db.run("DELETE FROM images WHERE id=?", iid)
        # У цели остаётся предыдущий вариант картинки, если он есть.
        await app.db.run("UPDATE goals SET image_id=(SELECT MAX(id) FROM images i WHERE i.goal_id=goals.id) "
                         "WHERE image_id=?", iid)
        await app.db.run("DELETE FROM prompts")
        app.remove_file(row["path"])
        await app.show(cb, "Картинка удалена из бота. Из чата Telegram её можно удалить вручную.")


async def place(app: App, cb: CallbackQuery, iid: int, cell: str) -> None:
    busy = await app.db.one("SELECT image_id FROM board WHERE cell=?", cell)
    if busy and busy["image_id"] != iid:
        await app.say(f"В клетке «{board.NAMES[cell]}» уже есть картинка. Прежняя останется во «Всех картинках».",
                      [("Заменить", f"img:force:{iid}:{cell}"), ("Отмена", "drop")])
        return
    await app.unbutton(cb)
    await put(app, iid, cell)


async def cb_drop(app: App, cb: CallbackQuery, args: list[str]) -> None:
    await app.show(cb, "Хорошо, оставляем как есть.")


async def cb_gallery(app: App, cb: CallbackQuery, args: list[str]) -> None:
    total = (await app.db.one("SELECT COUNT(*) n FROM images"))["n"]
    if not total:
        await app.say("Картинок пока нет.")
        return
    i = min(max(int(args[0]), 0), total - 1)
    row = await app.db.one("SELECT * FROM images ORDER BY id DESC LIMIT 1 OFFSET ?", i)
    cell = await app.db.one("SELECT cell FROM board WHERE image_id=?", row["id"])
    caption = f"{i + 1} из {total}"
    if row["prompt"]:
        caption += "\n" + esc(cut(row["prompt"], 500))
    if cell:
        caption += f"\nНа карте: {board.NAMES[cell['cell']]}"
    nav = ([("Раньше", f"gal:{i + 1}")] if i + 1 < total else []) + ([("Позже", f"gal:{i - 1}")] if i else [])
    rows = [nav, [("На карту", f"img:put:{row['id']}"), ("Удалить", f"img:del:{row['id']}")]]
    path = app.media / row["path"]
    if not path.exists():
        await app.say(caption + "\n\nФайл не найден на сервере.", *rows)
        return
    # Карту не заменяем на месте: листание начинается отдельным сообщением.
    in_gallery = bool(cb.message and getattr(cb.message, "caption", None) and " из " in cb.message.caption[:12])
    await app.show_photo(cb if in_gallery else None, path, caption, *rows)
