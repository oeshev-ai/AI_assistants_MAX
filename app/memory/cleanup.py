"""Ежедневная очистка. Явные факты, в том числе замещённые, и готовые файлы не удаляются.

Факты из файла затухают по тем же срокам, что факты из диалога.

Без воркера cron не запускается: бот задачу не ставит. ``MEMORY_DECAY_ENABLED=0``
выключает все удаления. В лог попадают только счётчики.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

import structlog

from app.infra.metrics import note_memory_cleanup
from app.infra.settings import get_settings
from app.memory.file_storage import FileStore, StoredFile
from app.memory.storage import FactStore

logger = structlog.get_logger("memory.cleanup")

_LAST_KEY = "memory:last_cleanup_at"
_ORPHAN_AGE = timedelta(hours=24)
_STALE_MARGIN = timedelta(minutes=2)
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


def log_retention(
    *,
    policy: str,
    kind: str,
    count: int,
    at: datetime | None = None,
) -> None:
    """Доказательство ретенции: политика, вид, число и момент. Без содержимого."""
    if count <= 0:
        return
    moment = at or datetime.now(UTC)
    logger.info(
        "retention_executed",
        policy=policy,
        kind=kind,
        count=count,
        at=moment.isoformat(),
    )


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
    log_retention(
        policy=f"superseded_keep_{settings.memory_superseded_keep_days}d",
        kind="fact",
        count=superseded,
        at=moment,
    )
    log_retention(
        policy=f"fact_decay_{settings.memory_fact_decay_days}d",
        kind="dialogue_or_file_fact",
        count=dialogue,
        at=moment,
    )
    log_retention(
        policy=f"failed_file_keep_{settings.memory_failed_keep_days}d",
        kind="memory_file",
        count=len(failed_keys),
        at=moment,
    )
    log_retention(policy="orphan_object_24h", kind="object", count=orphans, at=moment)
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
    prefix = get_settings().memory_s3_prefix
    listed = await blobs.list_prefix(prefix)
    if listed is None:
        return 0
    cutoff = now - _ORPHAN_AGE
    aged = [
        key
        for key, modified in listed
        if key.startswith(prefix) and _aware(modified) < cutoff
    ]
    known = await files.s3_keys_among(aged, prefix=prefix)
    removed = 0
    for key in aged:
        if key in known:
            continue
        try:
            await blobs.delete_object(key)
        except Exception as exc:
            logger.warning("memory_cleanup_s3_failed", error=type(exc).__name__)
            continue
        removed += 1
    return removed


def stale_limit() -> timedelta:
    """Дольше живой задачи: cron не снимает ингест, который ещё идёт."""
    return timedelta(seconds=get_settings().arq_job_timeout) + _STALE_MARGIN


def _stale_before(now: datetime) -> datetime:
    return now - stale_limit()


async def recover_stale_processing(
    files: FileStore,
    *,
    now: datetime | None = None,
    enqueue_ingest: Callable[[StoredFile], Awaitable[bool]],
    enqueue_facts: Callable[[StoredFile], Awaitable[bool]],
) -> dict[str, int]:
    """Снимает зависший processing и возвращает в очередь старый queued.

    Уже начатый разбор в очередь не ставим: скан мог уйти в vision.
    ``MEMORY_DECAY_ENABLED`` здесь ни при чём — это не затухание.
    """
    if not get_settings().memory_enabled:
        return {}
    moment = now or datetime.now(UTC)
    before = _stale_before(moment)
    interrupted = await files.fail_stale_processing(before)
    facts_failed = await files.fail_stale_facts(before)
    requeued = await _requeue(
        await files.stale_queued(before),
        enqueue_ingest,
        files.note_ingest_requeued,
        moment,
    )
    facts_requeued = await _requeue(
        await files.stale_facts_queued(before),
        enqueue_facts,
        files.note_facts_requeued,
        moment,
    )
    counts = {
        "interrupted": interrupted,
        "facts_failed": facts_failed,
        "requeued": requeued,
        "facts_requeued": facts_requeued,
    }
    logger.info("memory_stale_recovered", **counts)
    return counts


async def _requeue(
    rows: list[StoredFile],
    enqueue: Callable[[StoredFile], Awaitable[bool]],
    note: Callable[[int, str, datetime], Awaitable[None]],
    moment: datetime,
) -> int:
    done = 0
    for row in rows:
        try:
            accepted = await enqueue(row)
        except Exception as exc:
            logger.warning(
                "memory_stale_enqueue_failed",
                file_id=row.id,
                error=type(exc).__name__,
            )
            continue
        if not accepted:
            continue
        await note(row.user_id, row.id, moment)
        done += 1
    return done


async def memory_stale_task(ctx: dict[str, Any]) -> dict[str, int]:
    """Раз в час. Очередь — Redis воркера, не пул процесса бота."""
    if not get_settings().memory_enabled:
        return {}
    files = ctx.get("memory_files")
    if files is None:
        logger.info("memory_stale_skipped", reason="unconfigured")
        return {}
    redis = ctx.get("redis")

    async def enqueue_ingest(row: StoredFile) -> bool:
        if redis is None:
            return False
        job = await redis.enqueue_job(
            "ingest_file_task",
            row.id,
            row.user_id,
            row.s3_key,
            row.kind,
            row.filename,
        )
        return job is not None

    async def enqueue_facts(row: StoredFile) -> bool:
        if redis is None:
            return False
        job = await redis.enqueue_job("extract_file_facts_task", row.id, row.user_id)
        return job is not None

    return await recover_stale_processing(
        files,
        enqueue_ingest=enqueue_ingest,
        enqueue_facts=enqueue_facts,
    )


async def memory_cleanup_task(ctx: dict[str, Any]) -> dict[str, int]:
    """Задача cron. Без включённой памяти и хранилища сразу выходит."""
    settings = get_settings()
    if not settings.memory_enabled or not settings.memory_decay_enabled:
        logger.info("memory_cleanup_skipped")
        return {}
    files = ctx.get("memory_files")
    facts = ctx.get("memory_facts")
    if facts is None or files is None:
        logger.info("memory_cleanup_skipped", reason="unconfigured")
        return {}
    return await run_cleanup(
        facts,
        files,
        ctx.get("s3"),
        redis=ctx.get("billing_redis"),
    )
