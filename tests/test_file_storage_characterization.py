"""Characterization: текущее поведение file_storage, без смены кода."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import asyncpg
import pytest

from app.memory.file_storage import (
    DuplicateFile,
    FakeFileStorage,
    MissingFile,
    NewChunk,
    NewMemoryFile,
    PostgresFileStorage,
    _cosine,
    _replace,
    bind_file_store,
    current_file_store,
    file_store_for,
    open_ingest_store,
    open_worker_memory,
)
from app.memory.storage import MemoryFactStorage
from tests.wave2b_pg import ScriptedConn

_FILE_ID = "00000000-0000-0000-0000-0000000000aa"
_WHEN = datetime(2026, 6, 1, tzinfo=UTC)


def _file(
    user_id: int = 1,
    sha: str = "a" * 64,
    *,
    name: str = "notes.txt",
    kind: str = "text",
    size: int = 4,
    file_id: str | None = None,
) -> NewMemoryFile:
    return NewMemoryFile(
        user_id=user_id,
        filename=name,
        mime="text/plain",
        size_bytes=size,
        sha256=sha,
        s3_key=f"memory/{user_id}/{sha}/{name}",
        kind=kind,
        file_id=file_id,
    )


def _chunk(text: str = "заметка про чай", *, dim: int = 3) -> NewChunk:
    embedding = tuple(1.0 if index == 0 else 0.0 for index in range(dim))
    return NewChunk(
        ord=0,
        page=1,
        content=text,
        embedding=embedding,
        embedding_model="baai/bge-m3",
    )


def _row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "id": _FILE_ID,
        "user_id": 1,
        "filename": "notes.txt",
        "mime": "text/plain",
        "size_bytes": 4,
        "sha256": "a" * 64,
        "s3_key": "memory/1/aaa/notes.txt",
        "kind": "text",
        "status": "queued",
        "error_code": None,
        "chunks_count": 0,
        "created_at": _WHEN,
        "ready_at": None,
        "facts_status": "none",
        "facts_count": 0,
        "processing_at": None,
        "facts_processing_at": None,
    }
    row.update(overrides)
    return row


def _chunk_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "id": "00000000-0000-0000-0000-0000000000c1",
        "file_id": _FILE_ID,
        "user_id": 1,
        "ord": 0,
        "page": None,
        "content": "заметка про чай",
        "filename": "notes.txt",
    }
    row.update(overrides)
    return row


@pytest.mark.asyncio
async def test_fake_rejects_bad_kind_size_and_blank_fields() -> None:
    store = FakeFileStorage(dim=3)
    with pytest.raises(ValueError, match="guard_file_kind"):
        await store.insert_queued(_file(kind="exe"))
    with pytest.raises(ValueError, match="guard_file_size"):
        await store.insert_queued(_file(size=-1))
    with pytest.raises(ValueError, match="guard_file_fields"):
        await store.insert_queued(_file(name="   "))
    with pytest.raises(ValueError, match="guard_file_fields"):
        await store.insert_queued(_file(sha=""))
    blank_key = _file()
    blank_key = NewMemoryFile(
        user_id=1,
        filename="notes.txt",
        mime="text/plain",
        size_bytes=4,
        sha256="a" * 64,
        s3_key="",
        kind="text",
    )
    with pytest.raises(ValueError, match="guard_file_fields"):
        await store.insert_queued(blank_key)


@pytest.mark.asyncio
async def test_fake_zero_size_is_accepted() -> None:
    store = FakeFileStorage(dim=3)
    saved = await store.insert_queued(_file(size=0, file_id=_FILE_ID))
    assert saved.size_bytes == 0
    assert saved.id == _FILE_ID
    assert saved.status == "queued"


@pytest.mark.asyncio
async def test_fake_status_machine_and_missing_paths() -> None:
    moment = {"at": _WHEN}
    store = FakeFileStorage(dim=3, clock=lambda: moment["at"])
    saved = await store.insert_queued(_file(file_id=_FILE_ID))
    assert await store.mark_processing(1, "missing") is False
    assert await store.mark_processing(2, saved.id) is False
    await store.mark_failed(1, "missing", "parse")
    await store.mark_failed(2, saved.id, "parse")
    assert await store.mark_processing(1, saved.id) is True
    assert await store.mark_processing(1, saved.id) is False
    with pytest.raises(MissingFile):
        await store.save_chunks(2, saved.id, [_chunk()])
    with pytest.raises(MissingFile):
        await store.save_chunks(1, "missing", [_chunk()])
    store.fail_chunks = True
    with pytest.raises(OSError, match="chunks"):
        await store.save_chunks(1, saved.id, [_chunk()])
    assert store.fail_chunks is False
    with pytest.raises(ValueError, match="guard_chunk_content"):
        await store.save_chunks(1, saved.id, [_chunk("   ")])
    bad_model = NewChunk(
        ord=0,
        page=None,
        content="текст",
        embedding=(1.0, 0.0, 0.0),
        embedding_model="  ",
    )
    with pytest.raises(ValueError, match="guard_embedding_model"):
        await store.save_chunks(1, saved.id, [bad_model])
    assert await store.save_chunks(1, saved.id, [_chunk()]) == 1
    with pytest.raises(MissingFile):
        await store.save_chunks(1, saved.id, [_chunk("ещё")])
    await store.mark_failed(1, saved.id, "interrupted")
    ready = await store.get(1, saved.id)
    assert ready is not None
    assert ready.status == "ready"
    assert await store.list_chunk_texts(2, saved.id) == []
    assert await store.list_chunk_texts(1, saved.id) == ["заметка про чай"]
    await store.close()


@pytest.mark.asyncio
async def test_fake_facts_claim_and_stale_notes() -> None:
    store = FakeFileStorage(dim=3, clock=lambda: _WHEN)
    saved = await store.insert_queued(_file(file_id=_FILE_ID))
    assert await store.claim_facts(1, saved.id) is False
    await store.mark_processing(1, saved.id)
    await store.save_chunks(1, saved.id, [_chunk()])
    assert await store.claim_facts(2, saved.id) is False
    assert await store.claim_facts(1, saved.id) is True
    assert await store.claim_facts(1, saved.id) is False
    assert await store.mark_facts_processing(1, "missing") is False
    assert await store.mark_facts_processing(1, saved.id) is True
    assert await store.mark_facts_processing(1, saved.id) is False
    with pytest.raises(ValueError, match="guard_facts_status"):
        await store.finish_facts(1, saved.id, status="queued", count=1)
    await store.finish_facts(2, saved.id, status="done", count=3)
    await store.finish_facts(1, "missing", status="failed", count=-4)
    await store.finish_facts(1, saved.id, status="done", count=-4)
    row = await store.get(1, saved.id)
    assert row is not None
    assert row.facts_status == "done"
    assert row.facts_count == 0
    await store.note_ingest_requeued(1, saved.id, _WHEN)
    await store.note_facts_requeued(1, saved.id, _WHEN)
    queued = await store.insert_queued(_file(sha="b" * 64, name="b.txt"))
    await store.note_ingest_requeued(2, queued.id, _WHEN)
    await store.note_ingest_requeued(1, queued.id, _WHEN + timedelta(minutes=1))
    stamped = await store.get(1, queued.id)
    assert stamped is not None
    assert stamped.processing_at == _WHEN + timedelta(minutes=1)


@pytest.mark.asyncio
async def test_fake_search_empty_tokens_and_cosine_edges() -> None:
    store = FakeFileStorage(dim=3)
    saved = await store.insert_queued(_file(file_id=_FILE_ID))
    await store.mark_processing(1, saved.id)
    await store.save_chunks(1, saved.id, [_chunk("я и ты")])
    assert await store.text_candidates(1, "я", limit=5) == []
    assert await store.text_candidates(1, "!!!", limit=5) == []
    assert _cosine((1.0, 0.0), (1.0, 0.0, 0.0)) == 0.0
    assert _cosine((), ()) == 0.0
    assert _cosine((0.0, 0.0, 0.0), (1.0, 0.0, 0.0)) == 0.0
    hits = await store.vector_candidates(1, (0.0, 0.0, 0.0), limit=5)
    assert hits and hits[0].content == "я и ты"


@pytest.mark.asyncio
async def test_replace_rejects_unknown_status() -> None:
    store = FakeFileStorage(dim=3)
    saved = await store.insert_queued(_file(file_id=_FILE_ID))
    with pytest.raises(ValueError, match="guard_file_status"):
        _replace(saved, status="broken")
    with pytest.raises(ValueError, match="guard_facts_status"):
        _replace(saved, facts_status="broken")


@pytest.mark.asyncio
async def test_postgres_insert_maps_unique_and_missing_row() -> None:
    conn = ScriptedConn()
    store = PostgresFileStorage(conn, dim=3)  # type: ignore[arg-type]
    conn.queue("fetchrow", _row())
    saved = await store.insert_queued(_file(file_id=_FILE_ID))
    assert saved.id == _FILE_ID
    assert saved.filename == "notes.txt"
    conn.queue("execute", asyncpg.UniqueViolationError("dup"))
    with pytest.raises(DuplicateFile):
        await store.insert_queued(_file(file_id=_FILE_ID))
    conn.queue("execute", "INSERT 0 1")
    conn.queue("fetchrow", None)
    with pytest.raises(MissingFile):
        await store.insert_queued(_file(sha="b" * 64, file_id=_FILE_ID))
    generated = await _insert_without_id(store, conn)
    assert generated.user_id == 1


async def _insert_without_id(store: PostgresFileStorage, conn: ScriptedConn) -> object:
    conn.queue("execute", "INSERT 0 1")
    conn.queue("fetchrow", _row(id=str(uuid.uuid4()), sha256="c" * 64))
    return await store.insert_queued(_file(sha="c" * 64))


@pytest.mark.asyncio
async def test_postgres_reads_writes_and_uuid_guards() -> None:
    conn = ScriptedConn()
    store = PostgresFileStorage(conn, dim=3)  # type: ignore[arg-type]
    assert store.pool is conn
    assert store.embedding_dim == 3
    conn.queue("fetchval", None)
    assert await store.count_for(1) == 0
    conn.queue("fetchrow", None)
    assert await store.find_sha(1, "a" * 64) is None
    conn.queue("fetchrow", _row(error_code="parse", ready_at=_WHEN, status="ready"))
    found = await store.find_sha(1, "a" * 64)
    assert found is not None
    assert found.error_code == "parse"
    conn.queue("execute", "UPDATE 1")
    assert await store.mark_processing(1, _FILE_ID) is True
    conn.queue("execute", "UPDATE 0")
    assert await store.mark_processing(1, _FILE_ID) is False
    conn.queue("execute", "UPDATE x")
    assert await store.mark_processing(1, _FILE_ID) is False
    await store.mark_failed(1, _FILE_ID, "db")
    assert await store.list_chunk_texts(1, "not-a-uuid") == []
    conn.queue("fetch", [{"content": "один"}, {"content": "два"}])
    assert await store.list_chunk_texts(1, _FILE_ID) == ["один", "два"]
    assert await store.claim_facts(1, "bad") is False
    conn.queue("execute", "UPDATE 1")
    assert await store.claim_facts(1, _FILE_ID) is True
    assert await store.mark_facts_processing(1, "bad") is False
    conn.queue("execute", "UPDATE 1")
    assert await store.mark_facts_processing(1, _FILE_ID) is True
    with pytest.raises(ValueError, match="guard_facts_status"):
        await store.finish_facts(1, _FILE_ID, status="none", count=1)
    await store.finish_facts(1, "bad", status="done", count=1)
    await store.finish_facts(1, _FILE_ID, status="failed", count=-2)
    assert await store.get(1, "bad") is None
    conn.queue("fetchrow", None)
    assert await store.get(1, _FILE_ID) is None
    conn.queue("fetchrow", _row())
    loaded = await store.get(1, _FILE_ID)
    assert loaded is not None
    conn.queue("fetch", [_row(), _row(id="00000000-0000-0000-0000-0000000000bb")])
    listed = await store.list_files(1)
    assert len(listed) == 2
    assert await store.delete(1, "bad") is None
    conn.queue("fetchrow", None)
    assert await store.delete(1, _FILE_ID) is None
    conn.queue("fetchrow", _row())
    conn.queue("fetchval", 1, 2)
    deleted = await store.delete(1, _FILE_ID)
    assert deleted is not None
    conn.queue("fetch", [{"s3_key": "k1"}, {"s3_key": "k2"}])
    conn.queue("fetchval", 0, 0)
    assert await store.delete_all(1) == ["k1", "k2"]
    conn.queue("fetch", [_chunk_row(), _chunk_row(page=4)])
    vectors = await store.vector_candidates(1, (1.0, 0.0, 0.0), limit=2)
    assert vectors[0].page is None
    assert vectors[1].page == 4
    conn.queue("fetch", [_chunk_row(content="чай")])
    texts = await store.text_candidates(1, "чай", limit=1)
    assert texts[0].content == "чай"
    conn.queue(
        "fetch",
        [
            {"status": "ready", "n": 2, "bytes": 10},
            {"status": "failed", "n": 1, "bytes": 3},
        ],
    )
    conn.queue("fetchval", None)
    counts, total, chunks = await store.summary(1)
    assert counts == {"ready": 2, "failed": 1}
    assert total == 13
    assert chunks == 0
    conn.queue("fetch", [{"s3_key": "old"}])
    conn.queue("fetchval", 0, 0)
    assert await store.delete_failed_before(_WHEN) == ["old"]
    conn.queue("execute", "UPDATE 2")
    assert await store.fail_stale_processing(_WHEN) == 2
    conn.queue("execute", "UPDATE 1")
    assert await store.fail_stale_facts(_WHEN) == 1
    conn.queue("fetch", [_row()])
    assert len(await store.stale_queued(_WHEN)) == 1
    conn.queue("fetch", [_row(facts_status="queued")])
    assert len(await store.stale_facts_queued(_WHEN)) == 1
    await store.note_ingest_requeued(1, _FILE_ID, _WHEN)
    await store.note_facts_requeued(1, "bad", _WHEN)
    await store.note_facts_requeued(1, _FILE_ID, _WHEN)
    assert await store.s3_keys_among([]) == set()
    keys = [f"k{index}" for index in range(501)]
    conn.queue("fetch", [{"s3_key": "k0"}], [{"s3_key": "k500"}])
    assert await store.s3_keys_among(keys) == {"k0", "k500"}
    conn.queue("fetchval", RuntimeError("gauge"))
    await store.publish_counts()
    await store.close()
    assert conn.closed is False
    owned = PostgresFileStorage(conn, dim=3, owns_pool=True)  # type: ignore[arg-type]
    await owned.close()
    assert conn.closed is True


@pytest.mark.asyncio
async def test_postgres_save_chunks_missing_and_ready() -> None:
    conn = ScriptedConn()
    store = PostgresFileStorage(conn, dim=3)  # type: ignore[arg-type]
    conn.queue("fetchrow", None)
    with pytest.raises(MissingFile):
        await store.save_chunks(1, _FILE_ID, [_chunk()])
    conn.queue("fetchrow", {"status": "ready"})
    with pytest.raises(MissingFile):
        await store.save_chunks(1, _FILE_ID, [_chunk()])
    conn.queue("fetchrow", {"status": "processing"})
    conn.queue("execute", "DELETE 1", "INSERT 0 1", "UPDATE 0")
    with pytest.raises(MissingFile):
        await store.save_chunks(1, _FILE_ID, [_chunk()])
    conn.queue("fetchrow", {"status": "queued"})
    conn.queue("execute", "DELETE 0", "INSERT 0 1", "UPDATE 1")
    conn.queue("fetchval", 1, 1)
    assert await store.save_chunks(1, _FILE_ID, [_chunk()]) == 1


@pytest.mark.asyncio
async def test_file_store_for_and_openers(monkeypatch: pytest.MonkeyPatch) -> None:
    conn = ScriptedConn()
    facts = MemoryFactStorage(conn, dim=3)  # type: ignore[arg-type]
    wrapped = file_store_for(facts)
    assert wrapped is not None
    assert wrapped.embedding_dim == 3
    assert file_store_for(object()) is None

    class _PoolOnly:
        _pool = conn
        _dim = 3

    assert file_store_for(_PoolOnly()) is None
    previous = current_file_store()
    bind_file_store(None)
    try:
        assert current_file_store() is None
    finally:
        bind_file_store(previous)

    monkeypatch.setenv("MEMORY_ENABLED", "0")
    assert await open_ingest_store() is None
    files, facts_store = await open_worker_memory()
    assert files is None and facts_store is None

    monkeypatch.setenv("MEMORY_ENABLED", "1")
    monkeypatch.setenv("MEMORY_DB_URL", "")
    assert await open_ingest_store() is None

    pool = ScriptedConn()

    async def fake_pool(*_args: object, **_kwargs: object) -> ScriptedConn:
        return pool

    monkeypatch.setenv("MEMORY_DB_URL", "postgresql://postgres:secret@localhost/memory")
    monkeypatch.setattr(
        "assistant_core.memory.file_storage.asyncpg.create_pool", fake_pool
    )
    pool.queue("fetchval", 2, 5)
    opened = await open_ingest_store()
    assert opened is not None
    worker_files, worker_facts = await open_worker_memory()
    assert worker_files is not None
    assert worker_facts is not None
    await opened.close()

    async def boom(*_args: object, **_kwargs: object) -> ScriptedConn:
        raise OSError("connect")

    monkeypatch.setattr("assistant_core.memory.file_storage.asyncpg.create_pool", boom)
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("CAPABILITY_LEGACY", "1")
    assert await open_ingest_store() is None
    monkeypatch.delenv("CAPABILITY_LEGACY", raising=False)
    with pytest.raises(SystemExit):
        await open_ingest_store()
    monkeypatch.setenv("ENVIRONMENT", "production")
    with pytest.raises(SystemExit):
        await open_ingest_store()

    created = ScriptedConn()

    async def half(*_args: object, **_kwargs: object) -> ScriptedConn:
        return created

    async def fail_publish(self: PostgresFileStorage) -> None:
        raise RuntimeError("gauge")

    monkeypatch.setattr("assistant_core.memory.file_storage.asyncpg.create_pool", half)
    monkeypatch.setattr(PostgresFileStorage, "publish_counts", fail_publish)
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("CAPABILITY_LEGACY", "1")
    assert await open_ingest_store() is None
    assert created.closed is True
    monkeypatch.delenv("CAPABILITY_LEGACY", raising=False)
    with pytest.raises(SystemExit):
        await open_ingest_store()

    async def stop(*_args: object, **_kwargs: object) -> ScriptedConn:
        raise SystemExit(2)

    monkeypatch.setattr("assistant_core.memory.file_storage.asyncpg.create_pool", stop)
    with pytest.raises(SystemExit):
        await open_ingest_store()
