"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from typing import Any

from assistant_core.llm import retry
from assistant_core.memory.embeddings import (
    _BATCH as _BATCH,
    _PATH as _PATH,
    _finite_vector as _finite_vector,
    _payload as _payload,
    _polza as _polza,
    _post_with_retry as _post_with_retry,
    _retry_base_seconds as _retry_base_seconds,
    _retry_limit as _retry_limit,
    _token_counts as _token_counts,
    _vectors as _vectors,
)
from assistant_core.memory.embeddings import MemoryEmbeddings as _CoreMemoryEmbeddings

from app.infra.llm_port import as_llm_port

__all__ = [
    "MemoryEmbeddings",
    "retry",
]


class MemoryEmbeddings(_CoreMemoryEmbeddings):
    """App constructor still accepts AssistAIClient and wraps the LLM port."""

    def __init__(self, assistant: Any) -> None:
        super().__init__(as_llm_port(assistant))
