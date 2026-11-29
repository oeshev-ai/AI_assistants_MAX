"""HTTP-клиент platform-api2.max.ru.

Заголовок ``Authorization`` — сырой токен, без ``Bearer``. Не больше 30 запросов
в секунду на API и 2 ответа на callback в секунду на чат. Загрузки и скачивание
вложений идут без токена бота.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx
import structlog

from app.max.errors import MaxBadRequest, MaxNetworkError, MaxRetryAfter
from app.max.sslutil import api_ssl_context

logger = structlog.get_logger("max.client")

API_BASE = "https://platform-api2.max.ru"
_API_RPS = 30
_MIN_POLL_GAP = 0.3
_ANSWER_INTERVAL = 0.5  # 2 ответа/с на чат


class _Pace:
    """Минимальный интервал между вызовами."""

    def __init__(self, interval: float) -> None:
        self._interval = interval
        self._next = 0.0
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            now = time.monotonic()
            if now < self._next:
                await asyncio.sleep(self._next - now)
            self._next = max(self._next, time.monotonic()) + self._interval


class MaxClient:
    """Долгоживущий клиент одного бота."""

    def __init__(
        self,
        token: str,
        *,
        api: httpx.AsyncClient | None = None,
        plain: httpx.AsyncClient | None = None,
    ) -> None:
        self.token = token
        verify = api_ssl_context()
        self._owns_api = api is None
        self._owns_plain = plain is None
        self._api = api or httpx.AsyncClient(
            base_url=API_BASE,
            headers={"Authorization": token},
            verify=verify,
            timeout=httpx.Timeout(60.0, connect=10.0),
        )
        self._plain = plain or httpx.AsyncClient(
            verify=verify,
            timeout=httpx.Timeout(120.0, connect=10.0),
            follow_redirects=True,
        )
        self._api_pace = _Pace(1.0 / _API_RPS)
        self._answer_pace: dict[int, _Pace] = {}
        self._answer_lock = asyncio.Lock()

    async def aclose(self) -> None:
        if self._owns_api:
            await self._api.aclose()
        if self._owns_plain:
            await self._plain.aclose()

    async def _answer_wait(self, chat_id: int) -> None:
        async with self._answer_lock:
            pace = self._answer_pace.get(chat_id)
            if pace is None:
                pace = _Pace(_ANSWER_INTERVAL)
                self._answer_pace[chat_id] = pace
        await pace.wait()

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        timeout: httpx.Timeout | float | None = None,
    ) -> Any:
        await self._api_pace.wait()
        try:
            response = await self._api.request(
                method,
                path,
                params=params,
                json=json,
                timeout=timeout,
            )
        except httpx.TimeoutException as exc:
            raise MaxNetworkError(str(exc)) from exc
        except httpx.TransportError as exc:
            raise MaxNetworkError(str(exc)) from exc
        return _decode(response)

    async def get_me(self) -> dict[str, Any]:
        data = await self.request("GET", "/me")
        return data if isinstance(data, dict) else {}

    async def set_commands(self, commands: list[dict[str, str]]) -> None:
        await self.request("PATCH", "/me/commands", json={"commands": commands})

    async def get_updates(
        self,
        marker: int | None,
        *,
        timeout: int = 30,
        limit: int = 100,
    ) -> tuple[list[dict[str, Any]], int | None]:
        params: dict[str, Any] = {"timeout": timeout, "limit": limit}
        if marker is not None:
            params["marker"] = marker
        started = time.monotonic()
        data = await self.request(
            "GET",
            "/updates",
            params=params,
            timeout=httpx.Timeout(timeout + 15.0, connect=10.0),
        )
        elapsed = time.monotonic() - started
        if elapsed < _MIN_POLL_GAP:
            await asyncio.sleep(_MIN_POLL_GAP - elapsed)
        if not isinstance(data, dict):
            return [], marker
        updates = data.get("updates") or []
        if not isinstance(updates, list):
            updates = []
        next_marker = data.get("marker", marker)
        if next_marker is None:
            return [item for item in updates if isinstance(item, dict)], marker
        return [item for item in updates if isinstance(item, dict)], int(next_marker)

    async def subscribe(
        self,
        url: str,
        *,
        secret: str | None = None,
        update_types: list[str] | None = None,
    ) -> None:
        """``POST /subscriptions`` — webhook. С polling одновременно не работает."""
        body: dict[str, Any] = {"url": url}
        if secret:
            body["secret"] = secret
        if update_types:
            body["update_types"] = update_types
        await self.request("POST", "/subscriptions", json=body)

    async def list_subscriptions(self) -> list[dict[str, Any]]:
        data = await self.request("GET", "/subscriptions")
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        if isinstance(data, dict):
            items = data.get("subscriptions") or data.get("url") or []
            if isinstance(items, list):
                return [item for item in items if isinstance(item, dict)]
        return []

    async def delete_subscription(self, url: str) -> None:
        await self.request("DELETE", "/subscriptions", params={"url": url})

    async def clear_subscriptions(self) -> None:
        """Снимает все webhook-подписки — нужно перед long polling."""
        for item in await self.list_subscriptions():
            url = item.get("url")
            if isinstance(url, str) and url.strip():
                try:
                    await self.delete_subscription(url.strip())
                except Exception:
                    logger.warning("subscription_delete_failed", url=url)

    async def send_message(self, chat_id: int, body: dict[str, Any]) -> dict[str, Any]:
        data = await self.request(
            "POST",
            "/messages",
            params={"chat_id": chat_id},
            json=body,
        )
        return _message_object(data)

    async def edit_message(self, message_id: str, body: dict[str, Any]) -> None:
        await self.request(
            "PUT",
            "/messages",
            params={"message_id": message_id},
            json=body,
        )

    async def delete_message(self, message_id: str) -> None:
        await self.request("DELETE", "/messages", params={"message_id": message_id})

    async def answer_callback(
        self,
        callback_id: str,
        chat_id: int,
        *,
        notification: str | None = None,
    ) -> None:
        await self._answer_wait(chat_id)
        body: dict[str, Any] = {}
        if notification:
            body["notification"] = notification[:200]
        await self.request(
            "POST",
            "/answers",
            params={"callback_id": callback_id},
            json=body,
        )

    async def send_action(self, chat_id: int, action: str) -> None:
        await self.request(
            "POST",
            f"/chats/{chat_id}/actions",
            json={"action": action},
        )

    async def upload(self, kind: str, data: bytes, filename: str) -> str:
        """Двухшаговая загрузка. Возвращает token вложения."""
        meta = await self.request("POST", "/uploads", params={"type": kind})
        if not isinstance(meta, dict) or not meta.get("url"):
            raise MaxBadRequest("upload url missing", code="upload.url")
        url = str(meta["url"])
        try:
            uploaded = await self._plain.post(
                url,
                files={"data": (filename or "file.bin", data)},
            )
        except httpx.TimeoutException as exc:
            raise MaxNetworkError(str(exc)) from exc
        except httpx.TransportError as exc:
            raise MaxNetworkError(str(exc)) from exc
        if uploaded.status_code >= 400:
            raise MaxBadRequest(
                uploaded.text[:500],
                code="upload.failed",
            )
        return _attachment_token(kind, meta, _json_or_empty(uploaded))

    async def download_bytes(self, url: str, *, max_bytes: int | None = None) -> bytes:
        """Скачивает вложение по URL. Токен бота на CDN не уходит.

        ``max_bytes`` — потолок тела. Пустое значение = 25 МиБ, чтобы
        вложение без ``file_size`` не раздуло RAM контейнера.
        """
        if not url.startswith(("http://", "https://")):
            raise MaxBadRequest("attachment url missing", code="attachment.url")
        limit = 25 * 1024 * 1024 if max_bytes is None else int(max_bytes)
        if limit <= 0:
            raise MaxBadRequest("download limit invalid", code="attachment.limit")
        try:
            async with self._plain.stream("GET", url) as response:
                if response.status_code >= 400:
                    raise MaxBadRequest(
                        f"download {response.status_code}",
                        code="attachment.download",
                    )
                declared = response.headers.get("Content-Length")
                if declared is not None:
                    try:
                        if int(declared) > limit:
                            raise MaxBadRequest(
                                "attachment too large",
                                code="attachment.too_large",
                            )
                    except ValueError:
                        pass
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > limit:
                        raise MaxBadRequest(
                            "attachment too large",
                            code="attachment.too_large",
                        )
                    chunks.append(chunk)
        except MaxBadRequest:
            raise
        except httpx.TimeoutException as exc:
            raise MaxNetworkError(str(exc)) from exc
        except httpx.TransportError as exc:
            raise MaxNetworkError(str(exc)) from exc
        data = b"".join(chunks)
        if not data:
            raise MaxBadRequest("empty attachment", code="attachment.empty")
        return data


def _attachment_token(kind: str, issued: dict[str, Any], uploaded: Any) -> str:
    """Токен вложения.

    Картинка приходит в ``photos`` ответа CDN. Видео и аудио отдают токен
    сразу в ``POST /uploads``, файл — в теле загрузки.
    """
    if kind == "image":
        token = (
            _photo_token(uploaded) or _plain_token(uploaded) or _plain_token(issued)
        )
    elif kind in {"video", "audio"}:
        token = _plain_token(issued) or _plain_token(uploaded)
    else:
        token = _plain_token(uploaded) or _plain_token(issued)
    if token:
        return token
    keys = sorted(uploaded) if isinstance(uploaded, dict) else []
    logger.warning("upload_token_missing", kind=kind, keys=keys)
    raise MaxBadRequest("upload token missing", code="upload.token")


def _plain_token(body: Any) -> str:
    if not isinstance(body, dict):
        return ""
    token = body.get("token")
    if isinstance(token, str) and token.strip():
        return token.strip()
    return ""


def _photo_token(body: Any) -> str:
    if not isinstance(body, dict):
        return ""
    photos = body.get("photos")
    if not isinstance(photos, dict):
        return ""
    for item in photos.values():
        found = _plain_token(item)
        if found:
            return found
    return ""


def _json_or_empty(response: httpx.Response) -> Any:
    if not response.content:
        return {}
    try:
        return response.json()
    except ValueError:
        return {}


def _decode(response: httpx.Response) -> Any:
    if response.status_code == 429:
        retry = response.headers.get("Retry-After", "")
        seconds = int(retry) if retry.isdigit() else 1
        raise MaxRetryAfter(response.text[:500], retry_after=seconds)
    if response.status_code >= 500 or response.status_code in {408, 425}:
        raise MaxNetworkError(f"HTTP {response.status_code}")
    if response.status_code >= 400:
        body = _json_or_empty(response)
        code = ""
        message = response.text[:500]
        if isinstance(body, dict):
            code = str(body.get("code") or "")
            message = str(body.get("message") or message)
        raise MaxBadRequest(message, code=code)
    if not response.content:
        return {}
    try:
        return response.json()
    except ValueError as exc:
        raise MaxBadRequest("response is not json") from exc


def _message_object(data: Any) -> dict[str, Any]:
    if isinstance(data, dict) and isinstance(data.get("message"), dict):
        return data["message"]
    if isinstance(data, dict) and isinstance(data.get("body"), dict):
        return data
    raise MaxBadRequest("send response has no message")
