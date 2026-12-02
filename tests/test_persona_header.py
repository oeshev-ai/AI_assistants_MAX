"""Имя активной персоны — первая строка исходящих сообщений."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from app.bot.max_text import MAX_TEXT_SAFE
from app.bot.persona_header import (
    attach_persona_header,
    bind_persona_header,
    header_for_chat,
    with_persona_header,
)
from app.max.types import Bot, Chat, Message
from app.storage.assistant_storage import (
    InMemoryAssistantStorage,
    default_assistant_profile,
)
from app.storage.persona_icons import DEFAULT_ICON, persona_label
from app.storage.topic_history import InMemoryTopicStorage


def test_with_persona_header_prefixes_once() -> None:
    header = f"{DEFAULT_ICON} Стандартный"
    labeled = with_persona_header("Привет", header)
    assert labeled == f"{header}\nПривет"
    assert with_persona_header(labeled, header) == labeled


def test_with_persona_header_empty_body_is_just_the_name() -> None:
    header = f"{DEFAULT_ICON} Стандартный"
    assert with_persona_header("", header) == header


def test_with_persona_header_keeps_total_under_limit() -> None:
    header = f"{DEFAULT_ICON} Стандартный"
    body = "я" * (MAX_TEXT_SAFE + 50)
    labeled = with_persona_header(body, header)
    assert labeled.startswith(f"{header}\n")
    assert len(labeled) <= MAX_TEXT_SAFE


@pytest.mark.asyncio
async def test_header_for_chat_uses_active_persona() -> None:
    storage = InMemoryAssistantStorage()
    custom = default_assistant_profile().model_copy(
        update={"id": "coder", "name": "Сеньор", "icon": "🧑‍💻"}
    )
    await storage.save_assistant(3, custom)
    await storage.set_active_assistant(3, "coder")
    bind_persona_header(storage)
    try:
        assert await header_for_chat(3) == persona_label("Сеньор", "🧑‍💻")
        text = await attach_persona_header(3, "Готово")
        assert text == "🧑‍💻 Сеньор\nГотово"
    finally:
        bind_persona_header(None)


@pytest.mark.asyncio
async def test_header_appends_active_topic_in_brackets() -> None:
    storage = InMemoryAssistantStorage()
    topics = InMemoryTopicStorage()
    custom = default_assistant_profile().model_copy(
        update={"id": "coder", "name": "Сеньор", "icon": "🧑‍💻"}
    )
    await storage.save_assistant(3, custom)
    await storage.set_active_assistant(3, "coder")
    topic_id = await topics.create_topic(3, "coder", "General")
    await topics.set_active_topic(3, "coder", topic_id)
    bind_persona_header(storage, topics)
    try:
        assert await header_for_chat(3) == "🧑‍💻 Сеньор [Общая]"
        text = await attach_persona_header(3, "Готово")
        assert text == "🧑‍💻 Сеньор [Общая]\nГотово"
        assert await attach_persona_header(3, text) == text
    finally:
        bind_persona_header(None)


@pytest.mark.asyncio
async def test_attach_skips_when_unbound() -> None:
    bind_persona_header(None)
    assert await attach_persona_header(1, "как есть") == "как есть"


@pytest.mark.asyncio
async def test_chrome_bot_prefixes_send_edit_and_caption(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.bot.main import _REPLY_MARKUP_UNSET, _ChromeBot

    def _bucket(reply_markup: object, with_buttons: str, plain: str) -> str:
        has_buttons = (
            reply_markup is not None and reply_markup is not _REPLY_MARKUP_UNSET
        )
        return with_buttons if has_buttons else plain

    captured: dict[str, Any] = {}

    async def fake_send(
        self: Bot,
        chat_id: int,
        text: str,
        reply_markup: object | None = None,
        **_kwargs: object,
    ) -> Message:
        key = _bucket(reply_markup, "send", "plain_send")
        captured[key] = text
        return Message(message_id="m1", chat=Chat(id=chat_id), text=text, bot=self)

    async def fake_edit(
        self: Bot,
        text: str,
        *,
        chat_id: int,
        message_id: str | int,
        reply_markup: object = None,
    ) -> Message:
        key = _bucket(reply_markup, "edit", "plain_edit")
        captured[key] = text
        return Message(
            message_id=str(message_id), chat=Chat(id=chat_id), text=text, bot=self
        )

    async def fake_bytes(
        self: Bot,
        chat_id: int,
        *,
        kind: str,
        payload: object,
        filename: str,
        caption: str | None,
        reply_markup: object | None,
    ) -> Message:
        key = _bucket(reply_markup, "caption", "plain_caption")
        captured[key] = caption
        return Message(message_id="m2", chat=Chat(id=chat_id), bot=self)

    monkeypatch.setattr(Bot, "send_message", fake_send)
    monkeypatch.setattr(Bot, "edit_message_text", fake_edit)
    monkeypatch.setattr(Bot, "_send_bytes", fake_bytes)

    storage = InMemoryAssistantStorage()
    bind_persona_header(storage)
    bot = _ChromeBot(SimpleNamespace())
    try:
        await bot.send_message(9, "Ответ")
        await bot.edit_message_text("Статус", chat_id=9, message_id="m1")
        await bot._send_bytes(
            9,
            kind="image",
            payload=b"x",
            filename="a.jpg",
            caption=None,
            reply_markup=None,
        )
        menu = object()
        await bot.send_message(9, "Главное меню", reply_markup=menu)
        await bot.edit_message_text(
            "Настройки", chat_id=9, message_id="m1", reply_markup=menu
        )
        await bot._send_bytes(
            9,
            kind="image",
            payload=b"x",
            filename="a.jpg",
            caption="Картинка",
            reply_markup=menu,
        )
    finally:
        bind_persona_header(None)

    header = f"{DEFAULT_ICON} Стандартный"
    assert captured["send"] == "Главное меню"
    assert captured["edit"] == "Настройки"
    assert captured["caption"] == "Картинка"
    assert captured["plain_send"] == f"{header}\nОтвет"
    assert captured["plain_edit"] == f"{header}\nСтатус"
    assert captured["plain_caption"] == header
