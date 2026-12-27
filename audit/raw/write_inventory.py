"""Write audit/inventory.csv from tree compare + layer rules."""

from __future__ import annotations

import csv
from pathlib import Path

CMP = Path(r"D:\AI_assistants_MAX\audit\raw\tree_compare.csv")
OUT = Path(r"D:\AI_assistants_MAX\audit\inventory.csv")

BOT_UI = {
    "app/bot/constants.py",
    "app/bot/models.py",
    "app/bot/states.py",
    "app/bot/middleware.py",
    "app/bot/ui_chrome.py",
    "app/bot/nav_screens.py",
    "app/bot/persona_header.py",
    "app/bot/selection_notice.py",
}
TRANSPORT_BOT = {
    "app/bot/telegram_format.py",
    "app/bot/telegram_text.py",
    "app/bot/max_text.py",
    "app/bot/vk_text.py",
}
LEAKS = {
    "app/llm/vision.py",
    "app/llm/image_ops.py",
    "app/llm/image_tool.py",
    "app/media/media_tools.py",
    "app/memory/save_offer.py",
}


def layer_of(path: str) -> str:
    if path in {"bot.py", "worker.py"}:
        return "orchestration" if path == "bot.py" else "infra"
    if path.startswith("app/max/") or path.startswith("app/vk/") or path in TRANSPORT_BOT:
        return "transport"
    if path.startswith("app/llm/"):
        return "llm"
    if path.startswith("app/memory/"):
        return "memory"
    if path.startswith("app/storage/"):
        return "storage"
    if path.startswith("app/media/"):
        return "media"
    if path == "app/infra/settings.py":
        return "config"
    if path.startswith("app/infra/") or path == "app/python_version.py":
        return "infra"
    if path.startswith("app/bot/handlers/") or path.startswith("app/bot/screens/") or path in BOT_UI:
        return "bot-ui"
    if path.startswith("app/bot/") or path == "app/bot/__init__.py":
        return "orchestration"
    if path in {"app/__init__.py"}:
        return "infra"
    return "unclear"


def verdict_of(path: str, layer: str, category: str) -> tuple[str, str]:
    if layer == "transport":
        return "adapter", "platform transport"
    if path in LEAKS:
        return "core-with-leak", "product module imports bot/transport types"
    if category == "tg_only" and "demo" in path:
        return "core", "TG demo subsystem; product feature, not transport"
    if layer in {"bot-ui", "orchestration"} or path in {"bot.py"}:
        if category in {"identical_all"}:
            return "core", "identical orchestration helper"
        return "adapter", "scenario/UI still bound to messenger types"
    if path == "app/infra/settings.py":
        return "core-with-leak", "platform token/allowlist/webhook fields live here"
    if path == "app/infra/access.py":
        return "core-with-leak", "allowlist env name is platform-specific"
    if path == "app/infra/metrics.py" and category != "identical_all":
        return "core", "demo metrics only in TG; otherwise shared counters"
    if category == "identical_all":
        return "core", "byte-identical in all three"
    if category == "max_vk_same_tg_diff":
        return "core", "MAX/VK canon; TG lags or still has demo hooks"
    if category == "max_vk_only":
        return "core", "MAX/VK decomposition of a TG god-module"
    if category == "tg_max_same_vk_diff":
        return "core", "VK added platform-specific behaviour on top of TG/MAX"
    if category == "all_differ":
        return "unclear", "diverged in all three; see divergence.csv"
    if category in {"max_only", "vk_only", "max_vk_only_differ"}:
        return "adapter", "platform-specific bot/transport piece"
    return "unclear", category


def main() -> None:
    rows_in = list(csv.DictReader(CMP.open(encoding="utf-8")))
    out_rows = []
    for r in rows_in:
        path = r["path"]
        layer = layer_of(path)
        verdict, note = verdict_of(path, layer, r["category"])
        for repo, loc_k, bytes_k in (
            ("tg", "loc_tg", "bytes_tg"),
            ("max", "loc_max", "bytes_max"),
            ("vk", "loc_vk", "bytes_vk"),
        ):
            if not r[loc_k]:
                continue
            extra = note
            if r["category"] != "identical_all":
                extra = f"{note}; category={r['category']}"
            out_rows.append(
                {
                    "repo": repo,
                    "path": path,
                    "loc": r[loc_k],
                    "bytes": r[bytes_k],
                    "layer": layer,
                    "verdict": verdict,
                    "note": extra,
                }
            )
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["repo", "path", "loc", "bytes", "layer", "verdict", "note"],
        )
        w.writeheader()
        w.writerows(out_rows)
    print(f"wrote {OUT} rows={len(out_rows)}")

    # layer totals
    from collections import defaultdict

    stats = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
    for row in out_rows:
        stats[row["repo"]][row["layer"]][0] += 1
        stats[row["repo"]][row["layer"]][1] += int(row["loc"])
        stats[row["repo"]][row["layer"]][2] += int(row["bytes"])
    for repo in ("tg", "max", "vk"):
        print(f"== {repo} ==")
        total_f = total_l = 0
        for layer, (n, loc, b) in sorted(stats[repo].items()):
            print(f"  {layer:15} files={n:3} loc={loc:6} bytes={b}")
            total_f += n
            total_l += loc
        print(f"  TOTAL files={total_f} loc={total_l}")


if __name__ == "__main__":
    main()
