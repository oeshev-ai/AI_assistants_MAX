"""Long polling и маршрутизация апдейтов на хендлеры."""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable
from typing import Any

import structlog

from app.max.filters import matches
from app.max.fsm import FSMContext, MemoryStorage, RedisStorage
from app.max.types import (
    CallbackQuery,
    Chat,
    Message,
    User,
    callback_from_api,
    message_from_api,
)

logger = structlog.get_logger("max.dispatch")

Handler = Callable[..., Awaitable[Any]]
Storage = MemoryStorage | RedisStorage


class BaseMiddleware:
    async def __call__(
        self,
        handler: Callable[[Any, dict[str, Any]], Awaitable[Any]],
        event: Any,
        data: dict[str, Any],
    ) -> Any:
        return await handler(event, data)


class HandlerObject:
    def __init__(self, callback: Handler, filters: tuple[Any, ...]) -> None:
        self.callback = callback
        self.filters = filters

    async def check(
        self,
        event: object,
        raw_state: str | None = None,
        bot: object = None,
    ) -> tuple[bool, dict[str, Any]]:
        del bot
        for item in self.filters:
            if not matches(item, event, raw_state):
                return False, {}
        return True, {}


class Observer:
    def __init__(self) -> None:
        self.handlers: list[HandlerObject] = []
        self.middlewares: list[BaseMiddleware] = []

    def register(self, callback: Handler, *filters: Any) -> None:
        self.handlers.append(HandlerObject(callback, filters))

    def middleware(self, middleware: BaseMiddleware) -> None:
        self.middlewares.append(middleware)


class _Hooks:
    def __init__(self) -> None:
        self._items: list[Handler] = []

    def register(self, callback: Handler) -> None:
        self._items.append(callback)

    async def run(self, *args: Any) -> None:
        for callback in self._items:
            await callback(*args)


class Dispatcher:
    def __init__(self, storage: Storage | None = None) -> None:
        self.storage: Storage = storage or MemoryStorage()
        self.message = Observer()
        self.callback_query = Observer()
        self.workflow_data: dict[str, Any] = {}
        self.startup = _Hooks()
        self.shutdown = _Hooks()

    async def feed(self, bot: Any, update: dict[str, Any]) -> None:
        kind = str(update.get("update_type") or "")
        if kind in {"bot_stopped", "dialog_removed"}:
            chat_id = update.get("chat_id")
            if chat_id is not None:
                bot.stopped.add(int(chat_id))
                logger.info("dialog_stopped", chat_id=int(chat_id), update_type=kind)
            return
        if kind == "bot_started":
            chat_id = int(update.get("chat_id") or 0)
            bot.stopped.discard(chat_id)
            user_raw = update.get("user") or {}
            user_id = int(user_raw.get("user_id") or chat_id)
            logger.info("bot_started", user_id=user_id, chat_id=chat_id)
            message = Message(
                message_id=f"start.{chat_id}",
                chat=Chat(id=chat_id, type="dialog"),
                from_user=User(
                    id=user_id,
                    first_name=str(user_raw.get("first_name") or ""),
                ),
                text="/start",
                bot=bot,
            )
            await self._dispatch(self.message, message)
            return
        if kind == "message_created":
            raw = update.get("message")
            if not isinstance(raw, dict):
                return
            sender = raw.get("sender") or {}
            if isinstance(sender, dict) and sender.get("is_bot"):
                return
            await self._dispatch(self.message, message_from_api(raw, bot))
            return
        if kind == "message_callback":
            await self._dispatch(self.callback_query, callback_from_api(update, bot))

    async def _dispatch(
        self, observer: Observer, event: Message | CallbackQuery
    ) -> None:
        chat_id, user_id = _ids(event)
        state = FSMContext(self.storage, chat_id, user_id)
        data: dict[str, Any] = {
            **self.workflow_data,
            "state": state,
            "event_from_user": _user_of(event),
            "bot": getattr(event, "bot", None),
        }

        async def call_next(current: Any, payload: dict[str, Any]) -> Any:
            raw_state = await payload["state"].get_state()
            for handler in observer.handlers:
                matched, _extra = await handler.check(current, raw_state=raw_state)
                if matched:
                    return await _invoke(handler.callback, current, payload)
            if isinstance(current, CallbackQuery):
                from app.bot.capability_gate import reply_unknown_callback

                await reply_unknown_callback(current)
            return None

        wrapped: Callable[[Any, dict[str, Any]], Awaitable[Any]] = call_next
        for middleware in reversed(observer.middlewares):
            wrapped = _bind(middleware, wrapped)
        try:
            await wrapped(event, data)
        except Exception:
            logger.exception("handler_failed", chat_id=chat_id, user_id=user_id)


def _bind(
    middleware: BaseMiddleware,
    nxt: Callable[[Any, dict[str, Any]], Awaitable[Any]],
) -> Callable[[Any, dict[str, Any]], Awaitable[Any]]:
    async def wrapped(event: Any, data: dict[str, Any]) -> Any:
        return await middleware(nxt, event, data)

    return wrapped


def _ids(event: Message | CallbackQuery) -> tuple[int, int]:
    if isinstance(event, Message):
        chat_id = event.chat.id
        user_id = event.from_user.id if event.from_user is not None else chat_id
        return chat_id, user_id
    user_id = event.from_user.id
    chat_id = event.message.chat.id if event.message is not None else user_id
    return chat_id, user_id


def _user_of(event: Message | CallbackQuery) -> User | None:
    return event.from_user


async def _invoke(callback: Handler, event: Any, data: dict[str, Any]) -> Any:
    signature = inspect.signature(callback)
    kwargs: dict[str, Any] = {}
    for name, param in signature.parameters.items():
        if name == "message" and isinstance(event, Message):
            kwargs[name] = event
        elif name == "query" and isinstance(event, CallbackQuery):
            kwargs[name] = event
        elif name == "state":
            kwargs[name] = data.get("state")
        elif name in data:
            kwargs[name] = data[name]
        elif param.default is not inspect.Parameter.empty:
            continue
        else:
            raise TypeError(f"handler {callback.__name__} missing {name}")
    return await callback(**kwargs)
