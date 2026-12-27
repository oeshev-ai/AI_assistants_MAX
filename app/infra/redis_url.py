"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.infra.redis_url import *
from assistant_core.infra.redis_url import (
    compose_redis_url as compose_redis_url,
)

__all__ = [
    "compose_redis_url",
]
