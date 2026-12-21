"""Пропорции правки: fit_image_size и режим source."""

from __future__ import annotations

import io

import httpx
import pytest
from respx import MockRouter

from app.llm.assist_ai import AssistAIClient
from app.media.media_utils import fit_image_size


def _limits(width: int, height: int) -> None:
    assert width % 16 == 0
    assert height % 16 == 0
    assert max(width, height) <= 3840
    assert max(width / height, height / width) <= 3.0 + 1e-6
    assert 655_360 <= width * height <= 8_294_400


@pytest.mark.parametrize(
    ("width", "height"),
    [(4000, 3000), (1024, 1024), (3000, 1000), (100, 100), (944, 688), (800, 600)],
)
def test_fit_image_size_stays_inside_gpt_limits(width: int, height: int) -> None:
    fitted = fit_image_size(width, height)
    out_w, out_h = (int(part) for part in fitted.split("x"))
    _limits(out_w, out_h)
    source_ratio = min(3.0, max(1 / 3, width / height))
    assert abs((out_w / out_h) - source_ratio) / source_ratio <= 0.02


def test_fit_image_size_near_min_area_does_not_round_back() -> None:
    """944x688 уже кратно 16, но площадь ниже минимума GPT Image."""
    fitted = fit_image_size(944, 688)
    width, height = (int(part) for part in fitted.split("x"))
    assert fitted != "944x688"
    _limits(width, height)


@pytest.mark.asyncio
async def test_source_mode_keeps_three_to_two(
    assist_client: AssistAIClient, respx_mock: MockRouter
) -> None:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (1536, 1024), (20, 40, 60)).save(buffer, format="PNG")
    png = buffer.getvalue()
    route = respx_mock.post("https://api.proxyapi.ru/v1/images/edits").mock(
        return_value=httpx.Response(
            200, json={"data": [{"url": "https://cdn.example/edited.png"}]}
        )
    )
    assist_client.config = assist_client.config.model_copy(
        update={"image_edit_size_mode": "source"}
    )
    await assist_client.edit_images(
        [(png, "base.png", "image/png")],
        "замени фон",
        model="openai/gpt-image-2.6-flare",
    )
    body = route.calls[0].request.content.decode("latin1")
    assert "1536x1024" in body
    assert "1024x1024" not in body


@pytest.mark.asyncio
async def test_fixed_mode_keeps_square(
    assist_client: AssistAIClient, respx_mock: MockRouter
) -> None:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (1536, 1024), (1, 2, 3)).save(buffer, format="PNG")
    route = respx_mock.post("https://api.proxyapi.ru/v1/images/edits").mock(
        return_value=httpx.Response(
            200, json={"data": [{"url": "https://cdn.example/edited.png"}]}
        )
    )
    assist_client.config = assist_client.config.model_copy(
        update={"image_edit_size_mode": "fixed"}
    )
    await assist_client.edit_images(
        [(buffer.getvalue(), "base.png", "image/png")],
        "правка",
        model="openai/gpt-image-2.6-flare",
    )
    body = route.calls[0].request.content.decode("latin1")
    assert "1024x1024" in body


@pytest.mark.asyncio
async def test_unreadable_source_falls_back_to_auto(
    assist_client: AssistAIClient, respx_mock: MockRouter
) -> None:
    import structlog.testing

    route = respx_mock.post("https://api.proxyapi.ru/v1/images/edits").mock(
        return_value=httpx.Response(
            200, json={"data": [{"url": "https://cdn.example/edited.png"}]}
        )
    )
    assist_client.config = assist_client.config.model_copy(
        update={"image_edit_size_mode": "source"}
    )
    with structlog.testing.capture_logs() as logs:
        await assist_client.edit_images(
            [(b"not-an-image", "bad.jpg", "image/jpeg")],
            "правка",
            model="openai/gpt-image-2.6-flare",
        )
    body = route.calls[0].request.content.decode("latin1")
    assert 'name="size"' in body
    assert "\r\nauto\r\n" in body or "\nauto\n" in body
    assert any(item.get("event") == "edit_size_unreadable" for item in logs)


@pytest.mark.asyncio
async def test_flux_profile_size_is_not_sent_on_openai_edit(
    assist_client: AssistAIClient, respx_mock: MockRouter
) -> None:
    from PIL import Image

    from app.bot.photo_flow import _edit_size_for_model

    buffer = io.BytesIO()
    Image.new("RGB", (1536, 1024), (8, 8, 8)).save(buffer, format="PNG")
    route = respx_mock.post("https://api.proxyapi.ru/v1/images/edits").mock(
        return_value=httpx.Response(
            200, json={"data": [{"url": "https://cdn.example/edited.png"}]}
        )
    )
    edit_size = _edit_size_for_model(
        "1K",
        "black-forest-labs/flux-3-image-klein",
        "openai/gpt-image-2.6-flare",
    )
    await assist_client.edit_images(
        [(buffer.getvalue(), "base.png", "image/png")],
        "замени фон",
        model="openai/gpt-image-2.6-flare",
        size=edit_size,
    )
    body = route.calls[0].request.content.decode("latin1")
    assert "1K" not in body
    assert "1536x1024" in body


def test_same_family_helper_still_returns_profile_for_generate_refs() -> None:
    """Generate-with-refs may use persona size; edit path must pass None instead."""
    from app.bot.photo_flow import _edit_size_for_model

    assert (
        _edit_size_for_model(
            "1024x1536",
            "openai/gpt-image-2.6-flare",
            "openai/gpt-image-2.6-flare",
        )
        == "1024x1536"
    )


@pytest.mark.asyncio
async def test_flare_persona_size_must_not_override_source_on_edit(
    assist_client: AssistAIClient, respx_mock: MockRouter
) -> None:
    """Photo edit with Flare persona keeps source 3:2, not persona 1024x1536."""
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (1536, 1024), (8, 8, 8)).save(buffer, format="PNG")
    route = respx_mock.post("https://api.proxyapi.ru/v1/images/edits").mock(
        return_value=httpx.Response(
            200, json={"data": [{"url": "https://cdn.example/edited.png"}]}
        )
    )
    assist_client.config = assist_client.config.model_copy(
        update={"image_edit_size_mode": "source"}
    )
    # Edit path now passes size=None (not persona canvas).
    await assist_client.edit_images(
        [(buffer.getvalue(), "base.png", "image/png")],
        "замени фон",
        model="openai/gpt-image-2.6-flare",
        size=None,
    )
    body = route.calls[0].request.content.decode("latin1")
    assert "1536x1024" in body
    assert "1024x1536" not in body


@pytest.mark.asyncio
async def test_source_below_gpt_min_area_is_upscaled_for_proxyapi(
    assist_client: AssistAIClient, respx_mock: MockRouter
) -> None:
    """ProxyAPI отвергает 944x688: после fit площадь должна пройти минимум."""
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (944, 688), (4, 5, 6)).save(buffer, format="PNG")
    route = respx_mock.post("https://api.proxyapi.ru/v1/images/edits").mock(
        return_value=httpx.Response(
            200, json={"data": [{"url": "https://cdn.example/edited.png"}]}
        )
    )
    assist_client.config = assist_client.config.model_copy(
        update={"image_edit_size_mode": "source"}
    )
    await assist_client.edit_images(
        [(buffer.getvalue(), "base.png", "image/png")],
        "замени фон",
        model="openai/gpt-image-2.6-flare",
    )
    body = route.calls[0].request.content.decode("latin1")
    assert "944x688" not in body
    fitted = fit_image_size(944, 688)
    assert fitted in body
