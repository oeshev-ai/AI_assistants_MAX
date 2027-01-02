"""Close 2b: shared deploy policy, retry, remaining each-off, legacy slice."""

from __future__ import annotations

from pathlib import Path

import pytest
from prometheus_client import REGISTRY

from app.bot.capability_gate import help_for_capabilities, welcome_for_capabilities
from app.bot.handlers.register import _register_handlers
from app.infra.settings import (
    get_settings,
    require_valid_settings,
    reset_settings_cache,
)
from app.llm.assist_ai import AssistAIClient, AssistAIConfig
from app.llm.capability_registry import register_capability_tools, registered_tool_names
from app.max.dispatcher import Dispatcher
from app.prompts import assemble_system_tail, read_prompt

_ROOT = Path(__file__).resolve().parents[1]


def _metrics() -> tuple[str, ...]:
    return tuple(sorted(metric.name for metric in REGISTRY.collect()))


def _handlers() -> set[str]:
    dispatcher = Dispatcher()
    _register_handlers(dispatcher)
    names: set[str] = set()
    for observer in (dispatcher.message, dispatcher.callback_query):
        for handler in observer.handlers:
            names.add(handler.callback.__name__)
    return names


def test_deploy_script_calls_full_collector() -> None:
    text = (_ROOT / "scripts" / "check_capability_deploy.py").read_text(
        encoding="utf-8"
    )
    assert "collect_capability_problems" in text
    assert "_DATA_KEYS" not in text
    assert "required_keys" not in text


def test_worker_compose_waits_for_healthy_postgres() -> None:
    text = (_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert text.count("condition: service_healthy") >= 4
    worker = text.split("\n  worker:\n", 1)[1].split("\n  postgres:\n", 1)[0]
    assert "postgres:" in worker
    assert "condition: service_healthy" in worker


@pytest.mark.asyncio
async def test_postgres_retry_recovers_then_always_down_exits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from assistant_core.memory.storage import open_fact_store

    calls = {"n": 0}

    class _Recovered(BaseException):
        pass

    async def flaky(*_args: object, **_kwargs: object) -> object:
        calls["n"] += 1
        if calls["n"] < 3:
            raise OSError("connect")
        raise _Recovered()

    monkeypatch.setattr("assistant_core.memory.storage.asyncpg.create_pool", flaky)
    monkeypatch.setenv("MEMORY_ENABLED", "1")
    monkeypatch.setenv(
        "MEMORY_DB_URL", "postgresql://postgres:secret@127.0.0.1:1/memory"
    )
    monkeypatch.setenv("START_DEPENDENCY_RETRIES", "3")
    monkeypatch.setenv("START_DEPENDENCY_BACKOFF_SECONDS", "0")
    reset_settings_cache()
    with pytest.raises(_Recovered):
        await open_fact_store()
    assert calls["n"] == 3

    calls["n"] = 0

    async def down(*_args: object, **_kwargs: object) -> None:
        calls["n"] += 1
        raise OSError("connect")

    monkeypatch.setattr("assistant_core.memory.storage.asyncpg.create_pool", down)
    with pytest.raises(SystemExit, match="memory_db_unavailable"):
        await open_fact_store()
    assert calls["n"] == 3


def test_s3_dns_retry_recovers(monkeypatch: pytest.MonkeyPatch) -> None:
    import socket

    from app.storage.s3_endpoint import DEFAULT_S3_ENDPOINT, s3_endpoint_url

    calls = {"n": 0}
    real = socket.getaddrinfo

    def flaky(*args: object, **kwargs: object) -> object:
        calls["n"] += 1
        if calls["n"] < 3:
            raise socket.gaierror("down")
        return real(*args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", flaky)
    monkeypatch.setenv("START_DEPENDENCY_RETRIES", "3")
    monkeypatch.setenv("START_DEPENDENCY_BACKOFF_SECONDS", "0")
    monkeypatch.setenv("ENVIRONMENT", "development")
    assert s3_endpoint_url(DEFAULT_S3_ENDPOINT) == DEFAULT_S3_ENDPOINT
    assert calls["n"] == 3


def test_legacy_store_none_hides_search_memory_and_slice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("CAPABILITY_PROFILE", raising=False)
    monkeypatch.setenv("CAPABILITY_LEGACY", "1")
    monkeypatch.setenv("MEMORY_ENABLED", "1")
    reset_settings_cache()
    client = AssistAIClient(
        AssistAIConfig(
            proxyapi_key="proxy-test",
            tavily_api_key="tvly-test",
            openweather_api_key="owm-test",
            exchangerate_api_key="fx-test",
        )
    )
    register_capability_tools(client, memory_store=None)
    names = registered_tool_names(client)
    schema = [
        item.get("function", {}).get("name") for item in client.get_tools_schema()
    ]
    assert "search_memory" not in names
    assert "search_memory" not in schema
    tail = assemble_system_tail(tool_names=names)
    slice_text = read_prompt("system/memory_rag.txt").strip()
    if slice_text:
        assert slice_text not in tail
    assert get_settings().capabilities.enabled("memory_rag") is True


def test_legacy_with_explicit_profile_stays_strict(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CAPABILITY_LEGACY", "1")
    monkeypatch.setenv("CAPABILITY_PROFILE", "all_on")
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    reset_settings_cache()
    with pytest.raises(SystemExit, match="web_search:TAVILY_API_KEY"):
        require_valid_settings()


@pytest.mark.parametrize(
    "capability,absent_handler,help_gone,neighbor",
    [
        ("save_offer", "on_memory_save", "кнопке под ответом", "web_search"),
        ("albums", None, "Альбом", "vision_in"),
        ("image_edit", None, "убери фон", "image_gen"),
        ("memory_personal", "cmd_remember", "Запомни", "memory_rag"),
        ("memory_auto_extract", None, "автоматически", "memory_personal"),
        ("fact_decay", None, None, "memory_store"),
        ("file_retention", None, None, "memory_rag"),
        ("orphan_sweep", None, None, "s3"),
    ],
)
def test_remaining_each_off(
    capability: str,
    absent_handler: str | None,
    help_gone: str | None,
    neighbor: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CAPABILITY_PROFILE", "all_on")
    monkeypatch.setenv("MEMORY_ENABLED", "1")
    reset_settings_cache()
    baseline = _metrics()
    monkeypatch.delenv("MEMORY_ENABLED", raising=False)
    monkeypatch.setenv("CAPABILITY_MEMORY_STORE", "1")
    monkeypatch.setenv("CAPABILITY_MEMORY_PERSONAL", "1")
    monkeypatch.setenv("CAPABILITY_MEMORY_RAG", "1")
    monkeypatch.setenv("CAPABILITY_SAVE_OFFER", "1")
    monkeypatch.setenv("CAPABILITY_MEMORY_AUTO_EXTRACT", "1")
    monkeypatch.setenv("CAPABILITY_MEMORY_FILE_FACTS", "1")
    monkeypatch.setenv("CAPABILITY_FACT_DECAY", "1")
    monkeypatch.setenv("CAPABILITY_FILE_RETENTION", "1")
    monkeypatch.setenv("CAPABILITY_ORPHAN_SWEEP", "1")
    monkeypatch.setenv("CAPABILITY_S3", "1")
    monkeypatch.setenv(f"CAPABILITY_{capability.upper()}", "0")
    if capability == "memory_personal":
        monkeypatch.setenv("CAPABILITY_MEMORY_AUTO_EXTRACT", "0")
    reset_settings_cache()
    names = _handlers()
    if absent_handler:
        assert absent_handler not in names
    if capability == "memory_personal":
        assert "on_memory_remember" not in names
        assert "sg_remember_text" not in names
        assert "cmd_memory" in names
    if capability == "save_offer":
        assert "on_memory_save" not in names
    body = help_for_capabilities()
    start = welcome_for_capabilities()
    if help_gone:
        assert help_gone not in body
        assert help_gone not in start
    caps = get_settings().capabilities
    assert caps.enabled(capability) is False
    assert caps.enabled(neighbor) is True
    assert _metrics() == baseline
    client = AssistAIClient(
        AssistAIConfig(
            proxyapi_key="proxy-test",
            tavily_api_key="tvly-test",
            openweather_api_key="owm-test",
            exchangerate_api_key="fx-test",
        )
    )
    register_capability_tools(client, memory_store=object())
    tools = set(registered_tool_names(client))
    if capability == "image_edit":
        assert "edit_image" not in tools
        assert "generate_image" in tools
    if neighbor == "web_search":
        assert "web_search" in tools
