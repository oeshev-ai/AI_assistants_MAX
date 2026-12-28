"""Characterization: текущее поведение pending_media, без смены кода."""

from __future__ import annotations

import json

import pytest
from redis.exceptions import RedisError, WatchError

from app.storage.pending_media import (
    InMemoryPendingMediaStorage,
    PendingMedia,
    PendingMediaError,
    PendingMediaItem,
    PendingMediaStorage,
    RedisPendingMediaStorage,
    create_pending_media_storage,
    pending_ttl_seconds,
)


def _sample(*, user_id: int = 42, items: int = 1) -> PendingMedia:
    return PendingMedia(
        chat_id=7,
        user_id=user_id,
        assistant_id="asst",
        items=[
            PendingMediaItem(file_id=f"file-{index}", message_id=index, file_size=10)
            for index in range(1, items + 1)
        ],
        caption="секретная подпись",
        media_group_id="grp",
        topic_id="topic-a",
    )


class _BareStorage(PendingMediaStorage):
    def __init__(self) -> None:
        self.media: PendingMedia | None = _sample()
        self.cleared = False

    async def put(self, media: PendingMedia) -> None:
        self.media = media

    async def get(
        self, chat_id: int, assistant_id: str, user_id: int
    ) -> PendingMedia | None:
        return self.media

    async def clear(self, chat_id: int, assistant_id: str, user_id: int) -> None:
        self.cleared = True
        self.media = None

    async def clear_user(self, chat_id: int, user_id: int) -> bool:
        had = self.media is not None
        self.media = None
        return had

    async def _mutate(self, chat_id, assistant_id, user_id, mutator):  # type: ignore[no-untyped-def]
        if self.media is None:
            return None
        mutator(self.media)
        return self.media

    async def close(self) -> None:
        return None


class _BoomRedis:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error or RedisError("down")
        self.closed = False

    async def ping(self) -> None:
        raise self.error

    async def set(self, *_args: object, **_kwargs: object) -> None:
        raise self.error

    async def get(self, *_args: object, **_kwargs: object) -> None:
        raise self.error

    async def delete(self, *_args: object, **_kwargs: object) -> None:
        raise self.error

    async def getdel(self, *_args: object, **_kwargs: object) -> None:
        raise self.error

    async def scan_iter(self, **_kwargs: object):
        raise self.error
        yield ""  # pragma: no cover

    def pipeline(self, *_args: object, **_kwargs: object) -> object:
        raise self.error

    async def aclose(self) -> None:
        self.closed = True
        raise RedisError("close")


class _WatchPipe:
    def __init__(self, raw: str | None, *, fail: str | None = None) -> None:
        self.raw = raw
        self.fail = fail
        self.reset_called = False

    async def __aenter__(self) -> _WatchPipe:
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        return False

    async def watch(self, _key: str) -> None:
        if self.fail == "watch":
            raise WatchError("conflict")
        if self.fail == "redis":
            raise RedisError("down")

    async def get(self, _key: str) -> str | None:
        return self.raw

    async def reset(self) -> None:
        self.reset_called = True

    def multi(self) -> None:
        return None

    def set(self, *_args: object, **_kwargs: object) -> None:
        return None

    async def execute(self) -> list[object]:
        return []


class _WatchRedis:
    def __init__(self, pipe: _WatchPipe) -> None:
        self.pipe = pipe

    def pipeline(self, *_args: object, **_kwargs: object) -> _WatchPipe:
        return self.pipe


def test_pending_ttl_seconds_reads_settings() -> None:
    assert pending_ttl_seconds() == 900
    err = PendingMediaError("сбой")
    assert err.message == "сбой"


def test_from_json_skips_bad_items_and_rejects_non_dict() -> None:
    with pytest.raises(PendingMediaError, match="Повреждённые"):
        PendingMedia.from_json("[1, 2]")
    payload = {
        "chat_id": 7,
        "user_id": 42,
        "assistant_id": "asst",
        "items": [
            "skip",
            {"file_id": ""},
            {"file_id": 12},
            {"file_id": "keep", "message_id": 2},
            {"file_id": "keep-2", "filename": "a.png", "mime_type": "image/png"},
        ],
        "base_override": True,
        "created_at": 0,
    }
    loaded = PendingMedia.from_json(json.dumps(payload))
    assert [item.file_id for item in loaded.items] == ["keep", "keep-2"]
    assert loaded.items[1].filename == "a.png"
    assert loaded.base_override == 1
    roundtrip = PendingMedia.from_json(_sample(items=2).to_json())
    assert [item.file_id for item in roundtrip.items] == ["file-1", "file-2"]
    assert roundtrip.media_group_id == "grp"


@pytest.mark.asyncio
async def test_memory_closed_expiry_identity_and_default_ttl() -> None:
    store = InMemoryPendingMediaStorage()
    assert store._ttl == 900
    media = _sample(items=2)
    await store.put(media)
    loaded = await store.get(7, "asst", 42)
    assert loaded is media
    loaded.caption = "изменено снаружи"
    again = await store.get(7, "asst", 42)
    assert again is not None
    assert again.caption == "изменено снаружи"
    await store.close()
    with pytest.raises(PendingMediaError, match="закрыто"):
        await store.put(_sample())

    expired = InMemoryPendingMediaStorage(ttl_seconds=30)
    await expired.put(_sample())
    key = expired._key(7, 42, "asst")
    media_row, _deadline = expired._items[key]
    expired._items[key] = (media_row, 0.0)
    assert await expired.pop(7, "asst", 42) is None
    await expired.put(_sample())
    media_row, _deadline = expired._items[key]
    expired._items[key] = (media_row, 0.0)
    assert await expired.set_base_override(7, "asst", 42, 1) is None
    assert await expired.bump_round(7, "asst", 99) is None
    await expired.close()


@pytest.mark.asyncio
async def test_abc_default_pop_get_then_clear() -> None:
    store = _BareStorage()
    popped = await store.pop(7, "asst", 42)
    assert popped is not None
    assert store.cleared is True
    assert await store.pop(7, "asst", 42) is None


@pytest.mark.asyncio
async def test_redis_roundtrip_clear_bytes_and_errors() -> None:
    fakeredis = pytest.importorskip("fakeredis.aioredis")
    client = fakeredis.FakeRedis(decode_responses=True)
    store = RedisPendingMediaStorage(client, ttl_seconds=0.2, owns_client=False)
    await store.ping()
    await store.put(_sample(items=2))
    key = "chat:7:user:42:asst:asst:pending_photo"
    ttl = await client.ttl(key)
    assert ttl >= 1
    loaded = await store.get(7, "asst", 42)
    assert loaded is not None
    assert [item.file_id for item in loaded.items] == ["file-1", "file-2"]
    assert await store.get(7, "asst", 99) is None
    await store.clear(7, "asst", 42)
    assert await store.get(7, "asst", 42) is None
    assert await store.pop(7, "asst", 42) is None
    await store.put(_sample())
    other = _sample()
    other.assistant_id = "other"
    await store.put(other)
    assert await store.clear_user(7, 42) is True
    assert await store.clear_user(7, 42) is False
    await store.close()
    await store.close()
    with pytest.raises(PendingMediaError, match="закрыто"):
        await store.put(_sample())
    with pytest.raises(PendingMediaError, match="закрыто"):
        await store.set_base_override(7, "asst", 42, 1)
    await client.aclose()

    raw_client = fakeredis.FakeRedis(decode_responses=False)
    raw_store = RedisPendingMediaStorage(raw_client, ttl_seconds=30, owns_client=False)
    await raw_store.put(_sample())
    decoded = await raw_store.get(7, "asst", 42)
    assert decoded is not None
    popped = await raw_store.pop(7, "asst", 42)
    assert popped is not None
    await raw_client.set(key, "{not-json")
    with pytest.raises(PendingMediaError, match="Повреждённые"):
        await raw_store.get(7, "asst", 42)
    await raw_client.set(key, "{not-json")
    with pytest.raises(PendingMediaError, match="Повреждённые"):
        await raw_store.pop(7, "asst", 42)
    await raw_store.close()
    await raw_client.aclose()

    boom = RedisPendingMediaStorage(_BoomRedis(), ttl_seconds=5, owns_client=True)  # type: ignore[arg-type]
    with pytest.raises(PendingMediaError, match="недоступен"):
        await boom.ping()
    with pytest.raises(PendingMediaError, match="сохранить"):
        await boom.put(_sample())
    with pytest.raises(PendingMediaError, match="прочитать"):
        await boom.get(7, "asst", 42)
    with pytest.raises(PendingMediaError, match="удалить"):
        await boom.clear(7, "asst", 42)
    with pytest.raises(PendingMediaError, match="удалить"):
        await boom.clear_user(7, 42)
    with pytest.raises(PendingMediaError, match="извлечь"):
        await boom.pop(7, "asst", 42)
    with pytest.raises(PendingMediaError, match="обновить"):
        await boom.bump_round(7, "asst", 42, "вопрос")
    await boom.close()


@pytest.mark.asyncio
async def test_redis_mutate_missing_corrupt_watch_and_conflict() -> None:
    missing = RedisPendingMediaStorage(
        _WatchRedis(_WatchPipe(None)), ttl_seconds=5, owns_client=False
    )  # type: ignore[arg-type]
    assert await missing.set_base_override(7, "asst", 42, 1) is None

    corrupt = RedisPendingMediaStorage(
        _WatchRedis(_WatchPipe("{bad")), ttl_seconds=5, owns_client=False
    )  # type: ignore[arg-type]
    with pytest.raises(PendingMediaError, match="Повреждённые"):
        await corrupt.bump_round(7, "asst", 42)

    watching = RedisPendingMediaStorage(
        _WatchRedis(_WatchPipe(_sample().to_json(), fail="watch")),
        ttl_seconds=5,
        owns_client=False,
    )  # type: ignore[arg-type]
    with pytest.raises(PendingMediaError, match="конфликт"):
        await watching.mark_role_retry(7, "asst", 42)

    down = RedisPendingMediaStorage(
        _WatchRedis(_WatchPipe(_sample().to_json(), fail="redis")),
        ttl_seconds=5,
        owns_client=False,
    )  # type: ignore[arg-type]
    with pytest.raises(PendingMediaError, match="обновить"):
        await down.mark_role_retry(7, "asst", 42)

    ok_pipe = _WatchPipe(_sample().to_json())
    ok = RedisPendingMediaStorage(
        _WatchRedis(ok_pipe), ttl_seconds=5, owns_client=False
    )  # type: ignore[arg-type]
    updated = await ok.set_base_override(7, "asst", 42, 3)
    assert updated is not None
    assert updated.base_override == 3


@pytest.mark.asyncio
async def test_factory_redis_success_and_ping_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fakeredis = pytest.importorskip("fakeredis.aioredis")

    class _FactoryRedis:
        @staticmethod
        def from_url(url: str, decode_responses: bool = True) -> object:
            assert "redis://" in url
            if "down" in url:
                return _BoomRedis()
            return fakeredis.FakeRedis(decode_responses=decode_responses)

    monkeypatch.setattr("assistant_core.storage.pending_media.Redis", _FactoryRedis)
    live = await create_pending_media_storage("redis://localhost:6379/0")
    assert isinstance(live, RedisPendingMediaStorage)
    await live.close()

    monkeypatch.setenv("ENVIRONMENT", "development")
    fallback = await create_pending_media_storage("redis://down:6379/0")
    assert isinstance(fallback, InMemoryPendingMediaStorage)
    await fallback.close()

    monkeypatch.setenv("ENVIRONMENT", "production")
    with pytest.raises(SystemExit):
        await create_pending_media_storage("redis://down:6379/0")
