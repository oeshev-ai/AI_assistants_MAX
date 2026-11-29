"""Учёт usage и оценка стоимости chat/stream раундов."""

from __future__ import annotations

from typing import Any

from app.infra.cost_tracker import BudgetExceededError, chat_cost_usd, cost_tracker
from app.llm.chat_payload import _as_text
from app.llm.context import content_chars
from app.llm.providers import ProviderConfig
from app.llm.transport import ProviderTransportMixin


class ChatBillingMixin(ProviderTransportMixin):
    """Mixin: reserve/record для chat_completion и stream_chat."""

    async def _ensure_round_budget(self, messages: list[dict[str, Any]]) -> None:
        """Reserve headroom for the next tool-loop round after the hold is burned.

        Handlers reserve once for the turn; ``record`` only burns
        ``min(reserved, actual)``. Later rounds may need a fresh hold so the
        daily cap is checked again before another paid LLM call.
        """
        input_chars = sum(content_chars(m.get("content")) for m in messages)
        estimated = cost_tracker.estimate_chat_cost(
            input_chars=max(input_chars, 200), output_chars=400
        )
        try:
            await cost_tracker.check_budget(estimated=estimated)
        except BudgetExceededError:
            raise

    async def _bill_stream_round(
        self,
        messages: list[dict[str, Any]],
        output_text: str,
        *,
        usage: dict[str, Any] | None,
        model: str | None,
        provider: ProviderConfig | None,
    ) -> None:
        """Один record на раунд stream: финальный usage-chunk или эвристика."""
        provider_id = provider.id if provider is not None else None
        if usage is None:
            await self._record_chat_estimate(
                messages,
                output_text,
                provider_id=provider_id,
                provider=provider,
            )
            return
        await self._record_chat_usage(
            {"usage": usage, "model": model},
            messages[:-1],
            assistant_message=messages[-1] if messages else None,
            provider_id=provider_id,
            provider=provider,
        )

    async def _record_chat_usage(
        self,
        data: dict[str, Any],
        messages: list[dict[str, Any]],
        *,
        assistant_message: dict[str, Any] | None = None,
        provider_id: str | None = None,
        provider: ProviderConfig | None = None,
    ) -> None:
        """Record spend from ``cost_rub``, token usage, or a chars heuristic."""
        usage = data.get("usage") if isinstance(data, dict) else None
        if not isinstance(usage, dict):
            usage = None
        prompt_tokens = None
        completion_tokens = None
        if usage is not None:
            raw_in = usage.get("prompt_tokens")
            raw_out = usage.get("completion_tokens")
            if isinstance(raw_in, int) and not isinstance(raw_in, bool):
                prompt_tokens = raw_in
            if isinstance(raw_out, int) and not isinstance(raw_out, bool):
                completion_tokens = raw_out
        input_chars = sum(len(_as_text(m.get("content"))) for m in messages)
        output_chars = 0
        if isinstance(assistant_message, dict):
            output_chars = len(_as_text(assistant_message.get("content")))
            for call in assistant_message.get("tool_calls") or []:
                if not isinstance(call, dict):
                    continue
                function = call.get("function")
                if isinstance(function, dict):
                    output_chars += len(str(function.get("arguments") or ""))
        amount, source, rub = chat_cost_usd(
            usage=usage,
            provider=provider,
            rub_per_usd=self.config.rub_per_usd,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            input_chars=input_chars,
            output_chars=output_chars,
        )
        model_name = data.get("model") if isinstance(data, dict) else None
        await cost_tracker.record(
            kind="chat",
            amount_usd=amount,
            provider=provider_id or self._endpoint("text").id,
            model=model_name if isinstance(model_name, str) else None,
            source=source,
            cost_rub=rub,
        )

    async def _record_chat_estimate(
        self,
        messages: list[dict[str, Any]],
        output_text: str,
        *,
        provider_id: str | None = None,
        provider: ProviderConfig | None = None,
    ) -> None:
        """Estimate stream_chat spend when usage chunks are unavailable."""
        input_chars = sum(content_chars(m.get("content")) for m in messages[:-1])
        amount, source, rub = chat_cost_usd(
            usage=None,
            provider=provider,
            rub_per_usd=self.config.rub_per_usd,
            input_chars=input_chars,
            output_chars=len(output_text),
        )
        await cost_tracker.record(
            kind="chat",
            amount_usd=amount,
            provider=provider_id or self._endpoint("text").id,
            source=source,
            cost_rub=rub,
        )
