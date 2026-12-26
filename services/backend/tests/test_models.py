from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _build_test_app(tmp_path: Path, db_name: str = "models_test.db"):
    settings = Settings(
        GEMINI_API_KEY=None,
        DATABASE_PATH=str(tmp_path / db_name),
    )
    return create_app(settings=settings)


def _sample_model_payload(
    provider: str = "google",
    model_name: str = "Gemini 2.5 Flash",
    provider_model_id: str = "gemini-2.5-flash",
) -> dict:
    return {
        "provider": provider,
        "model_name": model_name,
        "provider_model_id": provider_model_id,
        "supported_capabilities": ["chat", "code"],
        "context_window": 1_000_000,
        "input_price_per_million_tokens": 0.15,
        "output_price_per_million_tokens": 0.60,
        "is_active": True,
    }


def test_model_registration_retrieval_and_listing_without_api_keys(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        gemini_res = client.post("/api/models", json=_sample_model_payload())
        openai_res = client.post(
            "/api/models",
            json=_sample_model_payload("openai", "GPT-4o Mini", "gpt-4o-mini"),
        )
        claude_res = client.post(
            "/api/models",
            json=_sample_model_payload("anthropic", "Claude 3.5 Sonnet", "claude-3-5-sonnet-latest"),
        )

        assert gemini_res.status_code == 201
        assert openai_res.status_code == 201
        assert claude_res.status_code == 201

        gemini_model = gemini_res.json()["model"]
        assert gemini_model["id"].startswith("mdl_")
        assert gemini_model["provider"] == "google"
        assert gemini_model["is_active"] is True

        get_res = client.get(f"/api/models/{gemini_model['id']}")
        assert get_res.status_code == 200
        assert get_res.json()["model"] == gemini_model

        list_res = client.get("/api/models")
        assert list_res.status_code == 200
        assert len(list_res.json()["models"]) == 3

        filtered_res = client.get("/api/models", params={"provider": "openai"})
        assert filtered_res.status_code == 200
        assert len(filtered_res.json()["models"]) == 1
        assert filtered_res.json()["models"][0]["provider_model_id"] == "gpt-4o-mini"


def test_duplicate_model_rejected(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        first = client.post("/api/models", json=_sample_model_payload())
        assert first.status_code == 201

        duplicate = client.post("/api/models", json=_sample_model_payload())
        assert duplicate.status_code == 409
        assert duplicate.json()["error"]["code"] == "DUPLICATE_MODEL"


def test_invalid_pricing_and_context_window_rejected(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        bad_input_price = _sample_model_payload()
        bad_input_price["input_price_per_million_tokens"] = -0.01
        res1 = client.post("/api/models", json=bad_input_price)
        assert res1.status_code == 422
        assert res1.json()["error"]["code"] == "VALIDATION_ERROR"

        bad_output_price = _sample_model_payload()
        bad_output_price["output_price_per_million_tokens"] = -1.0
        res2 = client.post("/api/models", json=bad_output_price)
        assert res2.status_code == 422
        assert res2.json()["error"]["code"] == "VALIDATION_ERROR"

        for bad_ctx in (0, -4096):
            bad_ctx_payload = _sample_model_payload()
            bad_ctx_payload["context_window"] = bad_ctx
            res_ctx = client.post("/api/models", json=bad_ctx_payload)
            assert res_ctx.status_code == 422
            assert res_ctx.json()["error"]["code"] == "VALIDATION_ERROR"


def test_updating_model_metadata_and_status(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        model_id = client.post("/api/models", json=_sample_model_payload()).json()["model"]["id"]

        update_res = client.put(
            f"/api/models/{model_id}",
            json={
                "model_name": "Gemini 2.5 Flash Updated",
                "provider_model_id": "gemini-2.5-flash",
                "supported_capabilities": ["chat", "code", "vision"],
                "context_window": 2_000_000,
                "input_price_per_million_tokens": 0.10,
                "output_price_per_million_tokens": 0.40,
            },
        )
        assert update_res.status_code == 200
        updated = update_res.json()["model"]
        assert updated["model_name"] == "Gemini 2.5 Flash Updated"
        assert updated["context_window"] == 2_000_000
        assert updated["supported_capabilities"] == ["chat", "code", "vision"]

        deactivate_res = client.patch(
            f"/api/models/{model_id}/status",
            json={"is_active": False},
        )
        assert deactivate_res.status_code == 200
        assert deactivate_res.json()["model"]["is_active"] is False

        active_only = client.get("/api/models", params={"is_active": "true"})
        assert active_only.status_code == 200
        assert active_only.json()["models"] == []

        activate_res = client.patch(
            f"/api/models/{model_id}/status",
            json={"is_active": True},
        )
        assert activate_res.status_code == 200
        assert activate_res.json()["model"]["is_active"] is True


def test_unmeasured_and_task_specific_performance_estimates(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        model_id = client.post("/api/models", json=_sample_model_payload()).json()["model"]["id"]

        # Unmeasured estimate with nullable metrics
        unmeasured_res = client.put(
            f"/api/models/{model_id}/performance",
            json={
                "task_category": "summarization",
                "estimated_latency_ms": None,
                "estimated_quality_score": None,
                "availability_rate": None,
                "observation_count": 0,
            },
        )
        assert unmeasured_res.status_code == 200
        unmeasured = unmeasured_res.json()["performance"]
        assert unmeasured["task_category"] == "summarization"
        assert unmeasured["estimated_latency_ms"] is None
        assert unmeasured["estimated_quality_score"] is None
        assert unmeasured["availability_rate"] is None
        assert unmeasured["observation_count"] == 0

        # Measured estimate for a separate task category
        coding_res = client.put(
            f"/api/models/{model_id}/performance",
            json={
                "task_category": "coding",
                "estimated_latency_ms": 820.5,
                "estimated_quality_score": 0.91,
                "availability_rate": 0.99,
                "observation_count": 25,
            },
        )
        assert coding_res.status_code == 200

        # Upsert coding category should update in place (still 2 categories total)
        coding_updated = client.put(
            f"/api/models/{model_id}/performance",
            json={
                "task_category": "coding",
                "estimated_latency_ms": 790.0,
                "estimated_quality_score": 0.92,
                "availability_rate": 0.995,
                "observation_count": 30,
            },
        )
        assert coding_updated.status_code == 200
        assert coding_updated.json()["performance"]["observation_count"] == 30

        all_perf = client.get(f"/api/models/{model_id}/performance")
        assert all_perf.status_code == 200
        assert len(all_perf.json()["performances"]) == 2

        by_cat = client.get(f"/api/models/{model_id}/performance/coding")
        assert by_cat.status_code == 200
        assert by_cat.json()["performance"]["estimated_latency_ms"] == 790.0


def test_invalid_performance_values_rejected(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        model_id = client.post("/api/models", json=_sample_model_payload()).json()["model"]["id"]

        invalid_payloads = [
            {"task_category": "chat", "estimated_latency_ms": 0, "observation_count": 1},
            {"task_category": "chat", "estimated_latency_ms": -50, "observation_count": 1},
            {"task_category": "chat", "estimated_quality_score": -0.1, "observation_count": 1},
            {"task_category": "chat", "estimated_quality_score": 1.1, "observation_count": 1},
            {"task_category": "chat", "availability_rate": -0.05, "observation_count": 1},
            {"task_category": "chat", "availability_rate": 1.01, "observation_count": 1},
            {"task_category": "chat", "observation_count": -1},
        ]

        for payload in invalid_payloads:
            res = client.put(f"/api/models/{model_id}/performance", json=payload)
            assert res.status_code == 422
            assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_nonexistent_model_and_performance_handling(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        assert client.get("/api/models/mdl_missing").status_code == 404
        assert (
            client.put(
                "/api/models/mdl_missing",
                json={
                    "model_name": "Missing",
                    "provider_model_id": "missing",
                    "supported_capabilities": [],
                    "input_price_per_million_tokens": 0.0,
                    "output_price_per_million_tokens": 0.0,
                },
            ).status_code
            == 404
        )
        assert (
            client.patch("/api/models/mdl_missing/status", json={"is_active": False}).status_code
            == 404
        )
        assert (
            client.put(
                "/api/models/mdl_missing/performance",
                json={"task_category": "chat", "observation_count": 0},
            ).status_code
            == 404
        )
        assert client.get("/api/models/mdl_missing/performance").status_code == 404
        assert client.get("/api/models/mdl_missing/performance/chat").status_code == 404

        model_id = client.post("/api/models", json=_sample_model_payload()).json()["model"]["id"]
        missing_cat = client.get(f"/api/models/{model_id}/performance/nonexistent")
        assert missing_cat.status_code == 404
        assert missing_cat.json()["error"]["code"] == "PERFORMANCE_NOT_FOUND"
