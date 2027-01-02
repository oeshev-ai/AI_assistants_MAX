"""Phase 1 capability matrix for the MAX app."""

from __future__ import annotations

import pytest
from assistant_core.config.capabilities import CapabilityDisabled
from structlog.testing import capture_logs

from app.infra.settings import (
    get_settings,
    require_valid_settings,
    reset_settings_cache,
)


def test_capabilities_effective_logged(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("MEMORY_ENABLED", "1")
    monkeypatch.setenv("MEMORY_S3_PREFIX", "memory/max/")
    monkeypatch.setenv("YC_BUCKET_NAME", "bucket")
    monkeypatch.setenv("YC_ACCESS_KEY_ID", "id")
    monkeypatch.setenv("YC_SECRET_ACCESS_KEY", "secret")
    with capture_logs() as logs:
        require_valid_settings()
    rows = [item for item in logs if item["event"] == "capabilities_effective"]
    assert len(rows) == 1
    row = rows[0]
    assert "profile" in row
    assert "tools" in row
    assert "prompt_hash" in row
    assert "text_chat" in row
    assert "strict" in row
    assert "provenance" in row
    assert "search_memory" in row["tools"]
    memory_at = [item["event"] for item in logs].index("memory_effective")
    caps_at = [item["event"] for item in logs].index("capabilities_effective")
    assert caps_at == memory_at + 1


def test_require_off_is_capability_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CAPABILITY_VIDEO", "0")
    reset_settings_cache()
    caps = get_settings().capabilities
    with pytest.raises(CapabilityDisabled):
        caps.require("video")


def test_alias_conflict_refuses_start(monkeypatch: pytest.MonkeyPatch) -> None:
    from assistant_core.config.capabilities import collect_alias_conflicts

    monkeypatch.setenv("MEMORY_ENABLED", "1")
    monkeypatch.setenv("MEMORY_S3_PREFIX", "memory/max/")
    monkeypatch.setenv("CAPABILITY_MEMORY_RAG", "0")
    monkeypatch.setenv("CAPABILITY_SAVE_OFFER", "0")
    monkeypatch.setenv("CAPABILITY_MEMORY_FILE_FACTS", "0")
    monkeypatch.setenv("CAPABILITY_MEMORY_RERANK", "0")
    monkeypatch.setenv("CAPABILITY_FILE_RETENTION", "0")
    monkeypatch.setenv("CAPABILITY_ORPHAN_SWEEP", "0")
    monkeypatch.setenv("YC_BUCKET_NAME", "bucket")
    monkeypatch.setenv("YC_ACCESS_KEY_ID", "id")
    monkeypatch.setenv("YC_SECRET_ACCESS_KEY", "secret")
    reset_settings_cache()
    with pytest.raises(SystemExit, match="MEMORY_ENABLED"):
        require_valid_settings()
    caps = get_settings().capabilities
    assert caps.enabled("memory_rag") is False
    assert caps.provenance["memory_rag"] == "explicit"
    conflicts = collect_alias_conflicts(get_settings())
    assert any("MEMORY_ENABLED" in item for item in conflicts)


def test_hidden_preset_stays_addressable(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.storage.assistant_presets import get_preset, visible_presets

    monkeypatch.setenv("CAPABILITY_IMAGE_GEN", "0")
    reset_settings_cache()
    visible_ids = {item.id for item in visible_presets()}
    assert "artist" not in visible_ids
    assert get_preset("artist") is not None


@pytest.mark.parametrize(
    "args",
    [
        ["--profile", "all_on"],
        ["--profile", "text_only"],
        ["--profile", "office"],
        ["--profile", "no_memory"],
        ["--profile", "rag_only"],
        ["--profile", "docs_only"],
        ["--profile", "no_external"],
    ],
)
def test_profile_smoke_exits_zero(args: list[str]) -> None:
    import subprocess
    import sys

    result = subprocess.run(  # noqa: S603
        [sys.executable, "scripts/capability_start_smoke.py", *args],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "name",
    [
        "rag_without_s3",
        "save_offer_without_rag",
        "albums_without_vision",
        "search_without_key",
    ],
)
def test_negative_smoke_exits_nonzero(name: str) -> None:
    import subprocess
    import sys

    result = subprocess.run(  # noqa: S603
        [sys.executable, "scripts/capability_start_smoke.py", "--negative", name],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
