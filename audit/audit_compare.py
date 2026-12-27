"""Compare app/*.py trees of TG / MAX / VK by git blob SHA (READ-ONLY)."""

from __future__ import annotations

import csv
import hashlib
import subprocess
from collections import defaultdict
from pathlib import Path

REPOS = {
    "tg": Path(r"C:\Users\Олег\audit-workspace\tg"),
    "max": Path(r"C:\Users\Олег\audit-workspace\max"),
    "vk": Path(r"C:\Users\Олег\audit-workspace\vk"),
}
OUT = Path(r"D:\AI_assistants_MAX\audit")


def git(repo: Path, *args: str) -> str:
    r = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return r.stdout


def list_py(repo: Path) -> dict[str, str]:
    """path -> blob sha for app/**/*.py and top-level bot.py/worker.py."""
    out: dict[str, str] = {}
    listing = git(repo, "ls-tree", "-r", "HEAD")
    for line in listing.splitlines():
        meta, path = line.split("\t", 1)
        mode, kind, sha = meta.split()
        if kind != "blob":
            continue
        if path.endswith(".py") and (
            path.startswith("app/") or path in {"bot.py", "worker.py"}
        ):
            out[path.replace("\\", "/")] = sha
    return out


def blob_bytes(repo: Path, sha: str) -> bytes:
    r = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "blob", sha],
        check=True,
        capture_output=True,
    )
    return r.stdout


def loc_of(data: bytes) -> int:
    if not data:
        return 0
    text = data.decode("utf-8", errors="replace")
    return text.count("\n") + (0 if text.endswith("\n") else 1)


def main() -> None:
    trees = {name: list_py(path) for name, path in REPOS.items()}
    all_paths = sorted(set().union(*[set(t) for t in trees.values()]))

    rows = []
    cats = defaultdict(list)
    for path in all_paths:
        present = {name: path in trees[name] for name in REPOS}
        shas = {name: trees[name].get(path) for name in REPOS}
        in_tg, in_max, in_vk = present["tg"], present["max"], present["vk"]
        sha_eq_tg_max = bool(in_tg and in_max and shas["tg"] == shas["max"])
        sha_eq_max_vk = bool(in_max and in_vk and shas["max"] == shas["vk"])
        sha_eq_tg_vk = bool(in_tg and in_vk and shas["tg"] == shas["vk"])
        sha_eq_all = bool(
            in_tg and in_max and in_vk and shas["tg"] == shas["max"] == shas["vk"]
        )

        locs = {}
        sizes = {}
        for name in REPOS:
            if present[name]:
                data = blob_bytes(REPOS[name], shas[name])
                locs[name] = loc_of(data)
                sizes[name] = len(data)
            else:
                locs[name] = ""
                sizes[name] = ""

        if in_tg and in_max and in_vk:
            if sha_eq_all:
                cat = "identical_all"
            elif sha_eq_max_vk and not sha_eq_tg_max:
                cat = "max_vk_same_tg_diff"
            elif sha_eq_tg_max and not sha_eq_max_vk:
                cat = "tg_max_same_vk_diff"
            elif sha_eq_tg_vk and not sha_eq_tg_max:
                cat = "tg_vk_same_max_diff"
            else:
                cat = "all_differ"
        elif in_max and in_vk and not in_tg:
            cat = "max_vk_only" if sha_eq_max_vk else "max_vk_only_differ"
        elif in_tg and not in_max and not in_vk:
            cat = "tg_only"
        elif in_max and not in_tg and not in_vk:
            cat = "max_only"
        elif in_vk and not in_tg and not in_max:
            cat = "vk_only"
        elif in_tg and in_max and not in_vk:
            cat = "tg_max_only"
        elif in_tg and in_vk and not in_max:
            cat = "tg_vk_only"
        else:
            cat = "other"

        cats[cat].append(path)
        loc_vals = [locs[n] for n in REPOS if locs[n] != ""]
        loc_delta = (max(loc_vals) - min(loc_vals)) if loc_vals else 0
        rows.append(
            {
                "path": path,
                "in_tg": int(in_tg),
                "in_max": int(in_max),
                "in_vk": int(in_vk),
                "sha_tg": shas["tg"] or "",
                "sha_max": shas["max"] or "",
                "sha_vk": shas["vk"] or "",
                "sha_equal_tg_max": int(sha_eq_tg_max) if in_tg and in_max else "",
                "sha_equal_max_vk": int(sha_eq_max_vk) if in_max and in_vk else "",
                "sha_equal_all": int(sha_eq_all) if in_tg and in_max and in_vk else "",
                "category": cat,
                "loc_tg": locs["tg"],
                "loc_max": locs["max"],
                "loc_vk": locs["vk"],
                "bytes_tg": sizes["tg"],
                "bytes_max": sizes["max"],
                "bytes_vk": sizes["vk"],
                "loc_delta": loc_delta,
            }
        )

    OUT.mkdir(parents=True, exist_ok=True)
    csv_path = OUT / "raw" / "tree_compare.csv"
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    summary_path = OUT / "raw" / "tree_summary.txt"
    with summary_path.open("w", encoding="utf-8") as f:
        f.write("HEAD commits\n")
        for name, repo in REPOS.items():
            head = git(repo, "log", "-1", "--format=%H %ci %s").strip()
            f.write(f"  {name}: {head}\n")
        f.write("\nFile counts (app/**/*.py + bot.py + worker.py)\n")
        for name in REPOS:
            f.write(f"  {name}: {len(trees[name])}\n")
        f.write("\nCategories\n")
        for cat, paths in sorted(cats.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            f.write(f"  {cat}: {len(paths)}\n")
            for p in paths:
                f.write(f"    {p}\n")

        # Known-facts check: app/*.py only (prompt said app/*.py)
        app_paths = [p for p in all_paths if p.startswith("app/")]
        ident = [
            p
            for p in app_paths
            if p in trees["tg"]
            and p in trees["max"]
            and p in trees["vk"]
            and trees["tg"][p] == trees["max"][p] == trees["vk"][p]
        ]
        maxvk_tgdiff = [
            p
            for p in app_paths
            if p in trees["tg"]
            and p in trees["max"]
            and p in trees["vk"]
            and trees["max"][p] == trees["vk"][p]
            and trees["tg"][p] != trees["max"][p]
        ]
        alldiff = [
            p
            for p in app_paths
            if p in trees["tg"]
            and p in trees["max"]
            and p in trees["vk"]
            and len({trees["tg"][p], trees["max"][p], trees["vk"][p]}) == 3
        ]
        not_everywhere = [
            p
            for p in app_paths
            if not (p in trees["tg"] and p in trees["max"] and p in trees["vk"])
        ]
        f.write("\nKnown-facts check (app/*.py recursive)\n")
        f.write(f"  identical all three: {len(ident)}\n")
        f.write(f"  MAX+VK identical, TG differs: {len(maxvk_tgdiff)}\n")
        f.write(f"  all three differ: {len(alldiff)}\n")
        f.write(f"  not present everywhere: {len(not_everywhere)}\n")
        ident_bytes = 0
        for p in ident:
            ident_bytes += len(blob_bytes(REPOS["max"], trees["max"][p]))
        maxvk_bytes = 0
        for p in maxvk_tgdiff:
            maxvk_bytes += len(blob_bytes(REPOS["max"], trees["max"][p]))
        f.write(f"  identical bytes (MAX blob): {ident_bytes}\n")
        f.write(f"  MAX+VK-same bytes (MAX blob): {maxvk_bytes}\n")

        # pairwise other splits
        tgmax_vkdiff = [
            p
            for p in app_paths
            if p in trees["tg"]
            and p in trees["max"]
            and p in trees["vk"]
            and trees["tg"][p] == trees["max"][p]
            and trees["vk"][p] != trees["tg"][p]
        ]
        tgvk_maxdiff = [
            p
            for p in app_paths
            if p in trees["tg"]
            and p in trees["max"]
            and p in trees["vk"]
            and trees["tg"][p] == trees["vk"][p]
            and trees["max"][p] != trees["tg"][p]
        ]
        two_same = [
            p
            for p in app_paths
            if p in trees["tg"]
            and p in trees["max"]
            and p in trees["vk"]
            and len({trees["tg"][p], trees["max"][p], trees["vk"][p]}) == 2
            and not (
                trees["max"][p] == trees["vk"][p] and trees["tg"][p] != trees["max"][p]
            )
        ]
        f.write(f"  TG+MAX identical, VK differs: {len(tgmax_vkdiff)}\n")
        f.write(f"  TG+VK identical, MAX differs: {len(tgvk_maxdiff)}\n")
        f.write(f"  two-of-three same but not MAX+VK canon: {len(two_same)}\n")
        for p in tgmax_vkdiff + tgvk_maxdiff + two_same:
            f.write(f"    {p}\n")

    print(summary_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    main()
