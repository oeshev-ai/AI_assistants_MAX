"""Characterization: текущее поведение memory/storage, без смены кода."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.memory.storage import (
    FakeMemoryStorage,
    MemoryFactMissing,
    MemoryFactStorage,
    NewFact,
    _cosine,
    open_fact_store,
    parse_vector,
)
from tests.wave2b_pg import ScriptedConn

_DIM = 3
_WHEN = datetime(2026, 6, 1, tzinfo=UTC)
_FACT_ID = "00000000-0000-0000-0000-0000000000f1"


def _new(
    user_id: int = 1,
    fact: str = "Пользователь любит чай",
    *,
    embedding: tuple[float, ...] = (1.0, 0.0, 0.0),
    source_kind: str = "explicit",
    model: str = "baai/bge-m3",
    confidence: float = 1.0,
) -> NewFact:
    return NewFact(
        user_id=user_id,
        fact=fact,
        embedding=embedding,
        embedding_model=model,
        source_kind=source_kind,
        confidence=confidence,
    )


def _fact_row(**overrides: object) -> dict[str, object]:
    row: dict[str, object] = {
        "id": _FACT_ID,
        "user_id": 1,
        "fact": "Пользователь любит чай",
        "embedding": "[1.0,0.0,0.0]",
        "embedding_model": "baai/bge-m3",
        "source_kind": "explicit",
        "source_ref": None,
        "confidence": 1.0,
        "status": "active",
        "superseded_by": None,
        "created_at": _WHEN,
        "last_used_at": _WHEN,
        "cosine": 0.91,
    }
    row.update(overrides)
    return row


def test_parse_vector_and_cosine_edges() -> None:
    assert parse_vector("[1.0, 2.0]") == (1.0, 2.0)
    assert parse_vector("[]") == ()
    assert parse_vector("[  ]") == ()
    assert parse_vector((1, 2, 3)) == (1.0, 2.0, 3.0)
    with pytest.raises(ValueError, match="guard_embedding_value"):
        parse_vector(b"1,2")
    with pytest.raises(ValueError, match="guard_embedding_value"):
        parse_vector(12)
    assert _cosine((1.0,), (1.0, 0.0)) == 0.0
    assert _cosine((), ()) == 0.0
    assert _cosine((0.0, 0.0, 0.0), (1.0, 0.0, 0.0)) == 0.0


@pytest.mark.asyncio
async def test_fake_guards_limit_replace_miss_and_close() -> None:
    store = FakeMemoryStorage(dim=_DIM, clock=lambda: _WHEN)
    with pytest.raises(ValueError, match="guard_fact_length"):
        await store.add(_new(fact=""), facts_limit=3)
    with pytest.raises(ValueError, match="guard_fact_length"):
        await store.add(_new(fact="x" * 301), facts_limit=3)
    with pytest.raises(ValueError, match="guard_source_kind"):
        await store.add(_new(source_kind="chat"), facts_limit=3)
    with pytest.raises(ValueError, match="guard_embedding_model"):
        await store.add(_new(model="  "), facts_limit=3)
    with pytest.raises(ValueError, match="guard_confidence"):
        await store.add(_new(confidence=float("nan")), facts_limit=3)
    with pytest.raises(ValueError, match="guard_facts_limit"):
        await store.add(_new(), facts_limit=0)
    saved = await store.add(_new(), facts_limit=3)
    with pytest.raises(MemoryFactMissing):
        await store.replace("missing", _new(fact="Другой факт"), facts_limit=3)
    replaced = await store.replace(
        saved.id, _new(fact="Пользователь любит кофе"), facts_limit=3
    )
    with pytest.raises(MemoryFactMissing):
        await store.replace(saved.id, _new(fact="Ещё факт"), facts_limit=3)
    assert await store.delete(1, "missing") is False
    nearest = await store.nearest(1, (0.0, 1.0, 0.0), limit=5, min_cosine=0.99)
    assert nearest == []
    hits = await store.nearest(1, (1.0, 0.0, 0.0), limit=5, min_cosine=0.0)
    assert hits and hits[0][0].id == replaced.id
    await store.close()


@pytest.mark.asyncio
async def test_sql_store_maps_rows_filters_and_decay() -> None:
    conn = ScriptedConn()
    store = MemoryFactStorage(conn, dim=_DIM)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="guard_facts_limit"):
        await store.add(_new(), facts_limit=0)
    with pytest.raises(ValueError, match="guard_facts_limit"):
        await store.replace(_FACT_ID, _new(), facts_limit=0)
    conn.queue("fetch", [])
    conn.queue("fetchval", 1)
    added = await store.add(_new(), facts_limit=4)
    assert added.fact == "Пользователь любит чай"
    conn.queue("execute", "UPDATE 1", "INSERT 0 1")
    conn.queue("fetch", [{"id": _FACT_ID}, {"id": added.id}])
    conn.queue("fetchval", 1)
    replaced = await store.replace(
        _FACT_ID, _new(fact="Пользователь любит кофе"), facts_limit=1
    )
    assert replaced.source_kind == "explicit"
    conn.queue(
        "fetch", [_fact_row(), _fact_row(superseded_by=_FACT_ID, source_ref="m")]
    )
    listed = await store.list_active(1)
    assert listed[0].embedding == (1.0, 0.0, 0.0)
    assert listed[1].superseded_by == _FACT_ID
    assert listed[1].source_ref == "m"
    conn.queue("fetch", [_fact_row(cosine=0.4)])
    nearest = await store.nearest(1, (1.0, 0.0, 0.0), limit=3, min_cosine=0.35)
    assert nearest[0][1] == 0.4
    await store.touch(1, ["not-a-uuid"])
    await store.touch(1, [_FACT_ID, "bad"])
    assert await store.delete(1, "bad") is False
    conn.queue("execute", "DELETE 0")
    assert await store.delete(1, _FACT_ID) is False
    conn.queue("execute", "DELETE 2")
    conn.queue("fetchval", 0)
    assert await store.delete_all(1) == 2
    conn.queue(
        "fetch",
        [
            {"status": "active", "n": 2},
            {"status": "superseded", "n": 1},
            {"status": "x", "n": 9},
        ],
    )
    assert await store.summary(1) == (2, 1)
    conn.queue("execute", "DELETE 0")
    assert await store.delete_superseded_before(_WHEN) == 0
    conn.queue("execute", "DELETE 3")
    conn.queue("fetchval", 1)
    assert await store.delete_superseded_before(_WHEN) == 3
    conn.queue("execute", "DELETE 0")
    assert await store.delete_stale_dialogue(_WHEN) == 0
    conn.queue("execute", "DELETE 1")
    conn.queue("fetchval", 1)
    assert await store.delete_stale_dialogue(_WHEN) == 1
    conn.queue("fetchval", None)
    await store.publish_active()
    await store.close()
    assert conn.closed is True
    with pytest.raises(MemoryFactMissing):
        await store.replace("not-a-uuid", _new(), facts_limit=2)


@pytest.mark.asyncio
async def test_open_fact_store_success_empty_url_and_system_exit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MEMORY_ENABLED", "1")
    monkeypatch.setenv("MEMORY_DB_URL", "")
    assert await open_fact_store() is None

    pool = ScriptedConn()

    async def fake_pool(*_args: object, **_kwargs: object) -> ScriptedConn:
        return pool

    async def no_migrations(_conn: object) -> list[str]:
        return []

    monkeypatch.setenv("MEMORY_DB_URL", "postgresql://postgres:secret@localhost/memory")
    monkeypatch.setattr("assistant_core.memory.storage.asyncpg.create_pool", fake_pool)
    monkeypatch.setattr("assistant_core.memory.migrate.apply_migrations", no_migrations)
    pool.queue("fetchval", 4)
    store = await open_fact_store()
    assert store is not None
    await store.close()

    async def stop(*_args: object, **_kwargs: object) -> ScriptedConn:
        raise SystemExit(3)

    monkeypatch.setattr("assistant_core.memory.storage.asyncpg.create_pool", stop)
    with pytest.raises(SystemExit):
        await open_fact_store()

    created = ScriptedConn()

    async def half(*_args: object, **_kwargs: object) -> ScriptedConn:
        return created

    async def fail_migrations(_conn: object) -> list[str]:
        raise RuntimeError("migrate")

    monkeypatch.setattr("assistant_core.memory.storage.asyncpg.create_pool", half)
    monkeypatch.setattr(
        "assistant_core.memory.migrate.apply_migrations", fail_migrations
    )
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("CAPABILITY_LEGACY", "1")
    assert await open_fact_store() is None
    assert created.closed is True
    monkeypatch.delenv("CAPABILITY_LEGACY", raising=False)
    with pytest.raises(SystemExit):
        await open_fact_store()
