"""Идемпотентные SQL-миграции памяти. Воркер их не запускает."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Protocol

_MIGRATIONS = Path(__file__).resolve().parent / "migrations"
_NAME = re.compile(r"^(\d+)_.*\.sql$")


class _MigrationTx(Protocol):
    async def __aenter__(self) -> object: ...

    async def __aexit__(
        self, exc_type: object, exc: object, tb: object
    ) -> bool | None: ...


class MigrationConn(Protocol):
    def transaction(self) -> _MigrationTx: ...

    async def execute(self, query: str, *args: object) -> str: ...

    async def fetch(self, query: str, *args: object) -> list[object]: ...


def migration_statements(sql: str) -> list[str]:
    """asyncpg готовит один оператор. Режем файл по ``;`` в конце строки."""
    statements: list[str] = []
    chunk: list[str] = []
    for line in sql.splitlines():
        if line.strip().startswith("--"):
            continue
        chunk.append(line)
        if line.strip().endswith(";"):
            statement = "\n".join(chunk).strip()
            if statement:
                statements.append(statement)
            chunk = []
    tail = "\n".join(chunk).strip()
    if tail:
        statements.append(tail)
    return statements


def _version(row: object) -> int:
    """Номер из ``row['version']``.

    ``asyncpg.Record`` так читается, но не является ``collections.abc.Mapping``,
    поэтому проверка ``isinstance(..., Mapping)`` на живой базе всегда падала.
    """
    getitem = getattr(row, "__getitem__", None)
    if getitem is None:
        raise TypeError("schema_migrations row")
    try:
        value = getitem("version")
    except (KeyError, IndexError, TypeError) as exc:
        raise TypeError("schema_migrations row") from exc
    return int(value)


def load_migrations(directory: Path | None = None) -> list[tuple[int, str]]:
    root = directory or _MIGRATIONS
    found: list[tuple[int, str]] = []
    for path in sorted(root.glob("*.sql")):
        match = _NAME.match(path.name)
        if match is None:
            continue
        found.append((int(match.group(1)), path.read_text(encoding="utf-8")))
    found.sort(key=lambda item: item[0])
    return found


async def apply_migrations(
    conn: MigrationConn,
    directory: Path | None = None,
) -> list[int]:
    """Применяет новые версии по порядку. Уже записанные пропускает.

    Каждая версия — одна транзакция: SQL и строка в ``schema_migrations``.
    Повторный запуск ничего не меняет.
    """
    await conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
          version int PRIMARY KEY,
          applied_at timestamptz NOT NULL DEFAULT now()
        )
        """
    )
    rows = await conn.fetch("SELECT version FROM schema_migrations")
    applied = {_version(row) for row in rows}
    fresh: list[int] = []
    for version, sql in load_migrations(directory):
        if version in applied:
            continue
        async with conn.transaction():
            for statement in migration_statements(sql):
                await conn.execute(statement)
            await conn.execute(
                "INSERT INTO schema_migrations (version) VALUES ($1)",
                version,
            )
        applied.add(version)
        fresh.append(version)
    return fresh
