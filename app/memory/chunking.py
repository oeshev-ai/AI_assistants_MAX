"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.memory.chunking import *
from assistant_core.memory.chunking import (
    TooManyChunks as TooManyChunks,
    _PARAGRAPH as _PARAGRAPH,
    _SENTENCE as _SENTENCE,
    _pack as _pack,
    _split_long as _split_long,
    _split_words as _split_words,
    _tail as _tail,
    _units as _units,
    chunk_pages as chunk_pages,
)

__all__ = [
    "TooManyChunks",
    "_PARAGRAPH",
    "_SENTENCE",
    "_pack",
    "_split_long",
    "_split_words",
    "_tail",
    "_units",
    "chunk_pages",
]
