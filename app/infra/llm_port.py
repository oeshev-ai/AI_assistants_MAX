"""Адаптер LlmPort поверх AssistAIClient. Порядок kwargs совпадает с портом."""

from __future__ import annotations

import inspect
from typing import Any

from app.llm.assist_ai import AssistAIClient


class AssistLlmAdapter:
    """Тонкая обёртка: память зовёт порт, транспорт остаётся в AssistAIClient."""

    def __init__(self, assistant: AssistAIClient) -> None:
        self._assistant = assistant

    async def post_json(
        self,
        path: str,
        payload: dict[str, Any],
        *,
        provider: Any = None,
        timeout: Any = None,
        operation: str = "text",
    ) -> dict[str, Any]:
        return await _call_post_json(
            self._assistant.post_json,
            path,
            payload,
            provider=provider,
            timeout=timeout,
            operation=operation,
        )

    def get_provider(self, name: str) -> Any:
        return self._assistant.get_provider(name)

    @property
    def rub_per_usd(self) -> float:
        return float(self._assistant.config.rub_per_usd)


def as_llm_port(assistant: object) -> AssistLlmAdapter:
    if isinstance(assistant, AssistLlmAdapter):
        return assistant
    return AssistLlmAdapter(assistant)  # type: ignore[arg-type]


async def _call_post_json(
    fn: Any,
    path: str,
    payload: dict[str, Any],
    *,
    provider: Any,
    timeout: Any,
    operation: str,
) -> dict[str, Any]:
    """Прокидывает только те kwargs, которые принимает реализация."""
    kwargs: dict[str, Any] = {
        "provider": provider,
        "timeout": timeout,
        "operation": operation,
    }
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        return await fn(path, payload, **kwargs)
    if any(item.kind is inspect.Parameter.VAR_KEYWORD for item in params.values()):
        return await fn(path, payload, **kwargs)
    filtered = {key: value for key, value in kwargs.items() if key in params}
    return await fn(path, payload, **filtered)
