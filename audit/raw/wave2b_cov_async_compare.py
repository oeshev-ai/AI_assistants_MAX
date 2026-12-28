"""Compare coverage data.lines() after await in pending_media vs file_storage."""

from __future__ import annotations

from pathlib import Path

import coverage
import pytest

ROOT = Path(__file__).resolve().parents[2]


def _lines(data_file: Path, target: Path) -> set[int]:
    cov = coverage.Coverage(data_file=str(data_file))
    cov.load()
    measured = cov.get_data()
    for filename in measured.measured_files():
        if Path(filename).resolve() == target.resolve():
            return set(measured.lines(filename) or [])
    return set()


def run(label: str, source: str, test: str, target: Path, watch: set[int]) -> None:
    data_file = ROOT / "audit" / "raw" / f".wave2b_cov_{label}"
    if data_file.exists():
        data_file.unlink()
    cov = coverage.Coverage(data_file=str(data_file), source=[source], branch=False)
    cov.start()
    try:
        pytest.main([test, "-q", "--tb=no"])
    finally:
        cov.stop()
        cov.save()
    hit = _lines(data_file, target)
    print(label, "watch", sorted(hit & watch), "missing", sorted(watch - hit))


if __name__ == "__main__":
    run(
        "pending",
        "app.storage.pending_media",
        "tests/test_pending_media.py::test_redis_key_has_file_id_only",
        ROOT / "app" / "storage" / "pending_media.py",
        {378, 381, 383, 385},
    )
    run(
        "files",
        "app.memory.file_storage",
        "tests/test_memory_files_storage.py::test_files_are_isolated_and_sha_is_per_user",
        ROOT / "app" / "memory" / "file_storage.py",
        {231, 232, 233, 238, 239, 240, 256},
    )
