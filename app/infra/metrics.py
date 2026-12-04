"""Prometheus metrics for the Telegram AI assistant bot."""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Any, ParamSpec, TypeVar

import structlog
from prometheus_client import Counter, Gauge, Histogram, start_http_server

logger = structlog.get_logger("metrics")

P = ParamSpec("P")
R = TypeVar("R")

API_CALLS = Counter(
    "api_calls_total",
    "Total API calls to external services",
    ["service", "endpoint", "status"],
)

ERRORS = Counter(
    "errors_total",
    "Total errors by type",
    ["error_type", "module"],
)

PROVIDER_FALLBACK = Counter(
    "provider_fallback_total",
    "Image provider fallbacks (primary unavailable, secondary used)",
    ["from", "to", "reason"],
)


def note_provider_fallback(source: str, target: str, reason: str) -> None:
    """Increment ``provider_fallback_total{from,to,reason}``."""
    PROVIDER_FALLBACK.labels(**{"from": source, "to": target, "reason": reason}).inc()


MEMORY_EMBED = Counter(
    "memory_embed_total",
    "Embedding requests for long-term memory",
    ["result"],
)


def note_memory_embed(result: str) -> None:
    """``memory_embed_total{result=ok|error}``. Текст запроса в метрику не входит."""
    MEMORY_EMBED.labels(result=result).inc()


MEMORY_EXTRACT = Counter(
    "memory_extract_total",
    "Fact extraction outcomes",
    ["result"],
)


def note_memory_extract(result: str) -> None:
    """``memory_extract_total{result}``. Текст факта в метрику не входит."""
    MEMORY_EXTRACT.labels(result=result).inc()


MEMORY_RETRIEVAL_SECONDS = Histogram(
    "memory_retrieval_seconds",
    "Time to build the memory block for one turn",
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0),
)

MEMORY_INJECTED_FACTS = Histogram(
    "memory_injected_facts",
    "How many facts were placed into the system prompt",
    buckets=(1, 2, 4, 8, 16),
)


def observe_memory_retrieval(seconds: float, injected: int) -> None:
    """Длительность подбора и число фактов в промпте. Тексты не пишутся."""
    MEMORY_RETRIEVAL_SECONDS.observe(max(0.0, seconds))
    MEMORY_INJECTED_FACTS.observe(max(0, injected))


MEMORY_FACTS_ACTIVE = Gauge(
    "memory_facts_active",
    "Active facts in Postgres, all users",
)


def set_memory_facts_active(count: int) -> None:
    """Сколько активных фактов лежит в базе. Текст фактов в метрику не входит."""
    MEMORY_FACTS_ACTIVE.set(max(0, count))


MEMORY_INGEST = Counter(
    "memory_ingest_total",
    "File ingest outcomes. rejected is before the worker, failed is inside it.",
    ["status"],
)

MEMORY_FILES_ACTIVE = Gauge(
    "memory_files_active",
    "Ready memory files in Postgres, all users",
)

MEMORY_CHUNKS_ACTIVE = Gauge(
    "memory_chunks_active",
    "Memory file chunks in Postgres, all users",
)

MEMORY_SEARCH = Counter(
    "memory_search_total",
    "search_memory outcomes. error still lets the chat continue.",
    ["result"],
)

MEMORY_SEARCH_SECONDS = Histogram(
    "memory_search_seconds",
    "Hybrid file search duration",
    buckets=(0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 15.0),
)

MEMORY_INGEST_SECONDS = Histogram(
    "memory_ingest_seconds",
    "File ingest duration, including failed attempts",
    buckets=(0.1, 0.5, 1.0, 2.5, 5.0, 15.0, 30.0, 60.0, 120.0),
)


def note_memory_ingest(status: str) -> None:
    """``ready``, ``failed`` или ``rejected``. Содержимое файла не пишется."""
    if status not in {"ready", "failed", "rejected"}:
        status = "failed"
    MEMORY_INGEST.labels(status=status).inc()


def set_memory_files_active(count: int) -> None:
    MEMORY_FILES_ACTIVE.set(max(0, count))


def set_memory_chunks_active(count: int) -> None:
    MEMORY_CHUNKS_ACTIVE.set(max(0, count))


def note_memory_search(result: str) -> None:
    if result not in {"hit", "empty", "error"}:
        result = "error"
    MEMORY_SEARCH.labels(result=result).inc()


def observe_memory_search(seconds: float) -> None:
    MEMORY_SEARCH_SECONDS.observe(max(0.0, seconds))


def observe_memory_ingest(seconds: float) -> None:
    MEMORY_INGEST_SECONDS.observe(max(0.0, seconds))


MEMORY_VISION = Counter(
    "memory_vision_total",
    "Vision captions for photos and scans. rejected is before the worker.",
    ["result"],
)

MEMORY_RERANK = Counter(
    "memory_rerank_total",
    "File-search rerank. fallback keeps the RRF order.",
    ["result"],
)

MEMORY_CLEANUP = Counter(
    "memory_cleanup_total",
    "Scheduled memory cleanup deletions. Explicit facts and ready files are excluded.",
    ["kind"],
)


MEMORY_FILE_FACTS = Counter(
    "memory_file_facts_total",
    "Facts taken from a saved file. limited stops the run, invalid drops one window.",
    ["result"],
)

MEMORY_FILE_FACTS_JOBS = Counter(
    "memory_file_facts_jobs_total",
    "File fact extraction jobs. skipped is a quiet no-op.",
    ["status"],
)


def note_memory_file_facts(result: str) -> None:
    """``added``, ``skipped``, ``limited`` или ``invalid``. Текст факта не пишется."""
    if result not in {"added", "skipped", "limited", "invalid"}:
        result = "invalid"
    MEMORY_FILE_FACTS.labels(result=result).inc()


def note_memory_file_facts_job(status: str) -> None:
    if status not in {"done", "failed", "skipped"}:
        status = "failed"
    MEMORY_FILE_FACTS_JOBS.labels(status=status).inc()


def note_memory_vision(result: str) -> None:
    if result not in {"ready", "failed", "rejected"}:
        result = "failed"
    MEMORY_VISION.labels(result=result).inc()


def note_memory_rerank(result: str) -> None:
    if result not in {"ok", "fallback", "error"}:
        result = "error"
    MEMORY_RERANK.labels(result=result).inc()


def note_memory_cleanup(kind: str, count: int) -> None:
    if kind not in {"fact_decay", "superseded", "failed_file", "orphan_s3"}:
        return
    if count <= 0:
        return
    MEMORY_CLEANUP.labels(kind=kind).inc(count)


LATENCY = Histogram(
    "api_latency_seconds",
    "API request latency in seconds",
    ["service", "endpoint"],
    buckets=(0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0),
)

MESSAGE_LATENCY = Histogram(
    "message_processing_seconds",
    "End-to-end message processing latency",
    ["input_kind"],
    buckets=(0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0),
)

ACTIVE_USERS = Gauge(
    "active_users",
    "Number of active users in the last hour",
)

REDIS_SIZE = Gauge(
    "redis_memory_bytes",
    "used_memory from INFO memory. role=state is chats and limits, role=queue is arq.",
    ["role"],
)

REDIS_MAXMEMORY = Gauge(
    "redis_maxmemory_bytes",
    "maxmemory from INFO memory, bytes. 0 means Redis has no ceiling.",
    ["role"],
)

REDIS_EVICTED = Gauge(
    "redis_evicted_keys",
    "Cumulative evicted_keys from INFO stats. Growth means maxmemory dropped keys.",
    ["role"],
)

INPUT_TRIM = Counter(
    "input_trim_total",
    "History or input shortened before a provider call",
    ["stage"],
)

INPUT_REFUSED = Counter(
    "input_refused_total",
    "Provider call skipped because the input did not fit",
    ["reason"],
)

RATE_LIMIT_DENIED = Counter(
    "rate_limit_denied_total",
    "User action denied by a rate limit",
    ["kind", "tier"],
)


def note_input_trim(stage: str) -> None:
    """``input_trim_total{stage}``: preflight, round или reactive."""
    INPUT_TRIM.labels(stage=stage).inc()


def note_input_refused(reason: str) -> None:
    """``input_refused_total{reason}``."""
    INPUT_REFUSED.labels(reason=reason).inc()


def note_rate_limit_denied(kind: str, tier: str) -> None:
    """``rate_limit_denied_total{kind,tier}``."""
    RATE_LIMIT_DENIED.labels(kind=kind, tier=tier).inc()


ARQ_ENQUEUE_FAILED = Counter(
    "arq_enqueue_failed_total",
    "Queue refused a job before the paid call (full memory, pool error, duplicate id).",
    ["task"],
)

_last_evicted: dict[str, int] = {}

_metrics_started = False
_active_user_hits: dict[int, float] = {}


def start_metrics_server(port: int = 8080, addr: str | None = None) -> None:
    """Start the Prometheus HTTP scrape endpoint (default ``/metrics``).

    Default bind is ``127.0.0.1`` (override with ``METRICS_BIND``, use
    ``0.0.0.0`` inside Docker so published ports work).
    """
    global _metrics_started
    if _metrics_started:
        return
    from app.infra.settings import get_settings

    raw = addr if addr is not None else get_settings().metrics_bind
    bind = (raw or "127.0.0.1").strip() or "127.0.0.1"
    start_http_server(port, addr=bind)
    _metrics_started = True


def note_active_user(user_id: int) -> None:
    """Record activity for the active-users gauge (1-hour sliding window)."""
    now = time.time()
    _active_user_hits[user_id] = now
    cutoff = now - 3600.0
    stale = [uid for uid, ts in _active_user_hits.items() if ts < cutoff]
    for uid in stale:
        del _active_user_hits[uid]
    ACTIVE_USERS.set(len(_active_user_hits))


def track_api_call(
    service: str, endpoint: str
) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]:
    """Decorator that records success/error counters and latency for async APIs."""

    def decorator(func: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
        @wraps(func)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            started = time.perf_counter()
            try:
                result = await func(*args, **kwargs)
                API_CALLS.labels(
                    service=service, endpoint=endpoint, status="success"
                ).inc()
                return result
            except Exception as exc:
                API_CALLS.labels(
                    service=service, endpoint=endpoint, status="error"
                ).inc()
                ERRORS.labels(error_type=type(exc).__name__, module=service).inc()
                raise
            finally:
                LATENCY.labels(service=service, endpoint=endpoint).observe(
                    time.perf_counter() - started
                )

        return wrapper

    return decorator


def observe_message(input_kind: str, seconds: float) -> None:
    """Record how long a user message took to process."""
    MESSAGE_LATENCY.labels(input_kind=input_kind).observe(seconds)


def note_arq_enqueue_failed(task: str) -> None:
    """Считает отказ принять задачу в очередь, до платного вызова."""
    ARQ_ENQUEUE_FAILED.labels(task=task).inc()


def note_evicted_keys(role: str, evicted: int) -> None:
    """Публикует ``evicted_keys`` и пишет error, когда счётчик вырос."""
    previous = _last_evicted.get(role)
    _last_evicted[role] = evicted
    REDIS_EVICTED.labels(role=role).set(evicted)
    if previous is not None and evicted > previous:
        logger.error(
            "redis_keys_evicted",
            role=role,
            evicted_keys=evicted,
            delta=evicted - previous,
        )


async def refresh_redis_gauge(redis_client: Any | None, *, role: str = "state") -> None:
    """Снимает used/maxmemory и ``evicted_keys`` для ``role``."""
    if redis_client is None:
        REDIS_SIZE.labels(role=role).set(0)
        return
    try:
        memory = await redis_client.info("memory")
        stats = await redis_client.info("stats")
        REDIS_SIZE.labels(role=role).set(int(memory.get("used_memory", 0)))
        REDIS_MAXMEMORY.labels(role=role).set(int(memory.get("maxmemory", 0)))
        note_evicted_keys(role, int(stats.get("evicted_keys", 0)))
    except Exception:
        # Gauge stays at the last known value; health check reports Redis separately.
        pass


async def refresh_queue_redis_gauge() -> None:
    """Очередь на другом инстансе учитывается отдельно. Тот же URL не дублирует алерт."""
    from app.infra.job_queue import queue_pool
    from app.infra.settings import get_settings

    pool = queue_pool()
    if pool is None:
        return
    settings = get_settings()
    if settings.queue_redis_url.strip() == settings.redis_url.strip():
        return
    await refresh_redis_gauge(pool, role="queue")
