"""Refuse deploy when aliases disagree with the declared profile. No secrets."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> None:
    from assistant_core.config.capabilities import (
        TG_CAPABILITY_NAMES,
        collect_alias_conflicts,
    )

    from app.infra.settings import bind_core, get_settings, load_project_dotenv

    load_project_dotenv()
    bind_core()
    settings = get_settings()
    extra = TG_CAPABILITY_NAMES if hasattr(settings, "demo_pass_enabled") else ()
    conflicts = collect_alias_conflicts(settings, extra_names=extra)
    if not conflicts:
        print("alias_conflicts 0")
        return
    print("alias_conflicts", len(conflicts))
    for item in conflicts:
        print(item)
    raise SystemExit(1)


if __name__ == "__main__":
    main()
