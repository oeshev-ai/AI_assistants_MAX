"""Collect postgres collation and backup status. Standard library only."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

STALE_AFTER = timedelta(hours=36)
DRILL_STALE_AFTER = timedelta(days=35)


def collation_matches(recorded: str | None, actual: str | None) -> bool:
    return bool(recorded) and bool(actual) and recorded == actual


def parse_collation_row(row: str) -> tuple[str, str]:
    recorded, actual = row.split()
    return recorded, actual


def parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc)


def backup_status(path: Path, now: datetime | None = None) -> dict[str, Any]:
    if not path.is_file():
        return {"present": False, "stale": True, "drill_stale": True}
    text = path.read_text(encoding="utf-8").strip()
    try:
        payload = json.loads(text)
    except ValueError:
        return {
            "present": True,
            "error": "unreadable",
            "stale": True,
            "drill_stale": True,
        }
    if not isinstance(payload, dict):
        return {
            "present": True,
            "error": "unreadable",
            "stale": True,
            "drill_stale": True,
        }
    current = now or datetime.now(timezone.utc)
    raw_success = payload.get("last_success_at")
    last_success = parse_utc(raw_success if isinstance(raw_success, str) else None)
    stale = last_success is None or (current - last_success) > STALE_AFTER
    raw_drill = payload.get("last_offsite_drill_at")
    last_drill = parse_utc(raw_drill if isinstance(raw_drill, str) else None)
    drill_stale = last_drill is None or (current - last_drill) > DRILL_STALE_AFTER
    return {
        "present": True,
        "ok": bool(payload.get("ok")),
        "last_success_at": payload.get("last_success_at"),
        "last_offsite_drill_at": payload.get("last_offsite_drill_at"),
        "stamp": payload.get("stamp"),
        "stale": stale,
        "drill_stale": drill_stale,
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
    backup = backup_status(status_path)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "collation": {
            "database": "memory",
            "datcollversion": recorded,
            "actual": actual,
            "match": match,
        },
        "backup": backup,
    }


def diagnostics_ok(bundle: dict[str, Any]) -> bool:
    backup = bundle.get("backup") or {}
    if not bundle.get("collation", {}).get("match"):
        return False
    if not backup.get("present") or backup.get("error") or not backup.get("ok"):
        return False
    if backup.get("stale") or backup.get("drill_stale"):
        return False
    return True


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
    if bundle["backup"].get("stale"):
        print("backup status stale", file=sys.stderr)
    if bundle["backup"].get("drill_stale"):
        print("offsite drill stale", file=sys.stderr)
    if not diagnostics_ok(bundle):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
