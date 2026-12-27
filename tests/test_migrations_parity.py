"""Packaged assistant-core SQL matches app/memory/migrations byte for byte."""

from __future__ import annotations

from importlib.resources import files
from pathlib import Path


def test_migrations_parity() -> None:
    packaged = files("assistant_core.memory").joinpath("migrations")
    app_dir = Path(__file__).resolve().parents[1] / "app" / "memory" / "migrations"
    packaged_names = sorted(
        entry.name for entry in packaged.iterdir() if entry.name.endswith(".sql")
    )
    app_names = sorted(path.name for path in app_dir.glob("*.sql"))
    assert packaged_names == app_names
    for name in packaged_names:
        left = packaged.joinpath(name).read_bytes()
        right = (app_dir / name).read_bytes()
        assert left == right, name
        assert b"\r" not in left
        assert b"\r" not in right
