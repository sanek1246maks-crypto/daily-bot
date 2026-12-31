"""Запуск: python main.py"""
import asyncio
import logging
import os
import sys
from datetime import datetime, timedelta

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramUnauthorizedError
from aiogram.types import BotCommand

from aff.config import Config, ConfigError, load, setup_logging
from aff.core import App
from aff.daily import Scheduler
from aff.handlers import dispatcher
from aff.pictures import resume_drawing

log = logging.getLogger("aff")


async def connect(bot: Bot) -> None:
    """Ждёт связи с Telegram, а не падает: хостинг может подняться раньше сети."""
    pause = 2
    while True:
        try:
            await bot.delete_webhook(drop_pending_updates=False)
            return
        except TelegramUnauthorizedError:
            raise
        except TelegramAPIError as e:
            log.warning("нет связи с Telegram (%s), повтор через %s с", type(e).__name__, pause)
            await asyncio.sleep(pause)
            pause = min(pause * 2, 60)


async def introduce(app: App) -> None:
    """Описание и команды бота. Ошибка здесь не мешает работе. Имя выбирает владелец в BotFather."""
    bot = app.bot
    try:
        await bot.set_my_commands([BotCommand(command="start", description="Меню"),
                                   BotCommand(command="cancel", description="Прервать вопрос"),
                                   BotCommand(command="help", description="Что умеет бот")])
        await bot.set_my_short_description("Личный бот: аффирмации, цели, карта желаний, дневник.")
    except TelegramAPIError as e:
        log.warning("описание бота не обновлено: %s", type(e).__name__)


async def welcome_back(app: App) -> None:
    try:
        if app.cfg.disk_warning:
            await app.say("Внимание: на сервере не подключён постоянный диск (Volume). При следующем обновлении "
                          "записи пропадут. Подключи Volume к сервису и перезапусти бота.")
        if not await app.db.get("linked"):  # первый запуск с номером владельца
            await app.say("Бот привязан к тебе и больше никому не отвечает. Нажми /start, и начнём.")
            await app.db.set("linked", "1")
        alive = await app.db.get("alive")
        if alive and app.now() - datetime.fromisoformat(alive) > timedelta(hours=24):
            await app.say("Бот не работал больше суток. Часть сообщений могла не дойти, проверь дневник.")
        await resume_drawing(app)
    except TelegramAPIError as e:  # например, владелец ещё не нажал /start
        log.warning("сообщение при запуске не отправлено: %s", type(e).__name__)


async def run(cfg: Config, clock=None, period: float = 20) -> None:
    session = AiohttpSession(api=TelegramAPIServer.from_base(cfg.telegram_api))
    bot = Bot(cfg.bot_token, session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    app = App(cfg, bot, clock)
    await app.open()
    try:
        # Очередь не сбрасываем: в ней сообщения, пришедшие, пока бот не работал.
        await connect(bot)
        await introduce(app)
        if app.owner:
            await welcome_back(app)
            app.start_scheduler = lambda: app.spawn(Scheduler(app).loop(period))
            app.start_scheduler()
        else:
            log.warning("OWNER_ID не задан: бот только подсказывает номер по команде /start")
        # Сообщения обрабатываются по одному и подтверждаются после записи: ни одно не потеряется.
        await dispatcher(app).start_polling(
            bot, handle_as_tasks=False, close_bot_session=False,
            allowed_updates=["message", "edited_message", "callback_query"])
    finally:
        await app.close()
        await bot.session.close()


def main() -> int:
    os.umask(0o077)  # файлы с записями не должны читать другие пользователи компьютера
    try:
        cfg = load()
    except ConfigError as e:
        print(f"Бот не запущен. {e}", file=sys.stderr)
        return 1
    setup_logging(cfg)
    try:
        asyncio.run(run(cfg))
    except TelegramUnauthorizedError:
        log.error("Telegram не принял BOT_TOKEN. Возьми новый у @BotFather")
        return 1
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
