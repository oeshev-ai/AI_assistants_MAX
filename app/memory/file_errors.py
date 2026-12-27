"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.memory.file_errors import *
from assistant_core.memory.file_errors import (
    _TEXT as _TEXT,
    failure_text as failure_text,
)

__all__ = [
    "_TEXT",
    "failure_text",
]
