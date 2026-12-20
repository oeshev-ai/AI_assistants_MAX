"""Исходящая разметка MAX: markdown модели и HTML подчёркивания."""

from __future__ import annotations

import pytest

from app.max.formatting import html_to_max_markdown, prepare_outgoing_text
from app.max.types import Bot

SAMPLE = (
    "**Жирный**\n"
    "*Курсив*\n"
    "<u>Подчеркнутый</u>\n"
    "~~Зачеркнутый~~\n"
    "\n"
    "Вместе: ***<u>~~жирный курсив подчёркнутый зачёркнутый~~</u>***"
)


def test_persona_sample_becomes_max_markdown() -> None:
    prepared, fmt = prepare_outgoing_text(SAMPLE)
    assert fmt == "markdown"
    assert prepared == (
        "**Жирный**\n"
        "*Курсив*\n"
        "++Подчеркнутый++\n"
        "~~Зачеркнутый~~\n"
        "\n"
        "Вместе: ***++~~жирный курсив подчёркнутый зачёркнутый~~++***"
    )


def test_plain_text_keeps_no_format() -> None:
    assert prepare_outgoing_text("Готовлю ответ…") == ("Готовлю ответ…", None)
    assert prepare_outgoing_text("🧑‍💻 Сеньор [Общая]\nПривет") == (
        "🧑‍💻 Сеньор [Общая]\nПривет",
        None,
    )


def test_html_tags_map_to_max_markdown() -> None:
    assert html_to_max_markdown("<b>жирный</b> и <i>курсив</i>") == (
        "**жирный** и *курсив*"
    )
    assert html_to_max_markdown("<strong>a</strong> <em>b</em> <ins>c</ins>") == (
        "**a** *b* ++c++"
    )
    assert html_to_max_markdown("<s>нет</s> и <del>тоже</del>") == "~~нет~~ и ~~тоже~~"


def test_html_inside_code_stays_literal() -> None:
    text = "пример `<u>код</u>` и дальше"
    prepared, fmt = prepare_outgoing_text(text)
    assert prepared == text
    assert fmt == "markdown"


def test_unclosed_markers_stay_plain() -> None:
    assert prepare_outgoing_text("ещё **жирный") == ("ещё **жирный", None)
    assert prepare_outgoing_text("<u>без закрытия") == ("<u>без закрытия", None)


def test_snake_case_is_not_italic() -> None:
    assert prepare_outgoing_text("модель eleven_multilingual_v2") == (
        "модель eleven_multilingual_v2",
        None,
    )


class _CaptureClient:
    def __init__(self) -> None:
        self.sent: list[dict[str, object]] = []
        self.edited: list[dict[str, object]] = []

    async def send_message(self, chat_id: int, body: dict[str, object]) -> dict:
        self.sent.append(body)
        return {
            "sender": {"user_id": 1, "is_bot": True, "first_name": "bot"},
            "recipient": {"chat_id": chat_id, "chat_type": "dialog"},
            "body": {"mid": "mid.fmt", "text": body.get("text")},
        }

    async def edit_message(self, message_id: str, body: dict[str, object]) -> None:
        del message_id
        self.edited.append(body)


@pytest.mark.asyncio
async def test_send_and_edit_set_markdown_format() -> None:
    client = _CaptureClient()
    bot = Bot(client)  # type: ignore[arg-type]
    await bot.send_message(4, SAMPLE)
    await bot.edit_message_text("**правка**", chat_id=4, message_id="mid.fmt")
    await bot.send_message(4, "просто текст")

    assert client.sent[0]["format"] == "markdown"
    assert client.sent[0]["text"] == (
        "**Жирный**\n"
        "*Курсив*\n"
        "++Подчеркнутый++\n"
        "~~Зачеркнутый~~\n"
        "\n"
        "Вместе: ***++~~жирный курсив подчёркнутый зачёркнутый~~++***"
    )
    assert client.edited[0] == {"text": "**правка**", "format": "markdown"}
    assert client.sent[1] == {"text": "просто текст"}
