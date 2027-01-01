"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.memory.extractor import *
from assistant_core.memory.extractor import (
    EXTRACTOR_SYSTEM as EXTRACTOR_SYSTEM,
    Embedder as Embedder,
    FactOp as FactOp,
    ParseResult as ParseResult,
    choice_text as choice_text,
    explicit_memory_text as explicit_memory_text,
    extract_turn as extract_turn,
    fact_text_hash as fact_text_hash,
    parse_fact_ops as parse_fact_ops,
    plain_text as plain_text,
    recent_dialogue as recent_dialogue,
    remember_explicit as remember_explicit,
    token_pair as token_pair,
    write_fact_op as write_fact_op,
    _EMBED_DIALOGUE_CHARS as _EMBED_DIALOGUE_CHARS,
    _IMPERATIVE_PREFIXES as _IMPERATIVE_PREFIXES,
    _OPS as _OPS,
    _dialogue_for_embed as _dialogue_for_embed,
    _complete as _complete,
    _extractor_user as _extractor_user,
    _is_duplicate as _is_duplicate,
    _new_fact as _new_fact,
    _one_op as _one_op,
    _rejected_fact as _rejected_fact,
    _write_op as _write_op,
)

_choice_text = choice_text
_token_pair = token_pair
