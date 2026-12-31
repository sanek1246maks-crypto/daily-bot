"""Знакомство, точка А, настройки, выгрузка и полное удаление."""
from __future__ import annotations

import asyncio
import json
import logging
import shutil
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from aiogram.types import CallbackQuery, FSInputFile, Message

from .core import App, Flow, cut, esc, nice_day, parse_time
from .daily import DEFAULTS, MOODS, STEPS, skip_passed
from .db import iso
from .diary import entry_text

log = logging.getLogger("aff.profile")

QUESTIONS = {
    "life": "Расскажи о себе в двух-трёх предложениях: чем живёшь сейчас?",
    "good": "Что в жизни уже хорошо?",
    "drain": "Что забирает силы?",
    "change": "Что хочется изменить в первую очередь?",
    "support": "На что можно опереться: умения, люди, опыт?",
}
SHORT = {"life": "Сейчас", "good": "Хорошо", "drain": "Забирает силы", "change": "Хочу изменить", "support": "Опора"}
CITIES = (
    ("Киев", "Europe/Kyiv"), ("Москва", "Europe/Moscow"), ("Варшава", "Europe/Warsaw"), ("Берлин", "Europe/Berlin"),
    ("Лондон", "Europe/London"), ("Лиссабон", "Europe/Lisbon"), ("Минск", "Europe/Minsk"),
    ("Стамбул", "Europe/Istanbul"), ("Тбилиси", "Asia/Tbilisi"), ("Ереван", "Asia/Yerevan"),
    ("Баку", "Asia/Baku"), ("Дубай", "Asia/Dubai"), ("Самара", "Europe/Samara"), ("Ташкент", "Asia/Tashkent"),
    ("Алматы", "Asia/Almaty"), ("Екатеринбург", "Asia/Yekaterinburg"), ("Омск", "Asia/Omsk"),
    ("Новосибирск", "Asia/Novosibirsk"), ("Бангкок", "Asia/Bangkok"), ("Бали", "Asia/Makassar"),
    ("Иркутск", "Asia/Irkutsk"), ("Токио", "Asia/Tokyo"), ("Владивосток", "Asia/Vladivostok"),
    ("Тель-Авив", "Asia/Jerusalem"), ("Тегеран", "Asia/Tehran"), ("Кабул", "Asia/Kabul"),
    ("Катманду", "Asia/Kathmandu"), ("Янгон", "Asia/Yangon"), ("Пекин", "Asia/Shanghai"), ("Магадан", "Asia/Magadan"),
    ("Камчатка", "Asia/Kamchatka"), ("Аделаида", "Australia/Adelaide"), ("Окленд", "Pacific/Auckland"),
    ("Гонолулу", "Pacific/Honolulu"), ("Анкоридж", "America/Anchorage"), ("Сент-Джонс", "America/St_Johns"),
    ("Азорские острова", "Atlantic/Azores"), ("Прая", "Atlantic/Cape_Verde"), ("Нью-Йорк", "America/New_York"), ("Чикаго", "America/Chicago"),
    ("Денвер", "America/Denver"), ("Лос-Анджелес", "America/Los_Angeles"), ("Торонто", "America/Toronto"),
    ("Сан-Паулу", "America/Sao_Paulo"), ("Дели", "Asia/Kolkata"), ("Сидней", "Australia/Sydney"),
)
LONG = 60 * 24  # знакомство можно продолжить в течение суток


def city(tz: str) -> str:
    return next((n for n, z in CITIES if z == tz), tz)


async def _ask(app: App, name: str, text: str, *rows, data: dict | None = None, setup: bool = True) -> None:
    from datetime import timedelta
    await app.ask(name, text, *rows, data={**(data or {}), "setup": setup},
                  expires=app.now() + timedelta(minutes=LONG) if setup else None, cancel=not setup)


# --- знакомство: шаг хранится в базе и продолжается после перезапуска
async def start(app: App) -> None:
    if await app.db.get("onboarded") == "1":
        name = await app.db.get("name")
        await app.say(f"Привет{', ' + esc(name) if name else ''}! Меню внизу.", menu=True)
        return
    step = await app.db.get("setup_step", "hello")
    await STEPS_SETUP[step](app)


async def _go(app: App, step: str) -> None:
    await app.db.set("setup_step", step)
    await STEPS_SETUP[step](app)


async def s_hello(app: App) -> None:
    await _ask(app, "hello", "Привет! Это твой личный бот «Аффирмация». Здесь можно держать цели, собирать карту "
               "желаний и вести дневник. Другим людям бот не отвечает.\n\nЗаписи лежат на сервере бота, а сама "
               "переписка, как любой обычный чат, хранится и в Telegram.", [("Начать", ":go")])


async def s_name(app: App) -> None:
    await _ask(app, "name", "Как к тебе обращаться?", [("Пропустить", ":skip")])


async def s_tz(app: App, setup: bool = True) -> None:
    now = await app.local()
    tz = str(now.tzinfo)
    await _ask(app, "tz", f"Сейчас у тебя {now:%H:%M}, {esc(city(tz))}?",
               [("Да, верно", ":yes"), ("Другой пояс", ":other")], setup=setup)


async def s_ai(app: App) -> None:
    await _ask(app, "consent", "Чтобы утренние фразы были про тебя, цели и точку А можно отправлять в ИИ-сервис "
               "(Anthropic, хранит запросы до 30 дней). Дневник, имя и фото туда не уходят.",
               [("Можно", ":yes"), ("Нет, без ИИ", ":no")])


async def s_point(app: App) -> None:
    row = await app.db.one("SELECT * FROM point_a ORDER BY id DESC LIMIT 1")
    if not row:
        await app.db.run("INSERT INTO point_a(created_at,answers) VALUES(?,?)", iso(app.now()), "{}")
        row = await app.db.one("SELECT * FROM point_a ORDER BY id DESC LIMIT 1")
        await app.say("Теперь твоя точка А: где ты сейчас. Пять коротких вопросов, любой можно пропустить.")
    await ask_point(app, row["id"], True)


async def s_goal(app: App) -> None:
    await _ask(app, "first_goal", "Точка А записана. Запишем первую цель?",
               [("Записать цель", ":yes"), ("Позже", ":no")])


async def finish(app: App) -> None:
    await skip_passed(app)
    await app.db.set("onboarded", "1")
    await app.db.end_flow()
    await app.say("Готово. Утром в 9:00 придёт настрой на день, вечером в 21:00 вопрос о том, как прошёл день. "
                  "Мысли можно писать в любой момент.\n\nЧтобы нарисовать картинку, напиши, например: "
                  "«Нарисуй дом у моря на рассвете».\n\nДля защиты включи в Telegram код-пароль и "
                  "двухэтапную проверку.", menu=True)


STEPS_SETUP = {"hello": s_hello, "name": s_name, "tz": s_tz, "ai": s_ai, "point": s_point, "goal": s_goal}


async def cb_hello(app: App, cb: CallbackQuery, f: Flow, args: list[str]) -> None:
    await app.unbutton(cb)
    await _go(app, "name")


async def on_name(app: App, m: Message, f: Flow) -> None:
    await app.db.set("name", cut(m.text, 60))
    await _after_name(app, f)


async def cb_name(app: App, cb: CallbackQuery, f: Flow, args: list[str]) -> None:
    await app.unbutton(cb)
    await _after_name(app, f)


async def _after_name(app: App, f: Flow) -> None:
    if f.data["setup"]:
        return await _go(app, "tz")
    await app.db.end_flow()
    await about(app)


async def cb_tz(app: App, cb: CallbackQuery, f: Flow, args: list[str]) -> None:
    await app.unbutton(cb)
    if args[0] == "yes":
        await _tz_done(app, f, str(await app.tz()))
    elif args[0] == "other":
        await _ask(app, "tz_time", "Напиши, который у тебя час, например 21:40.", setup=f.data["setup"])
    elif args[0] == "set" and int(args[1]) < len(CITIES):
        await _tz_done(app, f, CITIES[int(args[1])][1])


async def on_tz_time(app: App, m: Message, f: Flow) -> None:
    t = parse_time(m.text)
    if not t:
        await app.say("Не получилось разобрать время. Напиши часы и минуты, например 21:40.")
        return
    want, found = t.hour * 60 + t.minute, []
    for i, (name, zone) in enumerate(CITIES):
        local = app.now().astimezone(ZoneInfo(zone))
        diff = abs(local.hour * 60 + local.minute - want)
        if min(diff, 1440 - diff) <= 10:
            found.append((name, f":set:{i}"))
    if not found:
        await app.say("Не нашлось города, где сейчас такое время. Проверь часы и напиши ещё раз.")
        return
    await _ask(app, "tz", "Какой город ближе? От него зависит и перевод часов.",
               *[found[i:i + 2] for i in range(0, len(found), 2)], [("Другое время", ":other")],
               setup=f.data["setup"])


async def _tz_done(app: App, f: Flow, tz: str) -> None:
    await app.db.set("tz", tz)
    if f.data["setup"]:
        return await _go(app, "ai")
    await app.db.end_flow()
    await settings(app)


async def cb_consent(app: App, cb: CallbackQuery, f: Flow, args: list[str]) -> None:
    await app.unbutton(cb)
    await app.db.set("ai_texts", "1" if args[0] == "yes" else "0")
    await _go(app, "point")


async def ask_point(app: App, pid: int, setup: bool, only: str | None = None, draft: dict | None = None) -> None:
    """pid=0: новая версия. В базу она попадёт с первым ответом, до этого действует прежняя."""
    row = await app.db.one("SELECT answers FROM point_a WHERE id=?", pid)
    done = json.loads(row["answers"]) if row else draft or {}
    key = only or next((k for k in QUESTIONS if k not in done), None)
    if key is None:
        return await _point_done(app, setup)
    rows = [[("Пропустить", ":skip"), ("Закончить", ":stop")]] if not only else []
    await _ask(app, "point", QUESTIONS[key], *rows, setup=setup,
               data={"pid": pid, "key": key, "only": bool(only), "draft": {} if row else done})


async def _point_done(app: App, setup: bool) -> None:
    if setup:
        return await _go(app, "goal")
    await app.db.end_flow()
    await about(app)


async def _answer(app: App, f: Flow, value: str) -> None:
    pid = f.data["pid"]
    row = await app.db.one("SELECT answers FROM point_a WHERE id=?", pid)
    if pid and not row:
        await app.db.end_flow()
        return await app.stale()
    answers = {**(json.loads(row["answers"]) if row else f.data["draft"]), f.data["key"]: value}
    raw = json.dumps(answers, ensure_ascii=False)
    if row:
        await app.db.run("UPDATE point_a SET answers=? WHERE id=?", raw, pid)
    elif value:
        pid, _ = await app.db.run("INSERT INTO point_a(created_at,answers) VALUES(?,?)", iso(app.now()), raw)
    if f.data["only"]:
        await _point_done(app, False)
    else:
        await ask_point(app, pid, f.data["setup"], draft=answers)


async def on_point(app: App, m: Message, f: Flow) -> None:
    await _answer(app, f, m.text.strip())


async def cb_point(app: App, cb: CallbackQuery, f: Flow, args: list[str]) -> None:
    await app.unbutton(cb)
    if args[0] == "skip":
        await _answer(app, f, "")
    else:
        await _point_done(app, f.data["setup"])


async def cb_first_goal(app: App, cb: CallbackQuery, f: Flow, args: list[str]) -> None:
    from .goals import ask_new
    await app.unbutton(cb)
    await finish(app)
    if args[0] == "yes":
        await ask_new(app)


# --- обо мне
async def about(app: App, version: int | None = None) -> None:
    name = await app.db.get("name")
    rows_a = await app.db.all("SELECT * FROM point_a ORDER BY id DESC")
    lines, old = [f"<b>{esc(name) if name else 'Обо мне'}</b>"], []
    row = next((r for r in rows_a if r["id"] == version), rows_a[0]) if rows_a else None
    if row and row is not rows_a[0]:
        lines[0] = "<b>Прежняя версия</b>"
        old = [("Удалить прежние версии", "me:drop")]
    elif row and len(rows_a) > 1:
        old = [("Прежняя версия", f"me:ver:{rows_a[1]['id']}"), ("Удалить прежние", "me:drop")]
    if row:
        at = await app.local(datetime.fromisoformat(row["created_at"]))
        lines.append(f"Точка А, {nice_day(at.date())} {at.year}")
        ans = json.loads(row["answers"])
        lines += [f"<b>{SHORT[k]}.</b> {esc(cut(ans[k], 600)) if ans.get(k) else 'пока пусто'}" for k in QUESTIONS]
    else:
        lines.append("Точка А пока не записана.")
    if row and row is not rows_a[0]:
        await app.say("\n\n".join(lines), [("Открыть нынешнюю", "me:open")], old)
        return
    await app.say("\n\n".join(lines), [("Изменить ответ", "me:edit"), ("Изменить имя", "me:name")],
                  [("Записать точку А заново", "me:new")], old)


async def cb_me(app: App, cb: CallbackQuery, args: list[str]) -> None:
    act = args[0]
    row = await app.db.one("SELECT id FROM point_a ORDER BY id DESC LIMIT 1")
    if act == "open":
        await about(app)
    elif act == "ver":
        await about(app, int(args[1]))
    elif act == "name":
        await _ask(app, "name", "Как к тебе обращаться?", setup=False)
    elif act == "drop" and row:
        await app.show(cb, "Удалить прежние версии точки А навсегда? Последняя останется.",
                       [("Удалить", "me:drop2"), ("Отмена", "me:open")])
    elif act == "drop2" and row:
        await app.db.run("DELETE FROM point_a WHERE id<?", row["id"])
        await about(app)
    elif act == "new" or not row:
        await ask_point(app, 0, False)
    elif act == "edit":
        await app.show(cb, "Какой ответ изменить?", *[[(SHORT[k], f"me:q:{k}")] for k in QUESTIONS],
                       [("Назад", "me:open")])
    elif act == "q" and args[1] in QUESTIONS:
        await ask_point(app, row["id"], False, only=args[1])


# --- настройки
TIMES = {"morning": ("8:00", "9:00", "10:00"), "evening": ("20:00", "21:00", "22:00"),
         "weekly": ("12:00", "18:00", "20:00")}
TITLES = {"morning": "Утро", "evening": "Вечер", "weekly": "Обзор"}
RANGE = {"morning": (4, 14), "evening": (15, 23), "weekly": (10, 23)}


async def _time(app: App, kind: str) -> str:
    raw = await app.db.get(kind, DEFAULTS[kind])
    return "выключено" if raw == "off" else raw.lstrip("0") if not raw.startswith("00") else raw


async def settings(app: App, cb: CallbackQuery | None = None) -> None:
    from .pictures import left_today
    t = {k: await _time(app, k) for k in DEFAULTS}
    ai = await app.db.get("ai_texts", "0") == "1"
    month = await app.db.used("image", (await app.today())[:7])
    text = (f"<b>Настройки</b>\n\nЧасовой пояс: {esc(city(str(await app.tz())))}\n"
            f"Картинок осталось сегодня: {await left_today(app)}\n"
            f"Картинок за месяц: {month} из {app.cfg.images_per_month}")
    if ai and not app.ai.ready:
        text += "\n\nИИ-тексты разрешены, но на сервере нет ключа, поэтому фразы берутся из встроенного списка."
    if not app.img.ready:
        text += "\n\nРисование не подключено: на сервере нет ключа сервиса картинок."
    rows = [[(f"Утро: {t['morning']}", "set:morning"), (f"Вечер: {t['evening']}", "set:evening")],
            [(f"Обзор: вс {t['weekly']}" if t["weekly"] != "выключено" else "Обзор: выключен", "set:weekly"),
             ("Часовой пояс", "set:tz")],
            [(f"ИИ-тексты: {'включены' if ai else 'выключены'}", "set:ai")],
            [("Выгрузить всё", "set:export"), ("Удалить всё", "set:wipe")]]
    if cb:
        await app.show(cb, text, *rows)
    else:
        await app.say(text, *rows)


async def cb_set(app: App, cb: CallbackQuery, args: list[str]) -> None:
    act = args[0]
    if act in TIMES and len(args) == 1:
        await app.show(cb, f"{TITLES[act]}: во сколько?" + (" Обзор приходит по воскресеньям." if act == "weekly" else ""),
                       [(t, f"set:{act}:{t.replace(':', '-')}") for t in TIMES[act]],
                       [("Своё время", f"set:{act}:own"), ("Выключить", f"set:{act}:off")], [("Назад", "set:open")])
    elif act in TIMES and args[1] == "own":
        await app.ask("time", "Напиши время, например 7:30.", data={"kind": act})
    elif act in TIMES:
        await save_time(app, act, args[1], cb)
    elif act == "open":
        await settings(app, cb)
    elif act == "tz":
        await s_tz(app, setup=False)
    elif act == "ai":
        on = await app.db.get("ai_texts", "0") == "1"
        await app.db.set("ai_texts", "0" if on else "1")
        await settings(app, cb)
    elif act == "export":
        await app.show(cb, "Архив останется в этом чате. Сохрани его и удали сообщение.",
                       [("Выгрузить", "set:zip"), ("Отмена", "set:open")])
    elif act == "zip":
        await app.unbutton(cb)
        await export(app)
    elif act == "wipe":
        await app.show(cb, "Удалятся все записи, цели, картинки и резервные копии на сервере. Вернуть их будет "
                       "нельзя. Сначала лучше выгрузить архив.",
                       [("Выгрузить", "set:zip")], [("Удалить всё", "set:wipe2"), ("Отмена", "set:open")])
    elif act == "wipe2":
        await app.unbutton(cb)
        await app.ask("wipe", "Чтобы удалить всё, напиши слово УДАЛИТЬ.")


async def save_time(app: App, kind: str, raw: str, cb: CallbackQuery | None = None) -> None:
    now, note = app.now(), ""
    if raw == "off":
        await app.db.set(kind, "off")
    else:
        t = parse_time(raw)
        lo, hi = RANGE[kind]
        if not t or not lo <= t.hour <= hi:
            await app.ask("time", f"Подойдёт время с {lo}:00 до {hi}:59. Напиши, например, {lo + 3}:30.",
                          data={"kind": kind})
            return
        await app.db.set(kind, f"{t:%H:%M}")
        from .daily import due_at
        today = (await app.local()).date()
        due = await due_at(app, kind, today)
        sent = await app.db.one("SELECT status FROM sent WHERE kind=? AND day=?", kind, today.isoformat())
        if due and due > now and sent and sent["status"] == "skipped":
            # Сегодня ещё не приходило, а новое время впереди: сегодня и придёт.
            await app.db.run("DELETE FROM sent WHERE kind=? AND day=?", kind, today.isoformat())
        elif due and (due <= now or sent):
            await skip_passed(app, (kind,))
            note = "Новое время начнёт действовать завтра." if kind != "weekly" else \
                "Новое время начнёт действовать со следующего воскресенья."
    if note:
        await app.say(note)
    await settings(app, cb)


async def on_time(app: App, m: Message, f: Flow) -> None:
    await app.db.end_flow()
    await save_time(app, f.data["kind"], m.text)


# --- выгрузка
def _pack(folder: Path, base: dict[str, str], media: list[Path], limit: int) -> list[Path]:
    """Складывает архивы так, чтобы каждый проходил в Telegram (до 50 МБ)."""
    out, z, size = [], None, 0

    def new():
        out.append(folder / (f"affirmation-{len(out) + 1}.zip"))
        return zipfile.ZipFile(out[-1], "w", zipfile.ZIP_DEFLATED)

    z = new()
    for name, text in base.items():
        z.writestr(name, text)
    for p in media:
        n = p.stat().st_size
        if size and size + n > limit:
            z.close()
            z, size = new(), 0
        z.write(p, f"media/{p.name}")
        size += n
    z.close()
    return out


async def export(app: App, limit: int = 45 * 1024 * 1024) -> None:
    db = app.db
    data = {t: await db.all(f"SELECT * FROM {t}") for t in
            ("settings", "point_a", "goals", "images", "board", "diary", "days")}
    for d in data["days"]:
        d["morning"] = json.loads(d["morning"]) if d["morning"] else None
    for p in data["point_a"]:
        p["answers"] = json.loads(p["answers"])
    out = ["АФФИРМАЦИЯ: ТВОИ ЗАПИСИ", ""]
    for p in data["point_a"]:
        out += [f"Точка А, {(await app.local(datetime.fromisoformat(p['created_at']))).date()}"]
        out += [f"  {SHORT[k]}: {v}" for k, v in p["answers"].items() if v] + [""]
    out.append("ЦЕЛИ")
    status = {"active": "активная", "later": "на потом", "done": "достигнута"}
    for g in data["goals"]:
        out.append(f"- {g['text']} ({status[g['status']]})")
        out += [f"  Вслух: {g['phrase']}"] + ([f"  Если помешает: {g['plan']}"] if g["plan"] else [])
    out += ["", "ДНЕВНИК"]
    days = {d["day"]: d for d in data["days"]}
    entries = sorted(data["diary"], key=lambda e: (e["created_at"], e["id"]))
    for day in sorted({e["day"] for e in entries} | {d for d, v in days.items() if v["mood"] or v["step"]}):
        d = days.get(day, {})
        out += ["", day + (f", {MOODS[d['mood']].lower()}" if d.get("mood") in MOODS else "")]
        if d.get("step"):
            out.append(f"  Шаг дня: {d['step']}" + (f" ({STEPS[d['step_status']].lower()})" if d["step_status"] else ""))
        for e in entries:
            if e["day"] == day:
                at = (await app.local(datetime.fromisoformat(e["created_at"]))).strftime("%H:%M")
                out.append(f"  {at} {entry_text(e)}" + (f" [файл {e['path']}]" if e["path"] else ""))
    names = [r["path"] for r in data["images"] + data["diary"] if r["path"]]
    media = [app.media / n for n in names if (app.media / n).exists()]
    base = {"zapisi.txt": "\n".join(out), "data.json": json.dumps(data, ensure_ascii=False, indent=1)}
    folder = Path(tempfile.mkdtemp(prefix="export-", dir=app.cfg.data_dir))
    try:
        files = await asyncio.to_thread(_pack, folder, base, media, limit)
        for i, p in enumerate(files, 1):
            await app.bot.send_document(app.owner, FSInputFile(p), request_timeout=300,
                                        caption=f"Архив {i} из {len(files)}" if len(files) > 1 else "Твои записи")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


# --- полное удаление
async def on_wipe(app: App, m: Message, f: Flow) -> None:
    if m.text.strip().upper() != "УДАЛИТЬ":
        await app.db.end_flow()
        await app.say("Слово другое, поэтому всё осталось на месте.")
        return
    await app.stop_tasks()  # иначе начатое утро или картинка запишутся уже после удаления
    try:
        await app.db.wipe()
        app.drop_exports()
        for folder in (app.media, app.backups):
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True, exist_ok=True)
    finally:
        app.start_scheduler()
    from aiogram.types import ReplyKeyboardRemove
    await app.bot.send_message(app.owner, "Всё удалено с сервера бота. Переписку в Telegram можно очистить вручную. "
                               "Если на хостинге включены снимки диска, удали их там отдельно.\n\nЧтобы начать заново, нажми /start.", reply_markup=ReplyKeyboardRemove())
