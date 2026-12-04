"""Фоновая нарезка файла из S3 в чанки.

Семафор держит одновременно не больше ``MEMORY_INGEST_MAX_CONCURRENT``
разборов. Байты стримятся на диск: в очередь уходит только ключ объекта.
Текст чанка в лог не пишется.
"""

from __future__ import annotations

import asyncio
import tempfile
import time
from pathlib import Path
from typing import Any, Protocol

import structlog

from app.infra.cost_tracker import BudgetExceededError
from app.infra.metrics import note_memory_ingest, observe_memory_ingest
from app.infra.settings import get_settings
from app.memory.chunking import TooManyChunks, chunk_pages
from app.memory.file_storage import (
    FileStore,
    MissingFile,
    NewChunk,
    current_file_store,
)
from app.memory.parse import NoTextLayer, ParseFailed, pdf_pages, read_text_file

logger = structlog.get_logger("memory.ingest")

_gate: asyncio.Semaphore | None = None


class _Downloader(Protocol):
    async def download_file(
        self,
        object_key: str,
        destination: Path,
        *,
        max_bytes: int | None = None,
    ) -> None: ...


class _Embedder(Protocol):
    async def embed(
        self, texts: list[str], *, user_id: int | None = None
    ) -> tuple[tuple[float, ...], ...]: ...


class EmptyDocument(Exception):
    """После разбора не осталось текста."""


def reset_ingest_gate() -> None:
    global _gate
    _gate = None


def ingest_gate() -> asyncio.Semaphore:
    global _gate
    if _gate is None:
        _gate = asyncio.Semaphore(get_settings().memory_ingest_max_concurrent)
    return _gate


async def run_ingest(
    *,
    store: FileStore,
    storage: _Downloader,
    embedder: _Embedder,
    file_id: str,
    user_id: int,
    s3_key: str,
    kind: str,
    filename: str,
) -> str:
    """``ready`` или код отказа. Статус в базе уже записан."""
    started = time.perf_counter()
    outcome = "failed"
    try:
        async with ingest_gate():
            outcome = await _ingest_body(
                store=store,
                storage=storage,
                embedder=embedder,
                file_id=file_id,
                user_id=user_id,
                s3_key=s3_key,
                kind=kind,
                filename=filename,
            )
    finally:
        observe_memory_ingest(time.perf_counter() - started)
    return outcome


async def _ingest_body(
    *,
    store: FileStore,
    storage: _Downloader,
    embedder: _Embedder,
    file_id: str,
    user_id: int,
    s3_key: str,
    kind: str,
    filename: str,
) -> str:
    del filename
    if not await store.mark_processing(user_id, file_id):
        row = await store.get(user_id, file_id)
        if row is not None and row.status == "ready":
            return "ready"
        return "failed"
    settings = get_settings()
    limit = settings.memory_file_max_mb * 1024 * 1024
    try:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source"
            await storage.download_file(s3_key, path, max_bytes=limit)
            pages = _pages(path, kind)
            chunks = chunk_pages(
                pages,
                target_chars=int(
                    settings.memory_chunk_tokens * settings.chars_per_token
                ),
                overlap_chars=int(
                    settings.memory_chunk_overlap * settings.chars_per_token
                ),
                max_chunks=settings.memory_max_chunks_per_file,
            )
            if not chunks:
                raise EmptyDocument
            vectors = await embedder.embed(
                [text for _ord, _page, text in chunks],
                user_id=user_id,
            )
            if len(vectors) != len(chunks):
                raise ValueError("guard_embedding_count")
            model = settings.memory_embedding_model
            new_chunks = [
                NewChunk(
                    ord=ord_,
                    page=page,
                    content=text,
                    embedding=vector,
                    embedding_model=model,
                )
                for (ord_, page, text), vector in zip(chunks, vectors, strict=True)
            ]
            count = await store.save_chunks(user_id, file_id, new_chunks)
    except NoTextLayer:
        await _fail(store, user_id, file_id, "no_text_layer")
        return "no_text_layer"
    except EmptyDocument:
        await _fail(store, user_id, file_id, "empty")
        return "empty"
    except TooManyChunks:
        await _fail(store, user_id, file_id, "too_many_chunks")
        return "too_many_chunks"
    except BudgetExceededError:
        await _fail(store, user_id, file_id, "budget")
        return "budget"
    except ParseFailed:
        await _fail(store, user_id, file_id, "parse")
        return "parse"
    except MissingFile:
        await _fail(store, user_id, file_id, "db")
        return "db"
    except Exception as exc:
        code = _failure_code(exc)
        logger.warning(
            "memory_ingest_failed",
            file_id=file_id,
            error=type(exc).__name__,
        )
        await _fail(store, user_id, file_id, code)
        return code
    note_memory_ingest("ready")
    logger.info("memory_ingest_ready", file_id=file_id, chunks=count)
    return "ready"


def _pages(path: Path, kind: str) -> list[tuple[int | None, str]]:
    if kind == "pdf":
        return [(page, text) for page, text in pdf_pages(path)]
    if kind not in {"text", "transcript"}:
        raise ParseFailed
    text = read_text_file(path).strip()
    if not text:
        raise EmptyDocument
    return [(None, text)]


def _failure_code(exc: Exception) -> str:
    name = exc.__class__.__name__
    if name in {"AssistAIError", "ValueError"}:
        return "embed"
    if "S3" in name:
        return "s3"
    return "db"


async def _fail(store: FileStore, user_id: int, file_id: str, code: str) -> None:
    note_memory_ingest("failed")
    try:
        await store.mark_failed(user_id, file_id, code)
    except Exception as exc:
        logger.warning(
            "memory_ingest_status_failed",
            file_id=file_id,
            error=type(exc).__name__,
        )
    logger.info("memory_ingest_failed", file_id=file_id, error_code=code)


async def ingest_file_task(
    ctx: dict[str, Any],
    file_id: str,
    user_id: int,
    s3_key: str,
    kind: str,
    filename: str,
) -> dict[str, str]:
    """Задача arq. В аргументах нет байтов файла."""
    from app.infra.cost_tracker import set_billing_user
    from app.memory.embeddings import MemoryEmbeddings

    set_billing_user(user_id)
    store = ctx.get("memory_files") or current_file_store()
    storage = ctx.get("s3")
    assistant = ctx.get("assistant")
    if store is None or storage is None or assistant is None:
        logger.warning("memory_ingest_unconfigured", file_id=file_id)
        return {"status": "failed", "error_code": "db"}
    status = await run_ingest(
        store=store,
        storage=storage,
        embedder=MemoryEmbeddings(assistant),
        file_id=file_id,
        user_id=user_id,
        s3_key=s3_key,
        kind=kind,
        filename=filename,
    )
    if status == "ready":
        return {"status": "ready"}
    return {"status": "failed", "error_code": status}
