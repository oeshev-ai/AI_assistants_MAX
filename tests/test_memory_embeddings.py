"""Контракт эмбеддингов Polza: цена, размерность, без чужой модели."""

from __future__ import annotations

from collections.abc import Callable

import httpx
import pytest
import respx
from prometheus_client import REGISTRY

from app.infra.circuit_breaker import CircuitState, get_breaker
from app.infra.cost_tracker import CostTracker
from app.llm.assist_ai import AssistAIClient, AssistAIError
from app.memory.embeddings import MemoryEmbeddings

_POLZA = "https://polza.ai/api/v1/embeddings"
_PROXY = "https://api.proxyapi.ru/v1/embeddings"
_MODEL = "baai/bge-m3"


def _sample(source: str) -> float:
    value = REGISTRY.get_sample_value(
        "llm_cost_usd_total",
        {
            "kind": "embedding",
            "provider": "polza",
            "model": _MODEL,
            "source": source,
        },
    )
    return value or 0.0


def _embed_metric(result: str) -> float:
    value = REGISTRY.get_sample_value("memory_embed_total", {"result": result})
    return value or 0.0


def _body(
    vectors: list[list[float]], usage: dict[str, object] | None
) -> dict[str, object]:
    data = [
        {"object": "embedding", "index": index, "embedding": vector}
        for index, vector in enumerate(vectors)
    ]
    payload: dict[str, object] = {"object": "list", "data": data, "model": _MODEL}
    if usage is not None:
        payload["usage"] = usage
    return payload


def _client(factory: Callable[..., AssistAIClient]) -> AssistAIClient:
    return factory(
        routes={
            "text": "proxyapi",
            "image": "proxyapi",
            "audio": "proxyapi",
            "video": "proxyapi",
        },
        text_fallback="proxyapi",
        rub_per_usd=304.0,
    )


@pytest.fixture
def _dim4(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEMORY_EMBEDDING_MODEL", _MODEL)
    monkeypatch.setenv("MEMORY_EMBEDDING_DIM", "4")
    monkeypatch.delenv("MEMORY_EMBEDDING_UPSTREAM_ONLY", raising=False)


async def test_polza_contract_reorders_by_index(
    multi_client_factory: Callable[..., AssistAIClient],
    _dim4: None,
) -> None:
    client = _client(multi_client_factory)
    swapped = {
        "data": [
            {"index": 1, "embedding": [0.0, 0.0, 0.0, 2.0]},
            {"index": 0, "embedding": [0.0, 0.0, 0.0, 1.0]},
        ],
        "usage": {"cost_rub": 30.4},
    }
    before = _sample("cost_rub")
    with respx.mock(assert_all_called=False) as router:
        route = router.post(_POLZA).mock(return_value=httpx.Response(200, json=swapped))
        vectors = await MemoryEmbeddings(client).embed(["первый", "второй"], user_id=7)
    assert vectors == ((0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.0, 2.0))
    sent = route.calls[0].request
    body = sent.read().decode()
    assert '"model":"baai/bge-m3"' in body or '"model": "baai/bge-m3"' in body
    assert '"dimensions":4' in body or '"dimensions": 4' in body
    assert "provider" not in body
    assert _sample("cost_rub") == pytest.approx(before + 30.4 / 304.0)


async def test_token_estimate_uses_polza_multiplier(
    multi_client_factory: Callable[..., AssistAIClient],
    _dim4: None,
) -> None:
    client = _client(multi_client_factory)
    usage = {"prompt_tokens": 1000, "total_tokens": 1000}
    expected = CostTracker.estimate_chat_cost(prompt_tokens=1000, completion_tokens=0)
    before = _sample("usage")
    with respx.mock(assert_all_called=False) as router:
        router.post(_POLZA).mock(
            return_value=httpx.Response(200, json=_body([[1.0, 0.0, 0.0, 0.0]], usage))
        )
        await MemoryEmbeddings(client).embed(["текст"])
    assert _sample("usage") == pytest.approx(before + expected * 0.39)


@pytest.mark.parametrize("status", [400, 401, 404])
async def test_client_4xx_does_not_open_polza_breaker(
    multi_client_factory: Callable[..., AssistAIClient],
    _dim4: None,
    status: int,
) -> None:
    """Неверный model id — быстрый 4xx. Порог breaker эмбеддинги не закрывает."""
    client = _client(multi_client_factory)
    breaker = get_breaker("polza")
    attempts = breaker.failure_threshold + 1
    with respx.mock(assert_all_called=False) as router:
        route = router.post(_POLZA).mock(
            return_value=httpx.Response(
                status, json={"error": {"message": "unknown model"}}
            )
        )
        for _ in range(attempts):
            with pytest.raises(AssistAIError) as caught:
                await MemoryEmbeddings(client).embed(["текст"])
            assert caught.value.status_code == status
            assert caught.value.error_code != "CIRCUIT_OPEN"
    assert route.call_count == attempts
    assert breaker.state == CircuitState.CLOSED


async def test_wrong_dimension_is_guard_and_not_written(
    multi_client_factory: Callable[..., AssistAIClient],
    _dim4: None,
) -> None:
    client = _client(multi_client_factory)
    before_error = _embed_metric("error")
    with respx.mock(assert_all_called=False) as router:
        router.post(_POLZA).mock(
            return_value=httpx.Response(
                200,
                json=_body([[1.0, 2.0]], {"cost_rub": 1.0}),
            )
        )
        with pytest.raises(ValueError, match="guard_embedding_dim"):
            await MemoryEmbeddings(client).embed(["текст"])
        assert router.calls.call_count == 1
    assert _embed_metric("error") == before_error + 1


async def test_upstream_pin_and_no_proxy_fallback(
    multi_client_factory: Callable[..., AssistAIClient],
    monkeypatch: pytest.MonkeyPatch,
    _dim4: None,
) -> None:
    monkeypatch.setenv("MEMORY_EMBEDDING_UPSTREAM_ONLY", "BAAI")
    client = _client(multi_client_factory)
    with respx.mock(assert_all_called=False) as router:
        polza = router.post(_POLZA).mock(return_value=httpx.Response(503))
        proxy = router.post(_PROXY).mock(
            return_value=httpx.Response(
                200,
                json=_body([[1.0, 0.0, 0.0, 0.0]], {"cost_rub": 1.0}),
            )
        )
        with pytest.raises(AssistAIError):
            await MemoryEmbeddings(client).embed(["текст"])
    assert polza.call_count == 1
    assert proxy.call_count == 0
    sent = polza.calls[0].request.read().decode()
    assert "BAAI" in sent
    assert _MODEL in sent
    assert '"dimensions":4' in sent or '"dimensions": 4' in sent


async def test_non_finite_vector_is_guard(
    multi_client_factory: Callable[..., AssistAIClient],
    _dim4: None,
) -> None:
    client = _client(multi_client_factory)
    raw = b'{"data":[{"index":0,"embedding":[1.0,0.0,0.0,NaN]}],"model":"baai/bge-m3"}'
    with respx.mock(assert_all_called=False) as router:
        router.post(_POLZA).mock(
            return_value=httpx.Response(
                200,
                content=raw,
                headers={"content-type": "application/json"},
            )
        )
        with pytest.raises(ValueError, match="guard_embedding_value"):
            await MemoryEmbeddings(client).embed(["текст"])


async def test_embed_post_keeps_client_timeout(
    multi_client_factory: Callable[..., AssistAIClient],
    _dim4: None,
) -> None:
    """Эмбеддинги не передают timeout=None в httpx — иначе чат может зависнуть."""
    client = _client(multi_client_factory)
    provider = client.get_provider("polza")
    http = client._client_for(provider)
    seen: list[object] = []
    original = http.post

    async def wrapped(url: str, **kwargs: object) -> httpx.Response:
        seen.append(kwargs.get("timeout", "CLIENT_DEFAULT"))
        return await original(url, **kwargs)

    http.post = wrapped  # type: ignore[method-assign]
    with respx.mock(assert_all_called=False) as router:
        router.post(_POLZA).mock(
            return_value=httpx.Response(
                200,
                json=_body([[1.0, 0.0, 0.0, 0.0]], {"prompt_tokens": 3}),
            )
        )
        await MemoryEmbeddings(client).embed(["текст"], user_id=1)
    assert seen == ["CLIENT_DEFAULT"]
