"""Prove whether pending_media lines after await execute and whether coverage records them.

Uses coverage data.lines(), not analysis2: in coverage 7.18 analysis2 returns
statements/excluded/missing, so treating index 1 as executed is wrong.
Does not modify production sources.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import coverage
import pytest
from fakeredis.aioredis import FakeRedis

ROOT = Path(__file__).resolve().parents[2]
TARGET = (ROOT / "app" / "storage" / "pending_media.py").resolve()
WATCH = {378, 381, 382, 383, 384, 385, 386, 387, 400, 401, 412, 415, 416, 417, 418, 419, 420, 421, 492, 500, 501}


def _config_lines() -> list[str]:
    cov = coverage.Coverage()
    return [
        f"coverage_version {coverage.__version__}",
        f"concurrency {cov.get_option('run:concurrency')}",
        f"branch {cov.get_option('run:branch')}",
        f"source {cov.get_option('run:source')}",
        f"parallel {cov.get_option('run:parallel')}",
        f"data_file {cov.config.data_file}",
        "pytest_cov 7.1.0",
        "pytest_asyncio_mode auto",
        "coveragerc none; pyproject has no [tool.coverage]",
    ]


def _lines(data_file: Path) -> set[int]:
    cov = coverage.Coverage(data_file=str(data_file), source=["app.storage.pending_media"])
    cov.load()
    measured = cov.get_data()
    for filename in measured.measured_files():
        if Path(filename).resolve() == TARGET:
            return set(measured.lines(filename) or [])
    return set()


async def _exercise() -> None:
    from app.storage.pending_media import (
        PendingMedia,
        PendingMediaItem,
        RedisPendingMediaStorage,
    )

    client = FakeRedis(decode_responses=True)
    store = RedisPendingMediaStorage(client, ttl_seconds=30, owns_client=False)
    media = PendingMedia(
        chat_id=7,
        user_id=42,
        assistant_id="asst",
        items=[PendingMediaItem(file_id="file-1", message_id=1, file_size=10)],
        caption="cap",
    )
    await store.put(media)
    loaded = await store.get(7, "asst", 42)
    assert loaded is not None
    assert loaded.items[0].file_id == "file-1"
    missing = await store.get(7, "asst", 99)
    assert missing is None
    other = PendingMedia(
        chat_id=7,
        user_id=42,
        assistant_id="other",
        items=[PendingMediaItem(file_id="file-2", message_id=2, file_size=10)],
    )
    await store.put(other)
    assert await store.clear_user(7, 42) is True
    await store.put(media)
    popped = await store.pop(7, "asst", 42)
    assert popped is not None
    await client.aclose()


def _trace_lines() -> set[int]:
    seen: set[int] = set()

    def tracer(frame, event, arg):  # type: ignore[no-untyped-def]
        filename = frame.f_code.co_filename
        if event == "call":
            if Path(filename).resolve() == TARGET:
                return tracer
            return None
        if event == "line" and Path(filename).resolve() == TARGET:
            seen.add(frame.f_lineno)
        return tracer

    sys.settrace(tracer)
    try:
        asyncio.run(_exercise())
    finally:
        sys.settrace(None)
    return seen


def _coverage_direct() -> set[int]:
    data_file = ROOT / "audit" / "raw" / ".wave2b_sentinel_coverage"
    if data_file.exists():
        data_file.unlink()
    cov = coverage.Coverage(
        data_file=str(data_file),
        source=["app.storage.pending_media"],
        branch=False,
    )
    cov.start()
    try:
        asyncio.run(_exercise())
    finally:
        cov.stop()
        cov.save()
    return _lines(data_file)


def _coverage_pytest_api() -> set[int]:
    data_file = ROOT / "audit" / "raw" / ".wave2b_sentinel_pytest_coverage"
    if data_file.exists():
        data_file.unlink()
    cov = coverage.Coverage(
        data_file=str(data_file),
        source=["app.storage.pending_media"],
        branch=False,
    )
    cov.start()
    try:
        pytest.main(
            [
                "tests/test_pending_media.py::test_redis_key_has_file_id_only",
                "tests/test_pending_media.py::test_redis_pop_is_atomic",
                "tests/test_pending_media_characterization.py::test_redis_roundtrip_clear_bytes_and_errors",
                "-q",
                "--tb=line",
            ]
        )
    finally:
        cov.stop()
        cov.save()
    return _lines(data_file)


def main() -> int:
    report = _config_lines()
    traced = _trace_lines()
    direct = _coverage_direct()
    pytest_api = _coverage_pytest_api()
    rows = [
        f"traced_watch {sorted(traced & WATCH)}",
        f"coverage_direct_lines_watch {sorted(direct & WATCH)}",
        f"coverage_pytest_api_lines_watch {sorted(pytest_api & WATCH)}",
        f"line_382_traced {382 in traced}",
        f"line_381_traced {381 in traced}",
        f"line_383_traced {383 in traced}",
        f"line_385_traced {385 in traced}",
        f"line_382_coverage_direct {382 in direct}",
        f"line_385_coverage_direct {385 in direct}",
        f"line_382_coverage_pytest_api {382 in pytest_api}",
        f"line_385_coverage_pytest_api {385 in pytest_api}",
    ]
    for line in report + rows:
        print(line)
    out = ROOT / "audit" / "raw" / "wave2b_coverage_sentinel.txt"
    out.write_text("\n".join(report + rows) + "\n", encoding="utf-8")
    return 0 if 385 in traced else 1


if __name__ == "__main__":
    raise SystemExit(main())
