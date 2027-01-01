"""Адаптер CostRecorder поверх текущего cost_tracker приложения."""

from __future__ import annotations

from contextlib import AbstractAsyncContextManager
from typing import Any

from app.infra.cost_tracker import (
    chat_cost_usd,
    cost_tracker,
    isolated_budget_reservation,
)


class AppCostRecorder:
    """Делегирует шкалу и резерв существующему трекеру. Семантика не меняется."""

    async def check_budget(
        self, user_id: int | None = None, estimated: float = 0.0
    ) -> None:
        await cost_tracker.check_budget(user_id, estimated=estimated)

    async def record(
        self,
        *,
        kind: str,
        amount_usd: float,
        user_id: int | None = None,
        provider: str | None = None,
        model: str | None = None,
        source: str | None = None,
        cost_rub: float | None = None,
    ) -> None:
        await cost_tracker.record(
            kind=kind,
            amount_usd=amount_usd,
            user_id=user_id,
            provider=provider,
            model=model,
            source=source,
            cost_rub=cost_rub,
        )

    def isolated_budget_reservation(self) -> AbstractAsyncContextManager[None]:
        return isolated_budget_reservation()

    def chat_cost_usd(
        self,
        *,
        usage: dict[str, Any] | None,
        provider: Any,
        rub_per_usd: float,
        prompt_tokens: int | None = None,
        completion_tokens: int | None = None,
        input_chars: int = 0,
        output_chars: int = 0,
    ) -> tuple[float, str, float | None]:
        return chat_cost_usd(
            usage=usage,
            provider=provider,
            rub_per_usd=rub_per_usd,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            input_chars=input_chars,
            output_chars=output_chars,
        )


def current_cost_recorder() -> AppCostRecorder:
    return AppCostRecorder()
