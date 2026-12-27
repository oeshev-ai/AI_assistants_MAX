"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.llm.speechkit_tts import *
from assistant_core.llm.speechkit_tts import (
    logger as logger,
    DEFAULT_SPEECHKIT_URL as DEFAULT_SPEECHKIT_URL,
    DEFAULT_VOICE as DEFAULT_VOICE,
    DEFAULT_ROLE as DEFAULT_ROLE,
    DEFAULT_SPEED as DEFAULT_SPEED,
    SPEECHKIT_MODEL_ID as SPEECHKIT_MODEL_ID,
    PROXYAPI_LEGACY_VOICES as PROXYAPI_LEGACY_VOICES,
    is_speechkit_tts_model as is_speechkit_tts_model,
    SPEECHKIT_VOICES as SPEECHKIT_VOICES,
    SPEECHKIT_VOICE_ROLES as SPEECHKIT_VOICE_ROLES,
    SpeechKitError as SpeechKitError,
    SpeechKitConfig as SpeechKitConfig,
    resolve_speechkit_voice as resolve_speechkit_voice,
    speechkit_roles_for as speechkit_roles_for,
    resolve_speechkit_role as resolve_speechkit_role,
    _extract_audio_chunks as _extract_audio_chunks,
    parse_speechkit_audio as parse_speechkit_audio,
    _build_request_body as _build_request_body,
    synthesize as synthesize,
)

__all__ = [
    "logger",
    "DEFAULT_SPEECHKIT_URL",
    "DEFAULT_VOICE",
    "DEFAULT_ROLE",
    "DEFAULT_SPEED",
    "SPEECHKIT_MODEL_ID",
    "PROXYAPI_LEGACY_VOICES",
    "is_speechkit_tts_model",
    "SPEECHKIT_VOICES",
    "SPEECHKIT_VOICE_ROLES",
    "SpeechKitError",
    "SpeechKitConfig",
    "resolve_speechkit_voice",
    "speechkit_roles_for",
    "resolve_speechkit_role",
    "_extract_audio_chunks",
    "parse_speechkit_audio",
    "_build_request_body",
    "synthesize",
]
