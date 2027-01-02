"""Startup helpers for capabilities_effective. Registry stays unchanged."""

from __future__ import annotations

from typing import Any

from assistant_core.config.capabilities import log_capabilities_effective


def current_tool_names(settings: Any) -> list[str]:
    """Имена tools в том же порядке, что ``AssistAIClient.schema()`` сейчас."""
    names: list[str] = []
    if str(settings.openweather_api_key or "").strip():
        names.extend(
            [
                "get_weather_by_city",
                "get_weather_by_coords",
                "get_forecast_by_city",
                "get_forecast_by_coords",
                "get_air_pollution",
                "compare_cities",
                "format_notification",
            ]
        )
    if str(settings.exchangerate_api_key or "").strip():
        names.append("convert_currency")
    if str(settings.tavily_api_key or "").strip():
        names.append("web_search")
    names.extend(
        [
            "generate_image",
            "edit_image",
            "generate_video",
            "transcribe_media",
            "synthesize_speech",
            "request_large_media_upload",
        ]
    )
    return names


def log_startup_capabilities(settings: Any) -> None:
    from app.storage.assistant_storage import DEFAULT_SYSTEM_PROMPT

    log_capabilities_effective(
        settings.capabilities,
        tools=current_tool_names(settings),
        assembled_prompt=DEFAULT_SYSTEM_PROMPT,
    )
