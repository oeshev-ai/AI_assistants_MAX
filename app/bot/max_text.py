"""Длина текста так, как её считает Bot API MAX.

Лимит сообщения — 4000 символов (code points), не байты и не UTF-16.
Запас ниже потолка: отказ доставки откатывает уже оплаченный ход.
"""

from __future__ import annotations

# Потолок text у POST/PUT /messages.
MAX_TEXT_LIMIT = 4000
# Запас ниже потолка.
MAX_TEXT_SAFE = 3900


def max_text_units(text: str) -> int:
    """Длина в символах Unicode."""
    return len(text)


def clip_max_text(text: str, limit: int = MAX_TEXT_SAFE) -> str:
    """Префикс не длиннее ``limit`` символов."""
    if limit <= 0 or not text:
        return ""
    if len(text) <= limit:
        return text
    return text[:limit]


def split_max_text(text: str, limit: int = MAX_TEXT_SAFE) -> list[str]:
    """Режет текст на куски не длиннее ``limit`` символов."""
    if limit <= 0 or not text:
        return []
    return [text[index : index + limit] for index in range(0, len(text), limit)]
