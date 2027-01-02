"""Capability 2b: handler gate, help/start, secret source, persona notice."""

from __future__ import annotations

import pytest
from assistant_core.config.capabilities import (
    clear_capability_tool_keys,
)

from app.bot.capability_gate import (
    help_for_capabilities,
    maybe_notify_persona_capability,
    reset_persona_notices,
    welcome_for_capabilities,
)
from app.bot.constants import help_text, welcome_text
from app.bot.handlers.register import _register_handlers
from app.infra.settings import (
    get_settings,
    require_valid_settings,
    reset_settings_cache,
)
from app.llm.assist_ai import AssistAIClient, AssistAIConfig
from app.llm.capability_registry import register_capability_tools, registered_tool_names
from app.max.dispatcher import Dispatcher
from app.storage.assistant_storage import AssistantProfile


def _handler_names(dispatcher: Dispatcher) -> set[str]:
    names: set[str] = set()
    for observer in (dispatcher.message, dispatcher.callback_query):
        for handler in observer.handlers:
            names.add(handler.callback.__name__)
    return names


def test_all_on_help_and_start_match_legacy_builders(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MEMORY_ENABLED", "1")
    monkeypatch.setenv("MEMORY_S3_PREFIX", "memory/max/")
    reset_settings_cache()
    assert welcome_for_capabilities() == welcome_text(True)
    assert help_for_capabilities() == help_text(True, True, True)


def test_memory_off_drops_memory_handlers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAPABILITY_PROFILE", "no_memory")
    reset_settings_cache()
    dispatcher = Dispatcher()
    _register_handlers(dispatcher)
    names = _handler_names(dispatcher)
    assert "cmd_memory" not in names
    assert "cmd_remember" not in names
    assert "on_menu_memory" not in names
    assert "sg_remember_text" not in names
    assert "cmd_unknown" in names
    body = help_for_capabilities()
    start = welcome_for_capabilities()
    assert "🧠 Память" not in body
    assert "/memory" not in body
    assert "рисую" in start


def test_stt_off_drops_voice_handler(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAPABILITY_STT", "0")
    monkeypatch.setenv("CAPABILITY_LARGE_UPLOAD", "0")
    reset_settings_cache()
    dispatcher = Dispatcher()
    _register_handlers(dispatcher)
    names = _handler_names(dispatcher)
    assert "handle_voice" not in names
    assert "reply_stt_disabled" in names


def test_tool_key_only_on_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EXCHANGERATE_API_KEY", raising=False)
    reset_settings_cache()
    clear_capability_tool_keys()
    client = AssistAIClient(
        AssistAIConfig(
            proxyapi_key="proxy-test",
            exchangerate_api_key="fx-config",
            tavily_api_key="tvly-test",
            openweather_api_key="owm-test",
        )
    )
    register_capability_tools(client)
    assert "convert_currency" in registered_tool_names(client)


def test_tool_key_only_in_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EXCHANGERATE_API_KEY", "fx-env")
    reset_settings_cache()
    clear_capability_tool_keys()
    caps = get_settings().capabilities
    assert caps.enabled("currency") is True


def test_tool_key_absent_fails_strict(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("EXCHANGERATE_API_KEY", raising=False)
    reset_settings_cache()
    clear_capability_tool_keys()
    with pytest.raises(SystemExit, match="currency:EXCHANGERATE_API_KEY"):
        require_valid_settings()


@pytest.mark.asyncio
async def test_persona_notice_once_and_skips_hidden_preset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CAPABILITY_IMAGE_GEN", "0")
    monkeypatch.setenv("CAPABILITY_IMAGE_EDIT", "0")
    reset_settings_cache()
    reset_persona_notices()
    sent: list[str] = []

    class _Message:
        async def answer(self, text: str, reply_markup: object = None) -> None:
            sent.append(text)

    saved = AssistantProfile(
        id="custom1",
        name="Своя",
        system_prompt="Ты полезный ассистент для проверки уведомления.",
        image_model="black-forest-labs/flux-3-image-klein",
    )
    await maybe_notify_persona_capability(_Message(), 7, saved)  # type: ignore[arg-type]
    await maybe_notify_persona_capability(_Message(), 7, saved)  # type: ignore[arg-type]
    assert len(sent) == 1
    assert "Текст персоны не менялся" in sent[0]
    assert saved.system_prompt not in sent[0]

    hidden = AssistantProfile(
        id="artist",
        name="Художник",
        system_prompt="Ты художник и рисуешь по запросу пользователя.",
        image_model="black-forest-labs/flux-3-image-klein",
    )
    await maybe_notify_persona_capability(_Message(), 8, hidden)  # type: ignore[arg-type]
    assert len(sent) == 1


def test_legacy_start_warns(monkeypatch: pytest.MonkeyPatch) -> None:
    from structlog.testing import capture_logs

    monkeypatch.setenv("CAPABILITY_LEGACY", "1")
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.delenv("OPENWEATHER_API_KEY", raising=False)
    monkeypatch.delenv("EXCHANGERATE_API_KEY", raising=False)
    reset_settings_cache()
    with capture_logs() as logs:
        require_valid_settings()
    assert any(item["event"] == "capability_legacy" for item in logs)


def test_help_slice_absent_when_tool_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAPABILITY_WEB_SEARCH", "0")
    reset_settings_cache()
    body = help_for_capabilities()
    start = welcome_for_capabilities()
    assert "ищу в интернете" not in start
    assert "🔎 Поиск" not in body
    client = AssistAIClient(
        AssistAIConfig(
            proxyapi_key="proxy-test",
            tavily_api_key="tvly-test",
            openweather_api_key="owm-test",
            exchangerate_api_key="fx-test",
        )
    )
    register_capability_tools(client)
    assert "web_search" not in registered_tool_names(client)


@pytest.mark.asyncio
async def test_unreachable_postgres_strict_exits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from assistant_core.memory.storage import open_fact_store

    async def down(*_args: object, **_kwargs: object) -> None:
        raise OSError("connect")

    monkeypatch.setattr("assistant_core.memory.storage.asyncpg.create_pool", down)
    monkeypatch.setenv("MEMORY_ENABLED", "1")
    monkeypatch.setenv(
        "MEMORY_DB_URL", "postgresql://postgres:secret@127.0.0.1:1/memory"
    )
    monkeypatch.setenv("ENVIRONMENT", "development")
    reset_settings_cache()
    with pytest.raises(SystemExit):
        await open_fact_store()


def test_s3_dns_unreachable_strict_exits(monkeypatch: pytest.MonkeyPatch) -> None:
    import socket

    from app.storage.s3_endpoint import DEFAULT_S3_ENDPOINT, s3_endpoint_url

    def _fail(*_args: object, **_kwargs: object) -> list[object]:
        raise socket.gaierror("down")

    monkeypatch.setattr(socket, "getaddrinfo", _fail)
    monkeypatch.setenv("ENVIRONMENT", "development")
    with pytest.raises(SystemExit):
        s3_endpoint_url(DEFAULT_S3_ENDPOINT)


def test_s3_tcp_down_after_dns_does_not_probe_at_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import socket

    from app.storage.s3_storage import get_storage

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *_a, **_k: [
            (socket.AF_INET, socket.SOCK_STREAM, 0, "", ("77.88.55.88", 443))
        ],
    )
    storage = get_storage()
    assert storage is not None


def test_arq_compose_parity() -> None:
    from pathlib import Path

    text = (
        Path(__file__)
        .resolve()
        .parents[1]
        .joinpath("docker-compose.yml")
        .read_text(encoding="utf-8")
    )
    assert text.count("ARQ_ENABLED: ${ARQ_ENABLED:-0}") == 2
    assert "ARQ_ENABLED: ${ARQ_ENABLED:-1}" not in text
    assert text.count("CAPABILITY_PROFILE: ${CAPABILITY_PROFILE:-all_on}") == 2
