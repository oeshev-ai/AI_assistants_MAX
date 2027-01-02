"""Pre-up capability check: the same problem list as process start.

Prints problem labels only. Secret values are not printed.
Reads a compose-parsed environment, not ``docker run --env-file``.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> None:
    from assistant_core.config.capabilities import (
        TG_CAPABILITY_NAMES,
        collect_capability_problems,
        load_capabilities,
    )

    from app.infra.settings import bind_core, get_settings, load_project_dotenv

    load_project_dotenv()
    bind_core()
    settings = get_settings()
    extra = TG_CAPABILITY_NAMES if hasattr(settings, "demo_pass_enabled") else ()
    caps = load_capabilities(settings, extra_names=extra)
    problems = collect_capability_problems(caps, settings)
    bot_arq = (os.environ.get("ARQ_ENABLED") or "").strip()
    worker_arq = (os.environ.get("WORKER_ARQ_ENABLED") or bot_arq).strip()
    if bot_arq != worker_arq:
        problems.append("ARQ_ENABLED bot/worker mismatch")
    profile = caps.profile
    if not problems:
        print("capability_deploy_ok", profile)
        print("problems 0")
        print("arq_parity 1")
        return
    print("capability_deploy_refuse")
    print("problems", len(problems))
    for item in problems:
        print(item)
    raise SystemExit(1)


if __name__ == "__main__":
    main()
