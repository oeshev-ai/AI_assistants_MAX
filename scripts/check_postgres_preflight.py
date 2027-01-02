"""Preflight: postgres image ID and memory collation. No Config.Image compare."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

DIGEST = "sha256:e6d8e5e37ceb25639628e11ca011b90ff6f2b7beb9c2698b2575f3b0038a4c30"
IMAGE_REF = f"pgvector/pgvector@{DIGEST}"


def image_ids_match(target_id: str, running_id: str) -> bool:
    return bool(target_id) and target_id == running_id


def collation_matches(recorded: str | None, actual: str | None) -> bool:
    return bool(recorded) and bool(actual) and recorded == actual


def compose_image_ref(compose_text: str) -> str:
    for line in compose_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("image: pgvector/pgvector@"):
            return stripped.split(":", 1)[1].strip()
    raise ValueError("compose postgres image is not pinned by digest")


def _run(args: list[str]) -> str:
    proc = subprocess.run(args, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip()
        raise RuntimeError(err or f"command failed: {args[0]}")
    return proc.stdout.strip()


def inspect_image_id(ref: str) -> str:
    return _run(["docker", "image", "inspect", "-f", "{{.Id}}", ref])


def inspect_container_image_id(container: str) -> str:
    return _run(["docker", "inspect", "-f", "{{.Image}}", container])


def read_collation(container: str) -> tuple[str, str]:
    sql = (
        "SELECT datcollversion || ' ' || "
        "pg_database_collation_actual_version(oid) "
        "FROM pg_database WHERE datname = current_database();"
    )
    out = _run(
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
    recorded, actual = out.split()
    return recorded, actual


def preflight(compose_path: Path, container: str) -> None:
    ref = compose_image_ref(compose_path.read_text(encoding="utf-8"))
    if ref != IMAGE_REF:
        raise SystemExit(f"compose postgres ref {ref} != {IMAGE_REF}")
    target_id = inspect_image_id(ref)
    running_id = inspect_container_image_id(container)
    if not image_ids_match(target_id, running_id):
        raise SystemExit(f"postgres image id {running_id} != target {target_id}")
    recorded, actual = read_collation(container)
    if not collation_matches(recorded, actual):
        raise SystemExit(f"collation mismatch recorded={recorded} actual={actual}")
    print(f"image_id={running_id}")
    print(f"collation recorded={recorded} actual={actual}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--compose", type=Path, default=Path("docker-compose.yml"))
    parser.add_argument("--container", required=True)
    args = parser.parse_args(argv)
    try:
        preflight(args.compose, args.container)
    except (RuntimeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
