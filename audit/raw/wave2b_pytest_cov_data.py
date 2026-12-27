"""Inspect coverage data files left by pytest-cov."""

from __future__ import annotations

from pathlib import Path

from coverage import Coverage

ROOT = Path(__file__).resolve().parents[2]


def dump(label: str, data_file: str | None) -> None:
    cov = Coverage(data_file=data_file) if data_file else Coverage()
    cov.load()
    try:
        analysis = cov.analysis2(str(ROOT / "app" / "storage" / "pending_media.py"))
    except Exception as exc:
        print(label, "error", type(exc).__name__, exc)
        return
    executed = set(analysis[1])
    missing = set(analysis[2])
    print(
        label,
        "exec",
        sorted(x for x in executed if 378 <= x <= 387),
        "miss",
        sorted(x for x in missing if 378 <= x <= 387),
    )


def main() -> None:
    print("files", sorted(p.name for p in ROOT.glob(".coverage*")))
    dump("default", None)
    for path in sorted(ROOT.glob(".coverage*")):
        dump(path.name, str(path))


if __name__ == "__main__":
    main()
