"""Compare coverage CLI, pytest-cov, and Coverage API on the same Redis get test."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import coverage
import pytest

ROOT = Path(__file__).resolve().parents[2]
TARGET = str((ROOT / "app" / "storage" / "pending_media.py").resolve())
TEST = "tests/test_pending_media.py::test_redis_key_has_file_id_only"


def _watch_missing(cov: coverage.Coverage) -> list[int]:
    missing = set(cov.analysis2(TARGET)[2])
    return sorted(line for line in missing if line in {381, 382, 383, 384, 385, 386, 387})


def api() -> None:
    cov = coverage.Coverage(
        data_file=str(ROOT / "audit" / "raw" / ".wave2b_cov_api"),
        source=["app.storage.pending_media"],
    )
    cov.start()
    try:
        pytest.main([TEST, "-q", "--tb=no"])
    finally:
        cov.stop()
        cov.save()
    print("api_missing", _watch_missing(cov))


def cli_run() -> None:
    data = ROOT / "audit" / "raw" / ".wave2b_cov_cli"
    subprocess.run(
        [sys.executable, "-m", "coverage", "erase", f"--data-file={data}"],
        cwd=ROOT,
        check=False,
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            f"--data-file={data}",
            "--source=app.storage.pending_media",
            "-m",
            "pytest",
            TEST,
            "-q",
            "--tb=no",
        ],
        cwd=ROOT,
        check=False,
    )
    cov = coverage.Coverage(data_file=str(data), source=["app.storage.pending_media"])
    cov.load()
    print("cli_missing", _watch_missing(cov))


def pytest_cov() -> None:
    data = ROOT / "audit" / "raw" / ".wave2b_cov_pytest_cov"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            TEST,
            "-q",
            "--tb=no",
            "--cov=app.storage.pending_media",
            f"--cov-report=json:{data}",
        ],
        cwd=ROOT,
        check=False,
    )
    import json

    payload = json.loads(Path(str(data)).read_text(encoding="utf-8"))
    missing = payload["files"]["app\\storage\\pending_media.py"]["missing_lines"]
    watch = [line for line in missing if line in {381, 382, 383, 384, 385, 386, 387}]
    print("pytest_cov_missing", watch)


if __name__ == "__main__":
    api()
    cli_run()
    pytest_cov()
