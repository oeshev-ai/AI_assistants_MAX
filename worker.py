"""Compatibility shim for ``arq worker.WorkerSettings``."""

from app.python_version import ensure_supported_python

ensure_supported_python()

from app.infra.worker import WorkerSettings

__all__ = ["WorkerSettings"]
