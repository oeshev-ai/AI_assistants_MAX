"""Меню /menu одно: повтор заменяет прежнее сообщение и не висит после каждого ответа."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from app.bot.constants import (
    _CHROME_BUCKET,
    _MENU_ANCHOR,
    _MENU_STALE,
    _SCREEN_MEMORY,
    _SCREEN_SETTINGS,
)
from app.bot.models import _reply_menu
from app.bot.runtime import (
    _apply_reply_menu,
    _CleanChat,
    _drop_menu_anchor,
    _upsert_screen,
)
from app.bot.states import MemoryFileSG, RememberSG
from app.max.fsm import FSMContext, MemoryStorage
from app.max.types import (
    Chat,
    File,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)


class _State:
    def __init__(self, data: dict[str, Any] | None = None) -> None:
        self.data = dict(data or {})

    async def get_data(self) -> dict[str, Any]:
        return dict(self.data)

    async def update_data(
        self, data: dict[str, Any] | None = None, **kwargs: Any
    ) -> dict[str, Any]:
        if data:
            kwargs.update(data)
        self.data.update(kwargs)
        return dict(self.data)


class _Bot:
    def __init__(self) -> None:
        self.deleted: list[object] = []
        self.sent = 0
        self.edits: list[tuple[object, str]] = []

    async def delete_message(self, *, chat_id: int, message_id: object) -> None:
        self.deleted.append(message_id)

    async def edit_message_text(
        self,
        text: str,
        *,
        chat_id: int,
        message_id: object,
        reply_markup: object = None,
    ) -> None:
        self.edits.append((message_id, text))

    async def send_message(
        self, chat_id: int, text: str, reply_markup: object = None, **_kwargs: object
    ) -> SimpleNamespace:
        self.sent += 1
        return SimpleNamespace(
            message_id=f"menu.{self.sent}",
            chat=SimpleNamespace(id=chat_id),
            text=text,
            reply_markup=reply_markup,
        )


def _menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Персоны [A]", callback_data="menu:assistants")]
        ]
    )


def _message(bot: _Bot) -> SimpleNamespace:
    async def answer(text: str, reply_markup: object = None, **_kwargs: object):
        return await bot.send_message(7, text, reply_markup=reply_markup)

    return SimpleNamespace(chat=SimpleNamespace(id=7), bot=bot, answer=answer)


@pytest.mark.asyncio
async def test_apply_reply_menu_deletes_previous_and_stale() -> None:
    bot = _Bot()
    state = _State({_MENU_ANCHOR: "old.1", _MENU_STALE: ["old.2", "old.1"]})
    await _apply_reply_menu(_message(bot), _menu(), state)  # type: ignore[arg-type]
    assert state.data[_MENU_ANCHOR] == "menu.1"
    assert state.data[_MENU_STALE] == []
    assert bot.deleted == ["old.1", "old.2"]


@pytest.mark.asyncio
async def test_drop_menu_anchor_clears_current_menu() -> None:
    bot = _Bot()
    state = _State({_MENU_ANCHOR: "menu.9", _MENU_STALE: ["menu.8"]})
    await _drop_menu_anchor(_message(bot), state)  # type: ignore[arg-type]
    assert state.data[_MENU_ANCHOR] is None
    assert state.data[_MENU_STALE] == []
    assert bot.deleted == ["menu.9", "menu.8"]


def _fsm() -> FSMContext:
    return FSMContext(MemoryStorage(), chat_id=7, user_id=1)


@pytest.mark.asyncio
async def test_message_clears_the_previous_menu(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    async def drop(*_args: object) -> None:
        calls.append("drop")

    async def pin(*_args: object) -> None:
        calls.append("pin")

    monkeypatch.setattr("app.bot.ui_chrome._drop_menu_anchor", drop)
    monkeypatch.setattr("app.bot.ui_chrome._apply_reply_menu", pin)

    async def boom(_event: object, _data: dict[str, Any]) -> None:
        raise RuntimeError("network")

    message = Message(message_id="user.1", chat=Chat(id=7), text="привет")
    with pytest.raises(RuntimeError, match="network"):
        await _CleanChat()(boom, message, {"state": _fsm()})
    assert calls == ["drop"]


@pytest.mark.asyncio
async def test_reply_does_not_pin_the_menu(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    async def drop(*_args: object) -> None:
        calls.append("drop")

    async def pin(*_args: object) -> None:
        calls.append("pin")

    monkeypatch.setattr("app.bot.ui_chrome._drop_menu_anchor", drop)
    monkeypatch.setattr("app.bot.ui_chrome._apply_reply_menu", pin)

    async def ok(_event: object, _data: dict[str, Any]) -> None:
        return None

    message = Message(message_id="user.1", chat=Chat(id=7), text="привет")
    await _CleanChat()(ok, message, {"state": _fsm()})
    assert calls == ["drop"]


def test_reply_menu_has_personas_topics_and_settings() -> None:
    menu = _reply_menu("Стандартный", "Общая")
    labels = [row[0].text for row in menu.inline_keyboard]
    payloads = [row[0].callback_data for row in menu.inline_keyboard]
    assert labels[0].startswith("Персоны [")
    assert labels[1].startswith("Темы [")
    assert labels[2] == "Настройки"
    assert payloads == ["menu:assistants", "menu:topics", "menu:settings"]


def _screen_markup() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Модель", callback_data="set:model")]
        ]
    )


@pytest.mark.asyncio
async def test_upsert_screen_edits_menu_in_place() -> None:
    bot = _Bot()
    state = _State({_MENU_ANCHOR: "menu.9", _MENU_STALE: ["menu.8"]})
    bucket: list[object] = []
    token = _CHROME_BUCKET.set(bucket)  # type: ignore[arg-type]
    try:
        await _upsert_screen(
            _message(bot),  # type: ignore[arg-type]
            state,  # type: ignore[arg-type]
            _SCREEN_SETTINGS,
            "Настройки",
            _screen_markup(),
        )
    finally:
        _CHROME_BUCKET.reset(token)
    assert bot.edits == [("menu.9", "Настройки")]
    assert bot.sent == 0
    assert bot.deleted == ["menu.8"]
    assert state.data[_MENU_ANCHOR] is None
    assert state.data[_SCREEN_SETTINGS] == "menu.9"
    assert bucket == ["menu.9"]


@pytest.mark.asyncio
async def test_upsert_screen_answers_when_no_message_to_edit() -> None:
    bot = _Bot()
    state = _State()
    await _upsert_screen(
        _message(bot),  # type: ignore[arg-type]
        state,  # type: ignore[arg-type]
        _SCREEN_SETTINGS,
        "Настройки",
        _screen_markup(),
    )
    assert bot.edits == []
    assert bot.sent == 1
    assert state.data[_SCREEN_SETTINGS] == "menu.1"


@pytest.mark.asyncio
async def test_upsert_screen_replaces_the_pressed_screen() -> None:
    bot = _Bot()
    state = _State({_SCREEN_SETTINGS: "settings.1"})
    message = _message(bot)
    message.message_id = "settings.1"
    await _upsert_screen(
        message,  # type: ignore[arg-type]
        state,  # type: ignore[arg-type]
        _SCREEN_MEMORY,
        "Память",
        _screen_markup(),
    )
    assert bot.edits == [("settings.1", "Память")]
    assert bot.sent == 0
    assert state.data[_SCREEN_MEMORY] == "settings.1"
    assert state.data[_SCREEN_SETTINGS] == "settings.1"


@pytest.mark.asyncio
async def test_add_file_lets_a_photo_through(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def noop(*_args: object, **_kwargs: object) -> None:
        return None

    monkeypatch.setattr("app.bot.ui_chrome._drop_menu_anchor", noop)
    monkeypatch.setattr("app.bot.ui_chrome._sweep_chrome", noop)
    state = _fsm()
    await state.set_state(MemoryFileSG.upload)
    seen: list[str] = []

    async def ok(_event: object, _data: dict[str, Any]) -> None:
        seen.append("ok")

    photo = Message(
        message_id="user.2",
        chat=Chat(id=7),
        photo=[File("https://example/photo.jpg", mime_type="image/jpeg")],
    )
    await _CleanChat()(ok, photo, {"state": state})
    assert seen == ["ok"]

    await state.set_state(RememberSG.text)
    sent: list[str] = []

    async def answer(text: str, **_kwargs: object) -> None:
        sent.append(text)

    photo.answer = answer  # type: ignore[method-assign]
    await _CleanChat()(ok, photo, {"state": state})
    assert seen == ["ok"]
    assert sent[0].startswith("Сначала завершите текущий шаг")
