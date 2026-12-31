"""Поддельные серверы Telegram, Anthropic и Google на localhost, чтобы запускать бота целиком."""
from __future__ import annotations

import asyncio
import base64
import io
import json
import re
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser

from aiogram.types import BotFullInfo
from aiohttp import web
from PIL import Image

OWNER = 1001
TOKEN = "123456:TEST-token"


def picture(color=(200, 80, 60), size=(640, 640), fmt="JPEG") -> bytes:
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, fmt)
    return b.getvalue()


class _Html(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.out, self.bad = [], [], None

    def handle_starttag(self, tag, attrs):
        if tag not in ("b", "i", "code", "u", "s", "a", "pre", "blockquote"):
            self.bad = f"Unsupported start tag {tag}"
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            self.bad = f"Unmatched end tag {tag}"

    def handle_data(self, d):
        self.out.append(d)


def plain(text: str) -> str:
    p = _Html()
    p.feed(text)
    p.close()
    if p.bad or p.stack:
        raise ValueError(p.bad or "unclosed tag")
    return "".join(p.out)


class Fake:
    def __init__(self):
        self.now = datetime(2026, 12, 28, 10, 0, tzinfo=timezone.utc)
        self.updates: list[dict] = []
        self.next_update, self.next_id = 1, 100
        self.confirmed = 0
        self.calls: list[tuple[str, dict]] = []   # всё, что бот отправил в Telegram
        self.messages: dict[int, dict] = {}
        self.files: dict[str, bytes] = {}
        self.fail: dict[str, list[tuple[int, str]]] = {}  # метод -> очередь ошибок
        self.ai_requests: list[dict] = []
        self.ai_answer = None        # функция(body) -> (status, dict)
        self.img_requests: list[dict] = []
        self.img_answer = None       # функция(body) -> (status, dict)
        self.img_gate = asyncio.Event()
        self.img_gate.set()
        self.wake = asyncio.Event()
        self.bot_task = None
        self.polls = 0

    def clock(self) -> datetime:
        return self.now

    # --- сервер
    async def start(self) -> None:
        app = web.Application(client_max_size=60 * 2**20)
        app.router.add_route("*", "/bot{token}/{method}", self.telegram)
        app.router.add_get("/file/bot{token}/{path:.+}", self.file)
        app.router.add_post("/v1/messages", lambda r: self.anthropic(r))
        app.router.add_post("/v1/interactions", self.gemini)
        self.runner = web.AppRunner(app, shutdown_timeout=0.1)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        self.url = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"

    async def stop(self) -> None:
        await self.runner.cleanup()

    async def file(self, r: web.Request) -> web.Response:
        data = self.files.get(r.match_info["path"])
        return web.Response(body=data) if data is not None else web.Response(status=404)

    async def telegram(self, r: web.Request) -> web.Response:
        method = r.match_info["method"]
        assert r.match_info["token"] == TOKEN
        if r.content_type.startswith("multipart"):
            form = await r.post()
            p = {k: (v.file.read() if hasattr(v, "file") else v) for k, v in form.items()}
            names = {k: v.filename for k, v in form.items() if hasattr(v, "file")}
        else:
            p, names = dict(await r.post()), {}
        for k in ("reply_markup", "media", "reaction", "allowed_updates"):
            if isinstance(p.get(k), str):
                p[k] = json.loads(p[k])
        if method == "getUpdates":
            self.polls += 1
            return await self.get_updates(p)
        if self.fail.get(method):
            code, text = self.fail[method].pop(0)
            if code == 0:
                r.transport.close()  # обрыв связи
                return web.Response()
            return self.err(code, text)
        try:
            result = self.handle(method, p, names)
        except ValueError as e:
            self.calls.append((f"BAD {method}", {**p, "error": str(e)}))
            return self.err(400, f"Bad Request: {e}")
        return web.json_response({"ok": True, "result": result})

    @staticmethod
    def err(code: int, text: str) -> web.Response:
        return web.json_response({"ok": False, "error_code": code, "description": text}, status=code)

    async def get_updates(self, p: dict) -> web.Response:
        offset = int(p.get("offset") or 0)
        if offset:
            self.confirmed = max(self.confirmed, offset - 1)
            self.updates = [u for u in self.updates if u["update_id"] >= offset]
        if not self.updates:
            self.wake.clear()
            try:
                await asyncio.wait_for(self.wake.wait(), 0.3)
            except TimeoutError:
                pass
        return web.json_response({"ok": True, "result": self.updates[:100]})

    def _markup(self, p: dict) -> dict | None:
        mk = p.get("reply_markup")
        for row in (mk or {}).get("inline_keyboard", []):
            if not row or len(row) > 8:
                raise ValueError("bad keyboard row")
            for b in row:
                if not b["text"] or not 1 <= len(b["callback_data"].encode()) <= 64:
                    raise ValueError("BUTTON_DATA_INVALID")
        return mk

    def handle(self, method: str, p: dict, names: dict):
        if method == "getMe":
            flags = [n for n, f in BotFullInfo.model_fields.items() if f.is_required() and f.annotation is bool]
            return {**dict.fromkeys(flags, False), "id": 123456, "is_bot": True, "first_name": "Т",
                    "username": "test_bot"}
        if method == "getMyName":
            return {"name": "Т"}
        if method == "getFile":
            fid = p["file_id"]
            if fid not in self.files:
                raise ValueError("wrong file_id")
            return {"file_id": fid, "file_unique_id": fid, "file_path": fid, "file_size": len(self.files[fid])}
        if method in ("sendMessage", "sendPhoto", "sendDocument", "sendVoice"):
            raw = p.get("text") if method == "sendMessage" else p.get("caption", "")
            text, limit = plain(raw or ""), 4096 if method == "sendMessage" else 1024
            if method == "sendMessage" and not text.strip():
                raise ValueError("message text is empty")
            if len(text) > limit:
                raise ValueError("message is too long")
            mk = self._markup(p)
            if method == "sendVoice" and p["voice"] not in self.files:
                raise ValueError("wrong file identifier")
            self.next_id += 1
            m = {"message_id": self.next_id, "date": int(self.now.timestamp()),
                 "chat": {"id": int(p["chat_id"]), "type": "private"},
                 "from": {"id": 123456, "is_bot": True, "first_name": "Т"}}
            if mk and "inline_keyboard" in mk:
                m["reply_markup"] = mk
            data = next((v for v in p.values() if isinstance(v, bytes)), None)
            if method == "sendMessage":
                m["text"] = text
            else:
                m["caption"] = text
                if method == "sendPhoto":
                    im = Image.open(io.BytesIO(data))
                    if len(data) > 10 * 2**20 or sum(im.size) > 10000:
                        raise ValueError("PHOTO_INVALID_DIMENSIONS")
                    m["photo"] = [{"file_id": "p", "file_unique_id": "p", "width": 1, "height": 1}]
                elif method == "sendDocument":
                    m["document"] = {"file_id": "d", "file_unique_id": "d"}
            self.messages[self.next_id] = m
            self.calls.append((method, {"id": self.next_id, "chat": int(p["chat_id"]), "text": text, "data": data,
                                        "name": next(iter(names.values()), None), "markup": mk}))
            return m
        if method in ("editMessageText", "editMessageReplyMarkup", "editMessageMedia"):
            m = self.messages.get(int(p["message_id"]))
            if not m:
                raise ValueError("message to edit not found")
            old = json.dumps(m, sort_keys=True, ensure_ascii=False)
            if method == "editMessageText":
                if "text" not in m:
                    raise ValueError("there is no text in the message to edit")
                m["text"] = plain(p["text"])
                if not 0 < len(m["text"]) <= 4096:
                    raise ValueError("message is too long")
            if method == "editMessageMedia":
                m["caption"] = plain(p["media"].get("caption") or "")
                old = ""
            mk = self._markup(p)
            m.pop("reply_markup", None)
            if mk:
                m["reply_markup"] = mk
            if json.dumps(m, sort_keys=True, ensure_ascii=False) == old:
                raise ValueError("message is not modified")
            self.calls.append((method, {"id": m["message_id"], "text": m.get("text", m.get("caption", "")),
                                        "markup": mk, "data": None, "chat": m["chat"]["id"]}))
            return m
        self.calls.append((method, p))
        return True

    # --- ИИ
    async def anthropic(self, r: web.Request) -> web.Response:
        body = await r.json()
        self.ai_requests.append({"headers": dict(r.headers), "body": body})
        status, data = (self.ai_answer or self.ai_ok)(body)
        return web.json_response(data, status=status)

    @staticmethod
    def ai_message(payload, stop="end_turn") -> dict:
        return {"id": "msg_1", "type": "message", "role": "assistant", "model": "test", "stop_reason": stop,
                "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1},
                "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]}

    def ai_ok(self, body: dict):
        if "<goals>" in body["messages"][0]["content"]:
            n = len(self.ai_requests)
            return 200, self.ai_message({"affirmations": [f"Я выбираю шаг номер {n}{i}" for i in range(5)]})
        return 200, self.ai_message({"phrases": ["У меня есть светлый дом", "Я живу в светлом доме"]})

    async def gemini(self, r: web.Request) -> web.Response:
        body = await r.json()
        self.img_requests.append({"headers": dict(r.headers), "body": body})
        await self.img_gate.wait()
        status, data = (self.img_answer or self.img_ok)(body)
        return web.json_response(data, status=status)

    @staticmethod
    def img_ok(body: dict):
        data = base64.b64encode(picture()).decode()
        return 200, {"status": "completed", "steps": [
            {"type": "thought"},
            {"type": "model_output", "content": [{"type": "image", "mime_type": "image/jpeg", "data": data}]}]}

    # --- действия человека
    async def push(self, **event) -> int:
        uid = self.next_update
        self.next_update += 1
        self.updates.append({"update_id": uid, **event})
        self.wake.set()
        return uid

    async def settle(self, uid: int, timeout: float = 10) -> None:
        """Ждёт, пока бот обработает и подтвердит обновление."""
        end = asyncio.get_running_loop().time() + timeout
        while self.confirmed < uid:
            if self.bot_task and self.bot_task.done():
                self.bot_task.result()
                raise AssertionError("бот остановился")
            if asyncio.get_running_loop().time() > end:
                raise AssertionError("бот не обработал обновление")
            await asyncio.sleep(0.005)

    def message(self, user: int = OWNER, chat_type: str = "private", chat: int | None = None, **body) -> dict:
        self.next_id += 1
        return {"message_id": self.next_id, "date": int(self.now.timestamp()),
                "chat": {"id": chat or user, "type": chat_type},
                "from": {"id": user, "is_bot": False, "first_name": "Ч"}, **body}


class User:
    """Человек перед телефоном: пишет, жмёт кнопки по надписи, читает ответы."""

    def __init__(self, fake: Fake):
        self.f = fake

    async def _do(self, **event) -> list[dict]:
        start = len(self.f.calls)
        await self.f.settle(await self.f.push(**event))
        return self.since(start)

    def since(self, start: int) -> list[dict]:
        return [{"method": m, **c} for m, c in self.f.calls[start:]
                if m.startswith(("send", "editMessageText", "editMessageMedia")) and m != "sendChatAction"]

    async def text(self, text: str, **kw) -> list[dict]:
        self.last = self.f.message(text=text, **kw)
        if text.startswith("/"):
            self.last["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
        return await self._do(message=self.last)

    async def photo(self, data: bytes | None = None, caption: str | None = None, **kw) -> list[dict]:
        fid = f"photo{self.f.next_id}"
        self.f.files[fid] = picture() if data is None else data
        body = {"photo": [{"file_id": fid, "file_unique_id": fid, "width": 9, "height": 9,
                           "file_size": len(self.f.files[fid])}], **({"caption": caption} if caption else {})}
        self.last = self.f.message(**body, **kw)
        return await self._do(message=self.last)

    async def voice(self, seconds: int = 84, **kw) -> list[dict]:
        fid = f"voice{self.f.next_id}"
        self.f.files[fid] = b"OggS" + bytes(50)
        self.last = self.f.message(voice={"file_id": fid, "file_unique_id": fid, "duration": seconds,
                                          "file_size": 54}, **kw)
        return await self._do(message=self.last)

    async def edit(self, message: dict, text: str) -> list[dict]:
        return await self._do(edited_message={**message, "text": text, "edit_date": int(self.f.now.timestamp())})

    def find(self, label: str) -> tuple[dict, str]:
        for m in sorted(self.f.messages.values(), key=lambda m: -m["message_id"]):
            for row in (m.get("reply_markup") or {}).get("inline_keyboard", []):
                for b in row:
                    if b["text"] == label or re.fullmatch(label, b["text"]):
                        return m, b["callback_data"]
        raise AssertionError(f"нет кнопки «{label}»")

    async def press(self, label: str) -> list[dict]:
        m, data = self.find(label)
        return await self.raw(m, data)

    async def raw(self, message: dict, data: str, user: int = OWNER) -> list[dict]:
        return await self._do(callback_query={
            "id": "1", "chat_instance": "1", "data": data, "message": message,
            "from": {"id": user, "is_bot": False, "first_name": "Ч"}})

    async def until(self, text: str, timeout: float = 10) -> dict:
        """Ждёт сообщение от фоновой задачи."""
        end = asyncio.get_running_loop().time() + timeout
        while True:
            for m in self.since(0)[::-1]:
                if text in m["text"]:
                    return m
            if asyncio.get_running_loop().time() > end:
                raise AssertionError(f"не пришло: {text}")
            await asyncio.sleep(0.01)


def tick_to(f: Fake, **kw) -> None:
    f.now += timedelta(**kw)
