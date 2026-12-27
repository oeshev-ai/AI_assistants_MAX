"""Install a hashed lock, then the unhashed private assistant-core pin.

pip enters hash-checking mode when any requirement has hashes, and it cannot
hash a git VCS URL. PyPI pins stay hashed; assistant-core is installed from
the SHA already written in the lock.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path


def _split(lock: Path) -> tuple[list[str], list[str]]:
    hashed: list[str] = []
    core: list[str] = []
    skip_hash_warning = False
    for line in lock.read_text(encoding="utf-8").splitlines():
        if line.startswith("# WARNING: pip install will require"):
            skip_hash_warning = True
            continue
        if skip_hash_warning and line.startswith("# Consider using a hashable URL"):
            skip_hash_warning = False
            continue
        skip_hash_warning = False
        if line.startswith("assistant-core @"):
            core.append(line)
            continue
        hashed.append(line)
    if len(core) != 1:
        raise SystemExit(f"{lock} must contain exactly one assistant-core pin")
    return hashed, core


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: install_locked.py requirements.txt", file=sys.stderr)
        return 2
    lock = Path(sys.argv[1])
    hashed, core = _split(lock)
    with tempfile.TemporaryDirectory() as tmp:
        hashed_path = Path(tmp) / "hashed.txt"
        core_path = Path(tmp) / "core.txt"
        hashed_path.write_text("\n".join(hashed) + "\n", encoding="utf-8")
        core_path.write_text(core[0] + "\n", encoding="utf-8")
        subprocess.check_call(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--no-cache-dir",
                "-r",
                str(hashed_path),
            ]
        )
        subprocess.check_call(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--no-cache-dir",
                "--no-deps",
                "-r",
                str(core_path),
            ]
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
