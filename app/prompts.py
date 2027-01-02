"""Сборка хвоста system из файлов. Ядро продуктовый текст не хранит."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

from assistant_core.config.capabilities import CAPABILITY_TOOLS
from assistant_core.prompts import LazyText, read_prompt

PROMPT_ROOT = Path(__file__).resolve().parents[1] / "prompts"
OVERLAY_ROOT = Path(__file__).resolve().parents[1] / "prompts_overlay"

SLICE_ORDER: tuple[str, ...] = (
    "weather",
    "currency",
    "web_search",
    "image_gen",
    "image_edit",
    "video",
    "stt",
    "large_upload",
    "tts",
    "vision_in",
    "memory_personal",
    "memory_rag",
)


def overlay_dir() -> Path | None:
    return OVERLAY_ROOT if OVERLAY_ROOT.is_dir() else None


def persona_default() -> str:
    return read_prompt("persona_default.txt").strip()


def known_tails() -> tuple[str, ...]:
    raw = json.loads(read_prompt("known_tails.json"))
    return tuple(str(item) for item in raw)


def strip_known_tails(text: str) -> str:
    cleaned = text
    for tail in known_tails():
        if tail and tail in cleaned:
            cleaned = cleaned.replace(tail, "")
    return " ".join(cleaned.split()).strip() if cleaned != text else cleaned.strip()


def assemble_system_tail(
    *,
    tool_names: Iterable[str] | None = None,
    capabilities: object | None = None,
) -> str:
    """persona не входит. base всегда, слайс — если capability on и tool в реестре."""
    from app.infra.settings import get_settings

    caps = capabilities if capabilities is not None else get_settings().capabilities
    registered = set(tool_names) if tool_names is not None else None
    parts = [read_prompt("system/base.txt").strip()]
    enabled = getattr(caps, "enabled")
    for name in SLICE_ORDER:
        try:
            on = bool(enabled(name))
        except Exception:
            on = False
        if not on:
            continue
        tools = CAPABILITY_TOOLS.get(name, ())
        if (
            tools
            and registered is not None
            and not any(item in registered for item in tools)
        ):
            continue
        slice_text = read_prompt(f"system/{name}.txt").strip()
        if slice_text:
            parts.append(slice_text)
    return " ".join(parts)


def all_on_tool_names() -> tuple[str, ...]:
    names: list[str] = []
    for cap in SLICE_ORDER:
        names.extend(CAPABILITY_TOOLS.get(cap, ()))
    return tuple(names)


DEFAULT_SYSTEM_PROMPT = LazyText(
    lambda: assemble_system_tail(tool_names=all_on_tool_names())
)
