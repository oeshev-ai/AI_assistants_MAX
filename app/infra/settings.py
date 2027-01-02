"""Единое чтение переменных окружения приложения.

Имена, значения по умолчанию и разбор живут здесь. До ``require_valid_settings``
свойства читают ``os.environ`` при обращении, поэтому ``monkeypatch.setenv``
в тестах виден. После успешной проверки старт замораживает снимок, и горячий
цикл больше не трогает окружение. ``load_dotenv`` не перезаписывает уже
заданные переменные и вызывается только со старта процесса, не при импорте.

``REDIS_MAXMEMORY`` и ``APP_IMAGE`` читает только Compose, их здесь нет.
``REDIS_PASSWORD`` нужен процессу: в production пустое значение завершает старт.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import structlog
from assistant_core.config.core_settings import (
    CoreSettings,
    _choice,
    _stripped,
    getenv,
)
from dotenv import load_dotenv

logger = structlog.get_logger("settings")

_PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_project_dotenv() -> None:
    """Подхватывает ``.env`` проекта, затем ``.env`` из текущего каталога."""
    load_dotenv(_PROJECT_ROOT / ".env")
    load_dotenv()


class Settings(CoreSettings):
    """До заморозки свойства читают окружение, после — только снимок."""

    def __getattribute__(self, name: str) -> Any:
        snapshot = _snapshot
        if snapshot is not None and name in snapshot:
            return snapshot[name]
        return object.__getattribute__(self, name)

    @property
    def max_bot_token(self) -> str:
        return _stripped("MAX_BOT_TOKEN")

    @property
    def max_update_mode(self) -> str:
        """``polling`` (dev) или ``webhook`` (prod-рекомендация MAX)."""
        return _choice("MAX_UPDATE_MODE", "polling", {"polling", "webhook"})

    @property
    def max_webhook_secret(self) -> str:
        return _stripped("MAX_WEBHOOK_SECRET")

    @property
    def max_webhook_url(self) -> str:
        """Явный URL или ``{UPLOAD_PUBLIC_BASE_URL}/max/webhook``."""
        raw = _stripped("MAX_WEBHOOK_URL")
        if raw:
            return raw
        base = self.upload_public_base_url.rstrip("/")
        if base:
            return f"{base}/max/webhook"
        return ""

    @property
    def max_allowed_user_ids(self) -> str:
        return getenv("MAX_ALLOWED_USER_IDS", "") or ""

    @property
    def power_user_ids(self) -> frozenset[int]:
        """Свои пользователи. Пусто — никого. Чужой id вне allowlist роняет старт."""
        raw = _stripped("POWER_USER_IDS")
        if not raw:
            return frozenset()
        from app.infra.access import parse_allowed_user_ids

        parsed = parse_allowed_user_ids(raw)
        allowed = parse_allowed_user_ids(self.max_allowed_user_ids)
        extra = parsed - allowed
        if extra:
            logger.error("power_user_ids_outside_allowlist", ids=sorted(extra))
            raise SystemExit(1)
        return parsed


_SETTINGS = Settings()
_snapshot: dict[str, object] | None = None


def get_settings() -> Settings:
    """Общий объект настроек. После старта отдаёт замороженный снимок."""
    return _SETTINGS


def reset_settings_cache() -> None:
    """Сбрасывает снимок. Нужен тестам между проверками окружения."""
    global _snapshot
    _snapshot = None


def bind_core() -> None:
    """Привязывает синглтон приложения к ядру. Второй инстанс ядро не создаёт."""
    from assistant_core.config import bind
    from assistant_core.config.access import bind_access
    from assistant_core.config.capabilities import bind_capability_profiles
    from assistant_core.config.sandbox import bind_sandbox
    from assistant_core.memory.runtime import bind_memory_runtime
    from assistant_core.prompts import bind_prompts

    from app.infra import access as access_mod
    from app.infra.llm_port import as_llm_port
    from app.memory.notices import watch_file_facts
    from app.memory.runtime_ports import (
        EXTRACT_GUARD,
        FILE_FACTS_ENQUEUE,
        FILE_FACTS_GUARD,
        SANDBOX,
    )
    from app.prompts import PROMPT_ROOT, overlay_dir

    bind(_SETTINGS)
    bind_prompts(PROMPT_ROOT, overlay_dir())
    overlay = _PROJECT_ROOT / "capability_profiles.json"
    bind_capability_profiles(overlay if overlay.is_file() else None)
    bind_access(access_mod)
    bind_sandbox(SANDBOX)
    bind_memory_runtime(
        extract_guard=EXTRACT_GUARD,
        file_facts_guard=FILE_FACTS_GUARD,
        enqueue=FILE_FACTS_ENQUEUE,
        watch_file_facts=watch_file_facts,
        llm_adapter=as_llm_port,
    )


def _settings_properties() -> list[str]:
    names: list[str] = []
    seen: set[str] = set()
    for cls in Settings.__mro__:
        for name, attr in vars(cls).items():
            if name in seen or not isinstance(attr, property):
                continue
            seen.add(name)
            names.append(name)
    return names


def require_valid_settings() -> None:
    """Читает все настройки один раз. Опечатка завершает процесс до polling.

    Успешный проход замораживает значения: дальнейшие обращения не читают
    ``os.environ``.
    """
    global _snapshot
    previous = _snapshot
    _snapshot = None
    settings = get_settings()
    loaded: dict[str, object] = {}
    problems: list[str] = []
    for name in _settings_properties():
        try:
            loaded[name] = getattr(settings, name)
        except ValueError as exc:
            problems.append(str(exc))
    if problems:
        _snapshot = previous
        for item in problems:
            logger.error("invalid_setting", error=item)
        raise SystemExit(1)
    from assistant_core.config.capabilities import validate_capabilities

    try:
        validate_capabilities(loaded["capabilities"], settings)
    except SystemExit:
        _snapshot = previous
        raise
    _snapshot = loaded
    from assistant_core.memory.effective import memory_effective_payload

    logger.info("memory_effective", **memory_effective_payload(settings))
    from app.infra.capability_log import log_startup_capabilities

    log_startup_capabilities(settings)
