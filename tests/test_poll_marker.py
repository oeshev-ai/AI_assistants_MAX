"""Long poll advances marker only after a successful batch."""

from __future__ import annotations

import asyncio
import importlib
from typing import Any

import pytest

_poll = importlib.import_module("app.bot.main")._poll


class _FakeClient:
    def __init__(self, batches: list[tuple[list[dict[str, Any]], int]]) -> None:
        self._batches = list(batches)
        self.calls: list[int | None] = []
        self._done = asyncio.Event()

    async def get_updates(self, marker: int | None) -> tuple[list[dict[str, Any]], int]:
        self.calls.append(marker)
        if not self._batches:
            self._done.set()
            await asyncio.Event().wait()
            return [], marker or 0
        return self._batches.pop(0)


class _FakeBot:
    def __init__(self, client: _FakeClient) -> None:
        self.client = client


class _FakeDispatcher:
    def __init__(self, *, fail_once: bool = False) -> None:
        self.fail_once = fail_once
        self.feeds = 0

    async def feed(self, _bot: object, _update: dict[str, Any]) -> None:
        self.feeds += 1
        if self.fail_once and self.feeds == 1:
            raise RuntimeError("handler boom")


@pytest.mark.asyncio
async def test_poll_keeps_marker_until_batch_succeeds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _no_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr(asyncio, "sleep", _no_sleep)
    client = _FakeClient(
        [
            ([{"update_type": "message_created"}], 10),
            ([{"update_type": "message_created"}], 10),
            ([{"update_type": "message_created"}], 20),
        ]
    )
    dispatcher = _FakeDispatcher(fail_once=True)
    task = asyncio.create_task(_poll(_FakeBot(client), dispatcher))  # type: ignore[arg-type]
    try:
        await asyncio.wait_for(client._done.wait(), timeout=2)
        assert task.done() is False or task.exception() is None
        assert dispatcher.feeds >= 2
        assert client.calls[0] is None
        assert client.calls[1] is None
        assert client.calls[2] == 10
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
