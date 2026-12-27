"""Spot-check mutation for file_storage guards.

Never writes the application working tree. Each run copies HEAD into a
detached ``git worktree``, mutates only that copy, then removes the worktree.
"""

from __future__ import annotations

import ast
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ORIGINAL_SOURCE = ROOT / "app" / "memory" / "file_storage.py"
FUNCS = ("_check_file", "_check_chunk")
TESTS = [
    "tests/test_file_storage_characterization.py",
    "tests/test_memory_files_storage.py",
]
COPY_IF_PRESENT = [
    "tests/test_file_storage_characterization.py",
    "tests/wave2b_pg.py",
]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _function_source(module: str, name: str) -> str:
    tree = ast.parse(module)
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return ast.get_source_segment(module, node) or ""
    raise KeyError(name)


def _mutants(func_src: str) -> list[tuple[str, str]]:
    tree = ast.parse(func_src)
    found: list[tuple[str, str]] = []

    class Collect(ast.NodeVisitor):
        def visit_Compare(self, node: ast.Compare) -> None:
            self.generic_visit(node)
            for index, op in enumerate(node.ops):
                flipped = _flip(op)
                if flipped is None:
                    continue
                clone = ast.parse(func_src)
                target = _nth(clone, ast.Compare, _count_before(tree, node, ast.Compare))
                target.ops[index] = flipped
                found.append(
                    (
                        f"{node.lineno}:cmp:{type(op).__name__}->{type(flipped).__name__}",
                        ast.unparse(clone),
                    )
                )

        def visit_UnaryOp(self, node: ast.UnaryOp) -> None:
            self.generic_visit(node)
            if not isinstance(node.op, ast.Not):
                return
            clone = ast.parse(func_src)
            target = _nth(clone, ast.UnaryOp, _count_before(tree, node, ast.UnaryOp))
            _replace_unary(clone, target)
            found.append((f"{node.lineno}:drop-not", ast.unparse(clone)))

        def visit_BoolOp(self, node: ast.BoolOp) -> None:
            self.generic_visit(node)
            clone = ast.parse(func_src)
            target = _nth(clone, ast.BoolOp, _count_before(tree, node, ast.BoolOp))
            target.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
            found.append((f"{node.lineno}:bool-flip", ast.unparse(clone)))

    Collect().visit(tree)
    return found


def _flip(op: ast.cmpop) -> ast.cmpop | None:
    table: dict[type[ast.cmpop], ast.cmpop] = {
        ast.Lt: ast.LtE(),
        ast.LtE: ast.Lt(),
        ast.In: ast.NotIn(),
        ast.NotIn: ast.In(),
        ast.Eq: ast.NotEq(),
        ast.NotEq: ast.Eq(),
    }
    return table.get(type(op))


def _count_before(tree: ast.AST, target: ast.AST, kind: type[ast.AST]) -> int:
    count = 0
    for node in ast.walk(tree):
        if isinstance(node, kind):
            if node is target:
                return count
            count += 1
    raise LookupError("node")


def _nth(tree: ast.AST, kind: type[ast.AST], index: int) -> ast.AST:
    seen = 0
    for node in ast.walk(tree):
        if isinstance(node, kind):
            if seen == index:
                return node
            seen += 1
    raise LookupError("nth")


def _replace_unary(tree: ast.AST, target: ast.AST) -> None:
    for parent in ast.walk(tree):
        for field, value in ast.iter_fields(parent):
            if value is target:
                setattr(parent, field, target.operand)  # type: ignore[attr-defined]
                return
            if isinstance(value, list):
                for i, item in enumerate(value):
                    if item is target:
                        value[i] = target.operand  # type: ignore[attr-defined]
                        return
    raise LookupError("unary")


def _run(cmd: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)


def _run_tests(worktree: Path) -> bool:
    result = subprocess.run(
        [sys.executable, "-m", "pytest", *TESTS, "-q", "--tb=no"],
        cwd=worktree,
        capture_output=True,
        text=True,
    )
    return result.returncode == 0


def _copy_untracked(worktree: Path) -> None:
    for rel in COPY_IF_PRESENT:
        src = ROOT / rel
        if src.is_file():
            dest = worktree / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)


def main() -> int:
    original_hash = _sha256(ORIGINAL_SOURCE)
    scratch = Path(tempfile.mkdtemp(prefix="wave2b-mut-"))
    worktree = scratch / "wt"
    added = False
    results: list[str] = []
    killed = survived = 0
    try:
        add = _run(
            ["git", "worktree", "add", "--detach", str(worktree), "HEAD"],
            cwd=ROOT,
        )
        if add.returncode != 0:
            sys.stderr.write(add.stderr)
            return 2
        added = True
        _copy_untracked(worktree)
        source = worktree / "app" / "memory" / "file_storage.py"
        if source.resolve() == ORIGINAL_SOURCE.resolve():
            raise RuntimeError("worktree resolved to the application source")
        original = source.read_text(encoding="utf-8")
        index = 0
        for name in FUNCS:
            original_fn = _function_source(original, name)
            for label, mutated_fn in _mutants(original_fn):
                index += 1
                source.write_text(
                    original.replace(original_fn, mutated_fn, 1), encoding="utf-8"
                )
                status = "SURVIVED" if _run_tests(worktree) else "KILLED"
                if status == "KILLED":
                    killed += 1
                else:
                    survived += 1
                line = f"{status} {index} {name} {label}"
                results.append(line)
                print(line, flush=True)
                source.write_text(original, encoding="utf-8")
    finally:
        if added:
            _run(["git", "worktree", "remove", "--force", str(worktree)], cwd=ROOT)
        shutil.rmtree(scratch, ignore_errors=True)
        after_hash = _sha256(ORIGINAL_SOURCE)
        if after_hash != original_hash:
            sys.stderr.write(
                "application file_storage.py changed during mutation; abort\n"
            )
            return 3
    total = killed + survived
    score = 0.0 if total == 0 else 100.0 * killed / total
    summary = f"SCORE {killed}/{total} = {score:.1f}%"
    print(summary)
    print(f"WORKTREE scratch removed; original sha256 {original_hash}")
    out = ROOT / "audit" / "raw" / "wave2b_file_storage_mutation.txt"
    out.write_text(
        "\n".join(results)
        + "\n"
        + summary
        + "\n"
        + f"original_sha256 {original_hash}\n"
        + "mutated_copy worktree only\n",
        encoding="utf-8",
    )
    return 0 if score >= 80.0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
