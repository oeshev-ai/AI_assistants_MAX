"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.infra.db_url import *
from assistant_core.infra.db_url import (
    compose_memory_db_url as compose_memory_db_url,
    memory_db_url_has_password as memory_db_url_has_password,
)

__all__ = [
    "compose_memory_db_url",
    "memory_db_url_has_password",
]
