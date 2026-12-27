"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.media.photo_routing import *
from assistant_core.media.photo_routing import (
    PhotoIntent as PhotoIntent,
    _ANALYZE_MARKERS as _ANALYZE_MARKERS,
    _EDIT_MARKERS as _EDIT_MARKERS,
    _PERSON as _PERSON,
    _PHOTO_REF as _PHOTO_REF,
    _STYLE as _STYLE,
    _explicit_roles as _explicit_roles,
    _mentioned_indexes as _mentioned_indexes,
    _photo_intent as _photo_intent,
    resolve_roles as resolve_roles,
)

__all__ = [
    "PhotoIntent",
    "_ANALYZE_MARKERS",
    "_EDIT_MARKERS",
    "_PERSON",
    "_PHOTO_REF",
    "_STYLE",
    "_explicit_roles",
    "_mentioned_indexes",
    "_photo_intent",
    "resolve_roles",
]
