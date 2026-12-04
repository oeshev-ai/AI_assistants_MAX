"""Кнопка сохранения: владелец, срок токена, повтор файла."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from app.max.types import Chat, Message, User
from app.memory.file_storage import FakeFileStorage, NewMemoryFile, bind_file_store
from app.memory.save_flow import accept_save
from app.memory.save_offer import put_offer, reset_offers


class _Bucket:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    async def upload_bytes(
        self, *, object_key: str, data: bytes, content_type: str
    ) -> None:
        del content_type
        self.objects[object_key] = data

    async def upload_file(
        self, *, object_key: str, file_path: str, content_type: str
    ) -> None:
        del content_type
        self.objects[object_key] = Path(file_path).read_bytes()

    async def download_file(
        self,
        object_key: str,
        destination: Path,
        *,
        max_bytes: int | None = None,
    ) -> None:
        del max_bytes
        destination.write_bytes(self.objects[object_key])

    async def delete_object(self, object_key: str) -> None:
        self.objects.pop(object_key, None)


def _message(user_id: int) -> Message:
    return Message(
        message_id="m1",
        chat=Chat(id=70),
        from_user=User(id=user_id),
        text="",
    )


@pytest.fixture(autouse=True)
def _clean() -> None:
    reset_offers()
    bind_file_store(None)
    yield
    reset_offers()
    bind_file_store(None)


@pytest.mark.asyncio
async def test_foreign_callback_and_expired_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MEMORY_ENABLED", "1")
    store = FakeFileStorage(dim=3)
    bucket = _Bucket()
    offer = put_offer(
        user_id=1,
        chat_id=70,
        filename="notes.md",
        mime="text/markdown",
        kind="text",
        size_bytes=5,
        data=b"hello",
        now=1_000.0,
    )
    foreign = await accept_save(
        offer.token,
        2,
        storage=bucket,
        store=store,
        now=1_001.0,
    )
    assert foreign == "Сохранить этот файл не получилось."
    assert bucket.objects == {}
    expired = await accept_save(
        offer.token,
        1,
        storage=bucket,
        store=store,
        now=1_000.0 + 15 * 60 + 1,
    )
    assert "устарела" in expired


@pytest.mark.asyncio
async def test_duplicate_file_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEMORY_ENABLED", "1")
    data = "уже есть".encode()
    digest = hashlib.sha256(data).hexdigest()
    store = FakeFileStorage(dim=3)
    await store.insert_queued(
        NewMemoryFile(
            user_id=1,
            filename="notes.md",
            mime="text/markdown",
            size_bytes=len(data),
            sha256=digest,
            s3_key="memory/1/old/notes.md",
            kind="text",
        )
    )
    offer = put_offer(
        user_id=1,
        chat_id=70,
        filename="notes.md",
        mime="text/markdown",
        kind="text",
        size_bytes=len(data),
        data=data,
    )
    text = await accept_save(offer.token, 1, storage=_Bucket(), store=store)
    assert text == "Уже сохранён"
    assert await store.count_for(1) == 1


@pytest.mark.asyncio
async def test_save_callback_uses_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MEMORY_ENABLED", "1")
    from app.bot.handlers.memory_files import on_memory_save

    offer = put_offer(
        user_id=5,
        chat_id=70,
        filename="notes.md",
        mime="text/markdown",
        kind="text",
        size_bytes=4,
        data=b"text",
    )
    sent: list[str] = []

    class _Query:
        data = f"mem:save:{offer.token}"
        message = _message(9)
        from_user = User(id=9)

        async def answer(
            self, text: str | None = None, show_alert: bool = False
        ) -> None:
            del text, show_alert

    async def answer(text: str, **_kwargs: object) -> None:
        sent.append(text)

    _Query.message.answer = answer  # type: ignore[method-assign]
    await on_memory_save(
        _Query(), memory_files=FakeFileStorage(dim=3), s3_storage=_Bucket()
    )  # type: ignore[arg-type]
    assert sent == ["Сохранить этот файл не получилось."]
