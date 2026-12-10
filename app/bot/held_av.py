"""Последнее аудио или видео на один следующий ход.

Байты в историю не пишутся: хранится только ``file_id`` (URL MAX).
Следующий текстовый ход без нового файла скачивает его снова, чтобы
``transcribe_media`` видел вложение. Чужая персона и просроченный TTL
файл не получают.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import structlog

from app.media.media_tools import UserMedia, UserMediaKind

logger = structlog.get_logger("held_av")

_HELD: dict[tuple[int, int], HeldAv] = {}


@dataclass(frozen=True)
class HeldAv:
    assistant_id: str
    kind: UserMediaKind
    filename: str
    mime_type: str
    file_id: str
    saved_at: float


def reset_held_av() -> None:
    """Только для тестов."""
    _HELD.clear()


def drop_held_av(chat_id: int, user_id: int) -> bool:
    return _HELD.pop((chat_id, user_id), None) is not None


def remember_av(
    chat_id: int,
    user_id: int,
    assistant_id: str,
    items: list[UserMedia],
) -> None:
    """Запоминает последнее аудио или видео. Новый файл сменяет предыдущий."""
    chosen: UserMedia | None = None
    for item in items:
        if item.kind in {"audio", "video"}:
            chosen = item
    key = (chat_id, user_id)
    if chosen is None:
        return
    if not chosen.file_id:
        _HELD.pop(key, None)
        return
    _HELD[key] = HeldAv(
        assistant_id=assistant_id,
        kind=chosen.kind,
        filename=chosen.filename,
        mime_type=chosen.mime_type,
        file_id=chosen.file_id,
        saved_at=time.monotonic(),
    )


def take_av(chat_id: int, user_id: int, assistant_id: str) -> HeldAv | None:
    """Забирает файл этой персоны. Чужой слот не трогает."""
    key = (chat_id, user_id)
    held = _HELD.get(key)
    if held is None:
        return None
    if time.monotonic() - held.saved_at > _ttl():
        _HELD.pop(key, None)
        return None
    if held.assistant_id != assistant_id:
        return None
    _HELD.pop(key, None)
    return held


def followup_note(kind: UserMediaKind, filename: str) -> str:
    label = "видео" if kind == "video" else "аудио"
    return (
        f"[К этому сообщению приложено {label} «{filename}» с прошлого хода. "
        "Если пользователь просит расшифровку, речь в текст или транскрипт — "
        "вызови transcribe_media.]"
    )


async def carry_av(
    *,
    chat_id: int,
    user_id: int,
    assistant_id: str,
    user_media: list[UserMedia],
    user_text: str,
    bot: object | None,
) -> tuple[list[UserMedia], str]:
    """Новый файл запоминает. Пустой ход подставляет прошлый, один раз."""
    if any(item.kind in {"audio", "video"} for item in user_media):
        remember_av(chat_id, user_id, assistant_id, user_media)
        return user_media, user_text
    if bot is None:
        return user_media, user_text
    held = take_av(chat_id, user_id, assistant_id)
    if held is None:
        return user_media, user_text
    from app.infra.settings import get_settings
    from app.llm.vision import VisionError, download_telegram_file

    limit = get_settings().upload_max_mb * 1024 * 1024
    try:
        data = await download_telegram_file(bot, held.file_id, max_bytes=limit)
    except VisionError:
        logger.warning("held_av_download_failed", kind=held.kind)
        return user_media, user_text
    media = UserMedia(
        kind=held.kind,
        filename=held.filename,
        mime_type=held.mime_type,
        data=data,
        file_id=held.file_id,
    )
    note = followup_note(held.kind, held.filename)
    text = f"{user_text}\n\n{note}" if user_text else note
    return [media], text


def _ttl() -> float:
    from app.storage.pending_media import pending_ttl_seconds

    return float(pending_ttl_seconds())
