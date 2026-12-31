"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.memory.storage import *
from assistant_core.memory.storage import (
    logger as logger,
    _FACT_MIN as _FACT_MIN,
    _FACT_MAX as _FACT_MAX,
    _SOURCE_KINDS as _SOURCE_KINDS,
    _DECAY_KINDS as _DECAY_KINDS,
    MemoryFactMissing as MemoryFactMissing,
    MemoryPoolFull as MemoryPoolFull,
    NewFact as NewFact,
    StoredFact as StoredFact,
    FactStore as FactStore,
    vector_literal as vector_literal,
    parse_vector as parse_vector,
    _validate_fact as _validate_fact,
    _cosine as _cosine,
    _parse_uuid as _parse_uuid,
    _publish_active as _publish_active,
    _rowcount as _rowcount,
    FakeMemoryStorage as FakeMemoryStorage,
    _INSERT as _INSERT,
    _ACTIVE as _ACTIVE,
    _OLDEST as _OLDEST,
    _SUPERSEDE_IDS as _SUPERSEDE_IDS,
    _SUPERSEDE_ONE as _SUPERSEDE_ONE,
    MemoryFactStorage as MemoryFactStorage,
    _stored_from_new as _stored_from_new,
    _insert_args as _insert_args,
    _stored_from_row as _stored_from_row,
    _uuid_list as _uuid_list,
    _evict_sql as _evict_sql,
    open_fact_store as open_fact_store,
)

__all__ = [
    "logger",
    "MemoryFactMissing",
    "MemoryPoolFull",
    "NewFact",
    "StoredFact",
    "FactStore",
    "vector_literal",
    "parse_vector",
    "FakeMemoryStorage",
    "MemoryFactStorage",
    "open_fact_store",
]
