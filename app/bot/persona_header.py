"""Имя активной персоны первой строкой исходящего текста."""

from __future__ import annotations

import structlog

from app.bot.max_text import MAX_TEXT_SAFE, clip_max_text
from app.storage.assistant_storage import AssistantStorage
from app.storage.persona_icons import persona_label

logger = structlog.get_logger("AssistAI.persona_header")

_storage: AssistantStorage | None = None


def bind_persona_header(storage: AssistantStorage | None) -> None:
    """Хранилище профилей для подписи исходящих. ``None`` отключает заголовок."""
    global _storage
    _storage = storage


def with_persona_header(text: str, header: str) -> str:
    """Ставит ``header`` первой строкой. Повторно тот же заголовок не дублирует."""
    line = header.strip()
    if not line:
        return text
    body = text or ""
    if body == line or body.startswith(f"{line}\n"):
        return body
    room = MAX_TEXT_SAFE - len(line) - (1 if body else 0)
    if room < 0:
        return clip_max_text(line, MAX_TEXT_SAFE)
    if not body:
        return line
    return f"{line}\n{clip_max_text(body, room)}"


async def header_for_chat(chat_id: int) -> str | None:
    """Метка активной персоны чата. Нет хранилища или профиля — ``None``."""
    storage = _storage
    if storage is None:
        return None
    try:
        profile = await storage.get_active_assistant(chat_id)
    except Exception:
        logger.exception("persona_header_lookup_failed", chat_id=chat_id)
        return None
    if profile is None:
        return None
    label = persona_label(profile.name, profile.icon)
    return label or None


async def attach_persona_header(chat_id: int, text: str | None) -> str | None:
    """Подписывает текст. Пустая подпись к медиа становится одной строкой имени."""
    header = await header_for_chat(chat_id)
    if not header:
        return text
    return with_persona_header(text or "", header)
