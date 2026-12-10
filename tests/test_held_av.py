"""Последнее аудио или видео доступно на следующем ходе."""

from __future__ import annotations

import time

import pytest

from app.bot.held_av import (
    carry_av,
    drop_held_av,
    remember_av,
    reset_held_av,
    take_av,
)
from app.llm.vision import VisionError
from app.media.media_tools import UserMedia, get_user_media


@pytest.fixture(autouse=True)
def _clean() -> None:
    reset_held_av()
    yield
    reset_held_av()


def _video(**kwargs: object) -> UserMedia:
    fields: dict[str, object] = {
        "kind": "video",
        "filename": "clip.mp4",
        "mime_type": "video/mp4",
        "data": b"video",
        "file_id": "https://files.example/clip",
    }
    fields.update(kwargs)
    return UserMedia(**fields)  # type: ignore[arg-type]


def test_take_is_once_and_same_assistant() -> None:
    remember_av(1, 2, "standard", [_video()])
    assert take_av(1, 2, "other") is None
    held = take_av(1, 2, "standard")
    assert held is not None
    assert held.file_id == "https://files.example/clip"
    assert take_av(1, 2, "standard") is None


def test_expired_hold_is_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = {"now": 10.0}
    monkeypatch.setattr(time, "monotonic", lambda: clock["now"])
    remember_av(1, 2, "standard", [_video()])
    clock["now"] = 11.0
    monkeypatch.setattr("app.bot.held_av._ttl", lambda: 0.5)
    assert take_av(1, 2, "standard") is None


def test_new_file_without_id_drops_previous() -> None:
    remember_av(1, 2, "standard", [_video()])
    remember_av(1, 2, "standard", [_video(file_id="")])
    assert take_av(1, 2, "standard") is None


def test_drop_on_cancel() -> None:
    remember_av(1, 2, "standard", [_video()])
    assert drop_held_av(1, 2) is True
    assert drop_held_av(1, 2) is False


@pytest.mark.asyncio
async def test_followup_turn_redownloads_video(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []

    async def download(bot: object, file_id: str, *, max_bytes: int) -> bytes:
        del bot, max_bytes
        seen.append(file_id)
        return b"again"

    monkeypatch.setattr("app.llm.vision.download_telegram_file", download)
    remember_av(4, 5, "standard", [_video()])
    media, text = await carry_av(
        chat_id=4,
        user_id=5,
        assistant_id="standard",
        user_media=[],
        user_text="речь в текст",
        bot=object(),
    )
    assert seen == ["https://files.example/clip"]
    assert media[0].data == b"again"
    assert media[0].kind == "video"
    assert "transcribe_media" in text
    assert "речь в текст" in text
    assert take_av(4, 5, "standard") is None


@pytest.mark.asyncio
async def test_fresh_video_replaces_hold_and_is_not_downloaded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def download(*_args: object, **_kwargs: object) -> bytes:
        raise AssertionError("new file must not be re-downloaded")

    monkeypatch.setattr("app.llm.vision.download_telegram_file", download)
    media, text = await carry_av(
        chat_id=4,
        user_id=5,
        assistant_id="standard",
        user_media=[_video(data=b"fresh", file_id="https://files.example/new")],
        user_text="[Видеофайл: clip.mp4]",
        bot=object(),
    )
    assert media[0].data == b"fresh"
    assert text == "[Видеофайл: clip.mp4]"
    held = take_av(4, 5, "standard")
    assert held is not None
    assert held.file_id == "https://files.example/new"


@pytest.mark.asyncio
async def test_download_failure_does_not_attach(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def download(*_args: object, **_kwargs: object) -> bytes:
        raise VisionError("Не удалось загрузить файл")

    monkeypatch.setattr("app.llm.vision.download_telegram_file", download)
    remember_av(4, 5, "standard", [_video()])
    media, text = await carry_av(
        chat_id=4,
        user_id=5,
        assistant_id="standard",
        user_media=[],
        user_text="речь в текст",
        bot=object(),
    )
    assert media == []
    assert text == "речь в текст"
    assert get_user_media() == []
