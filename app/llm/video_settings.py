"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.llm.video_settings import *
from assistant_core.llm.video_settings import (
    DEFAULT_VIDEO_ASPECT_RATIO as DEFAULT_VIDEO_ASPECT_RATIO,
    DEFAULT_VIDEO_DURATION as DEFAULT_VIDEO_DURATION,
    DEFAULT_VIDEO_GENERATE_AUDIO as DEFAULT_VIDEO_GENERATE_AUDIO,
    DEFAULT_VIDEO_RESOLUTION as DEFAULT_VIDEO_RESOLUTION,
    VIDEO_ASPECT_RATIOS as VIDEO_ASPECT_RATIOS,
    VIDEO_DURATIONS as VIDEO_DURATIONS,
    VIDEO_RESOLUTIONS as VIDEO_RESOLUTIONS,
    VideoSettings as VideoSettings,
    VideoSettingsScope as VideoSettingsScope,
    _REQUEST_VIDEO as _REQUEST_VIDEO,
    _VIDEO_KINDS as _VIDEO_KINDS,
    coerce_aspect_ratio as coerce_aspect_ratio,
    coerce_duration as coerce_duration,
    coerce_generate_audio as coerce_generate_audio,
    coerce_resolution as coerce_resolution,
    current_video_settings as current_video_settings,
    parse_video_callback as parse_video_callback,
    resolve_video_settings as resolve_video_settings,
    split_video_persona as split_video_persona,
    video_settings_from as video_settings_from,
    video_settings_summary as video_settings_summary,
)

__all__ = [
    "DEFAULT_VIDEO_ASPECT_RATIO",
    "DEFAULT_VIDEO_DURATION",
    "DEFAULT_VIDEO_GENERATE_AUDIO",
    "DEFAULT_VIDEO_RESOLUTION",
    "VIDEO_ASPECT_RATIOS",
    "VIDEO_DURATIONS",
    "VIDEO_RESOLUTIONS",
    "VideoSettings",
    "VideoSettingsScope",
    "_REQUEST_VIDEO",
    "_VIDEO_KINDS",
    "coerce_aspect_ratio",
    "coerce_duration",
    "coerce_generate_audio",
    "coerce_resolution",
    "current_video_settings",
    "parse_video_callback",
    "resolve_video_settings",
    "split_video_persona",
    "video_settings_from",
    "video_settings_summary",
]
