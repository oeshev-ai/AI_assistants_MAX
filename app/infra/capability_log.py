"""Startup helpers for capabilities_effective. Tools come from the live registry."""

from __future__ import annotations

from typing import Any

from assistant_core.config.capabilities import log_capabilities_effective

from app.prompts import assemble_system_tail


def current_tool_names(settings: Any) -> list[str]:
    """Имена tools включённых capability. search_memory входит при memory_rag."""
    from assistant_core.config.capabilities import CAPABILITY_TOOLS

    names: list[str] = []
    caps = settings.capabilities
    for capability, tools in CAPABILITY_TOOLS.items():
        if caps.enabled(capability):
            names.extend(tools)
    return names


def log_startup_capabilities(settings: Any) -> None:
    tools = current_tool_names(settings)
    log_capabilities_effective(
        settings.capabilities,
        tools=tools,
        assembled_prompt=assemble_system_tail(tool_names=tools),
    )
