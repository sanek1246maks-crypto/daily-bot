"""Независимая проверка: необычный порядок действий, сбои посреди шага, старые кнопки, лимиты Telegram.

Каждый тест описывает ожидаемое поведение. Упал: ошибка воспроизведена.
"""
import asyncio
import json
import shutil
from datetime import datetime, timedelta, timezone

import main
import pytest
from fake import picture, tick_to

from aff.tone import crisis


def at(*a):
    return datetime(*a, tzinfo=timezone.utc)


def texts(msgs):
    return "\n---\n".join(m["text"] for m in msgs)


def u16(s: str) -> int:
    """Длина так, как её считает Telegram: эмодзи занимает две единицы."""
    return len(s.encode("utf-16-le")) // 2


def too_long(w):
    """Сообщения, которые настоящий Telegram отклонил бы по длине."""
    return [(m["method"], u16(m["text"])) for m in w.u.since(0)
            if u16(m["text"]) > (4096 if m["method"] in ("sendMessage", "editMessageText") else 1024)]


async def add_goal(w, text, sphere="Дом"):
    await w.u.text(f"Цель: {text}")
    await w.u.press("Подходит")
    await w.u.press(sphere)


async def draw(w, prompt="Нарисуй лес"):
    n = w.sql("SELECT COUNT(*) FROM images")[0][0]
    await w.u.text(prompt)
    await w.wait(lambda: w.sql("SELECT COUNT(*) FROM images")[0][0] > n and not w.sql("SELECT 1 FROM drawing"))
    await w.beat(3)


async def evening(w):
    w.f.now = at(2026, 12, 28, 19, 0)
    await w.wait(lambda: w.sql("SELECT 1 FROM sent WHERE kind='evening' AND status='sent'"))
    await w.beat(3)


# --- знакомство
async def test_double_tap_in_setup_does_not_offer_dead_menu(w):
    u = w.u
    await u.text("/start")
    old = u.find("Начать")
    await u.press("Начать")
    out = await u.raw(*old)  # второе касание той же кнопки
    if any("keyboard" in (m["markup"] or {}) for m in out):  # меню показано, значит оно должно работать
        await u.text("Настройки")
    assert w.sql("SELECT value FROM settings WHERE key='name'") != [("Настройки",)]


async def test_setup_next_day_old_button_leads_back_to_setup(w):
    u = w.u
    await u.text("/start")
    await u.press("Начать")
    await u.press("Пропустить")
    await u.press("Да, верно")
    tick_to(w.f, hours=25)
    out = await u.press("Можно")
    more = await u.text("Цели")
    assert not w.sql("SELECT text FROM diary"), "кнопка меню записана в дневник как мысль"
    assert "/start" in texts(out + more) or "ИИ-сервис" in texts(out + more)


# --- точка А
@pytest.mark.parametrize("leave", ["Отмена", "Закончить", "меню"])
async def test_point_a_again_then_leave_keeps_old_answers(w, leave):
    u = w.u
    await u.text("/start")
    await u.press("Начать")
    await u.press("Пропустить")
    await u.press("Да, верно")
    await u.press("Нет, без ИИ")
    await u.text("Живу у моря")
    await u.press("Закончить")
    await u.press("Позже")
    await u.text("Обо мне")
    await u.press("Записать точку А заново")
    await (u.text("Цели") if leave == "меню" else u.press(leave))
    assert "Живу у моря" in texts(await u.text("Обо мне"))


async def test_search_opens_the_version_it_found(w):
    u = w.u
    await w.setup(ai=False)
    for answer in ("Работаю бухгалтером", "Теперь пеку хлеб"):
        await u.text("Обо мне")
        await u.press("Записать точку А заново")
        await u.text(answer)
        await u.press("Закончить")
    await u.text("Дневник")
    await u.press("Найти")
    assert "бухгалтером" in texts(await u.text("бухгалтер"))
    assert "бухгалтером" in texts(await u.press("1"))


async def test_cancel_in_setup_stops_the_question(w):
    u = w.u
    await u.text("/start")
    await u.press("Начать")
    assert "/start" in texts(await u.text("/cancel"))
    await u.text("Купить хлеба")
    assert not w.sql("SELECT value FROM settings WHERE key='name'")


# --- «напиши ещё раз»: следующий текст должен быть ответом, а не записью в дневник
async def test_time_typed_again_after_mistake(w):
    u = w.u
    await w.setup(ai=False)
    await u.text("Настройки")
    await u.press("Утро: 9:00")
    await u.press("Своё время")
    assert "Напиши, например" in texts(await u.text("в 7:30"))
    out = await u.text("7:30")
    assert "Сохранено в дневник" not in texts(out)
    assert w.sql("SELECT value FROM settings WHERE key='morning'") == [("07:30",)]


async def test_goal_typed_shorter_after_too_long(w):
    u = w.u
    await w.setup(ai=False)
    await u.text("Цели")
    await u.press("Новая цель")
    assert "Напиши короче" in texts(await u.text("дом " * 300))
    out = await u.text("Дом у моря")
    assert "Сохранено в дневник" not in texts(out)
    assert w.sql("SELECT text FROM goals") == [("Дом у моря",)]


async def test_search_typed_again_when_nothing_found(w):
    u = w.u
    await w.setup(ai=False)
    await u.text("Мой дом")
    await u.text("Дневник")
    await u.press("Найти")
    assert "Попробуй часть слова" in texts(await u.text("домик"))
    out = await u.text("дом")
    assert "Нашлось" in texts(out)


async def test_photo_goes_to_cell_after_bot_asked_for_it(w):
    u = w.u
    await w.stop()
    w.env.update(GEMINI_API_KEY="")
    await w.start()
    await w.setup(ai=False)
    await u.text("Карта желаний")
    await u.press("\\+ Дом")
    assert "оно встанет на карту" in texts(await u.text("дом у моря"))
    await u.photo()
    assert w.sql("SELECT cell FROM board") == [("home",)]


# --- вечер
@pytest.mark.parametrize("request_,table", [("Нарисуй дом у моря", "drawing"), ("Цель: выучить испанский", "goals")])
async def test_help_phrases_work_after_day_is_closed(w, request_, table):
    u = w.u
    await w.setup()
    await evening(w)
    await u.text("День был хороший")
    await u.press("Радость")
    w.f.img_gate.clear()
    out = await u.text(request_)
    rows = w.sql(f"SELECT * FROM {table}")
    w.f.img_gate.set()
    assert rows and out


@pytest.mark.parametrize("kind,now", [("evening", at(2026, 12, 28, 19, 0)), ("weekly", at(2027, 1, 3, 16, 0))])
async def test_one_send_failure_delays_question_for_a_minute_not_half_an_hour(w, kind, now):
    await w.setup(ai=False)
    w.f.now = now - timedelta(minutes=1)
    await w.beat()
    w.f.fail["sendMessage"] = [(502, "Bad Gateway")]
    w.f.now = now
    await w.wait(lambda: not w.f.fail["sendMessage"])
    for _ in range(5):
        w.f.now += timedelta(seconds=61)
        await w.beat(4)
    assert w.sql("SELECT status FROM sent WHERE kind=? AND day=?", kind, now.date().isoformat()) == [("sent",)]


async def test_step_is_asked_in_the_evening_even_if_mood_was_set_at_noon(w):
    u = w.u
    await w.setup()
    await add_goal(w, "дом")
    await u.text("Дневник")
    await u.press("Записать")
    await u.text("Дневная мысль")
    await u.press("Радость")
    await u.text("Цели")
    await u.press("Проговорить цели")
    await u.press("Сказано вслух")
    await u.text("Позвонить риелтору")
    await evening(w)
    out = await u.text("Вечерняя мысль")
    seen = texts(out)
    assert "риелтору" in seen, f"ответ бота: {seen!r}"


async def test_weekly_answer_does_not_cancel_evening_question(w):
    await w.setup(ai=False)
    w.f.now = at(2027, 1, 3, 16, 0)
    await w.wait(lambda: w.sql("SELECT 1 FROM sent WHERE kind='weekly' AND status='sent'"))
    await w.beat(3)
    await w.u.text("Возьму прогулки")
    w.f.now = at(2027, 1, 3, 19, 0)
    await w.wait(lambda: w.sql("SELECT 1 FROM sent WHERE kind='evening' AND day='2027-01-03'"))
    assert w.sql("SELECT status FROM sent WHERE kind='evening' AND day='2027-01-03'") == [("sent",)]


async def test_goals_said_by_voice_do_not_cancel_evening_question(w):
    u = w.u
    await w.setup()
    await add_goal(w, "дом")
    w.f.now = at(2026, 12, 28, 17, 0)
    await u.text("Цели")
    await u.press("Проговорить цели")
    await u.voice()
    await u.press("Сегодня без шага")
    w.f.now = at(2026, 12, 28, 19, 0)
    # День обязателен: знакомство само записывает вчерашний вечер как skipped.
    q = "SELECT status FROM sent WHERE kind='evening' AND day='2026-12-28'"
    await w.wait(lambda: w.sql(q))
    assert w.sql(q) == [("sent",)]


async def test_photo_caption_in_the_evening_is_kept_with_the_diary(w):
    u = w.u
    await w.setup(ai=False)
    await evening(w)
    await u.photo(caption="Лучший день года, гуляли у реки")
    await u.text("Дневник")
    await u.press("Найти")
    assert "Нашлось" in texts(await u.text("гуляли"))


# --- часовой пояс
async def test_confirming_timezone_at_nine_does_not_eat_the_morning(w):
    u = w.u
    await w.setup(ai=False)
    await w.stop()
    # Планировщик реже обычного для стенда: в работе он тоже срабатывает раз в 20 секунд, а не между двумя запросами.
    w.task = w.f.bot_task = asyncio.create_task(main.run(w.config(), w.f.clock, period=0.4))
    w.f.now = at(2026, 12, 29, 6, 59)
    await u.text("Настройки")
    await u.press("Часовой пояс")
    w.f.now = at(2026, 12, 29, 7, 1)  # 9:01, утро ждёт конца сценария
    await asyncio.sleep(0.5)
    await u.press("Да, верно")
    for _ in range(3):
        w.f.now += timedelta(minutes=1)
        await asyncio.sleep(0.5)
    assert w.sql("SELECT status FROM sent WHERE kind='morning' AND day='2026-12-29'") == [("sent",)]


async def test_picture_limit_resets_at_local_midnight(w):
    await w.stop()
    w.env.update(IMAGES_PER_DAY="1")
    await w.start()
    await w.setup(ai=False)
    await draw(w)
    assert "Завтра можно" in texts(await w.u.text("Нарисуй лес"))
    w.f.now = at(2026, 12, 28, 22, 30)  # 0:30 следующего дня по Киеву
    assert "исчерпан" not in texts(await w.u.text("Нарисуй лес"))


# --- картинки: сбои и старые кнопки
async def test_paid_picture_is_not_lost_when_sending_fails(w):
    await w.setup()
    w.f.fail["sendPhoto"] = [(502, "Bad Gateway")]
    n = len(w.f.calls)
    await w.u.text("Нарисуй лес")
    await w.wait(lambda: w.sql("SELECT 1 FROM images"))
    await asyncio.sleep(1)
    out = [m for m in w.u.since(n) if "Рисую" not in m["text"]]
    assert out, "после «Рисую» бот молчит, хотя картинка готова и лежит во «Всех картинках»"


async def test_disk_error_does_not_block_drawing_forever(w):
    await w.setup()
    shutil.rmtree(w.data / "media")
    n = len(w.f.calls)
    await w.u.text("Нарисуй лес")
    await w.wait(lambda: w.f.img_requests)
    await asyncio.sleep(0.7)
    said = [m for m in w.u.since(n) if "Рисую" not in m["text"]]
    (w.data / "media").mkdir()
    tick_to(w.f, hours=3)
    out = await w.u.text("Нарисуй море")
    assert "уже рисуется" not in texts(out)
    assert said, "об ошибке не сказано"


async def test_old_retry_button_repeats_its_own_picture(w):
    u = w.u
    await w.setup()
    w.f.img_answer = lambda _: (500, {})
    await u.text("Нарисуй ЛЕС")
    await u.until("сервис не отвечает")
    first = u.find("Попробовать ещё раз")
    await u.text("Нарисуй МОРЕ")
    await w.wait(lambda: u.find("Попробовать ещё раз")[0]["message_id"] != first[0]["message_id"])
    w.f.img_answer = None
    n = len(w.f.img_requests)
    await u.raw(*first)
    await w.wait(lambda: len(w.f.img_requests) > n)
    assert "ЛЕС" in w.f.img_requests[-1]["body"]["input"][0]["text"]


async def test_old_remove_button_does_not_remove_another_picture(w):
    u = w.u
    await w.setup()

    async def put():
        await u.photo()
        await u.press("На карту")
        await u.press("Дом")

    await put()
    await u.press("Дом")  # клетка открыта: под первой картинкой «Убрать с карты»
    old = u.find("Убрать с карты")
    await put()
    await u.press("Заменить")
    second = w.sql("SELECT MAX(id) FROM images")[0][0]
    await u.raw(*old)
    assert w.sql("SELECT image_id FROM board WHERE cell='home'") == [(second,)]


async def test_goal_keeps_picture_when_extra_variant_is_deleted(w):
    u = w.u
    await w.setup()
    await add_goal(w, "дом")
    await u.press("Нарисовать")
    await w.wait(lambda: w.sql("SELECT COUNT(*) FROM images") == [(1,)])
    await u.until("Готово. Осталось")
    await u.press("Ещё вариант")
    await w.wait(lambda: w.sql("SELECT COUNT(*) FROM images") == [(2,)])
    await w.wait(lambda: len([m for m in u.since(0) if "Готово. Осталось" in m["text"]]) == 2)
    await u.press("Удалить")
    await u.press("Удалить")
    assert w.sql("SELECT COUNT(*) FROM images") == [(1,)]
    assert w.sql("SELECT image_id FROM goals") == [(1,)]


async def test_retry_button_survives_busy_answer(w):
    u = w.u
    await w.setup()
    w.f.img_answer = lambda _: (500, {})
    await u.text("Нарисуй ЛЕС")
    await u.until("сервис не отвечает")
    w.f.img_answer = None
    w.f.img_gate.clear()
    await u.text("Нарисуй МОРЕ")
    assert "Дождись" in texts(await u.press("Попробовать ещё раз"))
    w.f.img_gate.set()
    await u.until("Готово. Осталось")
    assert u.find("Попробовать ещё раз")


async def test_picture_follows_new_sphere_of_goal(w):
    u = w.u
    await w.setup()
    await add_goal(w, "дом")
    await u.press("Нарисовать")
    await u.until("Готово. Осталось")
    await u.text("Цели")
    await u.press("дом")
    await u.press("Изменить")
    await u.press("Сферу")
    await u.press("Путешествия")
    await u.press("На карту")
    assert w.sql("SELECT cell FROM board") == [("travel",)]


async def test_deleted_picture_leaves_board_and_goal_cleanly(w):
    u = w.u
    await w.setup()
    await add_goal(w, "дом")
    await u.press("Нарисовать")
    await u.until("Готово. Осталось")
    await u.press("На карту")
    await u.press("Дом")
    old = u.find("Убрать с карты")
    await u.press("Все картинки")
    await u.press("Удалить")
    await u.press("Удалить")
    assert w.sql("SELECT * FROM board") == [] and w.sql("SELECT image_id FROM goals") == [(None,)]
    assert await u.raw(*old)
    await u.text("Цели")
    assert "Скажи вслух" in texts(await u.press("Проговорить цели"))


async def test_thought_about_painting_is_saved_and_not_charged(w):
    await w.setup()
    await w.u.text("Нарисовать картину маслом было моей мечтой с детства")
    await w.beat()
    assert w.sql("SELECT COUNT(*) FROM diary") == [(1,)] and not w.f.img_requests


async def test_album_into_cell(w):
    u = w.u
    await w.setup()
    await u.text("Карта желаний")
    await u.press("\\+ Дом")
    for i in range(3):
        await u.photo(picture((i * 50, 0, 0)), media_group_id="g1")
    assert w.sql("SELECT cell, image_id FROM board") == [("home", 1)]
    assert w.sql("SELECT COUNT(*) FROM images") == [(3,)]


# --- голосовые
async def test_voice_saved_but_file_unavailable_is_not_reported_as_failure(w):
    await w.setup()

    class Gone(dict):
        def get(self, *_):  # getFile отвечает, а сам файл отдаёт 404
            return None

    w.f.files = Gone(w.f.files)
    out = await w.u.voice()
    assert w.sql("SELECT kind FROM diary") == [("voice",)]
    assert "пошло не так" not in texts(out)


@pytest.mark.parametrize("where", ["центр карты", "сфера цели"])
async def test_voice_hint_matches_the_question(w, where):
    u = w.u
    await w.setup()
    if where == "центр карты":
        await u.text("Карта желаний")
        await u.press("\\+ Я")
    else:
        await u.text("Цель: дом")
        await u.press("Подходит")
    assert "нужен текст" not in texts(await u.voice())


# --- сбой ответа, дубли
async def test_saved_entry_is_not_reported_as_failed(w):
    await w.setup(ai=False)
    w.f.fail["sendMessage"] = [(502, "Bad Gateway")]
    out = await w.u.text("важная мысль")
    assert w.sql("SELECT text FROM diary") == [("важная мысль",)]
    assert "Попробуй ещё раз" not in texts(out)


async def test_entries_survive_moving_to_a_new_bot(w):
    await w.setup(ai=False)
    first = w.f.next_id
    await w.u.text("старая запись")
    w.f.next_id = first  # у нового бота номера сообщений начинаются заново
    w.f.messages.clear()
    out = await w.u.text("новая запись")
    assert "Сохранено" in texts(out)
    assert w.sql("SELECT text FROM diary ORDER BY id") == [("старая запись",), ("новая запись",)]


# --- тяжёлые слова
@pytest.mark.parametrize("where", ["точка А", "вопрос с кнопками", "шаг"])
async def test_crisis_words_are_noticed_everywhere(w, where):
    u = w.u
    if where == "точка А":
        await u.text("/start")
        await u.press("Начать")
        await u.press("Пропустить")
        await u.press("Да, верно")
        await u.press("Нет, без ИИ")
    else:
        await w.setup()
        await add_goal(w, "дом")
        await u.text("Цели")
        await u.press("Проговорить цели")
        if where == "шаг":
            await u.press("Сказано вслух")
    assert "112" in texts(await u.text("Я не хочу жить"))


@pytest.mark.parametrize("text", ["Не хочу жить в съёмной квартире, хочу свой дом", "Не хочу жить в этом городе"])
def test_ordinary_wish_is_not_a_crisis(text):
    assert not crisis(text)


@pytest.mark.parametrize("text", ["жить не хочу", "мне не хочется больше жить", "не хочу більше жити", "жить не хочется"])
def test_crisis_word_order(text):
    assert crisis(text)


# --- правка
async def test_editing_point_a_answer_is_not_ignored_silently(w):
    u = w.u
    await u.text("/start")
    await u.press("Начать")
    await u.press("Пропустить")
    await u.press("Да, верно")
    await u.press("Нет, без ИИ")
    await u.text("Живу у моря")
    out = await u.edit(u.last, "Живу в горах")
    ans = json.loads(w.sql("SELECT answers FROM point_a")[0][0])
    assert ans["life"] == "Живу в горах" or out


# --- длина в UTF-16
E = "😀"


async def test_long_emoji_entry_opens(w):
    await w.setup(ai=False)
    await w.u.text(E * 2048)
    await w.u.text("Дневник")
    await w.u.press("Последние записи")
    await w.u.press("1")
    assert not too_long(w)


async def test_list_of_emoji_entries(w):
    await w.setup(ai=False)
    for i in range(5):
        w.f.now = at(2027, 1, 5 + i, 10)
        await w.beat(3)
        await w.u.text(E * 450)
    await w.u.text("Дневник")
    await w.u.press("Последние записи")
    assert not too_long(w)


async def test_about_and_goal_card_with_emoji(w):
    u = w.u
    await u.text("/start")
    await u.press("Начать")
    await u.text("Саша")
    await u.press("Да, верно")
    await u.press("Нет, без ИИ")
    for _ in range(5):
        await u.text(E * 700)
    await u.press("Позже")
    await u.text("Обо мне")
    about = too_long(w)
    await u.text("Цель: " + E * 900)
    await u.text(E * 900)
    await u.press("Дом")
    await u.press("Позже")
    await u.press("Изменить")
    await u.press("План на случай помех")
    await u.text(E * 900)
    assert not about and not too_long(w)


async def test_captions_with_emoji(w):
    u = w.u
    await w.setup(ai=False)
    await u.photo(caption=E * 510)
    await u.press("На карту")
    await u.press("Семья и друзья")
    await u.press("Все картинки")
    gallery = too_long(w)
    await u.text("Цель: дом")
    await u.text(E * 600)
    await u.press("Дом")
    await u.press("Нарисовать")
    await u.until("Готово. Осталось")
    await u.text("Цели")
    await u.press("Проговорить цели")
    assert not gallery and not too_long(w)


# --- прочий ввод
async def test_html_everywhere(w):
    u = w.u
    bad = "<b>&lt; a<i \"'</b> & 🏡"
    await u.text("/start")
    await u.press("Начать")
    await u.text(bad)
    await u.press("Да, верно")
    await u.press("Нет, без ИИ")
    for _ in range(5):
        await u.text(bad)
    await u.press("Позже")
    await u.text("/start")
    await u.text("Обо мне")
    await u.text(f"Цель: {bad}")
    await u.text(bad)
    await u.press("Дом")
    await u.press("Нарисовать")
    await u.until("Готово. Осталось")
    await u.press("Изменить описание")
    await u.press("Отмена")
    await u.press("На карту")
    await u.press("Все картинки")
    await u.text("Цели")
    await u.press("Проговорить цели")
    await u.press("Сказано вслух")
    await u.text(bad)
    await evening(w)
    await u.text(bad)
    assert bad in texts(await u.press("Грусть"))
    await u.press("Частично")
    await u.text("Дневник")
    await u.press("Последние записи")
    assert bad in texts(await u.press("1"))
    await u.text("Дневник")
    await u.press("Найти")
    assert bad in texts(await u.text("<i \"'"))
    await u.text("Цели")
    await u.press("<b>.*")
    await u.press("Удалить")
    await u.press("Отмена")
    await u.press("Получилось")


async def test_file_without_type_and_empty_requests(w):
    u = w.u
    await w.setup()
    doc = {"file_id": "x", "file_unique_id": "x"}
    assert "не сохраняется" in texts(await u._do(message=w.f.message(document=doc)))
    assert "Подпись сохранена" in texts(await u._do(message=w.f.message(document=doc, caption="слова")))
    assert "Опиши" in texts(await u.text("Нарисуй."))
    await u.press("Отмена")
    assert "Сохранено в дневник" in texts(await u.text("Цель:"))


async def test_restart_inside_goal_and_recite(w):
    u = w.u
    await w.setup()
    await u.text("Цель: дом")
    await w.restart()
    await u.press("Подходит")
    await w.restart()
    await u.press("Дом")
    await u.text("Цели")
    await u.press("Проговорить цели")
    await w.restart()
    assert "маленький шаг" in texts(await u.press("Сказано вслух"))
    await w.restart()
    assert "Шаг записан" in texts(await u.text("позвонить"))
    assert w.sql("SELECT sphere FROM goals") == [("home",)]
