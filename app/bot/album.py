"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.bot.album import *
from assistant_core.bot.album import (
    AlbumBuild as AlbumBuild,
    AlbumHub as AlbumHub,
    AlbumKey as AlbumKey,
    IncomingPhoto as IncomingPhoto,
    _LOCK_TTL_SEC as _LOCK_TTL_SEC,
    _notify_album_lost as _notify_album_lost,
    _REDIS_TTL_SEC as _REDIS_TTL_SEC,
    album_debounce_seconds as album_debounce_seconds,
    assemble_album as assemble_album,
    get_album_hub as get_album_hub,
    logger as logger,
    max_album_items as max_album_items,
    max_album_total_bytes as max_album_total_bytes,
    set_album_hub as set_album_hub,
)

__all__ = [
    "AlbumBuild",
    "AlbumHub",
    "AlbumKey",
    "IncomingPhoto",
    "_LOCK_TTL_SEC",
    "_notify_album_lost",
    "_REDIS_TTL_SEC",
    "album_debounce_seconds",
    "assemble_album",
    "get_album_hub",
    "logger",
    "max_album_items",
    "max_album_total_bytes",
    "set_album_hub",
]
