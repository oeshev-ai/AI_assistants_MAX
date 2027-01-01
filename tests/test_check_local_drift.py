"""Preflight classes: blocking fails the process, informational does not."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "check_local_drift", ROOT / "scripts" / "check_local_drift.py"
)
assert SPEC is not None and SPEC.loader is not None
drift = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(drift)

PIN = "4ba2fbd593a2a40b6660f5394060f0a50271ff72"
HEAD = "f5c79446f44676629def4a49654cdd6d59fac4a6"
IMAGE = "ai-assistans-max:f5c7944"


def _stack(**overrides: object) -> dict:
    row = {
        "label": "MAX",
        "head": HEAD,
        "origin_main": HEAD,
        "branch": "HEAD",
        "pin": PIN,
        "pin_in": PIN,
        "core_pin_env": PIN,
        "image_tag": HEAD[:7],
        "bot_pin": PIN,
        "worker_pin": PIN,
        "compose_default": IMAGE,
        "bot_image": IMAGE,
        "worker_image": IMAGE,
        "schema_version": 7,
        "check_present": True,
        "dirty_paths": [],
        "wave_prefixes": (
            "audit/",
            "scripts/check_local_drift.py",
            "tests/test_check_local_drift.py",
            "docker-compose.yml",
            ".env.example",
        ),
        "collect_error": "",
    }
    row.update(overrides)
    return row


def _obs(*stacks: dict, ambient: str = "") -> dict:
    return {"ambient_app_image": ambient, "stacks": list(stacks) or [_stack()]}


def test_clean_aligned_stand_has_no_blocking() -> None:
    result = drift.evaluate(_obs())
    assert result["blocking"] == []
    assert result["informational"] == []


def test_schema_behind_is_blocking() -> None:
    result = drift.evaluate(_obs(_stack(schema_version=6)))
    assert "MAX:schema_behind" in result["blocking"]


def test_missing_check_is_blocking() -> None:
    result = drift.evaluate(_obs(_stack(check_present=False)))
    assert "MAX:check_missing" in result["blocking"]


def test_pin_mismatch_is_blocking() -> None:
    result = drift.evaluate(
        _obs(_stack(bot_pin="bd80273294bef802abb5359a360d271d92fad317"))
    )
    assert "MAX:bot_pin_ne_lock" in result["blocking"]


def test_image_mismatch_is_blocking() -> None:
    result = drift.evaluate(_obs(_stack(bot_image="ai-assistans-max:8844e07")))
    assert "MAX:bot_image_ne_compose" in result["blocking"]


def test_ambient_app_image_is_blocking() -> None:
    result = drift.evaluate(_obs(ambient=IMAGE))
    assert "ambient_app_image" in result["blocking"]


def test_core_pin_mismatch_is_blocking() -> None:
    result = drift.evaluate(
        _obs(_stack(core_pin_env="bd80273294bef802abb5359a360d271d92fad317"))
    )
    assert "MAX:core_pin_ne_requirements" in result["blocking"]


def test_image_tag_mismatch_is_blocking() -> None:
    result = drift.evaluate(_obs(_stack(image_tag=PIN[:7])))
    assert "MAX:image_tag_ne_app_head" in result["blocking"]


def test_app_head_change_without_pin_change_yields_different_tag() -> None:
    other_head = "8732f65295704d67dc07060ee58663435608450c"
    tag_before = drift.expected_image_tag(HEAD)
    tag_after = drift.expected_image_tag(other_head)
    assert tag_before != tag_after
    assert tag_before != PIN[:7]
    assert drift.image_tag_matches(tag_before, HEAD, PIN)
    assert not drift.image_tag_matches(PIN[:7], HEAD, PIN)
    assert drift.image_tag_matches(f"{HEAD[:7]}-{PIN[:7]}", HEAD, PIN)


def test_head_ahead_on_feature_branch_is_informational() -> None:
    ahead = "8732f65295704d67dc07060ee58663435608450c"
    image = f"ai-assistans-max:{ahead[:7]}"
    result = drift.evaluate(
        _obs(
            _stack(
                head=ahead,
                origin_main=HEAD,
                branch="fix/memory-0007-file-id-kind",
                image_tag=ahead[:7],
                compose_default=image,
                bot_image=image,
                worker_image=image,
            )
        )
    )
    assert result["blocking"] == []
    assert "MAX:head_ne_origin_main" in result["informational"]


def test_dirty_wave_files_are_informational() -> None:
    result = drift.evaluate(
        _obs(
            _stack(
                dirty_paths=[
                    "audit/WAVE3B_PREP_REPORT.md",
                    "scripts/check_local_drift.py",
                    "docker-compose.yml",
                ]
            )
        )
    )
    assert result["blocking"] == []
    assert "MAX:dirty_wave" in result["informational"]
    assert "MAX:dirty_other" not in result["informational"]


def test_blocking_and_informational_together_still_block() -> None:
    result = drift.evaluate(
        _obs(
            _stack(
                schema_version=6,
                head="8732f65295704d67dc07060ee58663435608450c",
                dirty_paths=["audit/WAVE3B_PREP_REPORT.md"],
            )
        )
    )
    assert "MAX:schema_behind" in result["blocking"]
    assert "MAX:head_ne_origin_main" in result["informational"]
    assert "MAX:dirty_wave" in result["informational"]
