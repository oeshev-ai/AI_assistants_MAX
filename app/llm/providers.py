"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.llm.providers import *
from assistant_core.llm.providers import (
    _LOCAL_HTTP_HOSTS as _LOCAL_HTTP_HOSTS,
    require_secure_base_url as require_secure_base_url,
    ProviderConfig as ProviderConfig,
    _ROUTE_OPS as _ROUTE_OPS,
    PROXYAPI_CAPABILITIES as PROXYAPI_CAPABILITIES,
    _PROXYAPI_CAPABILITIES as _PROXYAPI_CAPABILITIES,
    _POLZA_CAPABILITIES as _POLZA_CAPABILITIES,
    load_providers as load_providers,
    load_routes as load_routes,
    load_image_fallback as load_image_fallback,
    load_text_fallback as load_text_fallback,
    load_audio_fallback as load_audio_fallback,
    load_video_fallback as load_video_fallback,
    ProviderRegistry as ProviderRegistry,
)

__all__ = [
    "_LOCAL_HTTP_HOSTS",
    "require_secure_base_url",
    "ProviderConfig",
    "_ROUTE_OPS",
    "PROXYAPI_CAPABILITIES",
    "_PROXYAPI_CAPABILITIES",
    "_POLZA_CAPABILITIES",
    "load_providers",
    "load_routes",
    "load_image_fallback",
    "load_text_fallback",
    "load_audio_fallback",
    "load_video_fallback",
    "ProviderRegistry",
]
