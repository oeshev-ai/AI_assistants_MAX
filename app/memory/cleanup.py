"""Ежедневная очистка. Явные факты и готовые файлы не удаляются.

Без воркера cron не запускается: бот задачу не ставит. ``MEMORY_DECAY_ENABLED=0``
выключает все удаления. В лог попадают только счётчики.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import structlog

from app.infra.metrics import note_memory_cleanup
from app.infra.settings import get_settings
from app.memory.file_storage import FileStore
from app.memory.storage import FactStore

logger = structlog.get_logger("memory.cleanup")

_LAST_KEY = "memory:last_cleanup_at"
_ORPHAN_AGE = timedelta(hours=24)
_last_cleanup_at: datetime | None = None


class _Blobs(Protocol):
    async def list_prefix(self, prefix: str) -> list[tuple[str, datetime]] | None: ...

    async def delete_object(self, object_key: str) -> None: ...


def last_cleanup_at() -> datetime | None:
    return _last_cleanup_at


async def displayed_cleanup_at() -> datetime | None:
    """Метка из Redis, если воркер и бот не делят память процесса."""
    from app.infra.cost_tracker import cost_tracker

    redis = getattr(cost_tracker, "_redis", None)
    if redis is not None:
        try:
            raw = await redis.get(_LAST_KEY)
        except Exception:
            raw = None
        if isinstance(raw, bytes):
            raw = raw.decode()
        if isinstance(raw, str) and raw:
            try:
                return datetime.fromisoformat(raw)
            except ValueError:
                return _last_cleanup_at
    return _last_cleanup_at


async def _remember(moment: datetime, redis: object | None) -> None:
    global _last_cleanup_at
    _last_cleanup_at = moment
    if redis is None:
        from app.infra.cost_tracker import cost_tracker

        redis = getattr(cost_tracker, "_redis", None)
    setter = getattr(redis, "set", None)
    if setter is None:
        return
    try:
        await setter(_LAST_KEY, moment.isoformat())
    except Exception as exc:
        logger.warning("memory_cleanup_stamp_failed", error=type(exc).__name__)


def _aware(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment


async def run_cleanup(
    facts: FactStore,
    files: FileStore,
    blobs: _Blobs | None,
    *,
    now: datetime | None = None,
    redis: object | None = None,
) -> dict[str, int]:
    """Удаления по правилам этапа. ``MEMORY_DECAY_ENABLED=0`` ничего не стирает."""
    settings = get_settings()
    if not settings.memory_enabled or not settings.memory_decay_enabled:
        return {}
    moment = now or datetime.now(UTC)
    superseded = await facts.delete_superseded_before(
        moment - timedelta(days=settings.memory_superseded_keep_days)
    )
    dialogue = await facts.delete_stale_dialogue(
        moment - timedelta(days=settings.memory_fact_decay_days)
    )
    failed_keys = await files.delete_failed_before(
        moment - timedelta(days=settings.memory_failed_keep_days)
    )
    failed = 0
    if blobs is not None:
        for key in failed_keys:
            try:
                await blobs.delete_object(key)
                failed += 1
            except Exception as exc:
                logger.warning("memory_cleanup_s3_failed", error=type(exc).__name__)
    else:
        failed = len(failed_keys)
    orphans = await _drop_orphans(files, blobs, now=moment)
    note_memory_cleanup("superseded", superseded)
    note_memory_cleanup("fact_decay", dialogue)
    note_memory_cleanup("failed_file", len(failed_keys))
    note_memory_cleanup("orphan_s3", orphans)
    await _remember(moment, redis)
    logger.info(
        "memory_cleanup",
        superseded=superseded,
        fact_decay=dialogue,
        failed_file=len(failed_keys),
        orphan_s3=orphans,
    )
    return {
        "superseded": superseded,
        "fact_decay": dialogue,
        "failed_file": len(failed_keys),
        "orphan_s3": orphans,
        "s3_deleted": failed,
    }


async def _drop_orphans(
    files: FileStore, blobs: _Blobs | None, *, now: datetime
) -> int:
    if blobs is None:
        return 0
    listed = await blobs.list_prefix("memory/")
    if listed is None:
        return 0
    known = await files.list_s3_keys()
    cutoff = now - _ORPHAN_AGE
    removed = 0
    for key, modified in listed:
        if not key.startswith("memory/") or key in known:
            continue
        if _aware(modified) >= cutoff:
            continue
        try:
            await blobs.delete_object(key)
        except Exception as exc:
            logger.warning("memory_cleanup_s3_failed", error=type(exc).__name__)
            continue
        removed += 1
    return removed


async def memory_cleanup_task(ctx: dict[str, Any]) -> dict[str, int]:
    """Задача cron. Без включённой памяти и хранилища сразу выходит."""
    settings = get_settings()
    if not settings.memory_enabled or not settings.memory_decay_enabled:
        logger.info("memory_cleanup_skipped")
        return {}
    files = ctx.get("memory_files")
    facts = ctx.get("memory_facts")
    if facts is None and files is not None:
        pool = getattr(files, "_pool", None)
        dim = getattr(files, "_dim", None)
        if pool is not None and isinstance(dim, int):
            from app.memory.storage import MemoryFactStorage

            facts = MemoryFactStorage(pool, dim=dim)
    if facts is None or files is None:
        logger.info("memory_cleanup_skipped", reason="unconfigured")
        return {}
    return await run_cleanup(
        facts,
        files,
        ctx.get("s3"),
        redis=ctx.get("billing_redis"),
    )
