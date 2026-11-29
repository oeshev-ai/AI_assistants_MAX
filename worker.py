"""Compatibility shim for ``arq worker.WorkerSettings``."""

import sys

MIN_PYTHON = (3, 11)

if sys.version_info < MIN_PYTHON:
    required = ".".join(str(part) for part in MIN_PYTHON)
    running = ".".join(str(part) for part in sys.version_info[:3])
    raise SystemExit(
        f"Unsupported Python {running}. This project requires Python {required}+."
    )

from app.infra.worker import WorkerSettings

__all__ = ["WorkerSettings"]
