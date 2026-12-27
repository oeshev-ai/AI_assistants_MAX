import hashlib
import subprocess
from collections import defaultdict
from pathlib import Path

REPOS = {
    "tg": Path(r"C:\Users\Олег\audit-workspace\tg"),
    "max": Path(r"C:\Users\Олег\audit-workspace\max"),
    "vk": Path(r"C:\Users\Олег\audit-workspace\vk"),
}


def tests(repo: Path) -> dict[str, str]:
    listing = subprocess.check_output(
        ["git", "-C", str(repo), "ls-tree", "-r", "HEAD", "tests"],
        text=True,
        encoding="utf-8",
    )
    out = {}
    for line in listing.splitlines():
        meta, path = line.split("\t", 1)
        sha = meta.split()[2]
        if path.endswith(".py"):
            out[path] = sha
    return out


def main() -> None:
    trees = {n: tests(p) for n, p in REPOS.items()}
    all_paths = sorted(set().union(*[set(t) for t in trees.values()]))
    ident = []
    differ = []
    partial = []
    for path in all_paths:
        present = {n: path in trees[n] for n in REPOS}
        if all(present.values()):
            shas = {trees[n][path] for n in REPOS}
            if len(shas) == 1:
                ident.append(path)
            else:
                differ.append(path)
        else:
            partial.append((path, present))
    print(f"identical tests: {len(ident)}")
    for p in ident:
        print("  IDENT", p)
    print(f"differing shared tests: {len(differ)}")
    for p in differ:
        flags = []
        if trees["tg"][p] == trees["max"][p]:
            flags.append("tg=max")
        if trees["max"][p] == trees["vk"][p]:
            flags.append("max=vk")
        if trees["tg"][p] == trees["vk"][p]:
            flags.append("tg=vk")
        print("  DIFF", p, ",".join(flags) or "all-differ")
    print(f"partial tests: {len(partial)}")
    for p, present in partial:
        where = ",".join(n for n, v in present.items() if v)
        print("  PART", p, where)


if __name__ == "__main__":
    main()
