"""Цели: запись, фраза, карточка, проговаривание вслух."""
from __future__ import annotations

from aiogram.types import CallbackQuery, Message

from . import board
from .ai import AIError
from .core import MAX_ACTIVE, App, Flow, cut, esc, size
from .db import iso

SPHERES = [c for c in board.CELLS if c != "me"]
STATUS = {"active": "Активные", "later": "На потом", "done": "Достигнутые"}
MAX_TEXT = 1000


async def get_goal(app: App, gid) -> dict | None:
    return await app.db.one("SELECT * FROM goals WHERE id=?", int(gid))


async def active(app: App) -> list[dict]:
    return await app.db.all("SELECT * FROM goals WHERE status='active' ORDER BY id")


async def screen(app: App, cb: CallbackQuery | None = None, status: str = "active") -> None:
    goals = await app.db.all("SELECT * FROM goals WHERE status=? ORDER BY id DESC LIMIT 40", status)
    counts = {r["status"]: r["n"] for r in await app.db.all("SELECT status, COUNT(*) n FROM goals GROUP BY status")}
    rows = [[(cut(g["text"], 45), f"goal:open:{g['id']}")] for g in (goals if status != "active" else goals[::-1])]
    if status == "active":
        text = "<b>Твои цели</b>" if goals else "Целей пока нет. Какая первая?"
        rows.append([("Новая цель", "goal:new")] + ([("Проговорить цели", "recite")] if goals else []))
        rows.append([(f"{STATUS[s]}: {counts[s]}", f"goal:list:{s}") for s in ("later", "done") if counts.get(s)])
    else:
        text = f"<b>{STATUS[status]}</b>" + ("" if goals else "\n\nЗдесь пусто.")
        rows.append([("Назад", "goal:list:active")])
    if cb:
        await app.show(cb, text, *rows)
    else:
        await app.say(text, *rows)


async def card(app: App, gid: int, cb: CallbackQuery | None = None) -> None:
    g = await get_goal(app, gid)
    if not g:
        return await app.stale()
    lines = [f"<b>{esc(cut(g['text'], 1200))}</b>"]
    if g["phrase"] != g["text"]:
        lines.append(f"Вслух: «{esc(cut(g['phrase'], 1200))}»")
    if g["plan"]:
        lines.append(f"Если что-то помешает: {esc(cut(g['plan'], 1200))}")
    if g["sphere"]:
        lines.append(f"Сфера: {board.NAMES[g['sphere']]}")
    rows = [[("Изменить", f"goal:edit:{gid}"), ("Нарисовать", f"goal:draw:{gid}")]]
    if g["status"] == "active":
        rows.append([("Получилось", f"goal:set:{gid}:done"), ("На потом", f"goal:set:{gid}:later")])
    else:
        rows.append([("Вернуть в активные", f"goal:set:{gid}:active")])
    rows.append([("Удалить", f"goal:del:{gid}"), ("Назад", f"goal:list:{g['status']}")])
    text = "\n\n".join(lines)
    if cb:
        await app.show(cb, text, *rows)
    else:
        await app.say(text, *rows)


async def ask_new(app: App) -> None:
    await app.ask("goal_text", "Напиши цель своими словами.")


async def create(app: App, text: str, tg_id: int | None, diary_id: int | None = None) -> None:
    """Цель сохраняется сразу, фраза и сфера уточняются потом: ничего не теряется на полпути."""
    text = text.strip()
    if len(text) > MAX_TEXT:
        await app.ask("goal_text", f"Это длинновато для цели, до {MAX_TEXT} знаков. Напиши короче, самую суть.")
        return
    old = tg_id and await app.db.one("SELECT id FROM goals WHERE tg_id=? AND text=?", tg_id, text)
    if old:
        gid = old["id"]
    else:
        status = "active" if len(await active(app)) < MAX_ACTIVE else "later"
        gid, _ = await app.db.run(
            "INSERT INTO goals(created_at,tg_id,text,phrase,status) VALUES(?,?,?,?,?)",
            iso(app.now()), tg_id, text, text, status)
        if diary_id:
            await app.db.run("UPDATE diary SET goal_id=? WHERE id=?", gid, diary_id)
        if status == "later":
            await app.say(f"Активных целей уже {MAX_ACTIVE}, поэтому эта лежит в «На потом». Ничего не потеряно.")
    await ask_phrase(app, gid, new=True)


async def ask_phrase(app: App, gid: int, new: bool, skip: list[str] | None = None,
                     options: list[str] | None = None) -> None:
    g = await get_goal(app, gid)
    head = "Цель сохранена. " if new else ""
    if options is None and await app.ai_allowed():
        await app.bot.send_chat_action(app.owner, "typing")
        try:
            options = await app.ai_call(lambda: app.ai.goal_phrases(g["text"]))
        except AIError:
            options = []
    if options:
        await app.ask("goal_phrase", f"{head}Можно проговаривать так:\n\n«{esc(options[0])}»",
                      [("Подходит", ":ok"), ("Другой вариант", ":next")],
                      [("Написать по-своему", ":own"), ("Оставить как есть", ":keep")],
                      data={"gid": gid, "options": options, "new": new}, cancel=False)
        return
    await app.ask("goal_phrase",
                  f"{head}Как проговаривать её вслух? Лучше всего звучит фраза от первого лица и в настоящем "
                  "времени: «У меня есть...», «Я умею...». Напиши свою или оставь текст цели.",
                  [("Оставить как есть", ":keep")], data={"gid": gid, "options": [], "new": new}, cancel=False)


async def ask_sphere(app: App, gid: int, new: bool) -> None:
    btn = [(board.NAMES[s], f":set:{s}") for s in SPHERES]
    await app.ask("goal_sphere", "К какой сфере относится цель?",
                  *[btn[i:i + 2] for i in range(0, len(btn), 2)], [("Без сферы", ":set:-")],
                  data={"gid": gid, "new": new}, cancel=False)


async def ask_draw(app: App, gid: int) -> None:
    await app.say("Готово. Нарисовать картинку к этой цели?",
                  [("Нарисовать", f"goal:draw:{gid}"), ("Позже", f"goal:open:{gid}")])


# --- ответы текстом
async def on_goal_text(app: App, m: Message, f: Flow) -> None:
    await app.db.end_flow()
    await create(app, m.text, m.message_id)


async def _phrase_done(app: App, f: Flow, phrase: str | None) -> None:
    gid = f.data["gid"]
    if not await get_goal(app, gid):
        await app.db.end_flow()
        return await app.stale()
    if phrase:
        await app.db.run("UPDATE goals SET phrase=? WHERE id=?", phrase, gid)
    await app.db.end_flow()
    if f.data["new"]:
        await ask_sphere(app, gid, True)
    else:
        await card(app, gid)


async def on_goal_phrase(app: App, m: Message, f: Flow) -> None:
    await _phrase_done(app, f, m.text.strip()[:MAX_TEXT])


async def cb_goal_phrase(app: App, cb: CallbackQuery, f: Flow, args: list[str]) -> None:
    await app.unbutton(cb)
    options = f.data["options"]
    if args[0] == "ok" and options:
        await _phrase_done(app, f, options[0])
    elif args[0] == "next":
        rest = options[1:]
        # Список кончился: просим новые варианты.
        await ask_phrase(app, f.data["gid"], f.data["new"], options=rest or None)
    elif args[0] == "own":
        await app.ask("goal_phrase", "Напиши фразу так, как тебе хочется её говорить.",
                      [("Оставить как есть", ":keep")], data={**f.data, "options": []}, cancel=False)
    else:
        await _phrase_done(app, f, None)


async def cb_goal_sphere(app: App, cb: CallbackQuery, f: Flow, args: list[str]) -> None:
    await app.unbutton(cb)
    gid, s = f.data["gid"], args[1]
    await app.db.run("UPDATE goals SET sphere=? WHERE id=?", s if s in SPHERES else None, gid)
    await app.db.end_flow()
    await (ask_draw(app, gid) if f.data["new"] else card(app, gid))


async def on_goal_edit(app: App, m: Message, f: Flow) -> None:
    field = {"text": "text", "plan": "plan"}[f.data["field"]]
    value = m.text.strip()
    if len(value) > MAX_TEXT:
        await app.say(f"Длинновато, до {MAX_TEXT} знаков. Попробуй короче.")
        return
    g = await get_goal(app, f.data["gid"])
    await app.db.end_flow()
    if not g:
        return await app.stale()
    if field == "text" and g["phrase"] == g["text"]:
        await app.db.run("UPDATE goals SET phrase=? WHERE id=?", value, g["id"])
    await app.db.run(f"UPDATE goals SET {field}=? WHERE id=?", value, g["id"])
    await card(app, g["id"])


# --- кнопки
async def cb_goal(app: App, cb: CallbackQuery, args: list[str]) -> None:
    act = args[0]
    if act == "new":
        return await ask_new(app)
    if act == "list" and args[1] in STATUS:
        return await screen(app, cb, args[1])
    g = await get_goal(app, args[1]) if len(args) > 1 and args[1].isdigit() else None
    if not g:
        return await app.stale()
    gid = g["id"]
    if act == "open":
        await card(app, gid, cb)
    elif act == "edit":
        await app.show(cb, f"<b>{esc(cut(g['text'], 300))}</b>\n\nЧто изменить?",
                       [("Текст", f"goal:field:{gid}:text"), ("Фразу вслух", f"goal:field:{gid}:phrase")],
                       [("Сферу", f"goal:field:{gid}:sphere"), ("План на случай помех", f"goal:field:{gid}:plan")],
                       [("Назад", f"goal:open:{gid}")])
    elif act == "field":
        field = args[2]
        if field == "phrase":
            await ask_phrase(app, gid, new=False)
        elif field == "sphere":
            await ask_sphere(app, gid, new=False)
        elif field == "plan":
            await app.ask("goal_edit", "Что может помешать и что тогда сделаешь? Например: «Если устану "
                          "вечером, то позанимаюсь 10 минут утром».", data={"gid": gid, "field": "plan"})
        else:
            await app.ask("goal_edit", "Напиши цель заново.", data={"gid": gid, "field": "text"})
    elif act == "draw":
        from .pictures import start_draw
        await start_draw(app, g["text"], sphere=g["sphere"], goal_id=gid)
    elif act == "set" and args[2] in STATUS:
        new = args[2]
        if new == "active" and g["status"] != "active" and len(await active(app)) >= MAX_ACTIVE:
            await app.say(f"Активных целей уже {MAX_ACTIVE}. Сначала отложи или заверши одну из них.")
            return
        await app.db.run("UPDATE goals SET status=?, done_at=? WHERE id=?", new,
                         iso(app.now()) if new == "done" else None, gid)
        if new == "done":
            await app.unbutton(cb)
            await app.say(f"Это получилось: «{esc(cut(g['text'], 300))}». Побудь немного с этим чувством.",
                          [("К целям", "goal:list:active")])
        else:
            await card(app, gid, cb)
    elif act == "del":
        await app.show(cb, f"Удалить цель «{esc(cut(g['text'], 300))}» навсегда?",
                       [("Удалить", f"goal:kill:{gid}"), ("Отмена", f"goal:open:{gid}")])
    elif act == "kill":
        await app.db.run("DELETE FROM goals WHERE id=?", gid)
        await app.db.run("UPDATE diary SET goal_id=NULL WHERE goal_id=?", gid)
        await app.db.run("DELETE FROM prompts")
        await app.show(cb, "Цель удалена. Из ежедневных копий на сервере она исчезнет через неделю.", [("К целям", "goal:list:active")])


# --- проговаривание: по одной цели
async def recite(app: App) -> None:
    goals = await active(app)
    if not goals:
        await app.say("Проговаривать пока нечего. Запишем первую цель?", [("Записать цель", "goal:new")])
        return
    await recite_step(app, [g["id"] for g in goals], 0, 0)


async def recite_step(app: App, ids: list[int], i: int, said: int) -> None:
    while i < len(ids):
        g = await get_goal(app, ids[i])
        if g and g["status"] == "active":
            break
        i += 1
    if i >= len(ids):
        return await ask_step(app, said)
    text = f"<b>{esc(g['phrase'])}</b>"
    if i == 0:
        text += "\n\nСкажи вслух и на несколько секунд представь, что это уже часть твоей жизни. Можно голосовым."
    if g["plan"]:
        text += f"\n\nЕсли что-то помешает: {esc(cut(g['plan'], 300))}"
    data = {"ids": ids, "i": i, "said": said}
    rows = ([("Сказано вслух", ":said")], [("Пропустить", ":next"), ("Закончить", ":stop")])
    img = g["image_id"] and await app.db.one("SELECT path FROM images WHERE id=?", g["image_id"])
    if img and (app.media / img["path"]).exists() and size(text) < 1000:
        fid = await app.db.set_flow(app.now(), "recite", data)
        try:
            await app.photo(app.media / img["path"], text, *[[(t, f"f:{fid}{d}") for t, d in r] for r in rows])
        except BaseException:
            await app.db.run("DELETE FROM flow WHERE id=?", fid)
            raise
    else:
        await app.ask("recite", text, *rows, data=data, cancel=False)


async def said_aloud(app: App, f: Flow) -> None:
    await app.db.set_day(await app.day_of(), "recited", 1)
    await recite_step(app, f.data["ids"], f.data["i"] + 1, f.data["said"] + 1)


async def cb_recite(app: App, cb: CallbackQuery, f: Flow, args: list[str]) -> None:
    await app.unbutton(cb)
    if args[0] == "said":
        await said_aloud(app, f)
    elif args[0] == "next":
        await recite_step(app, f.data["ids"], f.data["i"] + 1, f.data["said"])
    else:
        await ask_step(app, f.data["said"])


async def ask_step(app: App, said: int) -> None:
    if not said:
        await app.db.end_flow()
        await app.say("Хорошо, вернёмся к целям в другой раз.")
        return
    await app.ask("step", "Какой один маленький шаг к цели возможен сегодня?",
                  [("Сегодня без шага", ":skip")], cancel=False)


async def on_step(app: App, m: Message, f: Flow) -> None:
    await app.db.set_day(await app.day_of(m.date), "step", m.text.strip()[:MAX_TEXT])
    await app.db.set_day(await app.day_of(m.date), "step_status", None)
    await app.db.end_flow()
    await app.say("Шаг записан. Хорошего дня!")


async def cb_step(app: App, cb: CallbackQuery, f: Flow, args: list[str]) -> None:
    await app.unbutton(cb)
    await app.db.end_flow()
    await app.say("Хорошо. Хорошего дня!")
