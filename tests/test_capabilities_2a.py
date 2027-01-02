"""Capability 2a: each-off hides the tool and the prompt slice."""

from __future__ import annotations

import pytest
from assistant_core.config.capabilities import CAPABILITY_TOOLS
from prometheus_client import REGISTRY

from app.infra.settings import get_settings, reset_settings_cache
from app.llm.assist_ai import AssistAIClient, AssistAIConfig
from app.llm.capability_registry import register_capability_tools, registered_tool_names
from app.prompts import assemble_system_tail, read_prompt

_KEYS = {
    "CAPABILITY_PROFILE": "all_on",
    "MEMORY_ENABLED": "1",
    "MEMORY_S3_PREFIX": "memory/max/",
    "TAVILY_API_KEY": "tvly-test",
    "OPENWEATHER_API_KEY": "owm-test",
    "EXCHANGERATE_API_KEY": "fx-test",
    "YC_BUCKET_NAME": "bucket",
    "YC_ACCESS_KEY_ID": "id",
    "YC_SECRET_ACCESS_KEY": "secret",
    "UPLOAD_PUBLIC_BASE_URL": "https://example.test",
}

_DEPENDENTS: dict[str, tuple[str, ...]] = {
    "memory_rag": (
        "save_offer",
        "memory_file_facts",
        "memory_rerank",
        "file_retention",
        "orphan_sweep",
    ),
    "stt": ("large_upload",),
}


def _metric_names() -> tuple[str, ...]:
    return tuple(sorted(metric.name for metric in REGISTRY.collect()))


def _apply_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in _KEYS.items():
        monkeypatch.setenv(name, value)
    reset_settings_cache()


def _client() -> AssistAIClient:
    client = AssistAIClient(
        AssistAIConfig(
            proxyapi_key="proxy-test",
            tavily_api_key="tvly-test",
            openweather_api_key="owm-test",
            exchangerate_api_key="fx-test",
        )
    )
    register_capability_tools(client, memory_store=object())
    return client


def test_constructor_does_not_register_tools() -> None:
    client = AssistAIClient(AssistAIConfig(proxyapi_key="proxy-test"))
    assert client.get_tools_schema() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("capability", sorted(CAPABILITY_TOOLS))
async def test_each_off_hides_tool_and_slice(
    capability: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _apply_keys(monkeypatch)
    baseline_metrics = _metric_names()
    baseline = _client()
    try:
        baseline_tools = set(registered_tool_names(baseline))
    finally:
        await baseline.close()

    if capability == "memory_rag":
        monkeypatch.delenv("MEMORY_ENABLED", raising=False)
        monkeypatch.setenv("CAPABILITY_MEMORY_STORE", "1")
        monkeypatch.setenv("CAPABILITY_MEMORY_PERSONAL", "1")
        monkeypatch.setenv("CAPABILITY_SAVE_OFFER", "0")
    monkeypatch.setenv(f"CAPABILITY_{capability.upper()}", "0")
    for dependent in _DEPENDENTS.get(capability, ()):
        monkeypatch.setenv(f"CAPABILITY_{dependent.upper()}", "0")
    reset_settings_cache()

    client = _client()
    try:
        names = set(registered_tool_names(client))
        hidden = set(CAPABILITY_TOOLS[capability])
        assert hidden.isdisjoint(names)
        neighbors = baseline_tools - hidden
        if capability == "stt":
            neighbors -= set(CAPABILITY_TOOLS["large_upload"])
        assert neighbors <= names
        tail = assemble_system_tail(tool_names=sorted(names))
        slice_text = read_prompt(f"system/{capability}.txt").strip()
        if slice_text:
            assert slice_text not in tail
        assert _metric_names() == baseline_metrics
        assert "llm_cost_usd" in baseline_metrics
        assert "llm_daily_budget_remaining_usd" in baseline_metrics
        assert "llm_spend_usd" in baseline_metrics
        caps = get_settings().capabilities
        assert caps.enabled(capability) is False
    finally:
        await client.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "capability,tool,slice_name",
    [
        ("web_search", "web_search", "web_search"),
        ("weather", "get_weather_by_city", "weather"),
        ("currency", "convert_currency", "currency"),
        ("memory_rag", "search_memory", "memory_rag"),
    ],
)
async def test_legacy_explicit_zero_hides_tool_and_slice(
    capability: str,
    tool: str,
    slice_name: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in list(_KEYS):
        if name.startswith("CAPABILITY_"):
            monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("CAPABILITY_PROFILE", raising=False)
    monkeypatch.setenv("MEMORY_ENABLED", "1")
    monkeypatch.setenv("MEMORY_S3_PREFIX", "memory/max/")
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-test")
    monkeypatch.setenv("OPENWEATHER_API_KEY", "owm-test")
    monkeypatch.setenv("EXCHANGERATE_API_KEY", "fx-test")
    monkeypatch.setenv("YC_BUCKET_NAME", "bucket")
    monkeypatch.setenv("YC_ACCESS_KEY_ID", "id")
    monkeypatch.setenv("YC_SECRET_ACCESS_KEY", "secret")
    monkeypatch.setenv("UPLOAD_PUBLIC_BASE_URL", "https://example.test")
    if capability == "memory_rag":
        monkeypatch.setenv("CAPABILITY_MEMORY_STORE", "1")
        monkeypatch.setenv("CAPABILITY_MEMORY_PERSONAL", "1")
        monkeypatch.setenv("CAPABILITY_SAVE_OFFER", "0")
        monkeypatch.setenv("CAPABILITY_MEMORY_FILE_FACTS", "0")
        monkeypatch.setenv("CAPABILITY_MEMORY_RERANK", "0")
        monkeypatch.setenv("CAPABILITY_FILE_RETENTION", "0")
        monkeypatch.setenv("CAPABILITY_ORPHAN_SWEEP", "0")
    monkeypatch.setenv(f"CAPABILITY_{capability.upper()}", "0")
    reset_settings_cache()
    caps = get_settings().capabilities
    assert caps.enabled(capability) is False
    assert caps.provenance[capability] == "explicit"
    client = _client()
    try:
        names = set(registered_tool_names(client))
        assert tool not in names
        schema_names = {
            item.get("function", {}).get("name") for item in client.get_tools_schema()
        }
        assert tool not in schema_names
        tail = assemble_system_tail(tool_names=sorted(names))
        slice_text = read_prompt(f"system/{slice_name}.txt").strip()
        if slice_text:
            assert slice_text not in tail
    finally:
        await client.close()
