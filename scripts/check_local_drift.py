"""Refuse local smoke when checkout, pin, compose tag, or containers diverge.

Checks, per canon:
- HEAD == origin/main
- assistant-core SHA in requirements-prod.txt == direct_url in bot and worker
- compose default image tag == running bot/worker image
- APP_IMAGE, if set, equals that compose default

Prints labels and SHAs only. No secrets.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

PIN_RE = re.compile(
    r"assistant-core @ git\+ssh://git@github.com/oeshev-ai/assistant-core.git@([0-9a-f]{40})"
)
IMAGE_RE = re.compile(r"image:\s*\$\{APP_IMAGE:-([^}]+)\}")

STACKS = (
    {
        "label": "MAX",
        "root": Path(r"D:\AI_assistants_MAX"),
        "bot": "ai_assistants_max-bot-1",
        "worker": "ai_assistants_max-worker-1",
    },
    {
        "label": "TG",
        "root": Path(r"C:\Users\Олег\audit-workspace\tg"),
        "bot": "tg-bot-1",
        "worker": "tg-worker-1",
    },
    {
        "label": "VK",
        "root": Path(r"C:\Users\Олег\audit-workspace\vk"),
        "bot": "ai-assistants-vk-bot-1",
        "worker": "ai-assistants-vk-worker-1",
    },
)


def run(args: list[str], cwd: Path | None = None) -> str:
    return subprocess.check_output(
        args,
        cwd=cwd,
        text=True,
        encoding="utf-8",
        errors="replace",
    ).strip()


def compose_default(root: Path) -> str:
    text = (root / "docker-compose.yml").read_text(encoding="utf-8")
    match = IMAGE_RE.search(text)
    if match is None:
        raise RuntimeError(f"{root}: compose default image not found")
    return match.group(1)


def core_pin(root: Path) -> str:
    text = (root / "requirements-prod.txt").read_text(encoding="utf-8")
    match = PIN_RE.search(text)
    if match is None:
        raise RuntimeError(f"{root}: assistant-core pin not found")
    return match.group(1)


def direct_url(container: str) -> str:
    code = (
        "import glob, json;"
        "paths=glob.glob('/opt/venv/lib/python3.11/site-packages/"
        "assistant_core-*.dist-info/direct_url.json');"
        "data=json.load(open(paths[0], encoding='utf-8')) if paths else {};"
        "print((data.get('vcs_info') or {}).get('commit_id') or '')"
    )
    return run(["docker", "exec", "-w", "/app", container, "python", "-c", code])


def main() -> int:
    ambient = os.environ.get("APP_IMAGE", "").strip()
    failed = 0
    if ambient:
        print("APP_IMAGE_set", ambient)
    else:
        print("APP_IMAGE_set", "no")
    for stack in STACKS:
        label = str(stack["label"])
        root = Path(stack["root"])
        head = run(["git", "rev-parse", "HEAD"], cwd=root)
        origin = run(["git", "rev-parse", "origin/main"], cwd=root)
        declared = compose_default(root)
        pin = core_pin(root)
        bot_image = run(
            ["docker", "inspect", "-f", "{{.Config.Image}}", str(stack["bot"])]
        )
        worker_image = run(
            ["docker", "inspect", "-f", "{{.Config.Image}}", str(stack["worker"])]
        )
        bot_pin = direct_url(str(stack["bot"]))
        worker_pin = direct_url(str(stack["worker"]))
        print(f"=== {label} ===")
        print("head", head)
        print("origin_main", origin)
        print("core_pin", pin)
        print("compose_default", declared)
        print("bot_image", bot_image)
        print("worker_image", worker_image)
        print("bot_direct_url", bot_pin)
        print("worker_direct_url", worker_pin)
        checks = {
            "head_eq_origin": head == origin,
            "bot_pin_eq_lock": bot_pin == pin,
            "worker_pin_eq_lock": worker_pin == pin,
            "bot_image_eq_compose": bot_image == declared,
            "worker_image_eq_compose": worker_image == declared,
            "ambient_ok": (not ambient) or ambient == declared,
        }
        for name, ok in checks.items():
            print(name, "ok" if ok else "FAIL")
            if not ok:
                failed += 1
    if failed:
        print("drift", failed)
        return 1
    print("drift", 0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
