"""Pre-up capability check: required keys present, alias conflicts, ARQ parity.

Prints key names and conflict labels only. Secret values are not printed.
Reads a compose-parsed environment, not ``docker run --env-file``.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_DATA_KEYS = {
    "all_on": ("TAVILY_API_KEY", "OPENWEATHER_API_KEY", "EXCHANGERATE_API_KEY"),
    "office": ("OPENWEATHER_API_KEY", "EXCHANGERATE_API_KEY"),
    "no_memory": ("TAVILY_API_KEY", "OPENWEATHER_API_KEY", "EXCHANGERATE_API_KEY"),
    "rag_only": ("TAVILY_API_KEY", "OPENWEATHER_API_KEY", "EXCHANGERATE_API_KEY"),
    "docs_only": ("TAVILY_API_KEY", "OPENWEATHER_API_KEY", "EXCHANGERATE_API_KEY"),
    "text_only": ("OPENWEATHER_API_KEY", "EXCHANGERATE_API_KEY"),
    "no_external": (),
}
_S3_KEYS = ("YC_BUCKET_NAME", "YC_ACCESS_KEY_ID", "YC_SECRET_ACCESS_KEY")
_MEMORY_PROFILES = frozenset(
    {"all_on", "office", "rag_only", "docs_only", "no_external"}
)


def _present(name: str) -> bool:
    return bool((os.environ.get(name) or "").strip())


def required_keys(profile: str, memory_on: bool) -> list[str]:
    names = list(_DATA_KEYS.get(profile, ()))
    if memory_on and profile in _MEMORY_PROFILES:
        names.extend(_S3_KEYS)
        if _present("UPLOAD_PUBLIC_BASE_URL") or profile == "all_on":
            names.append("UPLOAD_PUBLIC_BASE_URL")
    return names


def main() -> None:
    from assistant_core.config.capabilities import (
        TG_CAPABILITY_NAMES,
        collect_alias_conflicts,
    )

    from app.infra.settings import bind_core, get_settings, load_project_dotenv

    load_project_dotenv()
    bind_core()
    settings = get_settings()
    profile = (os.environ.get("CAPABILITY_PROFILE") or "all_on").strip() or "all_on"
    memory_on = bool(settings.memory_enabled)
    missing = [name for name in required_keys(profile, memory_on) if not _present(name)]
    extra = TG_CAPABILITY_NAMES if hasattr(settings, "demo_pass_enabled") else ()
    conflicts = collect_alias_conflicts(settings, extra_names=extra)
    bot_arq = (os.environ.get("ARQ_ENABLED") or "").strip()
    worker_arq = (os.environ.get("WORKER_ARQ_ENABLED") or bot_arq).strip()
    problems: list[str] = []
    if missing:
        problems.append("missing_keys " + " ".join(missing))
    if conflicts:
        problems.extend(conflicts)
    if bot_arq != worker_arq:
        problems.append("ARQ_ENABLED bot/worker mismatch")
    if not problems:
        print("capability_deploy_ok", profile)
        print("missing_keys 0")
        print("alias_conflicts 0")
        print("arq_parity 1")
        return
    print("capability_deploy_refuse")
    print("missing_keys", len(missing))
    for name in missing:
        print("missing", name)
    print("alias_conflicts", len(conflicts))
    for item in conflicts:
        print(item)
    if bot_arq != worker_arq:
        print("ARQ_ENABLED bot/worker mismatch")
    raise SystemExit(1)


if __name__ == "__main__":
    main()
