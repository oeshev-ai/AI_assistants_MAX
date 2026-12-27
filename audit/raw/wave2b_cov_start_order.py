"""Compare coverage start-before-import vs start-after-import."""

from __future__ import annotations

from pathlib import Path

import coverage
import pytest

ROOT = Path(__file__).resolve().parents[2]
TARGET = str((ROOT / "app" / "storage" / "pending_media.py").resolve())
ARGS = [
    "tests/test_pending_media.py::test_redis_key_has_file_id_only",
    "-q",
    "--tb=no",
]


def _missing(cov: coverage.Coverage) -> list[int]:
    analysis = cov.analysis2(TARGET)
    return [line for line in analysis[2] if 379 <= line <= 387]


def start_before() -> None:
    cov = coverage.Coverage(
        data_file=str(ROOT / "audit" / "raw" / ".wave2b_cov_before_import"),
        source=["app.storage.pending_media"],
    )
    cov.start()
    try:
        pytest.main(ARGS)
    finally:
        cov.stop()
        cov.save()
    print("start_before_missing_379_387", _missing(cov))


def start_after() -> None:
    import app.storage.pending_media  # noqa: F401

    cov = coverage.Coverage(
        data_file=str(ROOT / "audit" / "raw" / ".wave2b_cov_after_import"),
        source=["app.storage.pending_media"],
    )
    cov.start()
    try:
        pytest.main(ARGS)
    finally:
        cov.stop()
        cov.save()
    print("start_after_missing_379_387", _missing(cov))


if __name__ == "__main__":
    start_before()
    start_after()
