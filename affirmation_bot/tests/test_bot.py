import asyncio
import json
import zipfile
from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from fake import OWNER, Fake, picture, tick_to
from PIL import Image


def at(*a):
    return datetime(*a, tzinfo=timezone.utc)


def texts(msgs):
    return "\n---\n".join(m["text"] for m in msgs)


# --- доступ
async def test_strangers_get_nothing(w):
    await w.setup()
    n = len(w.u.since(0))
    rows = w.sql("SELECT COUNT(*) FROM diary")[0][0]
    stranger = {"user": 666}
    for coro in (w.u.text("/start", **stranger), w.u.text("привет", **stranger), w.u.photo(**stranger),
                 w.u.voice(**stranger), w.u.text("из группы", chat_type="group", chat=-5)):
        await coro
    m = w.f.message(user=666, text="x")
    await w.u.raw(m, "set:zip", user=666)
    await w.u.raw(w.f.message(chat_type="group", chat=-5, text="x"), "set:zip")
    await w.u.edit(m, "правка")
    assert len(w.u.since(0)) == n
    assert w.sql("SELECT COUNT(*) FROM diary")[0][0] == rows
    assert all(c.get("chat", OWNER) == OWNER for _, c in w.f.calls)


async def test_without_owner_id_only_hints_number(w):
    await w.stop()
    w.env["OWNER_ID"] = ""
    await w.start()
    await w.u.text("/start", user=42)
    m = w.u.since(0)[-1]
    assert "42" in m["text"] and "OWNER_ID" in m["text"] and m["chat"] == 42
    n = len(w.u.since(0))
    await w.u.text("секрет", user=42)
    assert len(w.u.since(0)) == n and not w.sql("SELECT * FROM diary")


# --- знакомство
async def test_setup_survives_restart_and_keeps_answers(w):
    u = w.u
    assert "Начать" in str(await u.text("/start"))
    await u.press("Начать")
    await u.text("Саша <b>")
    await u.press("Да, верно")
    await u.press("Можно")
    await u.text("Живу у моря & работаю")
    await u.text("Есть друзья")
    await w.restart()
    out = await u.text("/start")
    assert "Что забирает силы?" in texts(out)
    await u.press("Пропустить")
    await u.text("Больше отдыха")
    await u.text("Опыт")
    out = await u.press("Записать цель")
    assert "Готово" in texts(out) and "Напиши цель" in texts(out)
    out = await u.text("Обо мне")
    assert "Саша <b>" in texts(out) and "Живу у моря & работаю" in texts(out)


async def test_timezone_other_city(w):
    u = w.u
    await u.text("/start")
    await u.press("Начать")
    await u.press("Пропустить")
    await u.press("Другой пояс")
    assert "разобрать" in texts(await u.text("не знаю"))
    # 10:00 UTC это 11:00 в Варшаве
    await u.text("11:00")
    await u.press("Варшава")
    assert w.sql("SELECT value FROM settings WHERE key='tz'") == [("Europe/Warsaw",)]


# --- утро
async def test_week_of_mornings_one_each_on_time(w):
    await w.setup(ai=False)
    w.f.now = at(2026, 12, 29, 5, 0)
    start = len(w.f.calls)
    end = w.f.now + timedelta(days=7)
    while w.f.now < end:  # неделя: вокруг событий шаг 10 минут, иначе час, и перезапуск каждый день
        busy = w.f.now.hour in (6, 7, 15, 16, 18, 19)
        w.f.now += timedelta(minutes=10 if busy or w.f.now.minute else 60)
        await asyncio.sleep(0.05)
        if w.f.now.hour == 7 and w.f.now.minute == 0:
            await w.wait(lambda: any(m["method"] == "sendMessage" and w.f.messages[m["id"]]["date"] ==
                                     int(w.f.now.timestamp()) for m in w.u.since(start)))
            await w.restart()
    got = [m for m in w.u.since(start) if "По мотивам" in m["text"] or "Практика дня" in m["text"]]
    when = [datetime.fromtimestamp(w.f.messages[m["id"]]["date"], timezone.utc) for m in got]
    assert [(t.day, t.hour, t.minute) for t in when] == [(d, 7, 0) for d in (29, 30, 31, 1, 2, 3, 4)]
    evenings = w.sql("SELECT COUNT(*) FROM sent WHERE kind='evening' AND status='sent'")[0][0]
    assert evenings == 7
    assert w.sql("SELECT COUNT(*) FROM sent WHERE kind='weekly' AND status='sent'") == [(1,)]
    assert len({m["text"] for m in got}) == 7


async def test_morning_in_local_time_across_dst(w):
    await w.setup(ai=False)
    # В Киеве часы переводят 28 марта 2027: 9:00 это 7:00 UTC до и 6:00 UTC после.
    for day, hour in ((27, 7), (28, 6), (29, 6)):
        w.f.now = at(2027, 3, day, hour - 1, 59, 30)
        await w.beat()
        assert not w.sql("SELECT 1 FROM sent WHERE kind='morning' AND day=?", f"2027-03-{day}")
        w.f.now = at(2027, 3, day, hour, 0, 5)
        await w.wait(lambda d=day: w.sql("SELECT 1 FROM sent WHERE kind='morning' AND day=?", f"2027-03-{d}"))


async def test_library_quotes_do_not_repeat_for_a_month(w):
    await w.setup(ai=False)
    seen = []
    for i in range(30):
        w.f.now = at(2027, 1, 1, 3, 0) + timedelta(days=i)
        seen.append(json.loads(w.sql("SELECT morning FROM days WHERE day=?", w.f.now.date().isoformat())[0][0])
                    if await _open_morning(w) else None)
    assert len({s["quote"]["text"] for s in seen}) == 30
    phrases = [p for s in seen for p in s["phrases"]]
    assert len(phrases) == 90 == len(set(phrases))


async def _open_morning(w):
    out = await w.u.text("Настрой на день")
    assert len(out) == 1
    return True


async def test_missed_morning(w):
    await w.setup(ai=False)
    await w.stop()
    w.f.now = at(2026, 12, 29, 9, 0)  # опоздание два часа
    await w.start()
    assert "Сегодня чуть позже" in (await w.u.until("чуть позже"))["text"]
    await w.stop()
    n = len(w.f.calls)
    w.f.now = at(2026, 12, 30, 10, 30)  # три с половиной часа: не приходит
    await w.start()
    await w.beat()
    assert not [m for m in w.u.since(n) if "По мотивам" in m["text"] or "Практика" in m["text"]]


async def test_send_failure_retries_once(w):
    await w.setup(ai=False)
    w.f.fail["sendMessage"] = [(500, "Internal"), (502, "Bad Gateway")]
    w.f.now = at(2026, 12, 29, 7, 0)
    await w.beat()
    w.f.now += timedelta(seconds=61)
    await w.beat()
    w.f.now += timedelta(seconds=61)
    await w.wait(lambda: w.sql("SELECT 1 FROM sent WHERE kind='morning' AND day='2026-12-29'"))
    await w.beat()
    assert len([m for m in w.u.since(0) if "По мотивам" in m["text"] or "Практика дня" in m["text"]]) == 1


async def test_settings_time_and_off(w):
    u = w.u
    await w.setup(ai=False)
    await u.text("Настройки")
    await u.press("Утро: 9:00")
    await u.press("Своё время")
    assert "Подойдёт время" in texts(await u.text("23:00"))
    await u.text("7:30")
    assert "Утро: 7:30" in str(w.u.since(0)[-1])
    w.f.now = at(2026, 12, 29, 5, 30)
    await w.wait(lambda: w.sql("SELECT 1 FROM sent WHERE kind='morning' AND day='2026-12-29'"))
    # перенос на позже в тот же день второго сообщения не даёт
    await u.text("Настройки")
    await u.press("Утро: 7:30")
    await u.press("10:00")
    w.f.now = at(2026, 12, 29, 8, 0)
    await w.beat()
    assert len(w.sql("SELECT 1 FROM sent WHERE kind='morning' AND status='sent'")) == 1
    await u.text("Настройки")
    await u.press("Утро: 10:00")
    await u.press("Выключить")
    w.f.now = at(2026, 12, 30, 8, 0)
    await w.beat()
    assert len(w.sql("SELECT 1 FROM sent WHERE kind='morning' AND status='sent'")) == 1


# --- цели
async def add_goal(w, text, sphere="Дом"):
    await w.u.text(f"Цель: {text}")
    await w.u.press("Подходит")
    await w.u.press(sphere)


async def test_goal_life(w):
    u = w.u
    await w.setup()
    await u.text("Цели")
    await u.press("Новая цель")
    out = await u.text("Светлый дом у парка")
    assert "У меня есть светлый дом" in texts(out)
    out = await u.press("Другой вариант")
    assert "Я живу в светлом доме" in texts(out)
    await u.press("Написать по-своему")
    await u.text("Мой дом <светлый>")
    await u.press("Дом")
    await u.press("Позже")
    out = await u.press("Изменить")
    await u.press("План на случай помех")
    await u.text("Если устану, то отложу на утро")
    assert w.sql("SELECT text, phrase, plan, sphere, status FROM goals") == [
        ("Светлый дом у парка", "Мой дом <светлый>", "Если устану, то отложу на утро", "home", "active")]
    await u.press("Получилось")
    assert w.sql("SELECT status FROM goals") == [("done",)]
    await u.text("Цели")
    await u.press("Достигнутые: 1")
    await u.press("Светлый дом у парка")
    await u.press("Удалить")
    await u.press("Удалить")
    assert w.sql("SELECT * FROM goals") == []


async def test_sixth_goal_goes_later(w):
    await w.setup()
    for i in range(6):
        await add_goal(w, f"номер {i}")
    assert [r[0] for r in w.sql("SELECT status FROM goals ORDER BY id")] == ["active"] * 5 + ["later"]


async def test_goal_is_saved_before_questions_finish(w):
    await w.setup()
    await w.u.text("Цель: бегать по утрам")
    await w.u.text("Дневник")
    assert w.sql("SELECT text, phrase FROM goals") == [("бегать по утрам", "бегать по утрам")]


async def test_recite_step_and_evening(w):
    u = w.u
    await w.setup()
    await add_goal(w, "первая")
    await add_goal(w, "вторая")
    await add_goal(w, "третья")
    await u.text("Цели")
    await u.press("Проговорить цели")
    old = u.find("Сказано вслух")
    await u.press("Сказано вслух")
    await u.voice()  # голосом тоже считается
    out = await u.raw(*old)
    assert "устарела" in texts(out)
    out = await u.press("Пропустить")
    assert "маленький шаг" in texts(out)
    await u.text("Позвонить риелтору")
    assert w.sql("SELECT recited, step FROM days WHERE recited=1") == [(1, "Позвонить риелтору")]
    w.f.now = at(2026, 12, 28, 19, 0)
    await w.wait(lambda: w.sql("SELECT 1 FROM sent WHERE kind='evening' AND status='sent'"))
    question = u.since(0)[-1]
    assert "риелтор" not in question["text"]  # на заблокированном экране не видно
    await u.text("День был хороший")
    assert "риелтору" in texts(await u.press("Радость"))
    await u.press("Получилось")
    assert w.sql("SELECT mood, step_status FROM days WHERE step IS NOT NULL") == [("joy", "yes")]


# --- дневник
async def test_five_entries_keep_order_and_night_belongs_to_yesterday(w):
    u = w.u
    await w.setup()
    w.f.now = at(2026, 12, 28, 19, 0)
    await w.wait(lambda: w.sql("SELECT 1 FROM sent WHERE kind='evening' AND status='sent'"))
    for i in range(5):
        out = await u.text(f"мысль {i}")
        assert bool(out) == (i == 0)  # дальше бот только ставит реакцию
        tick_to(w.f, minutes=1)
    w.f.now = at(2026, 12, 28, 23, 30)  # 1:30 ночи по Киеву
    await u.text("ночная")
    rows = w.sql("SELECT text, day FROM diary ORDER BY id")
    assert rows == [(f"мысль {i}", "2026-12-28") for i in range(5)] + [("ночная", "2026-12-28")]
    assert len([1 for m, _ in w.f.calls if m == "setMessageReaction"]) == 5
    w.f.now = at(2026, 12, 29, 3, 0)
    assert "Сохранено в дневник" in texts(await u.text("утренняя"))
    assert w.sql("SELECT day FROM diary WHERE text='утренняя'") == [("2026-12-29",)]


async def test_evening_skipped_if_already_written(w):
    await w.setup()
    w.f.now = at(2026, 12, 28, 17, 0)
    await w.u.text("Дневник")
    await w.u.press("Записать")
    await w.u.text("уже пишу про день")
    w.f.now = at(2026, 12, 28, 19, 0)
    q = "SELECT status FROM sent WHERE kind='evening' AND day='2026-12-28'"
    await w.wait(lambda: w.sql(q))
    assert w.sql(q) == [("skipped",)]


async def test_free_text_buttons_edit_and_long(w):
    u = w.u
    await w.setup()
    await u.text("Хочу <жить> у моря")
    first = u.last
    await u.press("Сделать целью")
    assert w.sql("SELECT text FROM goals") == [("Хочу <жить> у моря",)]
    assert "карточку" in texts(await u.edit(first, "Хочу жить в горах"))
    assert w.sql("SELECT text FROM diary") == [("Хочу жить в горах",)]
    long = "&" * 4096
    await u.text("Дневник")
    await u.text(long)
    await u.text("Дневник")
    await u.press("Последние записи")
    out = await u.press("1")
    assert "".join(m["text"] for m in out).count("&") == 4096
    await u.press("Удалить")
    await u.press("Удалить")
    assert w.sql("SELECT COUNT(*) FROM diary") == [(1,)]


async def test_crisis_words(w):
    await w.setup()
    out = await w.u.text("Я больше не хочу жить")
    assert "112" in texts(out) and "Нарисовать" not in str(out)
    assert w.sql("SELECT COUNT(*) FROM diary") == [(1,)]


async def test_voice_and_other_types(w):
    u = w.u
    await w.setup()
    assert "1:24" in texts(await u.voice(84))
    out = await u.press("Послушать")
    assert out[0]["method"] == "sendVoice"
    assert w.sql("SELECT kind, duration FROM diary") == [("voice", 84)]
    msg = w.f.message(sticker={"file_id": "s", "file_unique_id": "s", "type": "regular", "width": 1, "height": 1,
                               "is_animated": False, "is_video": False})
    assert "не сохраняется" in texts(await u._do(message=msg))


async def test_search(w):
    u = w.u
    await w.setup()
    for t in ("Маленький домик у озера", "Ещё один день", "Просто запись"):
        await u.text(t)

    async def find(q):
        await u.text("Дневник")
        await u.press("Найти")
        return texts(await u.text(q))

    assert "домик" in await find("ДОМ")
    assert "Ещё один" in await find("еще")
    assert "Ничего не нашлось" in await find("вертолёт")
    assert "две буквы" in await find("а")


async def test_week_review_counts(w):
    u = w.u
    await w.setup()
    for d, mood in ((29, "Радость"), (30, "Грусть"), (31, "Радость")):
        w.f.now = at(2026, 12, d, 12, 0)
        await u.text("Дневник")
        await u.press("Записать")
        await u.text(f"запись {d}")
        await u.press(mood)
    n_ai = len(w.f.ai_requests)
    w.f.now = at(2027, 1, 3, 16, 0)
    m = await u.until("Твоя неделя")
    assert "3 дня из 7" in m["text"] and "радость 2" in m["text"] and "грусть 1" in m["text"]
    out = await u.press("Перечитать неделю")
    assert texts(out).index("запись 29") < texts(out).index("запись 31")
    assert len(w.f.ai_requests) == n_ai
    await u.text("Возьму прогулки")
    assert w.sql("SELECT COUNT(*) FROM diary") == [(4,)]


async def test_db_error_is_not_reported_as_saved(w):
    await w.setup()
    import sqlite3
    c = sqlite3.connect(w.data / "affirmation.db")
    c.execute("CREATE TRIGGER t BEFORE INSERT ON diary BEGIN SELECT RAISE(ABORT, 'disk'); END")
    c.commit()
    c.close()
    out = await w.u.text("важное")
    assert "Не получилось сохранить" in texts(out) and "Сохранено" not in texts(out)


async def test_offline_messages_saved_in_order_and_not_twice(w):
    await w.setup()
    await w.stop()
    for i in range(4):
        await w.f.push(message=w.f.message(text=f"офлайн {i}"))
        tick_to(w.f, minutes=1)
    backlog = list(w.f.updates)
    tick_to(w.f, hours=1)
    await w.start()
    await w.f.settle(backlog[-1]["update_id"])
    want = [(f"офлайн {i}",) for i in range(4)]
    assert w.sql("SELECT text FROM diary ORDER BY id") == want
    for up in backlog:  # Telegram повторяет неподтверждённое
        await w.f.settle(await w.f.push(message=up["message"]))
    assert w.sql("SELECT text FROM diary ORDER BY id") == want


async def test_repeated_update_does_not_answer_next_question(w):
    u = w.u
    await u.text("/start")
    await u.press("Начать")
    await u.press("Пропустить")
    await u.press("Да, верно")
    await u.press("Нет, без ИИ")
    await u.text("первый ответ")
    n = len(w.f.calls)
    w.f.updates.append({"update_id": w.f.next_update - 1, "message": u.last})  # тот же номер обновления
    w.f.wake.set()
    await asyncio.sleep(0.3)
    assert len(w.f.calls) == n
    assert json.loads(w.sql("SELECT answers FROM point_a")[0][0]) == {"life": "первый ответ"}


async def test_waits_for_telegram_at_start(w):
    await w.stop()
    w.f.fail["deleteWebhook"] = [(502, "Bad Gateway")]
    await w.start()
    await w.wait(lambda: not w.f.fail["deleteWebhook"])
    await asyncio.sleep(2.2)
    assert await w.u.text("/start")


async def test_long_downtime_notice(w):
    await w.setup()
    await w.stop()
    tick_to(w.f, hours=30)
    await w.start()
    await w.u.until("больше суток")


async def test_backup_failure_does_not_stop_morning(w):
    await w.setup(ai=False)
    import shutil
    shutil.rmtree(w.data / "backups")
    (w.data / "backups").write_text("не папка")
    w.f.now = at(2026, 12, 29, 7, 0)
    await w.wait(lambda: w.sql("SELECT 1 FROM sent WHERE kind='morning' AND day='2026-12-29'"))


# --- картинки
async def test_draw_by_request_and_put_on_board(w):
    u = w.u
    await w.setup()
    await u.text("Создай изображение дома у моря")
    done = await u.until("Готово. Осталось")
    assert "9" in done["text"] and done["data"]
    body = w.f.img_requests[0]["body"]
    assert "дома у моря" in body["input"][0]["text"] and body["store"] is False
    assert not w.sql("SELECT * FROM diary")
    await u.press("На карту")
    out = await u.press("Дом")
    assert "заполнено 1 из 8" in texts(out)
    assert Image.open(BytesIO(out[-1]["data"])).size[0] > 1500


async def test_no_double_charge(w):
    u = w.u
    await w.setup()
    await u.text("море")
    await u.press("Нарисовать")
    w.f.img_gate.clear()
    m, data = u.find("Отправить запись")
    await u.raw(m, data)
    assert "уже рисуется" in texts(await u.raw(m, data))
    await u.text("мысль, пока рисуется")  # бот не зависает
    assert w.sql("SELECT COUNT(*) FROM diary") == [(2,)]
    w.f.img_gate.set()
    await u.until("Готово. Осталось")
    assert len(w.f.img_requests) == 1


async def test_daily_and_monthly_limits(w):
    await w.stop()
    w.env.update(IMAGES_PER_DAY="2", IMAGES_PER_MONTH="3")
    await w.start()
    await w.setup()

    async def draw(n):
        await w.u.text("Нарисуй лес")
        await w.wait(lambda: w.sql("SELECT COUNT(*) FROM images")[0][0] == n and not w.sql("SELECT 1 FROM drawing"))

    await draw(1)
    await draw(2)
    assert "на сегодня исчерпан" in texts(await w.u.text("Нарисуй лес"))
    w.f.now = at(2026, 12, 29, 10)
    await draw(3)
    assert "на этот месяц исчерпан" in texts(await w.u.text("Нарисуй лес"))
    assert len(w.f.img_requests) == 3


@pytest.mark.parametrize("status,body,expect", [
    (500, {}, "сервис не отвечает"),
    (429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "rate"}}, "сервис не отвечает"),
    (403, {"error": {"code": 403, "message": "API key not valid"}}, "ключом или балансом"),
    (402, {}, "ключом или балансом"),
    (400, {"error": {"code": "prohibited_content", "message": "x"}}, "не берётся"),
    (200, {"steps": []}, "не берётся"),
    (200, {"steps": [{"type": "model_output", "content": [{"type": "image", "data": "!!!"}]}]}, "сервис не отвечает"),
    (200, {"steps": [{"type": "model_output", "content": [{"type": "image", "data": "aGVsbG8="}]}]},
     "сервис не отвечает"),
])
async def test_image_failures(w, status, body, expect):
    await w.setup()
    w.f.img_answer = lambda _: (status, body)
    await w.u.text("Нарисуй озеро")
    await w.u.until(expect)
    assert not w.sql("SELECT 1 FROM drawing")
    w.f.img_answer = None
    if expect != "не берётся":
        await w.u.press("Попробовать ещё раз")
        await w.u.until("Готово. Осталось")


async def test_restart_while_drawing(w):
    await w.setup()
    w.f.img_gate.clear()
    await w.u.text("Нарисуй озеро")
    await w.wait(lambda: w.f.img_requests)
    await w.restart()
    w.f.img_gate.set()
    await w.u.until("картинка не дорисована")
    assert len(w.f.img_requests) == 1  # сам второй раз не платит
    await w.u.press("Попробовать ещё раз")
    await w.u.until("Готово. Осталось")


async def test_photos_center_gallery_replace(w):
    u = w.u
    await w.setup()
    await u.text("Карта желаний")
    await u.press("\\+ Я")
    assert "только фото" in texts(await u.text("я"))
    out = await u.photo()
    assert "заполнено 0 из 8" in texts(out)
    await u.photo(picture((0, 90, 200), (3000, 1000), "PNG"), caption="Мой <город>")
    await u.press("На карту")
    await u.press("Путешествия")
    await u.photo()
    await u.press("На карту")
    await u.press("Путешествия")
    assert "заполнено 1 из 8" in texts(await u.press("Заменить"))
    out = await u.press("Все картинки")
    assert "1 из 3" in texts(out)
    out = await u.press("Раньше")
    assert "2 из 3" in texts(out) and "Мой <город>" in texts(out) and out[0]["method"] == "editMessageMedia"
    await u.press("Удалить")
    await u.press("Удалить")
    assert w.sql("SELECT COUNT(*) FROM images") == [(2,)]
    assert len(list((w.data / "media").iterdir())) == 2
    assert "Не получилось открыть" in texts(await u.photo(b"not an image"))


async def test_photo_metadata_removed(w):
    await w.setup()
    im = Image.new("RGB", (300, 200))
    ex = im.getexif()
    ex[0x0112] = 6
    ex.get_ifd(0x8825)[1] = "N"
    b = BytesIO()
    im.save(b, "JPEG", exif=ex)
    await w.u.photo(b.getvalue())
    saved = Image.open(next((w.data / "media").iterdir()))
    assert saved.size == (200, 300) and not dict(saved.getexif())


async def test_no_keys_still_useful(w):
    await w.stop()
    w.env.update(ANTHROPIC_API_KEY="", GEMINI_API_KEY="")
    await w.start()
    await w.setup()
    assert "не подключено" in texts(await w.u.text("Нарисуй дом"))
    out = await w.u.text("Цель: учить испанский")
    assert "Как проговаривать" in texts(out)
    await w.u.press("Оставить как есть")
    await w.u.press("Развитие")
    assert len(await w.u.text("Настрой на день")) == 1
    assert "нет ключа" in texts(await w.u.text("Настройки"))


# --- ИИ
async def test_ai_gets_only_goals_and_point_a(w):
    u = w.u
    await u.text("/start")
    await u.press("Начать")
    await u.text("ИМЯСЕКРЕТ")
    await u.press("Да, верно")
    await u.press("Можно")
    await u.text("точкаа")
    await u.press("Закончить")
    await u.press("Позже")
    await u.text("ДНЕВНИКСЕКРЕТ")
    await add_goal(w, "моя цель")
    out = await u.text("Настрой на день")
    assert "Я выбираю шаг" in texts(out)
    sent = json.dumps([r["body"] for r in w.f.ai_requests + w.f.img_requests], ensure_ascii=False)
    assert "моя цель" in sent and "точкаа" in sent
    assert "ИМЯСЕКРЕТ" not in sent and "ДНЕВНИКСЕКРЕТ" not in sent
    r = w.f.ai_requests[-1]
    assert r["body"]["fallbacks"] == "default" and r["body"]["output_config"]["effort"] == "low"
    assert "server-side-fallback-2026-07-01" in r["headers"]["anthropic-beta"]
    assert "temperature" not in r["body"]


@pytest.mark.parametrize("answer", [
    lambda b: (500, {"type": "error", "error": {"type": "api_error", "message": "x"}}),
    lambda b: (401, {"type": "error", "error": {"type": "authentication_error", "message": "x"}}),
    lambda b: (200, Fake.ai_message({"affirmations": []}, "refusal")),
    lambda b: (200, {**Fake.ai_message({}), "content": []}),
    lambda b: (200, {**Fake.ai_message({}), "content": [{"type": "text", "text": '{"affirm'}]}),
    lambda b: (200, Fake.ai_message({"affirmations": ["Я уверена в себе", "Вселенная всё даст", "Я всё сделал сам"],
                                     "phrases": ["Я богат"]})),
])
async def test_ai_failure_falls_back(w, answer):
    await w.setup()
    w.f.ai_answer = answer
    out = await w.u.text("Цель: дом")
    assert "Как проговаривать" in texts(out)
    out = texts(await w.u.text("Настрой на день"))
    assert "уверена" not in out and "Вселенная" not in out and "сделал" not in out
    assert len(json.loads(w.sql("SELECT morning FROM days WHERE morning IS NOT NULL")[0][0])["phrases"]) == 3


async def test_ai_off_and_limit(w):
    await w.setup(ai=False)
    await w.u.text("Цель: дом")
    await w.u.text("Настрой на день")
    assert not w.f.ai_requests


# --- данные
async def test_export_matches_database(w):
    u = w.u
    await w.setup()
    for i in range(7):
        await u.text(f"запись {i}")
    await u.voice()
    await u.photo()
    await add_goal(w, "дом")
    await u.text("Настройки")
    await u.press("Выгрузить всё")
    out = await u.press("Выгрузить")
    z = zipfile.ZipFile(BytesIO(out[-1]["data"]))
    data = json.loads(z.read("data.json"))
    assert len(data["diary"]) == 8 == w.sql("SELECT COUNT(*) FROM diary")[0][0]
    assert len([n for n in z.namelist() if n.startswith("media/")]) == 2
    text = z.read("zapisi.txt").decode()
    assert all(f"запись {i}" in text for i in range(7)) and "дом" in text
    assert not list(w.data.glob("export-*"))


async def test_wipe_leaves_nothing(w):
    u = w.u
    await w.setup()
    await u.text("СОВСЕМСЕКРЕТНО")
    await u.photo()
    await u.voice()
    await w.wait(lambda: list((w.data / "backups").glob("*.db")))
    await u.text("Настройки")
    await u.press("Удалить всё")
    await u.press("Удалить всё")
    assert "осталось на месте" in texts(await u.text("нет"))
    assert w.sql("SELECT COUNT(*) FROM diary")[0][0] == 2
    await u.text("Настройки")
    await u.press("Удалить всё")
    await u.press("Удалить всё")
    await u.text("удалить")
    await w.beat()
    for p in w.data.rglob("*"):
        if p.is_file():
            assert "СОВСЕМСЕКРЕТНО".encode() not in p.read_bytes(), p
    assert not list((w.data / "media").iterdir())
    assert "личный бот" in texts(await u.text("/start"))


async def test_backup_daily_and_restore(w):
    await w.setup()
    await w.u.text("до копии")
    for i in range(9):
        w.f.now = at(2027, 1, 1 + i, 12)
        name = f"affirmation-2027-01-{1 + i:02d}.db"
        await w.wait(lambda n=name: (w.data / "backups" / n).exists())
    files = sorted((w.data / "backups").glob("*.db"))
    assert len(files) == 7
    await w.stop()
    (w.data / "affirmation.db").unlink()
    for x in w.data.glob("affirmation.db-*"):
        x.unlink()
    files[-1].rename(w.data / "affirmation.db")
    await w.start()
    assert "до копии" in texts(await w.u.text("Дневник") and await w.u.press("Последние записи"))


async def test_every_screen_and_old_buttons(w):
    u = w.u
    await w.setup()
    for item in ("Настрой на день", "Цели", "Карта желаний", "Дневник", "Обо мне", "Настройки"):
        assert await u.text(item)
    for data in ("goal:open:999", "note:open:999", "img:put:999", "f:1:ok", "мусор", "goal", "cell:zzz",
                 "set:morning:99-99", "week:x:0", "note:open:abc", "retry:9:same", "clear:home", "me:ver:9", "mood:1", "gal:x"):
        out = await u.raw(u.f.messages[max(u.f.messages)], data)
        assert out, data
        assert "пошло не так" not in texts(out), data
    assert "Что умеет" in texts(await u.text("/help"))
    assert "Что умеет" in texts(await u.text("/unknown"))
    assert "отменено" in texts(await u.text("/cancel"))


# --- по итогам проверки безопасности
async def test_wipe_during_morning_request_and_leftover_export(w):
    u = w.u
    await w.setup()
    await add_goal(w, "СТАРАЯЦЕЛЬ")
    (w.data / "export-old").mkdir()
    (w.data / "export-old" / "a.zip").write_bytes(b"x")
    gate = asyncio.Event()
    real = w.f.anthropic

    async def slow(r):
        await gate.wait()
        return await real(r)
    w.f.anthropic = slow
    w.f.now = at(2026, 12, 29, 7, 0)  # утро начинает готовиться и ждёт модель
    await w.beat()
    await u.text("Настройки")
    await u.press("Удалить всё")
    await u.press("Удалить всё")
    n = len(w.f.calls)
    await u.text("УДАЛИТЬ")
    gate.set()
    await w.beat(20)
    assert [m["text"][:12] for m in w.u.since(n)] == ["Всё удалено "]
    assert not w.sql("SELECT * FROM days") and not w.sql("SELECT * FROM used_content")
    assert not list(w.data.glob("export-*"))


async def test_failed_attempts_are_limited(w):
    await w.stop()
    w.env.update(IMAGES_PER_DAY="2")
    await w.start()
    await w.setup()
    w.f.img_answer = lambda _: (500, {})
    for _ in range(8):
        await w.u.text("Нарисуй лес")
        await w.wait(lambda: not w.sql("SELECT 1 FROM drawing"))
    assert len(w.f.img_requests) == 4


async def test_diary_goes_to_image_service_only_after_consent(w):
    await w.setup(ai=False)
    await w.u.text("личное и важное")
    assert "Google" in texts(await w.u.press("Нарисовать"))
    assert not w.f.img_requests
    await w.u.press("Описать отдельно")
    await w.u.text("тихое озеро")
    await w.u.until("Готово. Осталось")
    assert "личное" not in json.dumps([r["body"] for r in w.f.img_requests], ensure_ascii=False)


async def test_disk_error_does_not_block_drawing(w):
    await w.setup()
    (w.data / "media").rmdir()
    (w.data / "media").write_text("")
    await w.u.text("Нарисуй лес")
    await w.u.until("ошибка на сервере")
    (w.data / "media").unlink()
    (w.data / "media").mkdir()
    await w.u.press("Попробовать ещё раз")
    await w.u.until("Готово. Осталось")
    assert not w.sql("SELECT * FROM prompts")


async def test_huge_photo_is_refused_without_decoding(w):
    await w.setup()
    b = BytesIO()
    Image.new("L", (9000, 9000)).save(b, "PNG")
    assert "мегапикселей" in texts(await w.u.photo(b.getvalue()))
    b = BytesIO()
    Image.new("RGB", (7000, 7000), (9, 9, 9)).save(b, "JPEG")
    assert "сохранено" in texts(await w.u.photo(b.getvalue()))


async def test_ai_retry_is_counted(w):
    await w.setup()
    w.f.ai_answer = lambda b: (529, {"type": "error", "error": {"type": "overloaded_error", "message": "x"}})
    await w.u.text("Цель: дом")
    assert len(w.f.ai_requests) == 1  # человек ждёт: без повторов
    w.f.now = at(2026, 12, 29, 6, 50)  # утро готовится заранее: можно повторить
    await w.wait(lambda: w.sql("SELECT 1 FROM days WHERE morning IS NOT NULL"))
    assert len(w.f.ai_requests) == 3
    assert w.sql("SELECT n FROM usage WHERE kind='text' ORDER BY day") == [(1,), (2,)]


async def test_old_point_a_can_be_deleted(w):
    u = w.u
    await w.setup()
    await u.text("Обо мне")
    await u.press("Записать точку А заново")
    await u.text("новое начало")
    await u.press("Закончить")
    await u.press("Удалить прежние")
    await u.press("Удалить")
    assert [json.loads(r[0]) for r in w.sql("SELECT answers FROM point_a")] == [{"life": "новое начало"}]
