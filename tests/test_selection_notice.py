"""Выбор персоны или темы оставляет в чате строку, которую очистка не снимает."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from app.bot.constants import _CHROME_BUCKET, _KEEP_OUTGOING, _SKIP_PERSONA_HEADER
from app.bot.handlers.assistants import on_asst_use
from app.bot.handlers.topics import on_topic_use
from app.bot.persona_header import bind_persona_header
from app.bot.selection_notice import selection_notice, send_active_selection
from app.max.types import Bot, Chat, Message
from app.storage.assistant_storage import (
    InMemoryAssistantStorage,
    default_assistant_profile,
)
from app.storage.topic_history import InMemoryTopicStorage


def test_selection_notice_two_lines() -> None:
    assert selection_notice("Сеньор", "Общая", icon="🧑‍💻") == (
        "Персона: 🧑‍💻 Сеньор\nТема: Общая"
    )
    assert selection_notice("  Сеньор  ", "General", icon="🧑‍💻") == (
        "Персона: 🧑‍💻 Сеньор\nТема: General"
    )
    assert (
        selection_notice("Сеньор", "   ", icon="🧑‍💻")
        == "Персона: 🧑‍💻 Сеньор\nТема: Общая"
    )


@pytest.mark.asyncio
async def test_send_keeps_message_out_of_chat_cleanup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.bot.main import _ChromeBot

    captured: dict[str, Any] = {}

    async def fake_send(
        self: Bot,
        chat_id: int,
        text: str,
        reply_markup: object | None = None,
        **_kwargs: object,
    ) -> Message:
        captured["text"] = text
        captured["keep"] = _KEEP_OUTGOING.get()
        captured["skip"] = _SKIP_PERSONA_HEADER.get()
        return Message(
            message_id="notice.1", chat=Chat(id=chat_id), text=text, bot=self
        )

    monkeypatch.setattr(Bot, "send_message", fake_send)
    storage = InMemoryAssistantStorage()
    topics = InMemoryTopicStorage()
    profile = default_assistant_profile().model_copy(
        update={"id": "coder", "name": "Сеньор", "icon": "🧑‍💻"}
    )
    await storage.save_assistant(3, profile)
    await storage.set_active_assistant(3, "coder")
    topic_id = await topics.create_topic(3, "coder", "General")
    await topics.set_active_topic(3, "coder", topic_id)
    bind_persona_header(storage, topics)
    bot = _ChromeBot(SimpleNamespace())  # type: ignore[arg-type]
    message = Message(message_id="screen.1", chat=Chat(id=3), bot=bot)
    bucket: list[str] = []
    token = _CHROME_BUCKET.set(bucket)
    try:
        await send_active_selection(message, storage, topics, "coder")
    finally:
        _CHROME_BUCKET.reset(token)
        bind_persona_header(None)

    assert captured["text"] == "Персона: 🧑‍💻 Сеньор\nТема: Общая"
    assert captured["keep"] is True
    assert captured["skip"] is True
    assert bucket == []
    assert _KEEP_OUTGOING.get() is False
    assert _SKIP_PERSONA_HEADER.get() is False


@pytest.mark.asyncio
async def test_persona_choice_announces_active_topic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.bot.runtime as runtime

    storage = InMemoryAssistantStorage()
    topics = InMemoryTopicStorage()
    profile = default_assistant_profile().model_copy(
        update={"id": "coder", "name": "Сеньор", "icon": "🧑‍💻"}
    )
    await storage.save_assistant(4, profile)
    topic_id = await topics.create_topic(4, "coder", "Работа")
    await topics.set_active_topic(4, "coder", topic_id)
    sent: list[str] = []

    async def answer(text: str, reply_markup: object = None, **_kwargs: object) -> None:
        del reply_markup
        sent.append(text)

    message = SimpleNamespace(chat=SimpleNamespace(id=4), answer=answer)
    monkeypatch.setattr(runtime, "_query_message", lambda _query: message)
    monkeypatch.setattr(runtime, "_close_screen", AsyncMock())
    query = SimpleNamespace(data="asst:use:coder", answer=AsyncMock())
    await on_asst_use(
        query,  # type: ignore[arg-type]
        assistant_storage=storage,
        topic_storage=topics,
        state=SimpleNamespace(),  # type: ignore[arg-type]
    )
    assert sent == ["Персона: 🧑‍💻 Сеньор\nТема: Работа"]


@pytest.mark.asyncio
async def test_topic_choice_announces_selected_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.bot.runtime as runtime

    storage = InMemoryAssistantStorage()
    topics = InMemoryTopicStorage()
    profile = default_assistant_profile().model_copy(
        update={"id": "coder", "name": "Сеньор", "icon": "🧑‍💻"}
    )
    await storage.save_assistant(5, profile)
    await storage.set_active_assistant(5, "coder")
    topic_id = await topics.create_topic(5, "coder", "Работа")
    sent: list[str] = []

    async def answer(text: str, reply_markup: object = None, **_kwargs: object) -> None:
        del reply_markup
        sent.append(text)

    message = SimpleNamespace(chat=SimpleNamespace(id=5), answer=answer)
    monkeypatch.setattr(runtime, "_query_message", lambda _query: message)
    monkeypatch.setattr(runtime, "_close_screen", AsyncMock())
    monkeypatch.setattr(
        runtime, "_persona_id_for_query", AsyncMock(return_value="coder")
    )
    query = SimpleNamespace(data=f"topic:use:coder:{topic_id}", answer=AsyncMock())
    await on_topic_use(
        query,  # type: ignore[arg-type]
        topic_storage=topics,
        assistant_storage=storage,
        state=SimpleNamespace(),  # type: ignore[arg-type]
    )
    assert await topics.get_active_topic(5, "coder") == topic_id
    assert sent == ["Персона: 🧑‍💻 Сеньор\nТема: Работа"]
