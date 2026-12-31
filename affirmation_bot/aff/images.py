"""Генерация картинок: Google Gemini, запасной вариант OpenAI."""
from __future__ import annotations

import asyncio
import base64
import binascii
import logging

import aiohttp

from .config import Config

log = logging.getLogger("aff.images")

PROMPT = (
    "Квадратная картинка для карты желаний. Сюжет: {text}\n"
    "Стиль: реалистичная фотография, мягкий естественный свет, чистая композиция, один ясный главный объект, "
    "спокойное и радостное настроение. Если в сюжете есть люди, показывай их со спины или издалека, "
    "без узнаваемых лиц. На картинке не должно быть текста, надписей, логотипов, рамок и водяных знаков."
)


class ImageError(Exception):
    """Временный сбой: можно повторить."""


class ImageBlocked(ImageError):
    """Сервис отказался рисовать такое описание."""


class ImageAccess(ImageError):
    """Ключ не подходит или закончился баланс."""


class ImageAI:
    def __init__(self, cfg: Config, timeout: float = 150):
        self.cfg = cfg
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.providers = []
        if cfg.gemini_key:
            self.providers.append(("gemini", self._gemini))
        if cfg.openai_key:
            self.providers.append(("openai", self._openai))

    @property
    def ready(self) -> bool:
        return bool(self.providers)

    @property
    def where(self) -> str:
        return " или ".join({"gemini": "Google", "openai": "OpenAI"}[n] for n, _ in self.providers)

    async def draw(self, text: str) -> bytes:
        prompt = PROMPT.format(text=text)
        last: ImageError = ImageAccess("no provider")
        for name, call in self.providers:
            try:
                return await call(prompt)
            except ImageError as e:
                last = e
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
                last = ImageError(type(e).__name__)
            except (KeyError, TypeError, ValueError, AttributeError, binascii.Error) as e:
                last = ImageError(f"bad response {type(e).__name__}")
            log.warning("картинка, %s: %s %s", name, type(last).__name__, last)
        raise last

    async def _post(self, url: str, headers: dict, body: dict) -> tuple[int, dict]:
        # trust_env: учитывает прокси хостинга, если он есть.
        async with aiohttp.ClientSession(timeout=self.timeout, trust_env=True) as s:
            async with s.post(url, headers=headers, json=body) as r:
                try:
                    data = await r.json(content_type=None)
                except ValueError:
                    data = {}
                return r.status, data if isinstance(data, dict) else {}

    @staticmethod
    def _check(status: int, data: dict, blocked: tuple[str, ...]) -> None:
        if status == 200:
            return
        err = data.get("error")
        err = err if isinstance(err, dict) else {}
        code = f"{err.get('code', '')} {err.get('status', '')} {err.get('type', '')}".lower()
        text = f"{code} {err.get('message', '')}".lower()
        if status in (401, 402, 403) or "api key" in text or "billing" in text or "quota" in text:
            raise ImageAccess(f"HTTP {status}")
        if status == 400 and any(b in text for b in blocked):
            raise ImageBlocked(f"HTTP {status}")
        raise ImageError(f"HTTP {status}")

    async def _gemini(self, prompt: str) -> bytes:
        body = {
            "model": self.cfg.gemini_model, "store": False,
            "input": [{"type": "text", "text": prompt}],
            "response_format": {"type": "image", "mime_type": "image/jpeg",
                                "aspect_ratio": "1:1", "image_size": "1K"},
        }
        headers = {"x-goog-api-key": self.cfg.gemini_key}
        status, data = 404, {}
        for version in ("v1", "v1beta"):  # в примерах Google встречаются оба адреса
            status, data = await self._post(f"{self.cfg.gemini_api}/{version}/interactions", headers, body)
            if status != 404:
                break
        self._check(status, data, ("prohibited", "safety", "image_other", "blocked", "blocklist", "recitation"))
        for step in data.get("steps", []):
            if step.get("type") == "model_output":
                for part in step.get("content") or []:
                    if part.get("type") == "image" and part.get("data"):
                        return base64.b64decode(part["data"], validate=True)
        # Ответ без картинки означает, что сработал фильтр.
        raise ImageBlocked("no image")

    async def _openai(self, prompt: str) -> bytes:
        body = {"model": self.cfg.openai_model, "prompt": prompt, "size": "1024x1024",
                "quality": "low", "output_format": "jpeg"}
        status, data = await self._post(f"{self.cfg.openai_api}/v1/images/generations",
                                        {"Authorization": f"Bearer {self.cfg.openai_key}"}, body)
        self._check(status, data, ("moderation", "safety", "content_policy"))
        return base64.b64decode(data["data"][0]["b64_json"], validate=True)
