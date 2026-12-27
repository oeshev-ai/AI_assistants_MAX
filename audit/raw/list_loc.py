import csv
from pathlib import Path

p = Path(r"D:\AI_assistants_MAX\audit\raw\tree_compare.csv")
rows = list(csv.DictReader(p.open(encoding="utf-8")))
print("=== files with any loc>800 ===")
for r in rows:
    locs = [int(r[k]) for k in ("loc_tg", "loc_max", "loc_vk") if r[k]]
    if locs and max(locs) > 800:
        print(
            f"{r['path']:45} tg={r['loc_tg'] or '-':>5} max={r['loc_max'] or '-':>5} vk={r['loc_vk'] or '-':>5} cat={r['category']}"
        )
print()
for repo, key in (("MAX", "loc_max"), ("TG", "loc_tg"), ("VK", "loc_vk")):
    print(f"=== top 20 {repo} ===")
    subset = [r for r in rows if r[key]]
    subset.sort(key=lambda r: -int(r[key]))
    for r in subset[:20]:
        print(f"{int(r[key]):5} {r['path']}")
    print()
