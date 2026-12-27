"""Intersect 46 identical files with platform/bot imports. No project imports."""

from __future__ import annotations

import ast
import csv
from pathlib import Path

ROOT = Path(r"D:\AI_assistants_MAX")
INV = ROOT / "audit" / "inventory.csv"
LEAKS = ROOT / "audit" / "import_leaks.csv"
REPOS = {
    "tg": Path(r"C:\Users\Олег\audit-workspace\tg"),
    "max": Path(r"C:\Users\Олег\audit-workspace\max"),
    "vk": Path(r"C:\Users\Олег\audit-workspace\vk"),
}

PLATFORM_PREFIXES = (
    "aiogram",
    "app.max",
    "app.vk",
    "telegram",
    "vkbottle",
    "maxapi",
)


def identical_paths() -> list[str]:
    paths: list[str] = []
    with INV.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            if row["repo"] == "max" and row["note"] == "byte-identical in all three":
                paths.append(row["path"])
    return paths


def leak_files() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {"tg": set(), "max": set(), "vk": set()}
    with LEAKS.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            f = row["file"]
            if f.startswith("app/") or f.endswith(".py"):
                out[row["repo"]].add(f.replace("\\", "/"))
    return out


def resolve_from(current: str, module: str, level: int) -> str:
    parts = current.split(".")
    base = parts[:-1]
    if level > 1:
        cut = level - 1
        base = base[:-cut] if cut <= len(base) else []
    if module:
        return ".".join([*base, module]) if base else module
    return ".".join(base)


def module_name(path: str) -> str:
    rel = path
    if rel.endswith("/__init__.py"):
        rel = rel[: -len("/__init__.py")]
    elif rel.endswith(".py"):
        rel = rel[:-3]
    return rel.replace("/", ".")


def is_platform(name: str) -> bool:
    return any(name == p or name.startswith(p + ".") for p in PLATFORM_PREFIXES)


def is_app_bot(name: str) -> bool:
    return name == "app.bot" or name.startswith("app.bot.")


def collect_imports(src: str, mod: str) -> list[tuple[int, str, str]]:
    tree = ast.parse(src)
    found: list[tuple[int, str, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append((node.lineno, alias.name, alias.name))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                resolved = resolve_from(mod, node.module or "", node.level)
            else:
                resolved = node.module or ""
            names = ", ".join(a.name for a in node.names)
            found.append((node.lineno, resolved, names))
    return found


def main() -> None:
    paths = identical_paths()
    print("identical_count", len(paths))
    leaks = leak_files()
    print("--- identical files ---")
    for p in paths:
        print(p)

    print("--- csv intersection ---")
    for repo, files in leaks.items():
        hit = [p for p in paths if p in files]
        print(repo, hit or "NONE")

    print("--- platform/bot imports in identical files (max tree) ---")
    max_root = REPOS["max"]
    any_hit = False
    for rel in paths:
        path = max_root / rel
        src = path.read_text(encoding="utf-8")
        mod = module_name(rel)
        hits = []
        for line, imported, names in collect_imports(src, mod):
            if is_platform(imported) or is_app_bot(imported):
                hits.append((line, imported, names))
        if hits:
            any_hit = True
            print(rel)
            for line, imported, names in hits:
                print(f"  {line}: {imported} [{names}]")
    if not any_hit:
        print("NONE")

    print("--- all imports of identical files that mention bot/platform/vision/constants ---")
    for rel in paths:
        path = max_root / rel
        src = path.read_text(encoding="utf-8")
        mod = module_name(rel)
        for line, imported, names in collect_imports(src, mod):
            blob = imported + " " + names
            if any(
                key in blob
                for key in (
                    "bot",
                    "aiogram",
                    "max.",
                    "vk.",
                    "vision",
                    "constants",
                    "Message",
                    "Bot",
                    "types",
                )
            ):
                print(f"{rel}:{line} {imported} [{names}]")

    print("--- confirm tg/vk same platform/bot imports ---")
    for rel in paths:
        texts = {repo: (root / rel).read_bytes() for repo, root in REPOS.items()}
        if not (texts["tg"] == texts["max"] == texts["vk"]):
            print("NOT_IDENTICAL", rel)


if __name__ == "__main__":
    main()
