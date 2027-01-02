"""Image-ID and collation preflight: both match and mismatch outcomes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from scripts.check_postgres_preflight import (
    collation_matches,
    compose_image_ref,
    image_ids_match,
)
from scripts.collect_diagnostics import backup_status, parse_collation_row

DIGEST = "sha256:e6d8e5e37ceb25639628e11ca011b90ff6f2b7beb9c2698b2575f3b0038a4c30"


def test_image_ids_match_when_equal() -> None:
    assert image_ids_match(DIGEST, DIGEST) is True


def test_image_ids_mismatch_stops() -> None:
    other = "sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f"
    assert image_ids_match(DIGEST, other) is False
    assert image_ids_match("", DIGEST) is False


def test_collation_match_and_mismatch() -> None:
    assert collation_matches("2.41", "2.41") is True
    assert collation_matches("2.36", "2.41") is False
    assert collation_matches(None, "2.41") is False


def test_compose_image_ref_reads_digest_pin() -> None:
    text = (
        "  postgres:\n"
        f"    image: pgvector/pgvector@{DIGEST}\n"
        "  pg-backup:\n"
        f"    image: pgvector/pgvector@{DIGEST}\n"
    )
    assert compose_image_ref(text) == f"pgvector/pgvector@{DIGEST}"


def test_collect_diagnostics_collation_row_and_backup_status(tmp_path: Path) -> None:
    recorded, actual = parse_collation_row("2.41 2.41")
    assert collation_matches(recorded, actual) is True
    missing = backup_status(tmp_path / "absent.json")
    assert missing == {"present": False, "stale": True, "drill_stale": True}
    status = tmp_path / "status.json"
    status.write_text(
        '{"ok": true, "last_success_at": "2027-01-02T02:15:00Z",'
        ' "last_offsite_drill_at": "2027-01-02T02:20:00Z", "stamp": "x"}\n',
        encoding="utf-8",
    )
    now = datetime(2027, 1, 2, 3, 0, tzinfo=timezone.utc)
    got = backup_status(status, now=now)
    assert got["present"] is True
    assert got["ok"] is True
    assert got["last_success_at"] == "2027-01-02T02:15:00Z"
    assert got["last_offsite_drill_at"] == "2027-01-02T02:20:00Z"
    assert got["stale"] is False
    assert got["drill_stale"] is False
    stale = backup_status(status, now=now + timedelta(hours=37))
    assert stale["stale"] is True
    drill_stale = backup_status(status, now=now + timedelta(days=36))
    assert drill_stale["drill_stale"] is True
