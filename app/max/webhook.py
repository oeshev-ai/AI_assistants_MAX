"""Приём Update по HTTPS webhook (MAX → наш endpoint)."""

from __future__ import annotations

import asyncio
import hmac
import json
import re
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import urlparse

import structlog
from aiohttp import web

logger = structlog.get_logger("max.webhook")

WEBHOOK_PATH = "/max/webhook"
# Совпадает с nginx ``client_max_body_size 2m`` на /max/webhook.
# Health-app держит client_max_size под upload (сотни МБ) — без своего
# потолка webhook на 127.0.0.1 мог бы принять гигантское тело.
WEBHOOK_MAX_BODY_BYTES = 2 * 1024 * 1024
_SECRET_RE = re.compile(r"^[A-Za-z0-9_-]{5,256}$")
_SECRET_HEADER = "X-Max-Bot-Api-Secret"

UpdateHandler = Callable[[dict[str, Any]], Awaitable[None]]
WEBHOOK_TASKS_KEY: web.AppKey[set[asyncio.Task[Any]]] = web.AppKey(
    "max_webhook_tasks", set[asyncio.Task[Any]]
)


def secret_is_valid(secret: str) -> bool:
    return bool(_SECRET_RE.fullmatch(secret))


def secrets_match(got: str, expected: str) -> bool:
    """Constant-time compare. Разная длина — сразу False (как timingSafeEqual)."""
    left = got.encode("utf-8")
    right = expected.encode("utf-8")
    if len(left) != len(right):
        return False
    return hmac.compare_digest(left, right)


def validate_webhook_url(url: str) -> str:
    """HTTPS без порта, с path. Пустой / битый URL — ValueError."""
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme != "https":
        raise ValueError("MAX_WEBHOOK_URL должен начинаться с https://")
    if parsed.port is not None:
        raise ValueError("MAX_WEBHOOK_URL не должен содержать порт (только 443)")
    if not parsed.hostname or not parsed.path or parsed.path == "/":
        raise ValueError("MAX_WEBHOOK_URL нужен с путём, например …/max/webhook")
    if parsed.username or parsed.password:
        raise ValueError("MAX_WEBHOOK_URL не должен содержать credentials")
    return cleaned


async def _read_webhook_body(request: web.Request, limit: int) -> bytes:
    """Читает тело с жёстким потолком (не полагается на app client_max_size)."""
    length = request.content_length
    if length is not None and length > limit:
        raise web.HTTPRequestEntityTooLarge(max_size=limit, actual_size=length)
    body = await request.content.read(limit + 1)
    if len(body) > limit:
        raise web.HTTPRequestEntityTooLarge(max_size=limit, actual_size=len(body))
    return body


def setup_webhook_route(
    app: web.Application,
    *,
    secret: str,
    on_update: UpdateHandler,
    max_body_bytes: int = WEBHOOK_MAX_BODY_BYTES,
) -> None:
    """``POST /max/webhook``: 200 сразу, обработка в фоне (как в доке MAX)."""

    async def handle(request: web.Request) -> web.Response:
        got = request.headers.get(_SECRET_HEADER, "")
        if not secrets_match(got, secret):
            # Как TS SDK: 404, не 401 — не светим факт существования endpoint.
            return web.Response(status=404, text="Not Found")
        try:
            raw = await _read_webhook_body(request, max_body_bytes)
        except web.HTTPRequestEntityTooLarge:
            return web.Response(status=413, text="payload too large")
        try:
            payload = json.loads(raw) if raw else None
        except Exception:
            logger.warning("webhook_bad_json")
            return web.Response(status=400, text="bad json")
        updates = _updates_from_body(payload)
        if not updates:
            return web.Response(status=200, text="ok")
        tasks = request.app[WEBHOOK_TASKS_KEY]
        for update in updates:
            task = asyncio.create_task(_run_update(on_update, update))
            tasks.add(task)
            task.add_done_callback(tasks.discard)
        return web.Response(status=200, text="ok")

    app[WEBHOOK_TASKS_KEY] = set()
    app.router.add_post(WEBHOOK_PATH, handle)
    logger.info("max_webhook_route", path=WEBHOOK_PATH, max_body_bytes=max_body_bytes)


async def drain_webhook_tasks(app: web.Application, *, timeout: float = 25.0) -> None:
    """Дождаться фоновых feed при shutdown (лимит < 30 с доставки MAX)."""
    tasks = set(app.get(WEBHOOK_TASKS_KEY) or ())
    if not tasks:
        return
    done, pending = await asyncio.wait(tasks, timeout=timeout)
    for task in pending:
        task.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)
    _ = done


async def _run_update(on_update: UpdateHandler, update: dict[str, Any]) -> None:
    try:
        await on_update(update)
    except Exception:
        logger.exception(
            "webhook_update_failed",
            update_type=update.get("update_type"),
        )


def _updates_from_body(payload: object) -> list[dict[str, Any]]:
    if isinstance(payload, dict):
        if "update_type" in payload:
            return [payload]
        raw = payload.get("updates")
        if isinstance(raw, list):
            return [item for item in raw if isinstance(item, dict)]
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    return []
