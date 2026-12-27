"""AST import graph and leak finder for TG / MAX / VK (does not import the projects)."""

from __future__ import annotations

import ast
import csv
from collections import defaultdict
from pathlib import Path

REPOS = {
    "tg": Path(r"C:\Users\Олег\audit-workspace\tg"),
    "max": Path(r"C:\Users\Олег\audit-workspace\max"),
    "vk": Path(r"C:\Users\Олег\audit-workspace\vk"),
}
OUT = Path(r"D:\AI_assistants_MAX\audit")

PRODUCT_LAYERS = {"llm", "memory", "storage", "infra", "media", "config"}
BOT_UI_MODULES = {
    "app.bot.constants",
    "app.bot.models",
    "app.bot.states",
    "app.bot.middleware",
    "app.bot.ui_chrome",
    "app.bot.nav_screens",
    "app.bot.persona_header",
    "app.bot.selection_notice",
}
TRANSPORT_BOT_MODULES = {
    "app.bot.telegram_format",
    "app.bot.telegram_text",
    "app.bot.max_text",
    "app.bot.vk_text",
}


def module_name(repo: Path, path: Path) -> str:
    rel = path.relative_to(repo).as_posix()
    if rel.endswith("/__init__.py"):
        rel = rel[: -len("/__init__.py")]
    elif rel.endswith(".py"):
        rel = rel[:-3]
    return rel.replace("/", ".")


def classify_layer(mod: str) -> str:
    if mod in {"bot", "worker"}:
        return "orchestration"
    if mod == "app.python_version":
        return "infra"
    if mod.startswith("app.max") or mod.startswith("app.vk"):
        return "transport"
    if mod in TRANSPORT_BOT_MODULES:
        return "transport"
    if mod.startswith("app.llm"):
        return "llm"
    if mod.startswith("app.memory"):
        return "memory"
    if mod.startswith("app.storage"):
        return "storage"
    if mod.startswith("app.media"):
        return "media"
    if mod == "app.infra.settings":
        return "config"
    if mod.startswith("app.infra"):
        return "infra"
    if (
        mod.startswith("app.bot.handlers")
        or mod.startswith("app.bot.screens")
        or mod in BOT_UI_MODULES
    ):
        return "bot-ui"
    if mod.startswith("app.bot") or mod == "app.bot":
        return "orchestration"
    if mod == "app":
        return "infra"
    return "unclear"


def iter_py(repo: Path) -> list[Path]:
    files = []
    for p in [repo / "bot.py", repo / "worker.py"]:
        if p.exists():
            files.append(p)
    app = repo / "app"
    if app.exists():
        files.extend(sorted(app.rglob("*.py")))
    return files


def resolve_from(current: str, module: str, level: int) -> str:
    parts = current.split(".")
    base = parts[:-1]
    if level > 1:
        cut = level - 1
        base = base[:-cut] if cut <= len(base) else []
    if module:
        return ".".join([*base, module]) if base else module
    return ".".join(base)


def internal_target(name: str, known: set[str]) -> str | None:
    if name in known:
        return name
    parts = name.split(".")
    for i in range(len(parts), 0, -1):
        cand = ".".join(parts[:i])
        if cand in known:
            return cand
    return None


def is_platform_transport(name: str) -> bool:
    return (
        name == "aiogram"
        or name.startswith("aiogram.")
        or name == "app.max"
        or name.startswith("app.max.")
        or name == "app.vk"
        or name.startswith("app.vk.")
    )


def is_app_bot(name: str) -> bool:
    return name == "app.bot" or name.startswith("app.bot.")


def scc_cycles(graph: dict[str, set[str]]) -> list[list[str]]:
    index = 0
    stack: list[str] = []
    onstack: set[str] = set()
    indices: dict[str, int] = {}
    low: dict[str, int] = {}
    cycles: list[list[str]] = []

    def strongconnect(v: str) -> None:
        nonlocal index
        indices[v] = index
        low[v] = index
        index += 1
        stack.append(v)
        onstack.add(v)
        for w in graph.get(v, ()):
            if w not in indices:
                strongconnect(w)
                low[v] = min(low[v], low[w])
            elif w in onstack:
                low[v] = min(low[v], indices[w])
        if low[v] == indices[v]:
            comp = []
            while True:
                w = stack.pop()
                onstack.remove(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) > 1 or (comp and comp[0] in graph.get(comp[0], ())):
                cycles.append(sorted(comp))

    for v in sorted(graph):
        if v not in indices:
            strongconnect(v)
    return cycles


def analyze_repo(name: str, repo: Path) -> dict:
    files = iter_py(repo)
    modules = {module_name(repo, p): p for p in files}
    known = set(modules)
    graph: dict[str, set[str]] = {m: set() for m in known}
    rows: list[dict] = []

    for mod, path in modules.items():
        src = path.read_text(encoding="utf-8")
        rel = path.relative_to(repo).as_posix()
        layer_from = classify_layer(mod)
        try:
            tree = ast.parse(src, filename=str(path))
        except SyntaxError as exc:
            rows.append(
                {
                    "repo": name,
                    "file": rel,
                    "line": exc.lineno or 0,
                    "imported_module": f"SYNTAX_ERROR:{exc.msg}",
                    "layer_from": layer_from,
                    "layer_to": "unclear",
                    "verdict": "unclear",
                }
            )
            continue

        imports: list[tuple[int, str]] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append((node.lineno, alias.name))
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    resolved = resolve_from(mod, node.module or "", node.level)
                    imports.append((node.lineno, resolved))
                elif node.module:
                    imports.append((node.lineno, node.module))

        for lineno, raw in imports:
            internal = None
            layer_to = "external"
            if is_platform_transport(raw):
                layer_to = "transport"
            elif raw == "app" or raw.startswith("app."):
                internal = internal_target(raw, known)
                if internal:
                    layer_to = classify_layer(internal)
                    graph[mod].add(internal)
            elif raw in known:
                internal = raw
                layer_to = classify_layer(internal)
                graph[mod].add(internal)

            verdict = "ok"
            if layer_from in PRODUCT_LAYERS and (
                is_platform_transport(raw) or is_app_bot(raw)
            ):
                verdict = "leak-product-to-transport-or-bot"
            elif layer_from == "transport" and is_app_bot(raw):
                verdict = "leak-transport-to-bot-ui"
            elif layer_from == "transport" and layer_to in PRODUCT_LAYERS:
                verdict = "transport-to-product"
            elif layer_from in {"bot-ui", "orchestration"} and is_platform_transport(
                raw
            ):
                verdict = "scenario-to-transport"
            elif layer_from == "transport" and (
                raw.startswith("app.max") or raw.startswith("app.vk")
            ):
                verdict = "transport-internal"

            if verdict != "ok":
                rows.append(
                    {
                        "repo": name,
                        "file": rel,
                        "line": lineno,
                        "imported_module": raw,
                        "layer_from": layer_from,
                        "layer_to": layer_to,
                        "verdict": verdict,
                    }
                )

    cycles = scc_cycles(graph)
    for cyc in cycles:
        rows.append(
            {
                "repo": name,
                "file": ",".join(cyc[:8]) + ("…" if len(cyc) > 8 else ""),
                "line": 0,
                "imported_module": f"CYCLE size={len(cyc)}",
                "layer_from": "mixed",
                "layer_to": "mixed",
                "verdict": "cycle",
            }
        )
    return {"modules": modules, "graph": graph, "rows": rows, "cycles": cycles}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    all_rows: list[dict] = []
    md: list[str] = ["# Import graph and leaks\n"]
    md.append(
        "Граф построен AST-обходом без импорта проектов. "
        "Слои: transport = `app.max`/`app.vk`/`aiogram` + text helpers; "
        "product = llm/memory/storage/infra/media/config; "
        "orchestration/bot-ui = `app.bot`.\n"
    )

    for name, repo in REPOS.items():
        result = analyze_repo(name, repo)
        all_rows.extend(result["rows"])
        counts: dict[str, int] = defaultdict(int)
        leak_files: dict[str, int] = defaultdict(int)
        for row in result["rows"]:
            counts[row["verdict"]] += 1
            if row["verdict"] == "leak-product-to-transport-or-bot":
                leak_files[f"{row['layer_from']}:{row['file']}"] += 1

        md.append(f"## Repo `{name}`\n")
        md.append(f"- modules: {len(result['modules'])}")
        md.append(f"- cycles: {len(result['cycles'])}")
        md.append("- verdict counts:")
        for k, v in sorted(counts.items()):
            md.append(f"  - {k}: {v}")
        md.append("")
        md.append("### Product-layer leaks\n")
        leaks = [
            r
            for r in result["rows"]
            if r["verdict"] == "leak-product-to-transport-or-bot"
        ]
        if not leaks:
            md.append("None.\n")
        else:
            by_file: dict[str, list[dict]] = defaultdict(list)
            for r in leaks:
                by_file[r["file"]].append(r)
            for fpath, items in sorted(by_file.items()):
                imps = ", ".join(
                    f"`{it['imported_module']}`@{it['line']}" for it in items
                )
                md.append(f"- `{fpath}` ({items[0]['layer_from']}): {imps}")
            md.append("")

        md.append("### Transport → bot-ui / orchestration\n")
        t2b = [r for r in result["rows"] if r["verdict"] == "leak-transport-to-bot-ui"]
        if not t2b:
            md.append("None.\n")
        else:
            for r in t2b:
                md.append(
                    f"- `{r['file']}:{r['line']}` imports `{r['imported_module']}`"
                )
            md.append("")

        md.append("### Transport → product (expected, recorded)\n")
        t2p = [r for r in result["rows"] if r["verdict"] == "transport-to-product"]
        md.append(f"{len(t2p)} import sites.\n")
        for r in t2p:
            md.append(f"- `{r['file']}:{r['line']}` → `{r['imported_module']}`")
        md.append("")

        md.append("### Scenario (bot-ui/orchestration) → platform transport\n")
        s2t = [r for r in result["rows"] if r["verdict"] == "scenario-to-transport"]
        md.append(f"{len(s2t)} import sites.\n")
        by_file = defaultdict(list)
        for r in s2t:
            by_file[r["file"]].append(r)
        for fpath, items in sorted(by_file.items()):
            imps = ", ".join(f"`{it['imported_module']}`@{it['line']}" for it in items)
            md.append(f"- `{fpath}`: {imps}")
        md.append("")

        md.append("### Cycles\n")
        if not result["cycles"]:
            md.append("None.\n")
        else:
            for cyc in result["cycles"]:
                preview = ", ".join(cyc[:12])
                extra = f" … +{len(cyc) - 12}" if len(cyc) > 12 else ""
                md.append(f"- size {len(cyc)}: {preview}{extra}")
            md.append("")

        md.append("### Internal adjacency\n")
        md.append("```")
        for mod in sorted(result["graph"]):
            deps = sorted(result["graph"][mod])
            if deps:
                md.append(f"{mod} -> {', '.join(deps)}")
        md.append("```\n")

    csv_path = OUT / "import_leaks.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "repo",
                "file",
                "line",
                "imported_module",
                "layer_from",
                "layer_to",
                "verdict",
            ],
        )
        w.writeheader()
        w.writerows(all_rows)

    (OUT / "import_graph.md").write_text("\n".join(md), encoding="utf-8")
    print(f"wrote {csv_path}")
    print(f"wrote {OUT / 'import_graph.md'}")
    for name in REPOS:
        subset = [r for r in all_rows if r["repo"] == name]
        counts = defaultdict(int)
        for r in subset:
            counts[r["verdict"]] += 1
        print(name, dict(counts))


if __name__ == "__main__":
    main()
