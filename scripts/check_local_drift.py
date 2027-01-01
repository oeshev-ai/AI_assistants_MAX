"""Refuse local smoke only on blocking drift.

Blocking:
- memory schema behind prod version 7, or CHECK memory_facts_file_id_kind missing
- container assistant-core pin != lock
- CORE_PIN in .env != SHA in requirements-prod.in
- IMAGE_TAG in .env != app git short HEAD (or <app7>-<core7>)
- running image != compose default
- ambient APP_IMAGE

Informational:
- HEAD != origin/main, including a feature branch ahead of origin/main
- dirty tree; wave files are listed separately from other paths

Exit != 0 only when a blocking check fails. Prints labels and SHAs only.
No secrets.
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
IMAGE_RE = re.compile(r"image:\s*\$\{APP_IMAGE:-([A-Za-z0-9._-]+:\$\{IMAGE_TAG:\?\})\}")
PIN_IN_RE = PIN_RE
PROD_SCHEMA_VERSION = 7
CHECK_NAME = "memory_facts_file_id_kind"


def expected_image_tag(head: str) -> str:
    """Local IMAGE_TAG follows the application commit, not CORE_PIN."""
    return (head or "")[:7]


def image_tag_matches(image_tag: str, head: str, core_pin: str = "") -> bool:
    """Accept app7 or app7-core7. CORE_PIN stays a requirements check."""
    app7 = expected_image_tag(head)
    if not image_tag or not app7:
        return False
    if image_tag == app7:
        return True
    core7 = (core_pin or "")[:7]
    return bool(core7) and image_tag == f"{app7}-{core7}"


STACKS = (
    {
        "label": "MAX",
        "root": Path(r"D:\AI_assistants_MAX"),
        "bot": "ai_assistants_max-bot-1",
        "worker": "ai_assistants_max-worker-1",
        "postgres": "ai_assistants_max-postgres-1",
        "image_name": "ai-assistans-max",
        "wave_prefixes": (
            "audit/",
            "scripts/check_local_drift.py",
            "tests/test_check_local_drift.py",
            "docker-compose.yml",
            ".env.example",
        ),
    },
    {
        "label": "TG",
        "root": Path(r"C:\Users\Олег\audit-workspace\tg"),
        "bot": "tg-bot-1",
        "worker": "tg-worker-1",
        "postgres": "tg-postgres-1",
        "image_name": "ai-assistans-tg",
        "wave_prefixes": ("docker-compose.yml", ".env.example"),
    },
    {
        "label": "VK",
        "root": Path(r"C:\Users\Олег\audit-workspace\vk"),
        "bot": "ai-assistants-vk-bot-1",
        "worker": "ai-assistants-vk-worker-1",
        "postgres": "ai-assistants-vk-postgres-1",
        "image_name": "ai-assistans-vk",
        "wave_prefixes": ("docker-compose.yml", ".env.example"),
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


def dotenv_values(root: Path) -> dict[str, str]:
    path = root / ".env"
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def compose_default(root: Path, image_name: str) -> str:
    text = (root / "docker-compose.yml").read_text(encoding="utf-8")
    match = IMAGE_RE.search(text)
    if match is None:
        raise RuntimeError(f"{root}: compose default image not found")
    expected = f"{image_name}:${{IMAGE_TAG:?}}"
    if match.group(1) != expected:
        raise RuntimeError(f"{root}: compose default image is not IMAGE_TAG")
    tag = dotenv_values(root).get("IMAGE_TAG", "").strip()
    if not tag:
        raise RuntimeError(f"{root}: IMAGE_TAG missing")
    return f"{image_name}:{tag}"


def core_pin(root: Path) -> str:
    text = (root / "requirements-prod.txt").read_text(encoding="utf-8")
    match = PIN_RE.search(text)
    if match is None:
        raise RuntimeError(f"{root}: assistant-core pin not found")
    return match.group(1)


def core_pin_in(root: Path) -> str:
    text = (root / "requirements-prod.in").read_text(encoding="utf-8")
    match = PIN_IN_RE.search(text)
    if match is None:
        raise RuntimeError(
            f"{root}: assistant-core pin in requirements-prod.in not found"
        )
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


def porcelain_paths(root: Path) -> list[str]:
    raw = subprocess.check_output(
        ["git", "status", "--porcelain"],
        cwd=root,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    paths: list[str] = []
    for line in raw.splitlines():
        if len(line) < 4:
            continue
        path = line[3:]
        if " -> " in path:
            path = path.split(" -> ", 1)[1]
        paths.append(path.replace("\\", "/"))
    return paths


def is_wave_path(path: str, prefixes: tuple[str, ...]) -> bool:
    for prefix in prefixes:
        if path == prefix or path.startswith(prefix):
            return True
    return False


def psql(container: str, sql: str) -> str:
    last_err = ""
    for user in ("postgres", "assistant"):
        proc = subprocess.run(
            [
                "docker",
                "exec",
                container,
                "psql",
                "-U",
                user,
                "-d",
                "memory",
                "-Atc",
                sql,
            ],
            capture_output=True,
            check=False,
        )
        if proc.returncode == 0:
            return proc.stdout.decode("utf-8", errors="replace").strip()
        last_err = proc.stderr.decode("utf-8", errors="replace")[-200:]
    raise RuntimeError(container + " query failed: " + last_err)


def schema_version(container: str) -> int:
    raw = psql(container, "SELECT coalesce(max(version),0) FROM schema_migrations;")
    return int(raw)


def check_present(container: str) -> bool:
    raw = psql(
        container,
        f"SELECT count(*) FROM pg_constraint WHERE conname = '{CHECK_NAME}';",
    )
    return raw == "1"


def evaluate(observation: dict) -> dict[str, list[str]]:
    blocking: list[str] = []
    informational: list[str] = []
    ambient = str(observation.get("ambient_app_image") or "").strip()
    if ambient:
        blocking.append("ambient_app_image")
    for stack in observation["stacks"]:
        label = str(stack["label"])
        if stack.get("collect_error"):
            blocking.append(f"{label}:collect_error")
            continue
        if int(stack["schema_version"]) < PROD_SCHEMA_VERSION:
            blocking.append(f"{label}:schema_behind")
        if not stack["check_present"]:
            blocking.append(f"{label}:check_missing")
        if stack["bot_pin"] != stack["pin"]:
            blocking.append(f"{label}:bot_pin_ne_lock")
        if stack["worker_pin"] != stack["pin"]:
            blocking.append(f"{label}:worker_pin_ne_lock")
        env_pin = str(stack.get("core_pin_env") or "")
        pin_in = str(stack.get("pin_in") or stack["pin"])
        image_tag = str(stack.get("image_tag") or "")
        if not env_pin:
            blocking.append(f"{label}:core_pin_missing")
        elif env_pin != pin_in:
            blocking.append(f"{label}:core_pin_ne_requirements")
        if not image_tag:
            blocking.append(f"{label}:image_tag_missing")
        elif not image_tag_matches(image_tag, str(stack.get("head") or ""), env_pin):
            blocking.append(f"{label}:image_tag_ne_app_head")
        if stack["bot_image"] != stack["compose_default"]:
            blocking.append(f"{label}:bot_image_ne_compose")
        if stack["worker_image"] != stack["compose_default"]:
            blocking.append(f"{label}:worker_image_ne_compose")
        if stack["head"] != stack["origin_main"]:
            informational.append(f"{label}:head_ne_origin_main")
        dirty = list(stack.get("dirty_paths") or [])
        prefixes = tuple(stack.get("wave_prefixes") or ())
        wave = [path for path in dirty if is_wave_path(path, prefixes)]
        other = [path for path in dirty if not is_wave_path(path, prefixes)]
        if wave and not other:
            informational.append(f"{label}:dirty_wave")
        elif other:
            informational.append(f"{label}:dirty_other")
    return {"blocking": blocking, "informational": informational}


def collect_stack(stack: dict) -> dict:
    root = Path(stack["root"])
    collected = {
        "label": stack["label"],
        "wave_prefixes": stack["wave_prefixes"],
        "collect_error": "",
    }
    try:
        env = dotenv_values(root)
        collected["head"] = run(["git", "rev-parse", "HEAD"], cwd=root)
        collected["origin_main"] = run(["git", "rev-parse", "origin/main"], cwd=root)
        collected["branch"] = run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=root
        )
        collected["dirty_paths"] = porcelain_paths(root)
        collected["compose_default"] = compose_default(root, str(stack["image_name"]))
        collected["pin"] = core_pin(root)
        collected["pin_in"] = core_pin_in(root)
        collected["core_pin_env"] = env.get("CORE_PIN", "")
        collected["image_tag"] = env.get("IMAGE_TAG", "")
        collected["bot_image"] = run(
            ["docker", "inspect", "-f", "{{.Config.Image}}", str(stack["bot"])]
        )
        collected["worker_image"] = run(
            ["docker", "inspect", "-f", "{{.Config.Image}}", str(stack["worker"])]
        )
        collected["bot_pin"] = direct_url(str(stack["bot"]))
        collected["worker_pin"] = direct_url(str(stack["worker"]))
        collected["schema_version"] = schema_version(str(stack["postgres"]))
        collected["check_present"] = check_present(str(stack["postgres"]))
    except Exception as exc:
        collected["collect_error"] = type(exc).__name__
        collected.setdefault("head", "")
        collected.setdefault("origin_main", "")
        collected.setdefault("branch", "")
        collected.setdefault("dirty_paths", [])
        collected.setdefault("compose_default", "")
        collected.setdefault("pin", "")
        collected.setdefault("pin_in", "")
        collected.setdefault("core_pin_env", "")
        collected.setdefault("image_tag", "")
        collected.setdefault("bot_image", "")
        collected.setdefault("worker_image", "")
        collected.setdefault("bot_pin", "")
        collected.setdefault("worker_pin", "")
        collected.setdefault("schema_version", 0)
        collected.setdefault("check_present", False)
    return collected


def print_stack(stack: dict) -> None:
    print(f"=== {stack['label']} ===")
    if stack.get("collect_error"):
        print("collect_error", stack["collect_error"])
        return
    print("head", stack["head"])
    print("origin_main", stack["origin_main"])
    print("branch", stack["branch"])
    print("core_pin", stack["pin"])
    print("core_pin_in", stack.get("pin_in", ""))
    print("core_pin_env", stack.get("core_pin_env", ""))
    print("image_tag", stack.get("image_tag", ""))
    print("compose_default", stack["compose_default"])
    print("bot_image", stack["bot_image"])
    print("worker_image", stack["worker_image"])
    print("bot_direct_url", stack["bot_pin"])
    print("worker_direct_url", stack["worker_pin"])
    print("schema_version", stack["schema_version"])
    print("check_present", "yes" if stack["check_present"] else "no")
    dirty = list(stack.get("dirty_paths") or [])
    prefixes = tuple(stack.get("wave_prefixes") or ())
    wave = [path for path in dirty if is_wave_path(path, prefixes)]
    other = [path for path in dirty if not is_wave_path(path, prefixes)]
    print("dirty_wave", ",".join(wave) if wave else "no")
    print("dirty_other", ",".join(other) if other else "no")
    print("head_eq_origin", "ok" if stack["head"] == stack["origin_main"] else "info")
    print(
        "schema_ge_prod",
        "ok" if int(stack["schema_version"]) >= PROD_SCHEMA_VERSION else "FAIL",
    )
    print("check_present_ok", "ok" if stack["check_present"] else "FAIL")
    env_pin = str(stack.get("core_pin_env") or "")
    pin_in = str(stack.get("pin_in") or stack["pin"])
    image_tag = str(stack.get("image_tag") or "")
    print(
        "core_pin_eq_requirements",
        "ok" if env_pin and env_pin == pin_in else "FAIL",
    )
    print(
        "image_tag_eq_core_pin",
        "ok" if env_pin and image_tag == env_pin[:7] else "FAIL",
    )
    print("bot_pin_eq_lock", "ok" if stack["bot_pin"] == stack["pin"] else "FAIL")
    print(
        "worker_pin_eq_lock",
        "ok" if stack["worker_pin"] == stack["pin"] else "FAIL",
    )
    print(
        "bot_image_eq_compose",
        "ok" if stack["bot_image"] == stack["compose_default"] else "FAIL",
    )
    print(
        "worker_image_eq_compose",
        "ok" if stack["worker_image"] == stack["compose_default"] else "FAIL",
    )


def main() -> int:
    ambient = os.environ.get("APP_IMAGE", "").strip()
    print("APP_IMAGE_set", ambient if ambient else "no")
    stacks = [collect_stack(stack) for stack in STACKS]
    observation = {"ambient_app_image": ambient, "stacks": stacks}
    result = evaluate(observation)
    for stack in stacks:
        print_stack(stack)
    print("blocking", len(result["blocking"]))
    for item in result["blocking"]:
        print("blocking_item", item)
    print("informational", len(result["informational"]))
    for item in result["informational"]:
        print("informational_item", item)
    if result["blocking"]:
        print("drift_blocking", len(result["blocking"]))
        return 1
    print("drift_blocking", 0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
