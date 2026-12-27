"""Fail if product→platform import edges exceed the frozen wave-1.1 bound."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

BOUND = 6
PRODUCT_ROOTS = ("app/llm", "app/memory", "app/media", "app/infra", "app/storage")
PLATFORM_PREFIXES = (
    "app.bot",
    "app.max",
)


def _is_platform(module: str) -> bool:
    return any(
        module == prefix or module.startswith(prefix + ".")
        for prefix in PLATFORM_PREFIXES
    )


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.append(node.module)
    return found


def leak_edges(root: Path) -> list[tuple[str, int, str]]:
    edges: list[tuple[str, int, str]] = []
    for folder in PRODUCT_ROOTS:
        base = root / folder
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.py")):
            rel = path.relative_to(root).as_posix()
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                names: list[str] = []
                lineno = getattr(node, "lineno", 0)
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                for name in names:
                    if _is_platform(name):
                        edges.append((rel, lineno, name))
    return edges


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    edges = leak_edges(root)
    print(f"product→platform leaks: {len(edges)} (bound {BOUND})")
    for rel, lineno, name in edges:
        print(f"  {rel}:{lineno} -> {name}")
    if len(edges) > BOUND:
        print("BROKEN: leak count exceeded the frozen bound", file=sys.stderr)
        return 1
    if len(edges) < BOUND:
        print(
            "BROKEN: leak count dropped below the frozen bound; update the baseline",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
