"""Apply core migrations to WAVE2B_PG_DSN and dump schema-only."""

from __future__ import annotations

import asyncio
import os
import subprocess
from pathlib import Path

import asyncpg

from app.memory.migrate import apply_migrations

OUT = Path(__file__).resolve().parent / "wave2b_schema" / "fresh_migrated_schema.sql"


async def migrate() -> None:
    conn = await asyncpg.connect(os.environ["WAVE2B_PG_DSN"])
    try:
        applied = await apply_migrations(conn)
        print("applied", applied)
    finally:
        await conn.close()


def main() -> None:
    asyncio.run(migrate())
    dump = subprocess.run(
        [
            "docker",
            "exec",
            "wave2b-pg",
            "pg_dump",
            "-U",
            "postgres",
            "-d",
            "memory",
            "--schema-only",
            "--no-owner",
            "--no-privileges",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    OUT.write_text(dump.stdout, encoding="utf-8")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
