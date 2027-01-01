"""Эмбеддинги Polza для памяти. Другая модель и ProxyAPI не подставляются.

Векторы разных моделей несравнимы, поэтому повтор — только тот же id модели
и те же правила паузы на 429, что у картинок. ``dimensions`` равен
``MEMORY_EMBEDDING_DIM``: у ``openai/text-embedding-3-small`` нативный размер
1536, в Postgres колонка ``vector(1024)``.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import structlog

from app.infra.cost_port import current_cost_recorder
from app.infra.cost_tracker import BudgetExceededError
from app.infra.llm_port import AssistLlmAdapter, as_llm_port
from app.infra.metrics import note_memory_embed
from app.infra.settings import get_settings
from app.llm import retry
from app.llm.assist_ai import AssistAIClient
from app.llm.errors import AssistAIError, is_rate_limited
from app.llm.providers import ProviderConfig

logger = structlog.get_logger("memory.embeddings")

# Потолок input у Polza. Длиннее одного запроса провайдер не принимает:
# ``embed`` режет сам, ``_embed_chunk`` — нет.
_BATCH = 32
# ``POLZA_BASE_URL`` уже заканчивается на ``/api``, как у ``/v1/media``.
_PATH = "v1/embeddings"


class MemoryEmbeddings:
    """Один клиент Polza. Вызов не тратит резерв родительского хода."""

    def __init__(self, assistant: AssistAIClient | AssistLlmAdapter) -> None:
        self._assistant = as_llm_port(assistant)
        self._cost = current_cost_recorder()

    async def embed(
        self,
        texts: Sequence[str],
        *,
        user_id: int | None = None,
    ) -> tuple[tuple[float, ...], ...]:
        """Векторы в порядке текстов.

        Список длиннее ``_BATCH`` уходит несколькими запросами. Сейчас
        снаружи один текст (поиск, явная запись) или короткие факты
        экстрактора. Новый пакет передавайте сюда, не в ``_embed_chunk``:
        тот шлёт ``input`` как есть и на батче больше 32 получит ошибку.
        """
        if not texts:
            return ()
        settings = get_settings()
        model = settings.memory_embedding_model
        dim = settings.memory_embedding_dim
        provider = _polza(self._assistant)
        vectors: list[tuple[float, ...]] = []
        for offset in range(0, len(texts), _BATCH):
            chunk = texts[offset : offset + _BATCH]
            vectors.extend(
                await self._embed_chunk(
                    provider,
                    chunk,
                    model=model,
                    dim=dim,
                    user_id=user_id,
                )
            )
        return tuple(vectors)

    async def _embed_chunk(
        self,
        provider: ProviderConfig,
        texts: Sequence[str],
        *,
        model: str,
        dim: int,
        user_id: int | None,
    ) -> tuple[tuple[float, ...], ...]:
        payload = _payload(provider, texts, model=model, dim=dim)
        rub_per_usd = self._assistant.rub_per_usd
        estimated, _, _ = self._cost.chat_cost_usd(
            usage=None,
            provider=provider,
            rub_per_usd=rub_per_usd,
            input_chars=sum(len(text) for text in texts),
        )
        try:
            async with self._cost.isolated_budget_reservation():
                await self._cost.check_budget(user_id, estimated=estimated)
                data = await _post_with_retry(self._assistant, provider, payload)
                usage = (
                    data.get("usage") if isinstance(data.get("usage"), dict) else None
                )
                prompt_tokens, completion_tokens = _token_counts(usage)
                amount, source, cost_rub = self._cost.chat_cost_usd(
                    usage=usage,
                    provider=provider,
                    rub_per_usd=rub_per_usd,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    input_chars=sum(len(text) for text in texts),
                )
                await self._cost.record(
                    kind="embedding",
                    amount_usd=amount,
                    user_id=user_id,
                    provider=provider.id,
                    model=model,
                    source=source,
                    cost_rub=cost_rub,
                )
                vectors = _vectors(data, expected=len(texts), dim=dim)
        except (AssistAIError, BudgetExceededError, ValueError):
            note_memory_embed("error")
            raise
        note_memory_embed("ok")
        logger.info("memory_embed_ok", count=len(texts), model=model)
        return vectors


def _polza(assistant: AssistLlmAdapter) -> ProviderConfig:
    try:
        return assistant.get_provider("polza")
    except KeyError as exc:
        raise AssistAIError("Polza не настроена для эмбеддингов.") from exc


def _payload(
    provider: ProviderConfig,
    texts: Sequence[str],
    *,
    model: str,
    dim: int,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "model": model,
        "input": list(texts),
        "encoding_format": "float",
        "dimensions": dim,
    }
    only = get_settings().memory_embedding_upstream_only
    if only:
        body["provider"] = {
            "only": list(only),
            "allow_fallbacks": bool(provider.allow_upstream_fallbacks),
        }
    return body


def _token_counts(usage: dict[str, Any] | None) -> tuple[int | None, int | None]:
    if not usage:
        return None, None
    prompt = usage.get("prompt_tokens")
    if isinstance(prompt, int) and not isinstance(prompt, bool):
        completion = usage.get("completion_tokens")
        if isinstance(completion, int) and not isinstance(completion, bool):
            return prompt, completion
        return prompt, 0
    total = usage.get("total_tokens")
    if isinstance(total, int) and not isinstance(total, bool):
        return total, 0
    return None, None


def _vectors(
    data: dict[str, Any], expected: int, *, dim: int
) -> tuple[tuple[float, ...], ...]:
    rows = data.get("data")
    if not isinstance(rows, list):
        raise ValueError("guard_embedding_index")
    by_index: dict[int, tuple[float, ...]] = {}
    for item in rows:
        if not isinstance(item, dict) or isinstance(item.get("index"), bool):
            raise ValueError("guard_embedding_index")
        index = item.get("index")
        if not isinstance(index, int):
            raise ValueError("guard_embedding_index")
        by_index[index] = _finite_vector(item.get("embedding"), dim)
    if set(by_index) != set(range(expected)):
        raise ValueError("guard_embedding_index")
    return tuple(by_index[index] for index in range(expected))


def _finite_vector(raw: object, dim: int) -> tuple[float, ...]:
    if not isinstance(raw, list) or len(raw) != dim:
        raise ValueError("guard_embedding_dim")
    numbers: list[float] = []
    for item in raw:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise ValueError("guard_embedding_value")
        number = float(item)
        if not math.isfinite(number):
            raise ValueError("guard_embedding_value")
        numbers.append(number)
    return tuple(numbers)


async def _post_with_retry(
    assistant: AssistLlmAdapter,
    provider: ProviderConfig,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Тот же модельный id. ProxyAPI и другая модель не вызываются."""
    retries = 0
    while True:
        try:
            data = await assistant.post_json(_PATH, payload, provider=provider)
        except AssistAIError as exc:
            if not is_rate_limited(exc) or retries >= retry.RATE_LIMIT_RETRIES:
                raise
            delay = (
                exc.retry_after if exc.retry_after is not None else float(2**retries)
            )
            delay = min(max(delay, 0.0), retry.MAX_RETRY_AFTER_SECONDS)
            retries += 1
            logger.warning(
                "memory_embed_rate_limited",
                provider=provider.id,
                retry=retries,
                delay=delay,
            )
            await retry.sleep(delay)
            continue
        if not isinstance(data, dict):
            raise AssistAIError("Polza вернул неожиданный формат эмбеддингов.")
        return data
