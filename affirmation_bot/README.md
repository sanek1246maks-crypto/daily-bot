# Бот «Аффирмация»

Личный Telegram-бот для одного человека: утренний настрой в 9:00, цели, карта желаний с картинками, вечерний дневник. Чужим не отвечает.

## Запуск на Railway

1. В [@BotFather](https://t.me/BotFather) отправь `/newbot`, имя «Аффирмация», адрес любой свободный с окончанием `bot`. Скопируй токен.
2. На [railway.com](https://railway.com): **New Project** → **GitHub Repository** → этот репозиторий.
3. В настройках сервиса (**Settings**): **Root Directory** = `/affirmation_bot`, ветка = та, где лежит эта папка.
4. Там же, раздел **Volumes** → **Add Volume**, путь (Mount Path) `/data`. Без этого записи пропадут при обновлении.
5. Вкладка **Variables**: `BOT_TOKEN`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`. Затем **Deploy**.
6. Напиши боту `/start`. Он покажет твой номер. Добавь его в Variables как `OWNER_ID` и снова нажми **Deploy**.
7. Ещё раз `/start`, и начнётся знакомство.

Ключи не обязательны: без `ANTHROPIC_API_KEY` фразы берутся из встроенного списка, без `GEMINI_API_KEY` на карту можно ставить свои фото. Вместо Google подойдёт `OPENAI_API_KEY`. Все переменные описаны в [.env.example](.env.example).

Токен и ключи вписывай только в Variables. В чат, в файлы и в GitHub их класть нельзя.

## Запуск у себя на компьютере

Нужен Python 3.11 или новее.

```bash
cd affirmation_bot
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
BOT_TOKEN=... OWNER_ID=... python main.py
```

## Траты

Рисование и тексты платные. Бот сам ограничивает себя: 10 картинок в день, 100 в месяц, 30 запросов к текстовой модели в день. Меняется переменными `IMAGES_PER_DAY`, `IMAGES_PER_MONTH`, `TEXTS_PER_DAY`. Автопополнение баланса в кабинетах Google и Anthropic лучше выключить.

## Где данные

Всё лежит в папке `DATA_DIR` (на Railway это Volume): база `affirmation.db`, фото и голосовые в `media/`, ежедневные копии за 7 дней в `backups/`.

Восстановление из копии: остановить бота, удалить `affirmation.db`, `affirmation.db-wal`, `affirmation.db-shm`, скопировать нужный файл из `backups/` под именем `affirmation.db`, запустить бота.

## Проверка

```bash
pip install -r requirements-dev.txt
pytest -n auto
```

Тесты запускают бота целиком против поддельных серверов Telegram, Anthropic и Google. Настоящие ключи для них не нужны.
