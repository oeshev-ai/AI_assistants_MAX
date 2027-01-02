"""Normalize saved profiles to prompt_schema=2. Dry-run is required."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", required=True)
    parser.add_argument("--input", type=Path, help="JSON list of profile objects")
    args = parser.parse_args()
    if not args.dry_run:
        raise SystemExit("dry-run is required")

    from app.infra.settings import bind_core
    from app.prompts import strip_known_tails

    bind_core()
    rows: list[dict[str, object]] = []
    if args.input is not None:
        rows = json.loads(args.input.read_text(encoding="utf-8"))
    scanned = 0
    would_strip = 0
    already_v2 = 0
    for row in rows:
        scanned += 1
        schema = row.get("prompt_schema")
        prompt = str(row.get("system_prompt") or "")
        stripped = strip_known_tails(prompt)
        if schema == 2 and stripped == prompt:
            already_v2 += 1
            continue
        if stripped != prompt or schema in (None, 1):
            would_strip += 1
    print(
        json.dumps(
            {
                "dry_run": True,
                "scanned": scanned,
                "already_v2": already_v2,
                "would_change": would_strip,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
