"""Удаления оставляют запись о политике, виде, числе и моменте без содержимого."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
import structlog

from app.bot.handlers.memory_files import delete_user_files
from app.memory.cleanup import log_retention, run_cleanup
from app.memory.file_storage import FakeFileStorage
from app.memory.storage import FakeMemoryStorage, NewFact


def _events(captured: list[dict[str, object]]) -> list[dict[str, object]]:
    return [item for item in captured if item["event"] == "retention_executed"]


@pytest.mark.asyncio
async def test_cleanup_records_retention_without_content(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MEMORY_ENABLED", "1")
    monkeypatch.setenv("MEMORY_DECAY_ENABLED", "1")
    monkeypatch.setenv("MEMORY_FACT_DECAY_DAYS", "180")
    moment = datetime(2024, 1, 1, tzinfo=UTC)
    facts = FakeMemoryStorage(dim=3, clock=lambda: moment)
    files = FakeFileStorage(dim=3, clock=lambda: moment)
    await facts.add(
        NewFact(
            user_id=1,
            fact="Пользователь смотрит кино",
            embedding=(1.0, 0.0, 0.0),
            embedding_model="baai/bge-m3",
            source_kind="dialogue",
        ),
        facts_limit=20,
    )
    now = moment + timedelta(days=200)
    with structlog.testing.capture_logs() as captured:
        await run_cleanup(facts, files, None, now=now)
    events = _events(captured)
    assert len(events) == 1
    event = events[0]
    assert event["policy"] == "fact_decay_180d"
    assert event["kind"] == "dialogue_or_file_fact"
    assert event["count"] == 1
    assert event["at"] == now.isoformat()
    assert set(event) == {"event", "log_level", "policy", "kind", "count", "at"}
    assert "кино" not in repr(captured)


def test_zero_count_is_not_recorded() -> None:
    with structlog.testing.capture_logs() as captured:
        log_retention(policy="user_request", kind="fact", count=0)
    assert _events(captured) == []


@pytest.mark.asyncio
async def test_forget_files_records_count_only() -> None:
    class _Files:
        async def delete_all(self, user_id: int) -> list[str]:
            return ["memory/x/1/secret-name.pdf", "memory/x/1/other.pdf"]

    with structlog.testing.capture_logs() as captured:
        await delete_user_files(_Files(), None, 1)
    events = _events(captured)
    assert [(e["policy"], e["kind"], e["count"]) for e in events] == [
        ("user_request", "memory_file", 2)
    ]
    assert "secret-name" not in repr(captured)
