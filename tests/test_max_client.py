"""Клиент MAX: TLS, клавиатура, разбор апдейта, 429 и attachment.not.ready."""

from __future__ import annotations

import httpx
import pytest

from app.max.client import MaxClient, _attachment_token, _decode
from app.max.errors import MaxBadRequest, MaxRetryAfter
from app.max.sslutil import ROOT_SHA256, api_ssl_context, root_ca_path
from app.max.types import (
    Bot,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    callback_from_api,
    keyboard_attachment,
    message_from_api,
)


def test_root_ca_is_loaded_on_top_of_default_trust() -> None:
    assert root_ca_path().is_file()
    context = api_ssl_context()
    der_list = context.get_ca_certs(binary_form=True)
    assert der_list

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes

    pem = root_ca_path().read_bytes()
    cert = x509.load_pem_x509_certificate(pem)
    assert cert.fingerprint(hashes.SHA256()).hex().upper() == ROOT_SHA256
    loaded = {
        x509.load_der_x509_certificate(item)
        .fingerprint(hashes.SHA256())
        .hex()
        .upper()
        for item in der_list
    }
    assert ROOT_SHA256 in loaded


def test_image_upload_token_comes_from_photos_map() -> None:
    token = _attachment_token(
        "image",
        {"url": "https://upload.example/up"},
        {"photos": {"8t/PabcNTw==": {"token": "uploaded_token_123"}}},
    )
    assert token == "uploaded_token_123"


def test_video_upload_token_comes_from_uploads_endpoint() -> None:
    token = _attachment_token(
        "video",
        {"url": "https://upload.example/up", "token": "video_token_789"},
        {},
    )
    assert token == "video_token_789"


def test_keyboard_attachment_uses_callback_payload() -> None:
    markup = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Персоны", callback_data="menu:assistants"),
                InlineKeyboardButton(text="Пусто", callback_data=""),
            ]
        ]
    )
    attachment = keyboard_attachment(markup)
    assert attachment is not None
    buttons = attachment["payload"]["buttons"]
    assert buttons == [
        [{"type": "callback", "text": "Персоны", "payload": "menu:assistants"}]
    ]


def test_message_and_callback_parse_attachments() -> None:
    raw = {
        "sender": {"user_id": 7, "first_name": "Оля", "is_bot": False},
        "recipient": {"chat_id": 9, "chat_type": "dialog"},
        "body": {
            "mid": "mid.1",
            "text": "смотри",
            "attachments": [
                {
                    "type": "image",
                    "payload": {"url": "https://cdn.example/a.jpg", "token": "t"},
                },
                {
                    "type": "image",
                    "payload": {"url": "https://cdn.example/b.jpg", "token": "u"},
                },
            ],
        },
    }
    bot = Bot(client=None)  # type: ignore[arg-type]
    message = message_from_api(raw, bot)
    assert message.message_id == "mid.1"
    assert message.chat.id == 9
    assert message.from_user is not None and message.from_user.id == 7
    assert message.caption == "смотри"
    assert message.photo is not None and len(message.photo) == 2
    assert message.photo[0].file_id == "https://cdn.example/a.jpg"

    query = callback_from_api(
        {
            "callback": {
                "callback_id": "cb",
                "payload": "menu:topics",
                "user": {"user_id": 7, "first_name": "Оля", "is_bot": False},
            },
            "message": raw,
        },
        bot,
    )
    assert query.data == "menu:topics"
    assert query.message is not None and query.message.message_id == "mid.1"


def test_decode_maps_429_and_attachment_not_ready() -> None:
    retry = httpx.Response(429, headers={"Retry-After": "3"}, text="slow")
    exc = None
    try:
        _decode(retry)
    except MaxRetryAfter as caught:
        exc = caught
    assert exc is not None and exc.retry_after == 3

    not_ready = httpx.Response(
        400,
        json={"code": "attachment.not.ready", "message": "not processed"},
    )
    with pytest.raises(MaxBadRequest) as bad:
        _decode(not_ready)
    assert bad.value.code == "attachment.not.ready"


@pytest.mark.asyncio
async def test_send_retries_until_attachment_is_ready(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sends = 0

    async def _no_sleep(_seconds: float) -> None:
        return None

    monkeypatch.setattr("app.max.types.asyncio.sleep", _no_sleep)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal sends
        path = request.url.path
        if path.endswith("/uploads"):
            return httpx.Response(
                200,
                json={"url": "https://upload.example/up", "token": "tok"},
            )
        if request.url.host == "upload.example":
            return httpx.Response(200, json={"token": "ready"})
        sends += 1
        if sends == 1:
            return httpx.Response(
                400,
                json={"code": "attachment.not.ready", "message": "not processed"},
            )
        return httpx.Response(
            200,
            json={
                "message": {
                    "sender": {"user_id": 1, "is_bot": True, "first_name": "bot"},
                    "recipient": {"chat_id": 4, "chat_type": "dialog"},
                    "body": {"mid": "mid.ok", "text": None},
                }
            },
        )

    transport = httpx.MockTransport(handler)
    api = httpx.AsyncClient(
        transport=transport, base_url="https://platform-api2.max.ru"
    )
    plain = httpx.AsyncClient(transport=transport)
    client = MaxClient("token", api=api, plain=plain)
    bot = Bot(client)
    try:
        sent = await bot._send_bytes(
            4,
            kind="image",
            payload=type("P", (), {"data": b"png", "filename": "a.png"})(),
            filename="a.png",
            caption=None,
            reply_markup=None,
        )
    finally:
        await api.aclose()
        await plain.aclose()
    assert sent.message_id == "mid.ok"
    assert sends == 2
