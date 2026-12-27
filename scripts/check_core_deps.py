"""Fail if assistant-core runtime dependencies are missing from the app lock."""

from __future__ import annotations

import re
import sys
from importlib.metadata import PackageNotFoundError, requires
from pathlib import Path

LOCKS = ("requirements-prod.txt", "requirements.txt")
NAME = re.compile(r"^([A-Za-z0-9_.-]+)")


def _norm(name: str) -> str:
    return name.strip().casefold().replace("_", "-")


def _lock_names(path: Path) -> set[str]:
    found: set[str] = set()
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("--hash="):
            continue
        body = line.removesuffix("\\").strip()
        if " @ " in body:
            found.add(_norm(body.split(" @ ", 1)[0]))
            continue
        match = NAME.match(body)
        if match:
            found.add(_norm(match.group(1)))
    return found


def _core_runtime_deps() -> list[str]:
    try:
        raw = requires("assistant-core") or []
    except PackageNotFoundError as exc:
        raise SystemExit("assistant-core is not installed") from exc
    names: list[str] = []
    for item in raw:
        if "extra ==" in item:
            continue
        match = NAME.match(item)
        if match:
            names.append(_norm(match.group(1)))
    return names


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    deps = _core_runtime_deps()
    print("assistant-core runtime deps:", ", ".join(deps) or "(none)")
    failed = False
    for lock_name in LOCKS:
        lock = root / lock_name
        names = _lock_names(lock)
        missing = [dep for dep in deps if dep not in names]
        if missing:
            failed = True
            print(f"MISSING in {lock_name}: {', '.join(missing)}", file=sys.stderr)
        else:
            print(f"OK {lock_name} contains core runtime deps")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
