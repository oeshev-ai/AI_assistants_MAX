"""Cron очистки регистрируется только на воркере при включённой памяти."""

from __future__ import annotations

from typing import Any, cast

import pytest


def _settings(monkeypatch: pytest.MonkeyPatch, enabled: str) -> Any:
    import app.infra.worker as worker

    monkeypatch.setattr(worker, "_prepare_worker_process", lambda: None)
    monkeypatch.setattr(worker, "require_valid_settings", lambda: None)
    monkeypatch.setenv("MEMORY_ENABLED", enabled)
    monkeypatch.setenv("MEMORY_CLEANUP_CRON_HOUR", "4")
    return cast(Any, worker._worker_settings_class())


def test_cron_absent_when_memory_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, "0")
    assert settings.cron_jobs == []


def test_cron_registered_when_memory_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _settings(monkeypatch, "1")
    assert len(settings.cron_jobs) == 2
    job = settings.cron_jobs[0]
    assert job.name == "memory_cleanup_task" or job.coroutine.__name__ == (
        "memory_cleanup_task"
    )
    stale = settings.cron_jobs[1]
    assert stale.name == "memory_stale_task" or stale.coroutine.__name__ == (
        "memory_stale_task"
    )
    hour = job.hour
    hours = hour if isinstance(hour, (set, frozenset, tuple, list)) else {hour}
    assert 4 in hours
