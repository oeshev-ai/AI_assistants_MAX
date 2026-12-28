"""Скриптованный asyncpg-двойник для characterization-тестов волны 2b.

Реальной БД нет. Ответы задаются очередями; каждый вызов пишется в ``calls``.
"""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any


class ScriptedConn:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, tuple[object, ...]]] = []
        self._queues: dict[str, deque[Any]] = defaultdict(deque)
        self.closed = False

    def queue(self, method: str, *values: Any) -> None:
        self._queues[method].extend(values)

    def _take(self, method: str, default: Any) -> Any:
        bucket = self._queues[method]
        if not bucket:
            return default
        value = bucket.popleft()
        if isinstance(value, BaseException):
            raise value
        return value

    def acquire(self) -> ScriptedConn:
        return self

    def transaction(self) -> ScriptedConn:
        return self

    async def __aenter__(self) -> ScriptedConn:
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        return False

    async def execute(self, query: str, *args: object) -> str:
        self.calls.append(("execute", query, args))
        return str(self._take("execute", "UPDATE 1"))

    async def fetch(self, query: str, *args: object) -> list[Any]:
        self.calls.append(("fetch", query, args))
        value = self._take("fetch", [])
        return list(value)

    async def fetchrow(self, query: str, *args: object) -> Any:
        self.calls.append(("fetchrow", query, args))
        return self._take("fetchrow", None)

    async def fetchval(self, query: str, *args: object) -> Any:
        self.calls.append(("fetchval", query, args))
        return self._take("fetchval", 0)

    async def close(self) -> None:
        self.closed = True
        self.calls.append(("close", "", ()))
