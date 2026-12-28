"""Record coverage data.lines() after live asyncpg awaits.

Watch only paths the live tests actually execute, plus an explicit find_sha
probe so a missing line is not confused with an uncalled method.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import asyncpg
import coverage
import pytest

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "audit" / "raw" / ".wave2b_live_pg_coverage"
WATCH = {
    "app/memory/storage.py": {410, 411, 412, 413, 436, 437, 451, 452, 469},
    "app/memory/file_storage.py": {583, 584, 589, 622, 623, 632, 788, 789, 794},
}


def _lines(target: Path) -> set[int]:
    cov = coverage.Coverage(data_file=str(DATA))
    cov.load()
    measured = cov.get_data()
    for filename in measured.measured_files():
        if Path(filename).resolve() == target.resolve():
            return set(measured.lines(filename) or [])
    return set()


async def _find_sha_probe() -> None:
    from app.memory.file_storage import PostgresFileStorage

    pool = await asyncpg.create_pool(os.environ["WAVE2B_PG_DSN"], min_size=1, max_size=2)
    assert pool is not None
    store = PostgresFileStorage(pool, dim=1024)
    try:
        missing = await store.find_sha(8, "abc123")
        assert missing is not None
    finally:
        await pool.close()


def main() -> int:
    if not os.environ.get("WAVE2B_PG_DSN", "").strip():
        raise SystemExit("WAVE2B_PG_DSN is required")
    if DATA.exists():
        DATA.unlink()
    cov = coverage.Coverage(
        data_file=str(DATA),
        source=["app.memory.storage", "app.memory.file_storage"],
        branch=False,
    )
    cov.start()
    try:
        code = pytest.main(["tests/test_memory_pg_live.py", "-q", "--tb=line"])
        asyncio.run(_find_sha_probe())
    finally:
        cov.stop()
        cov.save()
    print("pytest_exit", code)
    rows = [f"pytest_exit {code}"]
    for rel, watch in WATCH.items():
        hit = _lines(ROOT / rel)
        row = f"{rel} watch_hit {sorted(hit & watch)} missing {sorted(watch - hit)}"
        print(row)
        rows.append(row)
    out = ROOT / "audit" / "raw" / "wave2b_live_pg_coverage.txt"
    out.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
