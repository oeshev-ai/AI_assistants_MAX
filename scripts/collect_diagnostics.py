"""Collect postgres collation and backup status. Standard library only."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def collation_matches(recorded: str | None, actual: str | None) -> bool:
    return bool(recorded) and bool(actual) and recorded == actual


def parse_collation_row(row: str) -> tuple[str, str]:
    recorded, actual = row.split()
    return recorded, actual


def backup_status(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"present": False}
    text = path.read_text(encoding="utf-8").strip()
    try:
        payload = json.loads(text)
    except ValueError:
        return {"present": True, "error": "unreadable"}
    if not isinstance(payload, dict):
        return {"present": True, "error": "unreadable"}
    return {
        "present": True,
        "ok": bool(payload.get("ok")),
        "last_success_at": payload.get("last_success_at"),
        "stamp": payload.get("stamp"),
    }


def _run(args: list[str]) -> str:
    proc = subprocess.run(args, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError((proc.stderr or proc.stdout).strip() or "command failed")
    return proc.stdout.strip()


def read_collation(container: str) -> tuple[str, str]:
    sql = (
        "SELECT datcollversion || ' ' || "
        "pg_database_collation_actual_version(oid) "
        "FROM pg_database WHERE datname = current_database();"
    )
    return parse_collation_row(
        _run(
            [
                "docker",
                "exec",
                container,
                "psql",
                "-U",
                "postgres",
                "-d",
                "memory",
                "-Atc",
                sql,
            ]
        )
    )


def collect(container: str, status_path: Path) -> dict[str, Any]:
    recorded, actual = read_collation(container)
    match = collation_matches(recorded, actual)
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "collation": {
            "database": "memory",
            "datcollversion": recorded,
            "actual": actual,
            "match": match,
        },
        "backup": backup_status(status_path),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", required=True)
    parser.add_argument(
        "--status",
        type=Path,
        default=Path("/home/deploy/backups/assistants/status.json"),
    )
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        bundle = collect(args.container, args.status)
    except (RuntimeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    payload = json.dumps(bundle, indent=2, ensure_ascii=False, sort_keys=True)
    if args.out:
        args.out.write_text(payload + "\n", encoding="utf-8")
    else:
        print(payload)
    if not bundle["collation"]["match"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
