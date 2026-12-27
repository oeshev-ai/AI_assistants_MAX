"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.storage.redis_await import *
from assistant_core.storage.redis_await import (
    _T as _T,
    await_redis as await_redis,
)

__all__ = [
    "_T",
    "await_redis",
]
