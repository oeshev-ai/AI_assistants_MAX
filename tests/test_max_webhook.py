"""Webhook endpoint: secret, URL rules, 200-then-process."""

from __future__ import annotations

import asyncio

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from app.max.webhook import (
    WEBHOOK_PATH,
    _read_webhook_body,
    secret_is_valid,
    secrets_match,
    setup_webhook_route,
    validate_webhook_url,
)


def test_secret_charset() -> None:
    assert secret_is_valid("abcde")
    assert secret_is_valid("A1_b-c")
    assert not secret_is_valid("ab")
    assert not secret_is_valid("has space")
    assert not secret_is_valid("bad!")


def test_secrets_match_constant_time() -> None:
    assert secrets_match("secret", "secret")
    assert not secrets_match("secret", "Secret")
    assert not secrets_match("short", "longer1")


def test_validate_webhook_url() -> None:
    assert (
        validate_webhook_url("https://assist.example/max/webhook")
        == "https://assist.example/max/webhook"
    )
    with pytest.raises(ValueError):
        validate_webhook_url("http://assist.example/max/webhook")
    with pytest.raises(ValueError):
        validate_webhook_url("https://assist.example:8443/max/webhook")
    with pytest.raises(ValueError):
        validate_webhook_url("https://assist.example/")


@pytest.mark.asyncio
async def test_webhook_rejects_bad_secret_with_404() -> None:
    seen: list[dict[str, object]] = []

    async def on_update(update: dict[str, object]) -> None:
        seen.append(update)

    app = web.Application()
    setup_webhook_route(app, secret="good_secret", on_update=on_update)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        bad = await client.post(
            WEBHOOK_PATH,
            json={"update_type": "bot_started", "chat_id": 1},
            headers={"X-Max-Bot-Api-Secret": "wrong"},
        )
        assert bad.status == 404
        assert seen == []
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_read_webhook_body_rejects_content_length() -> None:
    class _Req:
        content_length = 100
        content = None

    with pytest.raises(web.HTTPRequestEntityTooLarge):
        await _read_webhook_body(_Req(), limit=64)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_webhook_rejects_body_over_cap() -> None:
    seen: list[dict[str, object]] = []

    async def on_update(update: dict[str, object]) -> None:
        seen.append(update)

    app = web.Application(client_max_size=64 * 1024 * 1024)
    setup_webhook_route(
        app, secret="good_secret", on_update=on_update, max_body_bytes=64
    )
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        resp = await client.post(
            WEBHOOK_PATH,
            data=b"x" * 65,
            headers={
                "X-Max-Bot-Api-Secret": "good_secret",
                "Content-Type": "application/json",
            },
        )
        assert resp.status == 413
        assert seen == []
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_webhook_returns_200_before_handler_finishes() -> None:
    started = asyncio.Event()
    release = asyncio.Event()
    seen: list[str] = []

    async def on_update(update: dict[str, object]) -> None:
        started.set()
        await release.wait()
        seen.append(str(update.get("update_type")))

    app = web.Application()
    setup_webhook_route(app, secret="good_secret", on_update=on_update)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        resp = await client.post(
            WEBHOOK_PATH,
            json={"update_type": "message_created", "message": {}},
            headers={"X-Max-Bot-Api-Secret": "good_secret"},
        )
        assert resp.status == 200
        await asyncio.wait_for(started.wait(), timeout=1)
        assert seen == []
        release.set()
        for _ in range(50):
            if seen:
                break
            await asyncio.sleep(0)
        assert seen == ["message_created"]
    finally:
        release.set()
        await client.close()
