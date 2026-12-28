"""Compare prod schema-only dumps with a freshly migrated disposable database."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "wave2b_schema"


def normalize(sql: str) -> list[str]:
    lines: list[str] = []
    for raw in sql.splitlines():
        line = raw.strip()
        if not line or line.startswith("--") or line.startswith("\\"):
            continue
        if line.startswith("SET ") or line.startswith("SELECT pg_catalog.set_config"):
            continue
        line = re.sub(r"\s+", " ", line)
        lines.append(line)
    return lines


def main() -> None:
    fresh = normalize((ROOT / "fresh_migrated_schema.sql").read_text(encoding="utf-8"))
    for name in ("max_prod_schema.sql", "tg_prod_schema.sql", "vk_prod_schema.sql"):
        prod = normalize((ROOT / name).read_text(encoding="utf-8"))
        only_prod = [line for line in prod if line not in fresh]
        only_fresh = [line for line in fresh if line not in prod]
        print(f"==== {name} vs fresh ====")
        print("only_prod", len(only_prod))
        for line in only_prod:
            print("  P", line)
        print("only_fresh", len(only_fresh))
        for line in only_fresh:
            print("  F", line)


if __name__ == "__main__":
    main()
