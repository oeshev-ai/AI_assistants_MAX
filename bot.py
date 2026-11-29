"""Compatibility shim — prefer ``python -m app.bot``.

Implementation lives in ``app.bot.main``.
"""

from __future__ import annotations

import asyncio
import sys

MIN_PYTHON = (3, 11)


def _ensure_supported_python() -> None:
    if sys.version_info < MIN_PYTHON:
        required = ".".join(str(part) for part in MIN_PYTHON)
        running = ".".join(str(part) for part in sys.version_info[:3])
        raise SystemExit(
            f"Unsupported Python {running}. This project requires Python {required}+."
        )


if __name__ == "__main__":
    _ensure_supported_python()
    from app.bot.main import main

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
