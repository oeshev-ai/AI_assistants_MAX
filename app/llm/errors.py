"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.llm.errors import *
from assistant_core.llm.errors import (
    FALLBACK_CODES as FALLBACK_CODES,
    NO_FALLBACK_CODES as NO_FALLBACK_CODES,
    NO_FALLBACK_STATUSES as NO_FALLBACK_STATUSES,
    PAID_AMBIGUOUS_CODES as PAID_AMBIGUOUS_CODES,
    AssistAIError as AssistAIError,
    _normalized_code as _normalized_code,
    counts_toward_circuit as counts_toward_circuit,
    fallback_reason as fallback_reason,
    is_rate_limited as is_rate_limited,
)

__all__ = [
    "FALLBACK_CODES",
    "NO_FALLBACK_CODES",
    "NO_FALLBACK_STATUSES",
    "PAID_AMBIGUOUS_CODES",
    "AssistAIError",
    "_normalized_code",
    "counts_toward_circuit",
    "fallback_reason",
    "is_rate_limited",
]
