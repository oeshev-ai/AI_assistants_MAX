"""Экран фактов. Пять на страницу: весь список в одно сообщение не влезает."""

from __future__ import annotations

from app.bot.max_text import MAX_TEXT_SAFE, split_max_text
from app.bot.models import _confirm_row
from app.max.types import InlineKeyboardButton, InlineKeyboardMarkup
from app.memory.storage import StoredFact

# Не PAGE_SIZE тем: у памяти свой потолок, иначе пять длинных фактов режутся.
MEMORY_PAGE_SIZE = 5

_EMPTY = (
    "Память пуста.\n\n"
    "Запомнить фразу: /remember текст\n"
    "или кнопка «Запомнить».\n"
    "Список и удаление: /memory."
)
_FORGET_TEXT = (
    "Удалить все сохранённые факты?\n"
    "Следующее подтверждение сотрёт их без восстановления."
)


def _page_bounds(count: int, page: int) -> tuple[int, int, int]:
    total = max(1, (count + MEMORY_PAGE_SIZE - 1) // MEMORY_PAGE_SIZE)
    current = min(max(page, 0), total - 1)
    start = current * MEMORY_PAGE_SIZE
    return current, total, start


def _fit_lines(lines: list[str]) -> str:
    """Целые строки, пока сообщение короче потолка MAX. Хвост страницы отбрасывается."""
    kept: list[str] = []
    for line in lines:
        candidate = "\n".join([*kept, line])
        pieces = split_max_text(candidate, MAX_TEXT_SAFE)
        if pieces != [candidate] and kept:
            break
        kept.append(line)
    return "\n".join(kept)


def _memory_text(facts: list[StoredFact], page: int) -> str:
    if not facts:
        return _EMPTY
    current, total, start = _page_bounds(len(facts), page)
    shown = facts[start : start + MEMORY_PAGE_SIZE]
    lines = [f"Память. Страница {current + 1} из {total}", ""]
    for offset, fact in enumerate(shown, start=1):
        lines.append(f"{offset}. {fact.fact}")
    return _fit_lines(lines)


def _memory_keyboard(facts: list[StoredFact], page: int) -> InlineKeyboardMarkup:
    current, total, start = _page_bounds(len(facts), page)
    shown = facts[start : start + MEMORY_PAGE_SIZE]
    rows: list[list[InlineKeyboardButton]] = []
    for fact in shown:
        rows.append(
            [
                InlineKeyboardButton(
                    text="🗑 Удалить",
                    callback_data=f"mem:del:{current}:{fact.id}",
                )
            ]
        )
    if total > 1:
        pager: list[InlineKeyboardButton] = []
        if current > 0:
            pager.append(
                InlineKeyboardButton(text="◀️", callback_data=f"mem:page:{current - 1}")
            )
        if current < total - 1:
            pager.append(
                InlineKeyboardButton(text="▶️", callback_data=f"mem:page:{current + 1}")
            )
        if pager:
            rows.append(pager)
    rows.append([InlineKeyboardButton(text="Запомнить", callback_data="mem:remember")])
    if facts:
        rows.append(
            [InlineKeyboardButton(text="Забудь всё", callback_data="mem:forget")]
        )
    rows.append([InlineKeyboardButton(text="Готово", callback_data="mem:done")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _memory_markup(
    facts: list[StoredFact], page: int
) -> tuple[str, InlineKeyboardMarkup]:
    return _memory_text(facts, page), _memory_keyboard(facts, page)


def _memory_forget_markup() -> tuple[str, InlineKeyboardMarkup]:
    return _FORGET_TEXT, _confirm_row(
        "✅ Да, удалить всё", "mem:forget:yes", "mem:list"
    )
