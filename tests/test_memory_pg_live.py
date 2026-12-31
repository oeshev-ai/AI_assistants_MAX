"""Opt-in live Postgres checks for SQL the asyncpg double cannot prove.

Skipped unless ``WAVE2B_PG_DSN`` points at a disposable ``pgvector/pgvector:pg16``.
The main suite stays on fakes and the scripted double.
"""

from __future__ import annotations

import math
import os
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import asyncpg
import pytest
import pytest_asyncio

from app.memory.file_storage import (
    NewChunk,
    NewMemoryFile,
    PostgresFileStorage,
)
from app.memory.migrate import apply_migrations
from app.memory.storage import (
    FakeMemoryStorage,
    MemoryFactMissing,
    MemoryFactStorage,
    MemoryPoolFull,
    NewFact,
    parse_vector,
    vector_literal,
)

_DIM = 1024
_DSN = os.environ.get("WAVE2B_PG_DSN", "").strip()

pytestmark = pytest.mark.skipif(
    not _DSN,
    reason="WAVE2B_PG_DSN is unset; live Postgres checks are opt-in",
)


def _pad(*head: float) -> tuple[float, ...]:
    values = list(head) + [0.0] * (_DIM - len(head))
    return tuple(values)


def _unit_at(cosine: float) -> tuple[float, ...]:
    cosine = max(-1.0, min(1.0, cosine))
    return _pad(cosine, math.sqrt(max(0.0, 1.0 - cosine * cosine)))


def _fact(
    user_id: int, text: str, embedding: tuple[float, ...], *, kind: str = "dialogue"
) -> NewFact:
    return NewFact(
        user_id=user_id,
        fact=text,
        embedding=embedding,
        embedding_model="baai/bge-m3",
        source_kind=kind,
    )


@pytest_asyncio.fixture
async def pool() -> AsyncIterator[asyncpg.Pool]:
    created = await asyncpg.create_pool(dsn=_DSN, min_size=1, max_size=4, timeout=5.0)
    assert created is not None
    async with created.acquire() as conn:
        await apply_migrations(conn)
        await conn.execute(
            "TRUNCATE memory_chunks, memory_files, memory_facts RESTART IDENTITY CASCADE"
        )
    try:
        yield created
    finally:
        await created.close()


@pytest.mark.asyncio
async def test_live_nearest_min_cosine_boundary(pool: asyncpg.Pool) -> None:
    store = MemoryFactStorage(pool, dim=_DIM)
    fake = FakeMemoryStorage(dim=_DIM)
    query = _pad(1.0)
    rows = {
        "below": _unit_at(0.349),
        "equal": _unit_at(0.35),
        "above": _unit_at(0.351),
    }
    stored_ids: dict[str, str] = {}
    for name, embedding in rows.items():
        stored = await store.add(_fact(7, name, embedding), facts_limit=10)
        await fake.add(_fact(7, name, embedding), facts_limit=10)
        stored_ids[name] = stored.id

    sql_hits = await store.nearest(7, query, limit=10, min_cosine=0.35)
    fake_hits = await fake.nearest(7, query, limit=10, min_cosine=0.35)
    sql_names = {row.fact for row, _score in sql_hits}
    fake_names = {row.fact for row, _score in fake_hits}

    async with pool.acquire() as conn:
        equal_pg = float(
            await conn.fetchval(
                """
                SELECT 1 - (embedding <=> $2::vector)
                FROM memory_facts WHERE id = $1::uuid
                """,
                uuid.UUID(stored_ids["equal"]),
                "[" + ",".join(repr(item) for item in query) + "]",
            )
        )

    assert "below" not in sql_names
    assert "below" not in fake_names
    assert "above" in sql_names
    assert "above" in fake_names
    # Constructed 0.35 is exact in Fake and a few ulps under 0.35 in pgvector.
    assert equal_pg < 0.35
    assert "equal" in fake_names
    assert "equal" not in sql_names
    at_score = await store.nearest(7, query, limit=10, min_cosine=equal_pg)
    above_score = await store.nearest(7, query, limit=10, min_cosine=equal_pg + 1e-7)
    assert "equal" in {row.fact for row, _score in at_score}
    assert "equal" not in {row.fact for row, _score in above_score}


@pytest.mark.asyncio
async def test_live_replace_overflow_evicts_oldest(pool: asyncpg.Pool) -> None:
    store = MemoryFactStorage(pool, dim=_DIM)
    first = await store.add(
        _fact(3, "первый", _pad(1.0), kind="explicit"), facts_limit=2
    )
    second = await store.add(
        _fact(3, "второй", _pad(0.0, 1.0), kind="explicit"), facts_limit=2
    )
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE memory_facts SET last_used_at = $2 WHERE id = $1::uuid",
            uuid.UUID(first.id),
            datetime.now(UTC) - timedelta(days=2),
        )
        await conn.execute(
            "UPDATE memory_facts SET last_used_at = $2 WHERE id = $1::uuid",
            uuid.UUID(second.id),
            datetime.now(UTC) - timedelta(days=1),
        )
    replaced = await store.replace(
        second.id,
        _fact(3, "замена", _pad(0.0, 0.0, 1.0), kind="explicit"),
        facts_limit=2,
    )
    assert replaced.fact == "замена"
    active_after_replace = {row.fact for row in await store.list_active(3)}
    assert active_after_replace == {"первый", "замена"}
    retrieved = await store.nearest(3, _pad(0.0, 0.0, 1.0), limit=10, min_cosine=0.0)
    retrieved_facts = {row.fact for row, _score in retrieved}
    assert "замена" in retrieved_facts
    assert "второй" not in retrieved_facts
    async with pool.acquire() as conn:
        old_row = await conn.fetchrow(
            """
            SELECT status, superseded_by::text AS superseded_by
            FROM memory_facts WHERE id = $1::uuid
            """,
            uuid.UUID(second.id),
        )
        new_present = await conn.fetchval(
            "SELECT count(*) FROM memory_facts WHERE id = $1::uuid",
            uuid.UUID(replaced.id),
        )
        cycles = await conn.fetchval(
            """
            SELECT count(*) FROM memory_facts a
            JOIN memory_facts b ON a.superseded_by = b.id AND b.superseded_by = a.id
            """
        )
    assert old_row is not None
    assert old_row["status"] == "superseded"
    assert old_row["superseded_by"] == replaced.id
    assert new_present == 1
    assert cycles == 0

    with pytest.raises(MemoryPoolFull):
        await store.add(
            _fact(3, "третий", _pad(1.0, 1.0, 0.0), kind="explicit"), facts_limit=2
        )
    active = await store.list_active(3)
    facts = {row.fact for row in active}
    assert facts == {"первый", "замена"}
    async with pool.acquire() as conn:
        first_status = await conn.fetchval(
            "SELECT status FROM memory_facts WHERE id = $1::uuid",
            uuid.UUID(first.id),
        )
    assert first_status == "active"


@pytest.mark.asyncio
async def test_live_both_decay_deletes(pool: asyncpg.Pool) -> None:
    store = MemoryFactStorage(pool, dim=_DIM)
    stale = await store.add(_fact(4, "старый диалог", _pad(1.0)), facts_limit=10)
    kept = await store.add(_fact(4, "свежий диалог", _pad(0.0, 1.0)), facts_limit=10)
    explicit = await store.add(
        _fact(4, "явный", _pad(0.0, 0.0, 1.0), kind="explicit"), facts_limit=10
    )
    old = await store.add(_fact(4, "замещённый", _pad(0.5, 0.5)), facts_limit=10)
    cutoff = datetime.now(UTC) - timedelta(days=1)
    async with pool.acquire() as conn:
        await conn.execute(
            "UPDATE memory_facts SET last_used_at = $2 WHERE id = $1::uuid",
            uuid.UUID(stale.id),
            cutoff - timedelta(hours=1),
        )
        await conn.execute(
            """
            UPDATE memory_facts
            SET status = 'superseded', created_at = $2
            WHERE id = $1::uuid
            """,
            uuid.UUID(old.id),
            cutoff - timedelta(hours=1),
        )
        await conn.execute(
            "UPDATE memory_facts SET last_used_at = $2 WHERE id = $1::uuid",
            uuid.UUID(explicit.id),
            cutoff - timedelta(days=10),
        )
    removed_stale = await store.delete_stale_dialogue(cutoff)
    removed_superseded = await store.delete_superseded_before(cutoff)
    active = {row.fact for row in await store.list_active(4)}
    assert removed_stale == 1
    assert removed_superseded == 1
    assert "старый диалог" not in active
    assert "свежий диалог" in active
    assert "явный" in active
    async with pool.acquire() as conn:
        leftover = await conn.fetchval(
            "SELECT count(*) FROM memory_facts WHERE id = $1::uuid",
            uuid.UUID(old.id),
        )
        explicit_left = await conn.fetchval(
            "SELECT count(*) FROM memory_facts WHERE id = $1::uuid",
            uuid.UUID(explicit.id),
        )
        kept_left = await conn.fetchval(
            "SELECT count(*) FROM memory_facts WHERE id = $1::uuid",
            uuid.UUID(kept.id),
        )
    assert leftover == 0
    assert explicit_left == 1
    assert kept_left == 1


@pytest.mark.asyncio
async def test_live_bad_uuid_raise_and_swallow(pool: asyncpg.Pool) -> None:
    facts = MemoryFactStorage(pool, dim=_DIM)
    files = PostgresFileStorage(pool, dim=_DIM)
    with pytest.raises(MemoryFactMissing):
        await facts.replace(
            "not-a-uuid", _fact(1, "x", _pad(1.0), kind="explicit"), facts_limit=5
        )
    assert await facts.delete(1, "not-a-uuid") is False
    await facts.touch(1, ["not-a-uuid", "also-bad"])
    with pytest.raises(ValueError):
        await files.mark_processing(1, "not-a-uuid")
    with pytest.raises(ValueError):
        await files.mark_failed(1, "not-a-uuid", "parse")
    assert await files.get(1, "not-a-uuid") is None
    assert await files.delete(1, "not-a-uuid") is None
    assert await files.claim_facts(1, "not-a-uuid") is False
    assert await files.list_chunk_texts(1, "not-a-uuid") == []


@pytest.mark.asyncio
async def test_live_parse_vector_roundtrip_and_nan(pool: asyncpg.Pool) -> None:
    store = MemoryFactStorage(pool, dim=_DIM)
    embedding = _unit_at(0.8)
    stored = await store.add(
        _fact(5, "roundtrip", embedding, kind="explicit"), facts_limit=5
    )
    loaded = (await store.list_active(5))[0]
    assert loaded.id == stored.id
    assert loaded.embedding[0] == pytest.approx(embedding[0], abs=1e-6)
    assert loaded.embedding[1] == pytest.approx(embedding[1], abs=1e-6)
    parsed = parse_vector("[" + ",".join(repr(item) for item in embedding) + "]")
    assert parsed[0] == pytest.approx(embedding[0])

    nan_parsed = parse_vector("[nan]")
    assert math.isnan(nan_parsed[0])
    with pytest.raises(ValueError, match="guard_embedding_value"):
        vector_literal((math.nan,) + (0.0,) * (_DIM - 1), _DIM)
    nan_literal = "[" + ",".join(["nan"] + ["0"] * (_DIM - 1)) + "]"
    async with pool.acquire() as conn:
        with pytest.raises(asyncpg.DataError, match="NaN not allowed"):
            await conn.execute(
                """
                INSERT INTO memory_facts (
                  id, user_id, fact, embedding, embedding_model, source_kind, confidence
                ) VALUES ($1::uuid, $2, $3, $4::vector, $5, 'explicit', 1.0)
                """,
                uuid.uuid4(),
                5,
                "nan-vector",
                nan_literal,
                "baai/bge-m3",
            )


@pytest.mark.asyncio
async def test_live_mark_failed_on_ready_is_noop(pool: asyncpg.Pool) -> None:
    files = PostgresFileStorage(pool, dim=_DIM)
    queued = await files.insert_queued(
        NewMemoryFile(
            user_id=8,
            filename="note.txt",
            mime="text/plain",
            size_bytes=4,
            sha256="abc123",
            s3_key="memory/8/abc123/note.txt",
            kind="text",
        )
    )
    assert await files.mark_processing(8, queued.id) is True
    await files.save_chunks(
        8,
        queued.id,
        [
            NewChunk(
                ord=0,
                page=None,
                content="текст чанка",
                embedding=_pad(1.0),
                embedding_model="baai/bge-m3",
            )
        ],
    )
    await files.mark_failed(8, queued.id, "parse")
    ready = await files.get(8, queued.id)
    assert ready is not None
    assert ready.status == "ready"
    assert ready.error_code is None
