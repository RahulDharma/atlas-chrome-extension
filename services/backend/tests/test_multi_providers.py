import asyncio
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.providers.base import AtlasError, GenerateTextInput, ProviderMetadata
from app.providers.groq import GroqProvider
from app.providers.nvidia import NvidiaProvider
from app.providers.openrouter import OpenRouterProvider
from app.providers.registry import ProviderRegistry


def _mock_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_nvidia_provider_success_and_model_override() -> None:
    captured_models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        assert request.headers["Authorization"] == "Bearer nvapi-test-key"
        import json

        body = json.loads(request.content.decode("utf-8"))
        captured_models.append(body["model"])
        return httpx.Response(
            200,
            json={
                "model": body["model"],
                "choices": [{"message": {"content": "  NVIDIA NIM reply  "}}],
            },
        )

    client = _mock_client(handler)
    provider = NvidiaProvider(
        api_key="nvapi-test-key",
        default_model="meta/llama-3.1-8b-instruct",
        client=client,
    )

    res = asyncio.run(
        provider.generate_text(
            GenerateTextInput(message="Hello", model="mistralai/mixtral-8x7b-instruct-v0.1")
        )
    )
    asyncio.run(client.aclose())

    assert res.provider == "nvidia"
    assert res.model == "mistralai/mixtral-8x7b-instruct-v0.1"
    assert res.response == "NVIDIA NIM reply"
    assert captured_models == ["mistralai/mixtral-8x7b-instruct-v0.1"]


def test_openrouter_records_underlying_model_separately_from_gateway() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "model": "anthropic/claude-3.5-sonnet",
                "choices": [{"message": {"content": "Routed via OpenRouter"}}],
            },
        )

    client = _mock_client(handler)
    provider = OpenRouterProvider(
        api_key="or-test-key",
        default_model="openrouter/auto",
        client=client,
    )

    res = asyncio.run(provider.generate_text(GenerateTextInput(message="Explain routing")))
    asyncio.run(client.aclose())

    assert res.provider == "openrouter"
    assert res.model == "anthropic/claude-3.5-sonnet"
    assert res.response == "Routed via OpenRouter"


def test_groq_requires_model_when_none_configured() -> None:
    client = _mock_client(lambda _req: httpx.Response(200, json={}))
    provider = GroqProvider(api_key="gsk-test-key", default_model="", client=client)

    with pytest.raises(AtlasError) as exc_info:
        asyncio.run(provider.generate_text(GenerateTextInput(message="Hi")))
    asyncio.run(client.aclose())

    assert exc_info.value.status_code == 400
    assert exc_info.value.code == "MODEL_NOT_CONFIGURED"


def test_missing_api_keys_raise_provider_not_configured() -> None:
    for factory in (
        lambda: NvidiaProvider(api_key=None),
        lambda: OpenRouterProvider(api_key=""),
        lambda: GroqProvider(api_key="   "),
    ):
        with pytest.raises(AtlasError) as exc_info:
            factory()
        assert exc_info.value.status_code == 503
        assert exc_info.value.code == "PROVIDER_NOT_CONFIGURED"


@pytest.mark.parametrize(
    ("status_code", "expected_code", "expected_http"),
    [
        (401, "PROVIDER_AUTH_ERROR", 401),
        (403, "PROVIDER_AUTH_ERROR", 401),
        (404, "PROVIDER_INVALID_MODEL", 400),
        (429, "PROVIDER_RATE_LIMITED", 429),
        (503, "PROVIDER_SERVER_ERROR", 502),
    ],
)
def test_http_error_normalization(
    status_code: int,
    expected_code: str,
    expected_http: int,
) -> None:
    client = _mock_client(
        lambda _req: httpx.Response(status_code, json={"error": {"message": "secret upstream detail"}})
    )
    provider = NvidiaProvider(
        api_key="nvapi-test",
        default_model="meta/llama-3.1-8b-instruct",
        client=client,
    )

    with pytest.raises(AtlasError) as exc_info:
        asyncio.run(provider.generate_text(GenerateTextInput(message="Hi")))
    asyncio.run(client.aclose())

    assert exc_info.value.status_code == expected_http
    assert exc_info.value.code == expected_code
    assert "secret upstream detail" not in exc_info.value.message


def test_timeout_network_and_invalid_response_handling() -> None:
    def timeout_handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=req)

    c1 = _mock_client(timeout_handler)
    p1 = OpenRouterProvider(api_key="or-test", client=c1)
    with pytest.raises(AtlasError) as timeout_exc:
        asyncio.run(p1.generate_text(GenerateTextInput(message="Hi")))
    asyncio.run(c1.aclose())
    assert timeout_exc.value.status_code == 504
    assert timeout_exc.value.code == "PROVIDER_TIMEOUT"

    def network_handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("dns failed", request=req)

    c2 = _mock_client(network_handler)
    p2 = GroqProvider(api_key="gsk-test", default_model="llama-3.1-8b-instant", client=c2)
    with pytest.raises(AtlasError) as net_exc:
        asyncio.run(p2.generate_text(GenerateTextInput(message="Hi")))
    asyncio.run(c2.aclose())
    assert net_exc.value.status_code == 502
    assert net_exc.value.code == "PROVIDER_NETWORK_ERROR"

    c3 = _mock_client(lambda _req: httpx.Response(200, content=b"not-json"))
    p3 = NvidiaProvider(
        api_key="nv-test",
        default_model="meta/llama-3.1-8b-instruct",
        client=c3,
    )
    with pytest.raises(AtlasError) as json_exc:
        asyncio.run(p3.generate_text(GenerateTextInput(message="Hi")))
    asyncio.run(c3.aclose())
    assert json_exc.value.status_code == 502
    assert json_exc.value.code == "PROVIDER_INVALID_RESPONSE"


def test_chat_and_provider_test_endpoints_with_selected_provider(tmp_path: Path) -> None:
    settings = Settings(
        GEMINI_API_KEY=None,
        DATABASE_PATH=str(tmp_path / "multi_chat.db"),
    )
    registry = ProviderRegistry(default_provider_id="gemini")

    nv_client = _mock_client(
        lambda _req: httpx.Response(
            200,
            json={"model": "meta/llama-3.1-8b-instruct", "choices": [{"message": {"content": "OK"}}]},
        )
    )
    groq_client = _mock_client(
        lambda _req: httpx.Response(401, json={"error": "bad key"})
    )

    registry.register(
        ProviderMetadata(
            id="gemini",
            name="Google Gemini",
            configured=False,
            default_model="gemini-2.5-flash",
            type="cloud",
        )
    )
    registry.register(
        ProviderMetadata(
            id="nvidia",
            name="NVIDIA",
            configured=True,
            default_model="meta/llama-3.1-8b-instruct",
            type="cloud",
        ),
        factory=lambda: NvidiaProvider(
            api_key="nv-key",
            default_model="meta/llama-3.1-8b-instruct",
            client=nv_client,
        ),
    )
    registry.register(
        ProviderMetadata(
            id="groq",
            name="Groq",
            configured=True,
            default_model="llama-3.1-8b-instant",
            type="cloud",
        ),
        factory=lambda: GroqProvider(
            api_key="gsk-key",
            default_model="llama-3.1-8b-instant",
            client=groq_client,
        ),
    )

    app = create_app(settings=settings, registry=registry)
    with TestClient(app) as client:
        test_res = client.post("/api/providers/nvidia/test")
        assert test_res.status_code == 200
        assert test_res.json() == {
            "success": True,
            "provider": "nvidia",
            "model": "meta/llama-3.1-8b-instruct",
            "status": "ok",
            "response": "OK",
        }

        chat_res = client.post(
            "/api/chat",
            json={"message": "Hello NVIDIA", "provider": "nvidia"},
        )
        assert chat_res.status_code == 200
        assert chat_res.json()["provider"] == "nvidia"
        assert chat_res.json()["response"] == "OK"

        # Failing provider must NOT silently switch to another provider
        fail_res = client.post(
            "/api/chat",
            json={"message": "Hello Groq", "provider": "groq"},
        )
        assert fail_res.status_code == 401
        assert fail_res.json()["error"]["code"] == "PROVIDER_AUTH_ERROR"

    asyncio.run(nv_client.aclose())
    asyncio.run(groq_client.aclose())
