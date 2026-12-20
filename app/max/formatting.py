"""Разметка исходящего текста для Bot API MAX.

Площадка рисует жирный, курсив, подчёркивание и зачёркивание только если
в теле сообщения задан ``format``. Модель часто мешает Markdown и HTML
(``<u>``), а MAX в режиме markdown ждёт ``++подчёркивание++``.
"""

from __future__ import annotations

import re

_PLACEHOLDER = "\x00{}\x00"
_CODE_FENCE = re.compile(r"```.*?```", re.DOTALL)
_CODE_INLINE = re.compile(r"`[^`\n]+`")
_HTML_PAIR = re.compile(
    r"<(b|strong|i|em|u|ins|s|strike|del|code|pre)>(.*?)</\1>",
    re.IGNORECASE | re.DOTALL,
)
_HTML_WRAP = {
    "b": ("**", "**"),
    "strong": ("**", "**"),
    "i": ("*", "*"),
    "em": ("*", "*"),
    "u": ("++", "++"),
    "ins": ("++", "++"),
    "s": ("~~", "~~"),
    "strike": ("~~", "~~"),
    "del": ("~~", "~~"),
    "code": ("`", "`"),
    "pre": ("`", "`"),
}
_MARKUP = re.compile(
    r"""
    ```.+?```
    | `[^`\n]+`
    | \*\*\*[^*\n]+?\*\*\*
    | ___[^_\n]+?___
    | \*\*[^*\n]+?\*\*
    | __[^_\n]+?__
    | ~~.+?~~
    | \+\+.+?\+\+
    | (?<!\*)\*(?!\*)(?!\s)[^*\n]+?(?<!\s)\*(?!\*)
    | (?<![\w])_(?!_)(?!\s)[^_\n]+?(?<!\s)_(?![\w])
    | \[[^\]\n]+\]\([^)\n]+\)
    | ^\#{1,3}\s+\S
    | ^>\s+\S
    """,
    re.VERBOSE | re.DOTALL | re.MULTILINE,
)
_MAX_HTML_PASSES = 32


def prepare_outgoing_text(text: str) -> tuple[str, str | None]:
    """Готовит текст и ``format`` для POST/PUT ``/messages``.

    Без закрытой разметки ``format`` не ставится: обычные реплики бота
    уходят как раньше.
    """
    converted = html_to_max_markdown(text)
    if _MARKUP.search(converted):
        return converted, "markdown"
    return converted, None


def html_to_max_markdown(text: str) -> str:
    """Переводит HTML-теги MAX в markdown площадки. Код не трогает."""
    if not text or "<" not in text:
        return text
    protected, held = _protect_code(text)
    converted = _replace_html_pairs(protected)
    return _restore_code(converted, held)


def _protect_code(text: str) -> tuple[str, list[str]]:
    held: list[str] = []

    def _hold(match: re.Match[str]) -> str:
        held.append(match.group(0))
        return _PLACEHOLDER.format(len(held) - 1)

    without_fences = _CODE_FENCE.sub(_hold, text)
    return _CODE_INLINE.sub(_hold, without_fences), held


def _restore_code(text: str, held: list[str]) -> str:
    restored = text
    for index, chunk in enumerate(held):
        restored = restored.replace(_PLACEHOLDER.format(index), chunk)
    return restored


def _replace_html_pairs(text: str) -> str:
    current = text
    for _ in range(_MAX_HTML_PASSES):
        updated = _HTML_PAIR.sub(_html_pair_to_markdown, current)
        if updated == current:
            return updated
        current = updated
    return current


def _html_pair_to_markdown(match: re.Match[str]) -> str:
    tag = match.group(1).lower()
    inner = match.group(2)
    left, right = _HTML_WRAP[tag]
    return f"{left}{inner}{right}"
