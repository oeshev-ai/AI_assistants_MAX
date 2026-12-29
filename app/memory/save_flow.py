"""Кнопка «Сохранить в память» и постановка ингеста.

Пока память выключена, сюда не входят: ни база, ни S3, ни очередь.
Повтор того же файла отвечает «уже сохранён» и второй объект не кладёт.
"""

from __future__ import annotations

import asyncio
import hashlib
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Protocol

import structlog

from app.infra.cost_tracker import (
    BudgetExceededError,
    chat_cost_usd,
    cost_tracker,
    isolated_budget_reservation,
)
from app.infra.metrics import note_memory_ingest
from app.infra.rate_limiter import rate_limiter
from app.infra.settings import get_settings
from app.memory.file_errors import failure_text
from app.memory.file_storage import (
    DuplicateFile,
    FileStore,
    NewMemoryFile,
    current_file_store,
)
from app.memory.ingest import run_ingest
from app.memory.notices import watch_ingest
from app.memory.parse import (
    docx_signature_matches,
    is_docx_document,
    is_image_document,
    is_pdf_document,
    is_text_document,
)
from app.memory.save_offer import SaveOffer, peek_offer, take_offer

logger = structlog.get_logger("memory.save")

_SAVING = "Сохраняю…"
# До конца загрузки в хранилище кнопка больше ничего не пишет.
SAVING_PROGRESS = (
    "Сохраняю файл в память. Большой файл может загружаться несколько минут — "
    "напишу, когда он будет готов."
)
_DUPLICATE = "Уже сохранён"
_DENIED = "Сохранить этот файл не получилось."


class _Uploader(Protocol):
    async def upload_bytes(
        self, *, object_key: str, data: bytes, content_type: str
    ) -> None: ...

    async def upload_file(
        self, *, object_key: str, file_path: str, content_type: str
    ) -> None: ...

    async def download_file(
        self,
        object_key: str,
        destination: Path,
        *,
        max_bytes: int | None = None,
    ) -> None: ...

    async def delete_object(self, object_key: str) -> None: ...


def _safe_name(filename: str) -> str:
    base = Path(filename).name.replace("\\", "_").replace("/", "_")
    cleaned = "".join(ch if ch.isalnum() or ch in "._- " else "_" for ch in base)
    cleaned = cleaned.strip(" .") or "file"
    return cleaned[:120]


def memory_object_key(user_id: int, file_id: str, filename: str) -> str:
    from assistant_core.memory.s3_prefix import memory_object_key as build_key

    return build_key(
        get_settings().memory_s3_prefix,
        user_id,
        file_id,
        _safe_name(filename),
    )


def _kind_ok(offer: SaveOffer) -> bool:
    if offer.kind == "transcript":
        return True
    if offer.kind in {"pdf", "scan"}:
        return is_pdf_document(offer.mime, offer.filename)
    if offer.kind == "text":
        return is_text_document(offer.mime, offer.filename)
    if offer.kind == "docx":
        return is_docx_document(offer.mime, offer.filename)
    if offer.kind == "vision":
        return is_image_document(offer.mime, offer.filename)
    return False


async def accept_save(
    token: str,
    user_id: int,
    *,
    storage: _Uploader | None,
    store: FileStore | None = None,
    assistant: object | None = None,
    now: float | None = None,
    on_accepted: Callable[[], Awaitable[None]] | None = None,
) -> str:
    """Текст для чата. Чужой токен ничего не меняет."""
    settings = get_settings()
    if not settings.memory_enabled:
        return "Память выключена."
    offer = peek_offer(token, now=now)
    if offer is None:
        return "Кнопка устарела. Пришлите файл ещё раз."
    if offer.user_id != user_id:
        return _DENIED
    files = store if store is not None else current_file_store()
    if files is None or storage is None:
        return "Не удалось открыть память. Попробуйте позже."
    limit = settings.memory_file_max_mb * 1024 * 1024
    if offer.size_bytes > limit or (offer.data is not None and len(offer.data) > limit):
        note_memory_ingest("rejected")
        return f"Файл больше {settings.memory_file_max_mb} МБ."
    if not _kind_ok(offer):
        note_memory_ingest("rejected")
        return failure_text("type")
    if offer.kind == "docx" and not await _docx_bytes_ok(offer, storage):
        note_memory_ingest("rejected")
        return failure_text("type")
    if offer.kind == "scan":
        refusal = await asyncio.to_thread(_scan_refusal, offer.data)
        if refusal is not None:
            note_memory_ingest("rejected")
            from app.infra.metrics import note_memory_vision

            note_memory_vision("rejected")
            return refusal
    try:
        if await files.count_for(user_id) >= settings.memory_files_limit:
            note_memory_ingest("rejected")
            return failure_text("quota")
    except Exception as exc:
        logger.warning("memory_save_count_failed", error=type(exc).__name__)
        return "Не удалось открыть память. Попробуйте позже."
    taken = take_offer(token, now=now)
    if taken is None:
        return "Кнопка устарела. Пришлите файл ещё раз."
    if on_accepted is not None:
        try:
            await on_accepted()
        except Exception as exc:
            logger.warning("memory_save_progress_failed", error=type(exc).__name__)
    try:
        return await _store_offer(
            taken,
            user_id=user_id,
            storage=storage,
            files=files,
            assistant=assistant,
        )
    except Exception as exc:
        logger.warning("memory_save_failed", error=type(exc).__name__)
        note_memory_ingest("rejected")
        return "Не удалось сохранить файл. Попробуйте позже."


async def _store_offer(
    offer: SaveOffer,
    *,
    user_id: int,
    storage: _Uploader,
    files: FileStore,
    assistant: object | None,
) -> str:
    import uuid

    settings = get_settings()
    file_id = str(uuid.uuid4())
    digest, size = await _materialize_hash(offer, storage, settings.memory_file_max_mb)
    if size > settings.memory_file_max_mb * 1024 * 1024:
        note_memory_ingest("rejected")
        return f"Файл больше {settings.memory_file_max_mb} МБ."
    existing = await files.find_sha(user_id, digest)
    if existing is not None and existing.status != "failed":
        note_memory_ingest("rejected")
        return _DUPLICATE
    if existing is not None:
        # Ошибочная карточка не готова и не должна закрывать повтор того же файла.
        removed = await files.delete(user_id, existing.id)
        if removed is not None:
            await _drop(storage, removed.s3_key)
            from app.memory.cleanup import log_retention

            log_retention(policy="replace_failed_file", kind="memory_file", count=1)
    if not await rate_limiter.check_memory_ingest_limit(user_id):
        note_memory_ingest("rejected")
        return failure_text("hourly")
    key = memory_object_key(user_id, file_id, offer.filename)
    try:
        await _put_original(offer, storage, key, size)
    except Exception as exc:
        logger.warning("memory_save_s3_failed", error=type(exc).__name__)
        note_memory_ingest("failed")
        return failure_text("s3")
    pages = await asyncio.to_thread(_vision_pages, offer)
    try:
        await _probe_budget(assistant, user_id, size, pages=pages)
    except BudgetExceededError:
        await _drop(storage, key)
        note_memory_ingest("rejected")
        return failure_text("budget")
    try:
        await files.insert_queued(
            NewMemoryFile(
                user_id=user_id,
                filename=_safe_name(offer.filename),
                mime=offer.mime or "application/octet-stream",
                size_bytes=size,
                sha256=digest,
                s3_key=key,
                kind=offer.kind,
                file_id=file_id,
            )
        )
    except DuplicateFile:
        await _drop(storage, key)
        note_memory_ingest("rejected")
        return _DUPLICATE
    except Exception as exc:
        await _drop(storage, key)
        logger.warning("memory_save_insert_failed", error=type(exc).__name__)
        note_memory_ingest("failed")
        return failure_text("db")
    queued = await _enqueue_or_run(
        file_id=file_id,
        user_id=user_id,
        s3_key=key,
        kind=offer.kind,
        filename=_safe_name(offer.filename),
        storage=storage,
        files=files,
        assistant=assistant,
        chat_id=offer.chat_id,
    )
    return queued


async def _materialize_hash(
    offer: SaveOffer, storage: _Uploader, max_mb: int
) -> tuple[str, int]:
    if offer.data is not None:
        return hashlib.sha256(offer.data).hexdigest(), len(offer.data)
    if not offer.s3_key:
        raise ValueError("guard_offer_bytes")
    limit = max_mb * 1024 * 1024
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "source"
        await storage.download_file(offer.s3_key, path, max_bytes=limit)
        return _hash_file(path), path.stat().st_size


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


async def _put_original(
    offer: SaveOffer, storage: _Uploader, key: str, size: int
) -> None:
    del size
    mime = offer.mime or "application/octet-stream"
    if offer.data is not None:
        await storage.upload_bytes(object_key=key, data=offer.data, content_type=mime)
        return
    if not offer.s3_key:
        raise ValueError("guard_offer_bytes")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "source"
        await storage.download_file(offer.s3_key, path)
        await storage.upload_file(
            object_key=key, file_path=str(path), content_type=mime
        )


async def _docx_bytes_ok(offer: SaveOffer, storage: _Uploader) -> bool:
    """Сигнатура до очереди. Несовпадение расширения и байтов — отказ."""
    if offer.data is not None:
        return docx_signature_matches(offer.data)
    if not offer.s3_key:
        return False
    limit = get_settings().memory_file_max_mb * 1024 * 1024
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "source"
        await storage.download_file(offer.s3_key, path, max_bytes=limit)
        return docx_signature_matches(path.read_bytes())


def _scan_refusal(data: bytes | None) -> str | None:
    from app.memory.parse import pdf_overview

    if data is None:
        return failure_text("type")
    overview = pdf_overview(data)
    if overview is None:
        return failure_text("parse")
    _has_text, pages = overview
    limit = get_settings().memory_vision_max_pages
    if pages > limit:
        return (
            f"В скане {pages} стр. Память сохраняет описание не больше {limit} страниц."
        )
    if pages < 1:
        return failure_text("vision_empty")
    return None


def _vision_pages(offer: SaveOffer) -> int:
    if offer.kind == "vision":
        return 1
    if offer.kind != "scan" or offer.data is None:
        return 0
    from app.memory.parse import pdf_overview

    overview = pdf_overview(offer.data)
    if overview is None:
        return 1
    return max(1, overview[1])


async def _probe_budget(
    assistant: object | None, user_id: int, size: int, *, pages: int = 0
) -> None:
    """Короткий резерв: если лимит уже исчерпан, файл в очередь не ставим.

    Сам резерв отпускается сразу. Фактическую цену спишет эмбеддинг в воркере:
    удержание живёт в процессе и до задачи arq не доезжает.
    """
    provider = None
    rub = 100.0
    get_provider = getattr(assistant, "get_provider", None)
    if get_provider is not None:
        try:
            provider = get_provider("polza")
        except Exception:
            provider = None
    config = getattr(assistant, "config", None)
    if config is not None:
        rub = float(getattr(config, "rub_per_usd", rub))
    if pages > 0:
        settings = get_settings()
        vision_cost, _, _ = chat_cost_usd(
            usage=None,
            provider=provider,
            rub_per_usd=rub,
            prompt_tokens=pages * (settings.image_token_estimate + 200),
            completion_tokens=pages * settings.memory_vision_caption_tokens,
        )
        embed_cost, _, _ = chat_cost_usd(
            usage=None,
            provider=provider,
            rub_per_usd=rub,
            input_chars=int(
                pages * settings.memory_vision_caption_tokens * settings.chars_per_token
            ),
        )
        estimated = vision_cost + embed_cost
    else:
        estimated, _, _ = chat_cost_usd(
            usage=None,
            provider=provider,
            rub_per_usd=rub,
            input_chars=max(size, 1),
        )
    if estimated <= 0:
        return
    async with isolated_budget_reservation():
        await cost_tracker.check_budget(user_id, estimated=estimated)


async def _drop(storage: _Uploader, key: str) -> None:
    try:
        await storage.delete_object(key)
    except Exception as exc:
        logger.warning("memory_save_orphan", error=type(exc).__name__)


async def _enqueue_or_run(
    *,
    file_id: str,
    user_id: int,
    s3_key: str,
    kind: str,
    filename: str,
    storage: _Uploader,
    files: FileStore,
    assistant: object | None,
    chat_id: int,
) -> str:
    from app.infra.job_queue import enqueue_memory_ingest

    try:
        job_id = await enqueue_memory_ingest(
            file_id=file_id,
            user_id=user_id,
            s3_key=s3_key,
            kind=kind,
            filename=filename,
        )
    except Exception as exc:
        logger.warning("memory_save_enqueue_failed", error=type(exc).__name__)
        await files.mark_failed(user_id, file_id, "queue")
        note_memory_ingest("failed")
        return failure_text("queue")
    if job_id is not None:
        watch_ingest(chat_id, user_id, file_id)
        logger.info("memory_save_queued", file_id=file_id)
        return _SAVING
    if assistant is None:
        await files.mark_failed(user_id, file_id, "embed")
        note_memory_ingest("failed")
        return failure_text("embed")
    from app.llm.assist_ai import AssistAIClient
    from app.memory.embeddings import MemoryEmbeddings

    if not isinstance(assistant, AssistAIClient):
        await files.mark_failed(user_id, file_id, "embed")
        note_memory_ingest("failed")
        return failure_text("embed")
    status = await run_ingest(
        store=files,
        storage=storage,
        embedder=MemoryEmbeddings(assistant),
        file_id=file_id,
        user_id=user_id,
        s3_key=s3_key,
        kind=kind,
        filename=filename,
        assistant=assistant,
    )
    row = await files.get(user_id, file_id)
    if status == "ready" and row is not None:
        return f"Сохранено: {row.chunks_count} фрагментов"
    code = status if status != "ready" else "db"
    return f"Не удалось сохранить файл: {failure_text(code)}"


def saved_notice(chunks: int) -> str:
    return f"Сохранено: {chunks} фрагментов"


def failed_notice(code: str | None) -> str:
    return f"Не удалось сохранить файл: {failure_text(code)}"
