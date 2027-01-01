"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.memory.embeddings import MemoryEmbeddings as MemoryEmbeddings
from assistant_core.memory.retrieve import *
from assistant_core.memory.retrieve import (
    drain_memory_touches as drain_memory_touches,
    explicit_facts as explicit_facts,
    load_memory_block as load_memory_block,
    rank_facts as rank_facts,
    rank_score as rank_score,
    render_fact_block as render_fact_block,
    _select_block as _select_block,
    _HEADER as _HEADER,
    _PROFILE_KINDS as _PROFILE_KINDS,
)
