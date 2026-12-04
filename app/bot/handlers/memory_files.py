"""Вкладка файлов и кнопка «Сохранить в память».

Удаление и «Забудь всё» сносят и строку, и объект в S3.
Callback чужого пользователя файл не трогает.
"""

from __future__ import annotations

import uuid

import app.bot.screens as screens
from app.bot import runtime as R
from app.bot.constants import CallbackQuery, Message, logger
from app.bot.handlers.memory import _actor, _ready, _show
from app.infra.settings import get_settings
from app.llm.assist_ai import AssistAIClient
from app.memory.file_storage import FileStore
from app.memory.save_flow import accept_save
from app.memory.storage import FactStore
from app.storage.s3_storage import S3Storage

_DB = "Не удалось изменить память. Попробуйте позже."


async def _files_screen(
    message: Message,
    memory_files: FileStore,
    user_id: int,
    page: int,
) -> None:
    try:
        files = await memory_files.list_files(user_id)
    except Exception as exc:
        logger.warning("memory_files_screen_failed", error=type(exc).__name__)
        await message.answer(_DB)
        return
    limit = get_settings().memory_files_limit
    text, markup = screens._files_markup(files, page, limit=limit)
    await R._edit_inline(message, text, markup)


async def on_memory_files_tab(
    query: CallbackQuery,
    memory_store: FactStore | None = None,
    memory_files: FileStore | None = None,
) -> None:
    message = R._query_message(query)
    if message is None or not _ready(memory_store) or memory_files is None:
        await query.answer()
        return
    await query.answer()
    await _files_screen(message, memory_files, query.from_user.id, 0)


async def on_memory_stats_tab(
    query: CallbackQuery,
    memory_store: FactStore | None = None,
    memory_files: FileStore | None = None,
) -> None:
    message = R._query_message(query)
    if message is None or not _ready(memory_store) or memory_store is None:
        await query.answer()
        return
    if memory_files is None:
        await query.answer()
        return
    await query.answer()
    user_id = query.from_user.id
    try:
        active, superseded = await memory_store.summary(user_id)
        counts, size_bytes, chunks = await memory_files.summary(user_id)
    except Exception as exc:
        logger.warning("memory_stats_failed", error=type(exc).__name__)
        await message.answer(_DB)
        return
    from app.memory.cleanup import displayed_cleanup_at

    moment = await displayed_cleanup_at()
    cleaned = "ещё не было" if moment is None else moment.strftime("%d.%m.%Y %H:%M UTC")
    text, markup = screens._stats_markup(
        active=active,
        superseded=superseded,
        files_by_status=counts,
        size_bytes=size_bytes,
        chunks=chunks,
        cleaned=cleaned,
    )
    await R._edit_inline(message, text, markup)


async def on_memory_facts_tab(
    query: CallbackQuery,
    memory_store: FactStore | None = None,
) -> None:
    message = R._query_message(query)
    if message is None or not _ready(memory_store) or memory_store is None:
        await query.answer()
        return
    await query.answer()
    await _show(message, memory_store, query.from_user.id, 0)


async def on_memory_files_page(
    query: CallbackQuery,
    memory_store: FactStore | None = None,
    memory_files: FileStore | None = None,
) -> None:
    message = R._query_message(query)
    if message is None or not _ready(memory_store) or memory_files is None:
        await query.answer()
        return
    raw = (query.data or "").removeprefix("mem:fpage:")
    if not raw.isdigit():
        await query.answer("Неверная страница", show_alert=True)
        return
    await query.answer()
    await _files_screen(message, memory_files, query.from_user.id, int(raw))


def _file_target(data: str) -> tuple[int, str] | None:
    rest = data.removeprefix("mem:fdel:")
    page_raw, sep, file_id = rest.partition(":")
    if not sep or not page_raw.isdigit():
        return None
    try:
        uuid.UUID(file_id)
    except ValueError:
        return None
    return int(page_raw), file_id


async def on_memory_file_delete(
    query: CallbackQuery,
    memory_store: FactStore | None = None,
    memory_files: FileStore | None = None,
    s3_storage: S3Storage | None = None,
) -> None:
    message = R._query_message(query)
    if message is None or not _ready(memory_store) or memory_files is None:
        await query.answer()
        return
    target = _file_target(query.data or "")
    if target is None:
        await query.answer("Файл не найден.", show_alert=True)
        return
    page, file_id = target
    user_id = query.from_user.id
    try:
        removed = await memory_files.delete(user_id, file_id)
    except Exception as exc:
        logger.warning("memory_file_delete_failed", error=type(exc).__name__)
        await query.answer()
        await message.answer(_DB)
        return
    if removed is None:
        await query.answer("Файл не найден.", show_alert=True)
        return
    if s3_storage is not None:
        await s3_storage.delete_object(removed.s3_key)
    await query.answer()
    logger.info("memory_file_deleted", user_id=user_id)
    await _files_screen(message, memory_files, user_id, page)


async def on_memory_save(
    query: CallbackQuery,
    assistant: AssistAIClient | None = None,
    memory_files: FileStore | None = None,
    s3_storage: S3Storage | None = None,
) -> None:
    """Сохраняет файл того, кто нажал кнопку. Чужой токен отклоняется."""
    message = R._query_message(query)
    if message is None:
        await query.answer()
        return
    if not get_settings().memory_enabled:
        await query.answer("Память выключена.", show_alert=True)
        return
    token = (query.data or "").removeprefix("mem:save:")
    user_id = query.from_user.id if query.from_user else _actor(message)
    text = await accept_save(
        token,
        user_id,
        storage=s3_storage,
        store=memory_files,
        assistant=assistant,
    )
    await query.answer()
    await message.answer(text)


async def delete_user_files(
    memory_files: object | None,
    s3_storage: object | None,
    user_id: int,
) -> None:
    """Снос файлов пользователя и объектов. Ошибку базы отдаёт вызывающему."""
    delete_all = getattr(memory_files, "delete_all", None)
    if delete_all is None:
        return
    keys = await delete_all(user_id)
    delete_object = getattr(s3_storage, "delete_object", None)
    if delete_object is None:
        return
    for key in keys:
        await delete_object(key)
