"""Единая регистрация tools от capabilities. Конструктор состав не решает."""

from __future__ import annotations

from assistant_core.config.capabilities import CAPABILITY_TOOLS

from app.infra.settings import get_settings
from app.llm.assist_ai import AssistAIClient
from app.llm.builtin_tools import register_data_tools
from app.llm.image_ops import GenerateImageTool
from app.llm.search_tool import register_search_tool


def register_capability_tools(
    client: AssistAIClient,
    *,
    memory_store: object | None = None,
) -> None:
    """Регистрирует только tools включённых capability. Off — нет в schema()."""
    from assistant_core.config.capabilities import bind_capability_tool_keys

    config = getattr(client, "config", None)
    if config is not None:
        bind_capability_tool_keys(
            tavily_api_key=getattr(config, "tavily_api_key", ""),
            openweather_api_key=getattr(config, "openweather_api_key", ""),
            exchangerate_api_key=getattr(config, "exchangerate_api_key", ""),
        )
    caps = get_settings().capabilities
    registry = getattr(client, "_tools", None)
    if registry is None:
        return

    def _key(capability: str, config_key: str) -> str:
        key = (config_key or "").strip()
        if not key or not caps.enabled(capability):
            return ""
        return key

    client._weather_client = register_data_tools(
        registry,
        openweather_api_key=_key("weather", client.config.openweather_api_key),
        exchangerate_api_key=_key("currency", client.config.exchangerate_api_key),
    )
    register_search_tool(
        registry,
        tavily_api_key=_key("web_search", client.config.tavily_api_key),
    )
    if caps.enabled("image_gen"):
        client.register_tool(GenerateImageTool(client))
    from app.media.media_tools import (
        EditImageTool,
        GenerateVideoTool,
        RequestLargeMediaUploadTool,
        SynthesizeSpeechTool,
        TranscribeMediaTool,
    )

    if caps.enabled("image_edit"):
        client.register_tool(EditImageTool(client))
    if caps.enabled("video"):
        client.register_tool(GenerateVideoTool(client))
    if caps.enabled("stt"):
        client.register_tool(TranscribeMediaTool(client))
    if caps.enabled("tts"):
        client.register_tool(SynthesizeSpeechTool(client))
    if caps.enabled("large_upload"):
        client.register_tool(RequestLargeMediaUploadTool(client))
    if caps.enabled("memory_rag") and memory_store is not None:
        from app.memory.search_tool import register_search_memory

        register_search_memory(
            registry,
            assistant=client,
            enabled=True,
            store=memory_store,
        )


def registered_tool_names(client: AssistAIClient) -> list[str]:
    return list(client._tools.names())


def expected_tool_names(*, memory_store: object | None = None) -> list[str]:
    caps = get_settings().capabilities
    names: list[str] = []
    for capability, tools in CAPABILITY_TOOLS.items():
        if not caps.enabled(capability):
            continue
        if capability == "memory_rag" and memory_store is None:
            continue
        names.extend(tools)
    return names
