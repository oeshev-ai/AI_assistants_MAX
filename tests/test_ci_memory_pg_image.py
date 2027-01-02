"""CI memory-pg uses the prod Postgres digest, not the Debian 12 tag."""

from __future__ import annotations

from pathlib import Path

DIGEST = "sha256:e6d8e5e37ceb25639628e11ca011b90ff6f2b7beb9c2698b2575f3b0038a4c30"


def test_ci_memory_pg_pins_prod_digest() -> None:
    text = Path(".github/workflows/ci-memory-pg.yml").read_text(encoding="utf-8")
    assert f"pgvector/pgvector@{DIGEST}" in text
    assert "pgvector/pgvector:0.8.7-pg16" not in text
