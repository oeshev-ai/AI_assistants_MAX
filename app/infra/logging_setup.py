"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.infra.logging_setup import *
from assistant_core.infra.logging_setup import (
    bind_request_context as bind_request_context,
    clear_request_context as clear_request_context,
    configure_logging as configure_logging,
)

__all__ = [
    "bind_request_context",
    "clear_request_context",
    "configure_logging",
]
