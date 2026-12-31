"""Настройки из переменных окружения. Секреты нигде больше не хранятся."""
from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    bot_token: str
    owner_id: int | None
    data_dir: Path
    timezone: str
    anthropic_key: str = ""
    text_model: str = "claude-opus-5-6"
    gemini_key: str = ""
    gemini_model: str = "gemini-nano-banana-3"
    openai_key: str = ""
    openai_model: str = "gpt-image-2.6-flare"
    images_per_day: int = 10
    images_per_month: int = 100
    texts_per_day: int = 30
    telegram_api: str = "https://api.telegram.org"
    gemini_api: str = "https://generativelanguage.googleapis.com"
    openai_api: str = "https://api.openai.com"
    anthropic_api: str = "https://api.anthropic.com"
    disk_warning: bool = False

    @property
    def secrets(self) -> list[str]:
        return [s for s in (self.bot_token, self.anthropic_key, self.gemini_key, self.openai_key) if s]


def _int(env, name: str, default: int) -> int:
    raw = (env.get(name) or "").strip()
    if not raw:
        return default
    if not (raw.isascii() and raw.isdigit()):
        raise ConfigError(f"{name}: нужно целое число, без пробелов и знаков")
    return int(raw)


def load(env=None) -> Config:
    env = os.environ if env is None else env

    def get(name: str, default: str = "") -> str:
        return (env.get(name) or "").strip() or default

    token = get("BOT_TOKEN")
    if not token:
        raise ConfigError("Не задан BOT_TOKEN: возьми его у @BotFather и впиши в переменные хостинга")
    if ":" not in token:
        raise ConfigError("BOT_TOKEN не похож на токен: он выглядит как 123456789:буквы-и-цифры")

    timezone = get("TIMEZONE", "Europe/Kyiv")
    try:
        ZoneInfo(timezone)
    except Exception as e:
        raise ConfigError("TIMEZONE: нужен город вида Europe/Kyiv") from e

    # Railway сам сообщает, куда подключён постоянный диск.
    volume = get("RAILWAY_VOLUME_MOUNT_PATH")
    data_dir = get("DATA_DIR") or volume or "data"
    on_railway = bool(get("RAILWAY_ENVIRONMENT") or get("RAILWAY_ENVIRONMENT_NAME"))

    return Config(
        bot_token=token,
        owner_id=_int(env, "OWNER_ID", 0) or None,
        data_dir=Path(data_dir),
        timezone=timezone,
        anthropic_key=get("ANTHROPIC_API_KEY"),
        text_model=get("TEXT_MODEL", Config.text_model),
        gemini_key=get("GEMINI_API_KEY"),
        gemini_model=get("GEMINI_IMAGE_MODEL", Config.gemini_model),
        openai_key=get("OPENAI_API_KEY"),
        openai_model=get("OPENAI_IMAGE_MODEL", Config.openai_model),
        images_per_day=_int(env, "IMAGES_PER_DAY", Config.images_per_day),
        images_per_month=_int(env, "IMAGES_PER_MONTH", Config.images_per_month),
        texts_per_day=_int(env, "TEXTS_PER_DAY", Config.texts_per_day),
        telegram_api=get("TELEGRAM_API", Config.telegram_api),
        gemini_api=get("GEMINI_API", Config.gemini_api),
        openai_api=get("OPENAI_API", Config.openai_api),
        anthropic_api=get("ANTHROPIC_API", Config.anthropic_api),
        disk_warning=on_railway and not volume,
    )


class Redact(logging.Filter):
    """Вырезает токен и ключи из журнала, даже если они попали в текст ошибки."""

    def __init__(self, secrets: list[str]):
        super().__init__()
        self.secrets = secrets

    def filter(self, record: logging.LogRecord) -> bool:
        text = record.getMessage()
        if record.exc_info:
            text += "\n" + logging.Formatter().formatException(record.exc_info)
            record.exc_info = None
        # Библиотеки вставляют в текст ошибки ответ Telegram, а в нём сообщения владельца.
        text = re.sub(r"(Content: |input_value=).*", r"\1***", text, flags=re.S)
        for s in self.secrets:
            text = text.replace(s, "***")
        record.msg, record.args = text, ()
        return True


def setup_logging(cfg: Config) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.addFilter(Redact(cfg.secrets))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    for noisy in ("httpx", "httpx2", "httpcore", "anthropic", "aiogram.event", "PIL"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
