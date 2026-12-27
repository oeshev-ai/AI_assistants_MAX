"""Dump short diff stats and first hunks for diverging files."""

from __future__ import annotations

import csv
import subprocess
from pathlib import Path

REPOS = {
    "tg": Path(r"C:\Users\Олег\audit-workspace\tg"),
    "max": Path(r"C:\Users\Олег\audit-workspace\max"),
    "vk": Path(r"C:\Users\Олег\audit-workspace\vk"),
}
CMP = Path(r"D:\AI_assistants_MAX\audit\raw\tree_compare.csv")
OUT = Path(r"D:\AI_assistants_MAX\audit\raw\diffs")
OUT.mkdir(parents=True, exist_ok=True)


def blob(repo: Path, sha: str) -> str:
    r = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "blob", sha],
        check=True,
        capture_output=True,
    )
    return r.stdout.decode("utf-8", errors="replace")


def write_pair(path: str, left_name: str, right_name: str, left: str, right: str) -> None:
    import difflib

    diff = list(
        difflib.unified_diff(
            left.splitlines(),
            right.splitlines(),
            fromfile=f"{left_name}/{path}",
            tofile=f"{right_name}/{path}",
            lineterm="",
            n=2,
        )
    )
    added = sum(1 for line in diff if line.startswith("+") and not line.startswith("+++"))
    removed = sum(1 for line in diff if line.startswith("-") and not line.startswith("---"))
    safe = path.replace("/", "__")
    dest = OUT / f"{left_name}_vs_{right_name}__{safe}.diff"
    dest.write_text("\n".join(diff[:400]), encoding="utf-8")
    return added, removed, len(diff)


def main() -> None:
    rows = list(csv.DictReader(CMP.open(encoding="utf-8")))
    summary = []
    for r in rows:
        cat = r["category"]
        path = r["path"]
        if cat == "identical_all":
            continue
        blobs = {}
        for name in ("tg", "max", "vk"):
            sha = r[f"sha_{name}"]
            if sha:
                blobs[name] = blob(REPOS[name], sha)
        pairs = []
        if "tg" in blobs and "max" in blobs and blobs["tg"] != blobs["max"]:
            pairs.append(("tg", "max"))
        if "max" in blobs and "vk" in blobs and blobs["max"] != blobs["vk"]:
            pairs.append(("max", "vk"))
        if "tg" in blobs and "vk" in blobs and "max" not in blobs:
            pairs.append(("tg", "vk"))
        rec = {"path": path, "category": cat}
        for a, b in pairs:
            added, removed, n = write_pair(path, a, b, blobs[a], blobs[b])
            rec[f"{a}_{b}_plus"] = added
            rec[f"{a}_{b}_minus"] = removed
        summary.append(rec)
        print(path, cat, rec)

    with (OUT / "diff_stats.csv").open("w", encoding="utf-8", newline="") as f:
        keys = sorted({k for rec in summary for k in rec})
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(summary)


if __name__ == "__main__":
    main()
