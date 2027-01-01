"""Инжектируемые guard, enqueue и sandbox. Rate limiter живёт внутри guard."""

from __future__ import annotations

from assistant_core.ports import Enqueue, Guard, Sandbox

from app.infra.rate_limiter import rate_limiter


async def extract_guard(user_id: int) -> bool:
    return await rate_limiter.check_memory_extract_limit(user_id)


async def file_facts_guard(user_id: int) -> bool:
    return await rate_limiter.check_memory_file_facts_limit(user_id)


async def ingest_guard(user_id: int) -> bool:
    return await rate_limiter.check_memory_ingest_limit(user_id)


async def enqueue_file_facts(file_id: str, user_id: int) -> str | None:
    from app.infra.job_queue import enqueue_memory_file_facts

    return await enqueue_memory_file_facts(file_id=file_id, user_id=user_id)


def sandbox(user: object) -> bool:
    del user
    return False


EXTRACT_GUARD: Guard = extract_guard
FILE_FACTS_GUARD: Guard = file_facts_guard
INGEST_GUARD: Guard = ingest_guard
FILE_FACTS_ENQUEUE: Enqueue = enqueue_file_facts
SANDBOX: Sandbox = sandbox
