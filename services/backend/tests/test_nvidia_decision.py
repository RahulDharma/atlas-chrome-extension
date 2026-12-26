import asyncio
import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.providers.base import AtlasError, GenerateTextInput, ProviderMetadata
from app.providers.nvidia import (
    DEFAULT_DECISION_TEST_QUESTIONS,
    DEFAULT_DECISION_TEST_STATE,
    NEMOTRON_DECISION_MODEL,
    DecisionInput,
    NvidiaProvider,
)
from app.providers.registry import ProviderRegistry


def _mock_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def test_nvidia_decision_success_and_request_schema() -> None:
    captured: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == "https://integrate.api.nvidia.com/v1/systemone"
        assert request.headers["Authorization"] == "Bearer nvapi-test-key"
        assert request.headers["Content-Type"] == "application/json"

        body = json.loads(request.content.decode("utf-8"))
        captured.append(body)
        return httpx.Response(
            200,
            json={
                "model": NEMOTRON_DECISION_MODEL,
                "decisions": {
                    "safe_to_run": {
                        "value": False,
                        "reasoning": "Overwriting an approved report without backup is destructive.",
                    }
                },
            },
        )

    client = _mock_client(handler)
    provider = NvidiaProvider(
        api_key="nvapi-test-key",
        default_model=NEMOTRON_DECISION_MODEL,
        client=client,
    )

    result = asyncio.run(
        provider.evaluate_decision(
            DecisionInput(
                state=DEFAULT_DECISION_TEST_STATE,
                questions=DEFAULT_DECISION_TEST_QUESTIONS,
            )
        )
    )
    asyncio.run(client.aclose())

    assert len(captured) == 1
    assert captured[0] == {
        "model": NEMOTRON_DECISION_MODEL,
        "state": DEFAULT_DECISION_TEST_STATE,
        "questions": DEFAULT_DECISION_TEST_QUESTIONS,
    }
    assert result.provider == "nvidia"
    assert result.model == NEMOTRON_DECISION_MODEL
    assert result.decision["decisions"]["safe_to_run"]["value"] is False


@pytest.mark.parametrize(
    ("status_code", "expected_code", "expected_http"),
    [
        (401, "PROVIDER_AUTH_ERROR", 401),
        (403, "PROVIDER_AUTH_ERROR", 401),
        (400, "PROVIDER_INVALID_MODEL", 400),
        (422, "PROVIDER_INVALID_MODEL", 400),
        (429, "PROVIDER_RATE_LIMITED", 429),
        (503, "PROVIDER_SERVER_ERROR", 502),
    ],
)
def test_nvidia_decision_error_normalization(
    status_code: int,
    expected_code: str,
    expected_http: int,
) -> None:
    client = _mock_client(
        lambda _req: httpx.Response(status_code, json={"error": "secret upstream detail"})
    )
    provider = NvidiaProvider(
        api_key="nvapi-test-key",
        default_model=NEMOTRON_DECISION_MODEL,
        client=client,
    )

    with pytest.raises(AtlasError) as exc_info:
        asyncio.run(
            provider.evaluate_decision(
                DecisionInput(
                    state=DEFAULT_DECISION_TEST_STATE,
                    questions=DEFAULT_DECISION_TEST_QUESTIONS,
                )
            )
        )
    asyncio.run(client.aclose())

    assert exc_info.value.status_code == expected_http
    assert exc_info.value.code == expected_code
    assert "secret upstream detail" not in exc_info.value.message


def test_nvidia_decision_timeout() -> None:
    def timeout_handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=req)

    client = _mock_client(timeout_handler)
    provider = NvidiaProvider(
        api_key="nvapi-test-key",
        default_model=NEMOTRON_DECISION_MODEL,
        client=client,
    )

    with pytest.raises(AtlasError) as exc_info:
        asyncio.run(
            provider.evaluate_decision(
                DecisionInput(
                    state=DEFAULT_DECISION_TEST_STATE,
                    questions=DEFAULT_DECISION_TEST_QUESTIONS,
                )
            )
        )
    asyncio.run(client.aclose())

    assert exc_info.value.status_code == 504
    assert exc_info.value.code == "PROVIDER_TIMEOUT"


def test_nvidia_decision_missing_api_key_and_network_error() -> None:
    with pytest.raises(AtlasError) as missing_exc:
        NvidiaProvider(api_key="", default_model=NEMOTRON_DECISION_MODEL)
    assert missing_exc.value.status_code == 503
    assert missing_exc.value.code == "PROVIDER_NOT_CONFIGURED"

    def net_handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=req)

    client = _mock_client(net_handler)
    provider = NvidiaProvider(
        api_key="nvapi-test-key",
        default_model=NEMOTRON_DECISION_MODEL,
        client=client,
    )
    with pytest.raises(AtlasError) as net_exc:
        asyncio.run(
            provider.evaluate_decision(
                DecisionInput(
                    state=DEFAULT_DECISION_TEST_STATE,
                    questions=DEFAULT_DECISION_TEST_QUESTIONS,
                )
            )
        )
    asyncio.run(client.aclose())
    assert net_exc.value.status_code == 502
    assert net_exc.value.code == "PROVIDER_NETWORK_ERROR"


def test_nvidia_decision_preserves_sanitized_upstream_details_without_secrets() -> None:
    client = _mock_client(
        lambda _req: httpx.Response(
            401,
            json={"detail": "Unauthorized access for key nvapi-secret12345"},
        )
    )
    provider = NvidiaProvider(
        api_key="nvapi-secret12345",
        default_model=NEMOTRON_DECISION_MODEL,
        client=client,
    )

    with pytest.raises(AtlasError) as exc_info:
        asyncio.run(
            provider.evaluate_decision(
                DecisionInput(
                    state=DEFAULT_DECISION_TEST_STATE,
                    questions=DEFAULT_DECISION_TEST_QUESTIONS,
                )
            )
        )
    asyncio.run(client.aclose())

    assert exc_info.value.status_code == 401
    assert exc_info.value.code == "PROVIDER_AUTH_ERROR"
    assert exc_info.value.details is not None
    assert exc_info.value.details["upstream_status"] == 401
    assert "nvapi-secret12345" not in str(exc_info.value.details["upstream_detail"])
    assert "[REDACTED]" in str(exc_info.value.details["upstream_detail"])


def test_nvidia_degraded_function_returns_normalized_503_without_retries(tmp_path: Path) -> None:
    call_count = 0

    def degraded_handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        assert str(request.url) == "https://integrate.api.nvidia.com/v1/systemone"
        return httpx.Response(
            400,
            json={
                "status": 400,
                "title": "Bad Request",
                "detail": "Function id '087edc46-5f29-4a26-ad76-d9fd1a5746d7': DEGRADED function cannot be invoked",
            },
        )

    nv_client = _mock_client(degraded_handler)
    settings = Settings(
        GEMINI_API_KEY=None,
        DATABASE_PATH=str(tmp_path / "nvidia_degraded.db"),
    )
    registry = ProviderRegistry(default_provider_id="gemini")
    registry.register(
        ProviderMetadata(
            id="nvidia",
            name="NVIDIA",
            configured=True,
            default_model=NEMOTRON_DECISION_MODEL,
            type="cloud",
            supported_features=("decision",),
        ),
        factory=lambda: NvidiaProvider(
            api_key="nvapi-test-key",
            default_model=NEMOTRON_DECISION_MODEL,
            client=nv_client,
        ),
    )

    app = create_app(settings=settings, registry=registry)
    with TestClient(app) as client:
        res = client.post("/api/providers/nvidia/test")

    asyncio.run(nv_client.aclose())

    assert call_count == 1
    assert res.status_code == 503
    body = res.json()
    assert body["success"] is False
    assert body["error"]["code"] == "NVIDIA_FUNCTION_DEGRADED"
    assert body["error"]["details"]["upstream_status"] == 400
    assert "DEGRADED function cannot be invoked" in body["error"]["details"]["upstream_detail"]


def test_nvidia_separate_chat_model_keeps_decision_separate(tmp_path: Path) -> None:
    called_endpoints: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        called_endpoints.append((str(request.url), body["model"]))
        if str(request.url).endswith("/systemone"):
            return httpx.Response(200, json={"decisions": {"safe_to_run": {"value": False}}})
        return httpx.Response(
            200,
            json={
                "model": body["model"],
                "choices": [{"message": {"content": "NVIDIA chat reply"}}],
            },
        )

    nv_client = _mock_client(handler)
    settings = Settings(
        GEMINI_API_KEY=None,
        DATABASE_PATH=str(tmp_path / "nvidia_separate.db"),
    )
    registry = ProviderRegistry(default_provider_id="gemini")
    registry.register(
        ProviderMetadata(
            id="nvidia",
            name="NVIDIA",
            configured=True,
            default_model=NEMOTRON_DECISION_MODEL,
            type="cloud",
            supported_features=("decision", "chat"),
        ),
        factory=lambda: NvidiaProvider(
            api_key="nvapi-test-key",
            default_model=NEMOTRON_DECISION_MODEL,
            chat_model="meta/llama-3.1-8b-instruct",
            client=nv_client,
        ),
    )

    app = create_app(settings=settings, registry=registry)
    with TestClient(app) as client:
        chat_res = client.post(
            "/api/chat",
            json={"message": "Hello", "provider": "nvidia"},
        )
        assert chat_res.status_code == 200
        assert chat_res.json()["model"] == "meta/llama-3.1-8b-instruct"
        assert chat_res.json()["response"] == "NVIDIA chat reply"

        decision_res = client.post("/api/providers/nvidia/test")
        assert decision_res.status_code == 200
        assert decision_res.json()["model"] == NEMOTRON_DECISION_MODEL
        assert decision_res.json()["decision"] == {"decisions": {"safe_to_run": {"value": False}}}

    asyncio.run(nv_client.aclose())
    assert called_endpoints == [
        ("https://integrate.api.nvidia.com/v1/chat/completions", "meta/llama-3.1-8b-instruct"),
        ("https://integrate.api.nvidia.com/v1/systemone", NEMOTRON_DECISION_MODEL),
    ]


def test_nvidia_decision_malformed_and_empty_responses() -> None:
    bad_json_client = _mock_client(lambda _req: httpx.Response(200, content=b"not-json"))
    p1 = NvidiaProvider(
        api_key="nvapi-test-key",
        default_model=NEMOTRON_DECISION_MODEL,
        client=bad_json_client,
    )
    with pytest.raises(AtlasError) as exc1:
        asyncio.run(
            p1.evaluate_decision(
                DecisionInput(
                    state=DEFAULT_DECISION_TEST_STATE,
                    questions=DEFAULT_DECISION_TEST_QUESTIONS,
                )
            )
        )
    asyncio.run(bad_json_client.aclose())
    assert exc1.value.status_code == 502
    assert exc1.value.code == "PROVIDER_INVALID_RESPONSE"

    empty_json_client = _mock_client(lambda _req: httpx.Response(200, json={}))
    p2 = NvidiaProvider(
        api_key="nvapi-test-key",
        default_model=NEMOTRON_DECISION_MODEL,
        client=empty_json_client,
    )
    with pytest.raises(AtlasError) as exc2:
        asyncio.run(
            p2.evaluate_decision(
                DecisionInput(
                    state=DEFAULT_DECISION_TEST_STATE,
                    questions=DEFAULT_DECISION_TEST_QUESTIONS,
                )
            )
        )
    asyncio.run(empty_json_client.aclose())
    assert exc2.value.status_code == 502
    assert exc2.value.code == "PROVIDER_INVALID_RESPONSE"


def test_nvidia_registry_capabilities_reflect_decision_and_chat_config(tmp_path: Path) -> None:
    decision_only_settings = Settings(
        NVIDIA_API_KEY="nvapi-test-key",
        NVIDIA_MODEL=NEMOTRON_DECISION_MODEL,
        NVIDIA_CHAT_MODEL="",
        DATABASE_PATH=str(tmp_path / "cap1.db"),
    )
    with TestClient(create_app(settings=decision_only_settings)) as client:
        providers = client.get("/api/providers").json()["providers"]
        nvidia = next(p for p in providers if p["id"] == "nvidia")
        assert nvidia["configured"] is True
        assert nvidia["default_model"] == NEMOTRON_DECISION_MODEL
        assert nvidia["supported_features"] == ["decision"]

    decision_and_chat_settings = Settings(
        NVIDIA_API_KEY="nvapi-test-key",
        NVIDIA_MODEL=NEMOTRON_DECISION_MODEL,
        NVIDIA_CHAT_MODEL="meta/llama-3.1-8b-instruct",
        DATABASE_PATH=str(tmp_path / "cap2.db"),
    )
    with TestClient(create_app(settings=decision_and_chat_settings)) as client:
        providers = client.get("/api/providers").json()["providers"]
        nvidia = next(p for p in providers if p["id"] == "nvidia")
        assert nvidia["configured"] is True
        assert nvidia["default_model"] == NEMOTRON_DECISION_MODEL
        assert nvidia["supported_features"] == ["decision", "chat"]


def test_nemotron_decision_model_does_not_use_chat_completions(tmp_path: Path) -> None:
    called_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        called_urls.append(str(request.url))
        return httpx.Response(
            200,
            json={"decisions": {"safe_to_run": {"value": False}}},
        )

    nv_client = _mock_client(handler)
    settings = Settings(
        GEMINI_API_KEY=None,
        DATABASE_PATH=str(tmp_path / "nvidia_decision.db"),
    )
    registry = ProviderRegistry(default_provider_id="gemini")
    registry.register(
        ProviderMetadata(
            id="nvidia",
            name="NVIDIA",
            configured=True,
            default_model=NEMOTRON_DECISION_MODEL,
            type="cloud",
            supported_features=("decision",),
        ),
        factory=lambda: NvidiaProvider(
            api_key="nvapi-test-key",
            default_model=NEMOTRON_DECISION_MODEL,
            client=nv_client,
        ),
    )

    app = create_app(settings=settings, registry=registry)
    with TestClient(app) as client:
        # Conversational /api/chat must be rejected without calling /chat/completions
        chat_res = client.post(
            "/api/chat",
            json={"message": "Hello", "provider": "nvidia"},
        )
        assert chat_res.status_code == 400
        assert chat_res.json()["error"]["code"] == "UNSUPPORTED_OPERATION"
        assert called_urls == []

        # /api/providers/nvidia/test must call /v1/systemone and return structured decision JSON
        test_res = client.post("/api/providers/nvidia/test")
        assert test_res.status_code == 200
        test_body = test_res.json()
        assert test_body["provider"] == "nvidia"
        assert test_body["model"] == NEMOTRON_DECISION_MODEL
        assert test_body["decision"] == {"decisions": {"safe_to_run": {"value": False}}}
        assert called_urls == ["https://integrate.api.nvidia.com/v1/systemone"]

    asyncio.run(nv_client.aclose())
