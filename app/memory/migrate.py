"""Compatibility re-export. Implementation lives in assistant_core."""

from __future__ import annotations

from assistant_core.memory.migrate import *
from assistant_core.memory.migrate import (
    MigrationConn as MigrationConn,
    _DOLLAR_QUOTE as _DOLLAR_QUOTE,
    _MIGRATIONS as _MIGRATIONS,
    _MigrationTx as _MigrationTx,
    _NAME as _NAME,
    _load_from_directory as _load_from_directory,
    _version as _version,
    apply_migrations as apply_migrations,
    load_migrations as load_migrations,
    migration_statements as migration_statements,
)

__all__ = [
    "MigrationConn",
    "_DOLLAR_QUOTE",
    "_MIGRATIONS",
    "_MigrationTx",
    "_NAME",
    "_load_from_directory",
    "_version",
    "apply_migrations",
    "load_migrations",
    "migration_statements",
]
