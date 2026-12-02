"""Имя активной персоны и темы первой строкой исходящего текста."""

from __future__ import annotations

import structlog

from app.bot.max_text import MAX_TEXT_SAFE, clip_max_text
from app.bot.models import _topic_display_name
from app.storage.assistant_storage import AssistantStorage
from app.storage.persona_icons import persona_label
from app.storage.topic_history import TopicHistoryStorage

logger = structlog.get_logger("AssistAI.persona_header")

_storage: AssistantStorage | None = None
_topics: TopicHistoryStorage | None = None


def bind_persona_header(
    storage: AssistantStorage | None,
    topic_storage: TopicHistoryStorage | None = None,
) -> None:
    """Хранилища профиля и тем для подписи исходящих. ``None`` отключает заголовок."""
    global _storage, _topics
    _storage = storage
    _topics = topic_storage if storage is not None else None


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
    if not label:
        return None
    topic = await _active_topic_label(chat_id, profile.id)
    if topic:
        return f"{label} [{topic}]"
    return label


async def _active_topic_label(chat_id: int, assistant_id: str) -> str | None:
    """Имя активной темы. Нет хранилища или темы — ``None``, без создания темы."""
    storage = _topics
    if storage is None:
        return None
    try:
        topic_id = await storage.get_active_topic(chat_id, assistant_id)
        topics = await storage.list_topics(chat_id, assistant_id)
    except Exception:
        logger.exception("persona_header_topic_lookup_failed", chat_id=chat_id)
        return None
    found = next((item["name"] for item in topics if item["id"] == topic_id), "")
    shown = " ".join(_topic_display_name(found).split())
    return shown or None


async def attach_persona_header(chat_id: int, text: str | None) -> str | None:
    """Подписывает текст. Пустая подпись к медиа становится одной строкой имени."""
    header = await header_for_chat(chat_id)
    if not header:
        return text
    return with_persona_header(text or "", header)
