import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import httpx
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.providers.base import ProviderMetadata
from app.providers.gemini import GeminiProvider
from app.providers.groq import GroqProvider
from app.providers.nvidia import NEMOTRON_DECISION_MODEL, NvidiaProvider
from app.providers.openrouter import OpenRouterProvider
from app.providers.registry import ProviderRegistry


def _mock_http_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _create_contract(
    client: TestClient,
    *,
    allowed_providers: list[str] | None = None,
    allow_fallback: bool = False,
    cost_weight: float = 0.6,
    latency_weight: float = 0.25,
    quality_weight: float = 0.15,
    max_cost: float = 0.05,
    max_latency_ms: float = 3000.0,
    min_quality: float = 0.70,
) -> dict:
    app_id = client.post("/api/applications", json={"name": "Routing App"}).json()["application"]["id"]
    res = client.post(
        "/api/contracts",
        json={
            "application_id": app_id,
            "contract_name": "Routing Contract",
            "hard_constraints": {
                "max_cost_per_request": max_cost,
                "max_latency_ms": max_latency_ms,
                "min_quality_score": min_quality,
                "allowed_providers": allowed_providers if allowed_providers is not None else [],
                "required_capabilities": ["chat"],
                "privacy_requirements": [],
                "allow_fallback": allow_fallback,
            },
            "soft_preferences": {
                "cost_weight": cost_weight,
                "latency_weight": latency_weight,
                "quality_weight": quality_weight,
            },
        },
    )
    assert res.status_code == 201
    return res.json()["contract"]


def _register_model(
    client: TestClient,
    *,
    provider: str,
    model_name: str,
    provider_model_id: str,
    input_price: float = 0.15,
    output_price: float = 0.60,
    latency_ms: float = 700.0,
    quality_score: float = 0.90,
) -> str:
    res = client.post(
        "/api/models",
        json={
            "provider": provider,
            "model_name": model_name,
            "provider_model_id": provider_model_id,
            "supported_capabilities": ["chat", "code"],
            "context_window": 128_000,
            "input_price_per_million_tokens": input_price,
            "output_price_per_million_tokens": output_price,
            "is_active": True,
        },
    )
    assert res.status_code == 201
    model_id = res.json()["model"]["id"]
    client.put(
        f"/api/models/{model_id}/performance",
        json={
            "task_category": "coding",
            "estimated_latency_ms": latency_ms,
            "estimated_quality_score": quality_score,
            "availability_rate": 0.99,
            "observation_count": 10,
        },
    )
    return model_id


def _build_registry(
    *,
    gemini_client=None,
    openrouter_client=None,
    groq_client=None,
    nvidia_client=None,
    nvidia_chat_model: str = "",
) -> ProviderRegistry:
    registry = ProviderRegistry(default_provider_id="gemini")

    registry.register(
        ProviderMetadata(
            id="gemini",
            name="Google Gemini",
            configured=gemini_client is not None,
            default_model="gemini-2.5-flash",
            type="cloud",
        ),
        factory=(
            lambda: GeminiProvider(
                api_key="gem-key",
                default_model="gemini-2.5-flash",
                client=gemini_client,
            )
        )
        if gemini_client is not None
        else None,
    )

    registry.register(
        ProviderMetadata(
            id="openrouter",
            name="OpenRouter",
            configured=openrouter_client is not None,
            default_model="openai/gpt-4o-mini",
            type="gateway",
        ),
        factory=(
            lambda: OpenRouterProvider(
                api_key="or-key",
                default_model="openai/gpt-4o-mini",
                client=openrouter_client,
            )
        )
        if openrouter_client is not None
        else None,
    )

    registry.register(
        ProviderMetadata(
            id="groq",
            name="Groq",
            configured=groq_client is not None,
            default_model="llama-3.1-8b-instant",
            type="cloud",
        ),
        factory=(
            lambda: GroqProvider(
                api_key="gsk-key",
                default_model="llama-3.1-8b-instant",
                client=groq_client,
            )
        )
        if groq_client is not None
        else None,
    )

    registry.register(
        ProviderMetadata(
            id="nvidia",
            name="NVIDIA",
            configured=nvidia_client is not None,
            default_model=NEMOTRON_DECISION_MODEL,
            type="cloud",
        ),
        factory=(
            lambda: NvidiaProvider(
                api_key="nv-key",
                default_model=NEMOTRON_DECISION_MODEL,
                chat_model=nvidia_chat_model,
                client=nvidia_client,
            )
        )
        if nvidia_client is not None
        else None,
    )
    return registry


def test_successful_gemini_openrouter_groq_and_nvidia_chat_executions(tmp_path: Path) -> None:
    class _GeminiModels:
        def generate_content(self, *, model: str, contents: str):
            return SimpleNamespace(
                text="Gemini response",
                usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=50),
            )

    gem_client = SimpleNamespace(models=_GeminiModels())
    or_client = _mock_http_client(
        lambda _req: httpx.Response(
            200,
            json={
                "model": "openai/gpt-4o-mini",
                "choices": [{"message": {"content": "OpenRouter response"}}],
                "usage": {"prompt_tokens": 80, "completion_tokens": 40},
            },
        )
    )
    groq_client = _mock_http_client(
        lambda _req: httpx.Response(
            200,
            json={
                "model": "llama-3.1-8b-instant",
                "choices": [{"message": {"content": "Groq response"}}],
            },
        )
    )
    nv_client = _mock_http_client(
        lambda _req: httpx.Response(
            200,
            json={
                "model": "meta/llama-3.1-8b-instruct",
                "choices": [{"message": {"content": "NVIDIA chat response"}}],
            },
        )
    )

    settings = Settings(GEMINI_API_KEY=None, DATABASE_PATH=str(tmp_path / "exec_all.db"))
    registry = _build_registry(
        gemini_client=gem_client,
        openrouter_client=or_client,
        groq_client=groq_client,
        nvidia_client=nv_client,
        nvidia_chat_model="meta/llama-3.1-8b-instruct",
    )
    app = create_app(settings=settings, registry=registry)

    with TestClient(app) as client:
        _register_model(
            client,
            provider="google",
            model_name="Gemini 2.5 Flash",
            provider_model_id="gemini-2.5-flash",
            input_price=0.15,
            output_price=0.60,
        )
        _register_model(
            client,
            provider="openrouter",
            model_name="GPT-4o Mini via OR",
            provider_model_id="openai/gpt-4o-mini",
            input_price=0.20,
            output_price=0.80,
        )
        _register_model(
            client,
            provider="groq",
            model_name="Llama 3.1 8B",
            provider_model_id="llama-3.1-8b-instant",
            input_price=0.05,
            output_price=0.10,
        )
        _register_model(
            client,
            provider="nvidia",
            model_name="NVIDIA Llama Chat",
            provider_model_id="meta/llama-3.1-8b-instruct",
            input_price=0.10,
            output_price=0.20,
        )

        # 1. Gemini (with usage -> actual_cost computed)
        c_gem = _create_contract(client, allowed_providers=["google"])
        r_gem = client.post(
            "/api/routing/execute",
            json={"contract_id": c_gem["id"], "task_category": "coding", "prompt": "Hi Gemini"},
        )
        assert r_gem.status_code == 200
        b_gem = r_gem.json()
        assert b_gem["routing_status"] == "EXECUTED"
        assert b_gem["provider"] == "gemini"
        assert b_gem["response"] == "Gemini response"
        assert b_gem["execution_metrics"]["actual_input_tokens"] == 100
        assert b_gem["execution_metrics"]["actual_output_tokens"] == 50
        # (100 * 0.15 + 50 * 0.60) / 1_000_000 = 0.000045
        assert b_gem["execution_metrics"]["actual_cost"] == 0.000045

        # 2. OpenRouter
        c_or = _create_contract(client, allowed_providers=["openrouter"])
        r_or = client.post(
            "/api/routing/execute",
            json={"contract_id": c_or["id"], "task_category": "coding", "prompt": "Hi OR"},
        )
        assert r_or.status_code == 200
        assert r_or.json()["provider"] == "openrouter"
        assert r_or.json()["response"] == "OpenRouter response"

        # 3. Groq (no usage returned -> actual tokens & actual_cost must remain None)
        c_groq = _create_contract(client, allowed_providers=["groq"])
        r_groq = client.post(
            "/api/routing/execute",
            json={"contract_id": c_groq["id"], "task_category": "coding", "prompt": "Hi Groq"},
        )
        assert r_groq.status_code == 200
        b_groq = r_groq.json()
        assert b_groq["provider"] == "groq"
        assert b_groq["execution_metrics"]["actual_input_tokens"] is None
        assert b_groq["execution_metrics"]["actual_output_tokens"] is None
        assert b_groq["execution_metrics"]["actual_cost"] is None
        assert b_groq["execution_metrics"]["estimated_cost"] is not None

        # 4. NVIDIA chat
        c_nv = _create_contract(client, allowed_providers=["nvidia"])
        r_nv = client.post(
            "/api/routing/execute",
            json={"contract_id": c_nv["id"], "task_category": "coding", "prompt": "Hi NVIDIA"},
        )
        assert r_nv.status_code == 200
        assert r_nv.json()["provider"] == "nvidia"
        assert r_nv.json()["response"] == "NVIDIA chat response"

        # Execution logs persisted across all 4 runs without overwriting
        logs = asyncio.run(app.state.db.list_execution_logs())
        assert len(logs) == 4

    asyncio.run(or_client.aclose())
    asyncio.run(groq_client.aclose())
    asyncio.run(nv_client.aclose())


def test_infeasible_evaluation_returns_explicit_infeasible_without_provider_call(tmp_path: Path) -> None:
    called = False

    def handler(_req: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={})

    groq_client = _mock_http_client(handler)
    settings = Settings(GEMINI_API_KEY=None, DATABASE_PATH=str(tmp_path / "infeasible.db"))
    app = create_app(settings=settings, registry=_build_registry(groq_client=groq_client))

    with TestClient(app) as client:
        contract = _create_contract(client, min_quality=0.99)
        _register_model(
            client,
            provider="groq",
            model_name="Groq Fast",
            provider_model_id="llama-3.1-8b-instant",
            quality_score=0.80,
        )

        res = client.post(
            "/api/routing/execute",
            json={"contract_id": contract["id"], "task_category": "coding", "prompt": "Test"},
        )

        assert res.status_code == 200
        body = res.json()
        assert body["success"] is False
        assert body["routing_status"] == "INFEASIBLE"
        assert body["selected_model"] is None
        assert body["response"] is None
        assert called is False

        logs = asyncio.run(app.state.db.list_execution_logs(contract["id"]))
        assert len(logs) == 1
        assert logs[0]["status"] == "INFEASIBLE"

    asyncio.run(groq_client.aclose())


def test_highest_ranked_selection_and_permitted_vs_disabled_fallback(tmp_path: Path) -> None:
    call_order: list[str] = []

    def groq_timeout(req: httpx.Request) -> httpx.Response:
        call_order.append("groq")
        raise httpx.ReadTimeout("timeout", request=req)

    def or_success(_req: httpx.Request) -> httpx.Response:
        call_order.append("openrouter")
        return httpx.Response(
            200,
            json={
                "model": "openai/gpt-4o-mini",
                "choices": [{"message": {"content": "Fallback succeeded"}}],
            },
        )

    groq_client = _mock_http_client(groq_timeout)
    or_client = _mock_http_client(or_success)
    settings = Settings(GEMINI_API_KEY=None, DATABASE_PATH=str(tmp_path / "fallback.db"))
    app = create_app(
        settings=settings,
        registry=_build_registry(groq_client=groq_client, openrouter_client=or_client),
    )

    with TestClient(app) as client:
        # Rank 1: groq (cheapest), Rank 2: openrouter (eligible), Rejected: nvidia (disallowed)
        _register_model(
            client,
            provider="groq",
            model_name="Groq Rank 1",
            provider_model_id="llama-3.1-8b-instant",
            input_price=0.05,
            output_price=0.10,
            latency_ms=300.0,
            quality_score=0.85,
        )
        m_or = _register_model(
            client,
            provider="openrouter",
            model_name="OpenRouter Rank 2",
            provider_model_id="openai/gpt-4o-mini",
            input_price=0.50,
            output_price=1.00,
            latency_ms=600.0,
            quality_score=0.90,
        )
        _register_model(
            client,
            provider="nvidia",
            model_name="Disallowed NVIDIA",
            provider_model_id="meta/llama-3.1-8b-instruct",
            input_price=0.01,
            output_price=0.01,
        )

        # Disabled fallback (default allow_fallback=False) -> must fail at Rank 1 without calling OR
        c_no_fb = _create_contract(
            client,
            allowed_providers=["groq", "openrouter"],
            allow_fallback=False,
        )
        r_no_fb = client.post(
            "/api/routing/execute",
            json={"contract_id": c_no_fb["id"], "task_category": "coding", "prompt": "Test"},
        )
        assert r_no_fb.status_code == 504
        assert r_no_fb.json()["error"]["code"] == "PROVIDER_TIMEOUT"
        assert call_order == ["groq"]

        # Permitted fallback (allow_fallback=True) -> Rank 1 fails (timeout) -> Rank 2 succeeds
        call_order.clear()
        c_fb = _create_contract(
            client,
            allowed_providers=["groq", "openrouter"],
            allow_fallback=True,
        )
        r_fb = client.post(
            "/api/routing/execute",
            json={"contract_id": c_fb["id"], "task_category": "coding", "prompt": "Test"},
        )
        assert r_fb.status_code == 200
        b_fb = r_fb.json()
        assert b_fb["routing_status"] == "EXECUTED"
        assert b_fb["selected_model"]["model_id"] == m_or
        assert b_fb["provider"] == "openrouter"
        assert b_fb["response"] == "Fallback succeeded"
        assert b_fb["execution_metrics"]["fallback_attempts"] == 1
        assert len(b_fb["fallback_history"]) == 1
        assert b_fb["fallback_history"][0]["error_code"] == "PROVIDER_TIMEOUT"
        assert call_order == ["groq", "openrouter"]

        # Contract remains immutable
        c_fb_after = client.get(f"/api/contracts/{c_fb['id']}").json()["contract"]
        assert c_fb_after["version"] == 1
        assert c_fb_after["hard_constraints"]["allow_fallback"] is True

    asyncio.run(groq_client.aclose())
    asyncio.run(or_client.aclose())


def test_non_retryable_errors_nvidia_systemone_and_degraded_behavior(tmp_path: Path) -> None:
    or_calls = 0

    def or_auth_fail(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "bad key"})

    def or_ok(_req: httpx.Request) -> httpx.Response:
        nonlocal or_calls
        or_calls += 1
        return httpx.Response(
            200,
            json={"model": "openai/gpt-4o-mini", "choices": [{"message": {"content": "OK"}}]},
        )

    nv_degraded_calls = 0

    def nv_degraded(_req: httpx.Request) -> httpx.Response:
        nonlocal nv_degraded_calls
        nv_degraded_calls += 1
        return httpx.Response(
            400,
            json={"detail": "Function id 'abc': DEGRADED function cannot be invoked"},
        )

    # 1. Auth error is non-retryable even when allow_fallback=True
    c1 = _mock_http_client(or_auth_fail)
    c2 = _mock_http_client(lambda req: httpx.ConnectError("net err", request=req))
    nv_c = _mock_http_client(nv_degraded)

    settings = Settings(GEMINI_API_KEY=None, DATABASE_PATH=str(tmp_path / "errors.db"))
    app = create_app(
        settings=settings,
        registry=_build_registry(openrouter_client=c1, nvidia_client=nv_c),
    )

    with TestClient(app) as client:
        # Register OpenRouter (Rank 1) + Gemini (unconfigured Rank 2)
        _register_model(
            client,
            provider="openrouter",
            model_name="OR",
            provider_model_id="openai/gpt-4o-mini",
            input_price=0.1,
            output_price=0.1,
        )
        _register_model(
            client,
            provider="google",
            model_name="Gemini Unconfigured",
            provider_model_id="gemini-2.5-flash",
            input_price=0.5,
            output_price=0.5,
        )

        contract_auth = _create_contract(client, allow_fallback=True)
        auth_res = client.post(
            "/api/routing/execute",
            json={"contract_id": contract_auth["id"], "task_category": "coding", "prompt": "Hi"},
        )
        assert auth_res.status_code == 401
        assert auth_res.json()["error"]["code"] == "PROVIDER_AUTH_ERROR"
        # Non-retryable -> did NOT fall back to Gemini
        assert len(auth_res.json()["error"]["details"]["fallback_history"]) == 1

        # 2. Missing provider configuration
        contract_missing = _create_contract(client, allowed_providers=["google"])
        miss_res = client.post(
            "/api/routing/execute",
            json={"contract_id": contract_missing["id"], "task_category": "coding", "prompt": "Hi"},
        )
        assert miss_res.status_code == 503
        assert miss_res.json()["error"]["code"] == "PROVIDER_NOT_CONFIGURED"

        # 3. NVIDIA SystemOne decision model rejected as unsupported for chat
        _register_model(
            client,
            provider="nvidia",
            model_name="Nemotron Decision",
            provider_model_id=NEMOTRON_DECISION_MODEL,
            input_price=0.05,
            output_price=0.05,
        )
        contract_nv_dec = _create_contract(
            client, allowed_providers=["nvidia"], allow_fallback=True
        )
        nv_dec_res = client.post(
            "/api/routing/execute",
            json={"contract_id": contract_nv_dec["id"], "task_category": "coding", "prompt": "Hi"},
        )
        assert nv_dec_res.status_code == 400
        assert nv_dec_res.json()["error"]["code"] == "UNSUPPORTED_OPERATION"

        # 4. NVIDIA degraded chat model returns 503 NVIDIA_FUNCTION_DEGRADED once (no retries)
        _register_model(
            client,
            provider="nvidia",
            model_name="NVIDIA Chat Degraded",
            provider_model_id="meta/llama-3.1-8b-instruct",
            input_price=0.01,
            output_price=0.01,
        )
        # Deactivate Nemotron Decision so only NVIDIA Chat Degraded is evaluated
        models = client.get("/api/models", params={"provider": "nvidia"}).json()["models"]
        dec_id = next(m["id"] for m in models if m["provider_model_id"] == NEMOTRON_DECISION_MODEL)
        client.patch(f"/api/models/{dec_id}/status", json={"is_active": False})

        nv_deg_res = client.post(
            "/api/routing/execute",
            json={"contract_id": contract_nv_dec["id"], "task_category": "coding", "prompt": "Hi"},
        )
        assert nv_deg_res.status_code == 503
        assert nv_deg_res.json()["error"]["code"] == "NVIDIA_FUNCTION_DEGRADED"
        assert nv_degraded_calls == 1

    # 5. Network error test
    c_net = _mock_http_client(lambda req: (_ for _ in ()).throw(httpx.ConnectError("dns", request=req)))
    app_net = create_app(
        settings=Settings(GEMINI_API_KEY=None, DATABASE_PATH=str(tmp_path / "net.db")),
        registry=_build_registry(groq_client=c_net),
    )
    with TestClient(app_net) as client:
        c_g = _create_contract(client, allowed_providers=["groq"])
        _register_model(
            client,
            provider="groq",
            model_name="Groq",
            provider_model_id="llama-3.1-8b-instant",
        )
        net_res = client.post(
            "/api/routing/execute",
            json={"contract_id": c_g["id"], "task_category": "coding", "prompt": "Hi"},
        )
        assert net_res.status_code == 502
        assert net_res.json()["error"]["code"] == "PROVIDER_NETWORK_ERROR"

    asyncio.run(c1.aclose())
    asyncio.run(c2.aclose())
    asyncio.run(nv_c.aclose())
    asyncio.run(c_net.aclose())
