"""Find platform-specific constants in non-transport layers."""

from __future__ import annotations

import csv
import re
from pathlib import Path

REPOS = {
    "tg": Path(r"C:\Users\Олег\audit-workspace\tg"),
    "max": Path(r"C:\Users\Олег\audit-workspace\max"),
    "vk": Path(r"C:\Users\Олег\audit-workspace\vk"),
}
OUT = Path(r"D:\AI_assistants_MAX\audit\platform_constants.csv")

SKIP_PREFIXES = (
    "app/max/",
    "app/vk/",
)
SKIP_FILES = {
    "app/bot/telegram_text.py",
    "app/bot/telegram_format.py",
    "app/bot/max_text.py",
    "app/bot/vk_text.py",
}

PATTERNS = [
    (re.compile(r"\b4096\b"), "4096", "Telegram/VK edit limit or leftover TG ceiling"),
    (re.compile(r"UTF-16|utf-16|utf_16"), "UTF-16", "Telegram counts UTF-16 code units"),
    (re.compile(r"MarkdownV2|parse_mode"), "MarkdownV2/parse_mode", "Telegram formatting API"),
    (re.compile(r"\bHTML\b"), "HTML", "markup dialect differs by platform"),
    (re.compile(r"callback_data"), "callback_data", "Telegram inline keyboard field"),
    (re.compile(r"TELEGRAM_|telegram_"), "telegram_*", "Telegram identifier in non-transport layer"),
    (re.compile(r"download_telegram_file"), "download_telegram_file", "Telegram download helper name"),
    (re.compile(r"20\s*\*\s*1024\s*\*\s*1024|MAX_IMAGE_SIZE_MB\s*=\s*20|_TELEGRAM_GET_FILE"), "20MB", "Telegram getFile 20MB ceiling"),
    (re.compile(r"50\s*\*\s*1024\s*\*\s*1024|FILE_MAX_MB.*50|MEMORY_FILE_MAX_MB"), "50MB", "file size ceiling, check if platform"),
    (re.compile(r"TEXT_LIMIT\s*=\s*10|20 msg|msg/min"), "rate", "message rate; TG bots often 20/min, code uses 10/min"),
    (re.compile(r"max_album_items|MAX_ALBUM_ITEMS|альбом"), "album", "album size; TG albums are up to 10"),
    (re.compile(r"InlineKeyboardButton|InlineKeyboardMarkup"), "InlineKeyboard*", "Telegram keyboard types reused as facade"),
    (re.compile(r"from_user|message\.chat"), "from_user/chat", "aiogram-shaped message fields"),
]


def is_transport(path: str) -> bool:
    return path.startswith(SKIP_PREFIXES) or path in SKIP_FILES


def main() -> None:
    rows = []
    for repo, root in REPOS.items():
        files = [root / "bot.py", root / "worker.py", *sorted((root / "app").rglob("*.py"))]
        for path in files:
            if not path.exists():
                continue
            rel = path.relative_to(root).as_posix()
            if is_transport(rel):
                continue
            text = path.read_text(encoding="utf-8")
            for i, line in enumerate(text.splitlines(), 1):
                stripped = line.strip()
                if stripped.startswith("#"):
                    # still record comment leftovers of platform limits
                    pass
                for cre, constant, why in PATTERNS:
                    if cre.search(line):
                        proposal = "keep in adapter / inject PlatformLimits"
                        if constant in {"50MB"}:
                            proposal = "verify: likely product limit, not platform"
                        if constant == "album":
                            proposal = "default is 5 in settings; TG API album is 10 — confirm"
                        if constant == "rate":
                            proposal = "TEXT_LIMIT=10/min is product; do not copy TG 20/min blindly"
                        rows.append(
                            {
                                "repo": repo,
                                "file": rel,
                                "line": i,
                                "constant": constant,
                                "why_platform_specific": why,
                                "proposal": proposal,
                                "snippet": stripped[:160],
                            }
                        )
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=[
                "repo",
                "file",
                "line",
                "constant",
                "why_platform_specific",
                "proposal",
                "snippet",
            ],
        )
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {OUT} rows={len(rows)}")
    from collections import Counter

    c = Counter((r["repo"], r["constant"]) for r in rows)
    for k, v in sorted(c.items()):
        print(k, v)


if __name__ == "__main__":
    main()
