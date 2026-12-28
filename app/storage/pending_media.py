"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.storage.pending_media import *
from assistant_core.storage.pending_media import (
    logger as logger,
    _KEY as _KEY,
    pending_ttl_seconds as pending_ttl_seconds,
    PendingMediaError as PendingMediaError,
    PendingMediaItem as PendingMediaItem,
    PendingMedia as PendingMedia,
    PendingMediaStorage as PendingMediaStorage,
    InMemoryPendingMediaStorage as InMemoryPendingMediaStorage,
    RedisPendingMediaStorage as RedisPendingMediaStorage,
    create_pending_media_storage as create_pending_media_storage,
)

__all__ = [
    "logger",
    "pending_ttl_seconds",
    "PendingMediaError",
    "PendingMediaItem",
    "PendingMedia",
    "PendingMediaStorage",
    "InMemoryPendingMediaStorage",
    "RedisPendingMediaStorage",
    "create_pending_media_storage",
]
