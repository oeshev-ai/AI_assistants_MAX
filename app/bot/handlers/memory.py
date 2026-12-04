"""Команды и кнопки памяти. Чужой user_id в callback не смотрит чужие факты."""

from __future__ import annotations

import uuid

import app.bot.screens as screens
from app.bot import runtime as R
from app.bot.constants import (
    _SCREEN_MEMORY,
    CallbackQuery,
    FSMContext,
    Message,
    logger,
)
from app.bot.states import RememberSG
from app.infra.settings import get_settings
from app.llm.assist_ai import AssistAIClient
from app.max.types import BotCommand
from app.memory.embeddings import MemoryEmbeddings
from app.memory.extractor import remember_explicit
from app.memory.storage import FactStore

_OFF = "Память выключена."
_ASK = "Что запомнить? Одной фразой, до 300 символов.\n/cancel — отмена"
_INVALID = "Не получилось запомнить. Нужна короткая фраза о вас, до 300 символов."
_DB = "Не удалось открыть память. Попробуйте позже."
_DB_CHANGE = "Не удалось изменить память. Попробуйте позже."
_DB_SAVE = "Не удалось запомнить. Попробуйте позже."
_REPLIES = {
    "added": "Запомнила.",
    "duplicate": "Уже помню",
    "invalid": _INVALID,
}


def memory_commands() -> list[BotCommand]:
    """В меню команд бота только при включённой памяти."""
    if not get_settings().memory_enabled:
        return []
    return [
        BotCommand(command="memory", description="Сохранённые факты"),
        BotCommand(command="remember", description="Запомнить фразу"),
    ]


def _ready(store: FactStore | None) -> bool:
    return get_settings().memory_enabled and store is not None


def _actor(message: Message) -> int:
    user = message.from_user
    if user is not None:
        return user.id
    return message.chat.id


def _command_body(text: str | None) -> str:
    _name, _sep, body = (text or "").strip().partition(" ")
    return body.strip()


async def open_memory(
    message: Message,
    state: FSMContext,
    memory_store: FactStore | None,
    *,
    page: int = 0,
    user_id: int | None = None,
) -> bool:
    """Список фактов этого пользователя. Выключено — экран не открываем."""
    if not _ready(memory_store) or memory_store is None:
        return False
    # У callback автор сообщения — бот, владелец фактов — тот, кто нажал.
    if user_id is None:
        user_id = _actor(message)
    try:
        facts = await memory_store.list_active(user_id)
    except Exception as exc:
        logger.warning("memory_screen_failed", error=type(exc).__name__)
        await message.answer("Не удалось открыть память. Попробуйте позже.")
        return True
    text, markup = screens._memory_markup(facts, page)
    await R._upsert_screen(message, state, _SCREEN_MEMORY, text, markup)
    return True


async def _show(
    message: Message,
    memory_store: FactStore,
    user_id: int,
    page: int,
) -> None:
    """Список на уже открытом экране. Сбой базы — сообщение, не исключение."""
    try:
        facts = await memory_store.list_active(user_id)
    except Exception as exc:
        logger.warning("memory_screen_failed", error=type(exc).__name__)
        await message.answer(_DB)
        return
    text, markup = screens._memory_markup(facts, page)
    await R._edit_inline(message, text, markup)


async def cmd_memory(
    message: Message,
    state: FSMContext,
    memory_store: FactStore | None = None,
) -> None:
    """Открывает список. При выключенной памяти кнопки в меню нет, команда молчит коротко."""
    if not await open_memory(message, state, memory_store):
        await message.answer(_OFF)


async def _save(
    message: Message,
    assistant: AssistAIClient,
    memory_store: FactStore,
    text: str,
) -> None:
    user_id = _actor(message)
    try:
        status = await remember_explicit(
            memory_store, MemoryEmbeddings(assistant), user_id, text
        )
    except Exception as exc:
        logger.warning("memory_save_failed", error=type(exc).__name__)
        await message.answer(_DB_SAVE)
        return
    # Текст факта в лог не пишем: это личные данные.
    logger.info("memory_explicit", user_id=user_id, result=status)
    await message.answer(_REPLIES.get(status, _INVALID))


async def cmd_remember(
    message: Message,
    state: FSMContext,
    assistant: AssistAIClient | None = None,
    memory_store: FactStore | None = None,
) -> None:
    """``/remember текст`` пишет сразу. Без текста ждёт следующую фразу."""
    if not _ready(memory_store) or memory_store is None or assistant is None:
        await message.answer(_OFF)
        return
    body = _command_body(message.text)
    if not body:
        await R._drop_flow(state)
        await state.set_state(RememberSG.text)
        await message.answer(_ASK)
        return
    await _save(message, assistant, memory_store, body)
    await R._reset_flow(state)


async def sg_remember_text(
    message: Message,
    state: FSMContext,
    assistant: AssistAIClient | None = None,
    memory_store: FactStore | None = None,
) -> None:
    """Фраза после «Запомнить». Экстрактор для этого пути не вызывается."""
    if not _ready(memory_store) or memory_store is None or assistant is None:
        await R._reset_flow(state)
        await message.answer(_OFF)
        return
    body = (message.text or "").strip()
    if not body:
        await message.answer(_ASK)
        return
    await _save(message, assistant, memory_store, body)
    await R._reset_flow(state)


async def on_menu_memory(
    query: CallbackQuery,
    state: FSMContext,
    memory_store: FactStore | None = None,
) -> None:
    message = R._query_message(query)
    if message is None:
        await query.answer()
        return
    await query.answer()
    if not await open_memory(message, state, memory_store, user_id=query.from_user.id):
        await message.answer(_OFF)


async def on_memory_list(
    query: CallbackQuery,
    memory_store: FactStore | None = None,
) -> None:
    message = R._query_message(query)
    if message is None or not _ready(memory_store) or memory_store is None:
        await query.answer()
        return
    await query.answer()
    await _show(message, memory_store, query.from_user.id, 0)


async def on_memory_page(
    query: CallbackQuery,
    memory_store: FactStore | None = None,
) -> None:
    message = R._query_message(query)
    if message is None or not _ready(memory_store) or memory_store is None:
        await query.answer()
        return
    raw = (query.data or "").removeprefix("mem:page:")
    if not raw.isdigit():
        await query.answer("Неверная страница", show_alert=True)
        return
    await query.answer()
    await _show(message, memory_store, query.from_user.id, int(raw))


def _delete_target(data: str) -> tuple[int, str] | None:
    rest = data.removeprefix("mem:del:")
    page_raw, sep, fact_id = rest.partition(":")
    if not sep or not page_raw.isdigit():
        return None
    try:
        uuid.UUID(fact_id)
    except ValueError:
        return None
    return int(page_raw), fact_id


async def on_memory_delete(
    query: CallbackQuery,
    memory_store: FactStore | None = None,
) -> None:
    """Удаляет факт только у того, кто нажал кнопку."""
    message = R._query_message(query)
    if message is None or not _ready(memory_store) or memory_store is None:
        await query.answer()
        return
    target = _delete_target(query.data or "")
    if target is None:
        await query.answer("Факт не найден.", show_alert=True)
        return
    page, fact_id = target
    user_id = query.from_user.id
    try:
        removed = await memory_store.delete(user_id, fact_id)
    except Exception as exc:
        logger.warning("memory_delete_failed", error=type(exc).__name__)
        await query.answer()
        await message.answer(_DB_CHANGE)
        return
    if not removed:
        await query.answer("Факт не найден.", show_alert=True)
        return
    await query.answer()
    logger.info("memory_fact_deleted", user_id=user_id)
    await _show(message, memory_store, user_id, page)


async def on_memory_forget_ask(
    query: CallbackQuery,
    memory_store: FactStore | None = None,
) -> None:
    message = R._query_message(query)
    if message is None or not _ready(memory_store):
        await query.answer()
        return
    await query.answer()
    text, markup = screens._memory_forget_markup()
    await R._edit_inline(message, text, markup)


async def on_memory_forget_yes(
    query: CallbackQuery,
    memory_store: FactStore | None = None,
    memory_files: object | None = None,
    s3_storage: object | None = None,
) -> None:
    message = R._query_message(query)
    if message is None or not _ready(memory_store) or memory_store is None:
        await query.answer()
        return
    user_id = query.from_user.id
    try:
        from app.bot.handlers.memory_files import delete_user_files

        await delete_user_files(memory_files, s3_storage, user_id)
        removed = await memory_store.delete_all(user_id)
    except Exception as exc:
        logger.warning("memory_forget_failed", error=type(exc).__name__)
        await query.answer()
        await message.answer(_DB_CHANGE)
        return
    await query.answer()
    logger.info("memory_facts_cleared", user_id=user_id, removed=removed)
    await _show(message, memory_store, user_id, 0)


async def on_memory_remember(
    query: CallbackQuery,
    state: FSMContext,
    memory_store: FactStore | None = None,
) -> None:
    message = R._query_message(query)
    if message is None:
        await query.answer()
        return
    if not _ready(memory_store):
        await query.answer(_OFF, show_alert=True)
        return
    await R._drop_flow(state)
    await state.set_state(RememberSG.text)
    await query.answer()
    await message.answer(_ASK)


async def on_memory_done(query: CallbackQuery, state: FSMContext) -> None:
    message = R._query_message(query)
    if message is None:
        await query.answer()
        return
    await query.answer()
    await R._close_screen(message, state, _SCREEN_MEMORY)
