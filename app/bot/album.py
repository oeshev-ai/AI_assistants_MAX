"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

import sys

from assistant_core.bot import album as _impl
from assistant_core.bot.album import (
    AlbumBuild as AlbumBuild,
    AlbumHub as AlbumHub,
    AlbumKey as AlbumKey,
    IncomingPhoto as IncomingPhoto,
    _hub as _hub,
    _LOCK_TTL_SEC as _LOCK_TTL_SEC,
    _notify_album_lost as _notify_album_lost,
    _REDIS_TTL_SEC as _REDIS_TTL_SEC,
    album_debounce_seconds as album_debounce_seconds,
    assemble_album as assemble_album,
    get_album_hub as get_album_hub,
    logger as logger,
    max_album_items as max_album_items,
    max_album_total_bytes as max_album_total_bytes,
)

# ``_hub`` is a mutable process global. Alias the core module so assignments
# such as ``album_module._hub = hub`` still reach ``get_album_hub()``.
sys.modules[__name__] = _impl
