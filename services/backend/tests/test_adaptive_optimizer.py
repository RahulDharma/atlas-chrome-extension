import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.schemas.feedback import FeedbackProcessRequest
from app.services.adaptive_optimizer import AdaptiveOptimizer


def _build_test_app(tmp_path: Path, db_name: str = "feedback_test.db"):
    settings = Settings(
        GEMINI_API_KEY=None,
        DATABASE_PATH=str(tmp_path / db_name),
    )
    return create_app(settings=settings)


def _register_model(
    client: TestClient,
    *,
    provider: str = "google",
    model_name: str = "Gemini 2.5 Flash",
    provider_model_id: str = "gemini-2.5-flash",
    input_price: float = 0.15,
    output_price: float = 0.60,
    is_active: bool = True,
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
            "is_active": is_active,
        },
    )
    assert res.status_code == 201
    return res.json()["model"]["id"]


def _insert_log(
    app,
    *,
    contract_id: str = "ctr_1",
    contract_version: int = 1,
    model_id: str | None,
    provider: str | None = "google",
    provider_model_id: str | None = "gemini-2.5-flash",
    task_category: str = "coding",
    actual_latency_ms: float | None = 500.0,
    actual_input_tokens: int | None = 100,
    actual_output_tokens: int | None = 50,
    estimated_cost: float | None = 0.001,
    actual_cost: float | None = 0.0005,
    status: str = "SUCCEEDED",
    error_code: str | None = None,
) -> str:
    row = asyncio.run(
        app.state.db.record_execution_log(
            contract_id=contract_id,
            contract_version=contract_version,
            selected_model_id=model_id,
            provider=provider,
            provider_model_id=provider_model_id,
            task_category=task_category,
            actual_latency_ms=actual_latency_ms,
            actual_input_tokens=actual_input_tokens,
            actual_output_tokens=actual_output_tokens,
            estimated_cost=estimated_cost,
            actual_cost=actual_cost,
            status=status,
            error_code=error_code,
            fallback_attempts=0,
        )
    )
    return row["id"]


def test_first_observation_and_ema_with_configurable_alpha(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        model_id = _register_model(client)

        # 1. First observation initializes latency=400.0, availability=1.0
        _insert_log(app, model_id=model_id, actual_latency_ms=400.0, status="SUCCEEDED")
        r1 = client.post("/api/feedback/process", json={"alpha": 0.2})
        assert r1.status_code == 200
        assert r1.json()["valid_observations_processed"] == 1

        fb1 = client.get(f"/api/feedback/models/{model_id}").json()["categories"][0]
        assert fb1["estimated_latency_ms"] == 400.0
        assert fb1["availability_rate"] == 1.0
        assert fb1["estimated_quality_score"] is None
        assert fb1["observation_count"] == 1

        # 2. Second observation with alpha=0.5: 0.5*600 + 0.5*400 = 500.0
        _insert_log(app, model_id=model_id, actual_latency_ms=600.0, status="SUCCEEDED")
        r2 = client.post("/api/feedback/process", json={"alpha": 0.5})
        assert r2.status_code == 200

        fb2 = client.get(f"/api/feedback/models/{model_id}").json()["categories"][0]
        assert fb2["estimated_latency_ms"] == 500.0
        assert fb2["availability_rate"] == 1.0
        assert fb2["observation_count"] == 2


def test_availability_calculation_and_failed_execution_handling(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        model_id = _register_model(client)

        # Success (latency=500) -> latency=500, availability=1.0
        _insert_log(app, model_id=model_id, actual_latency_ms=500.0, status="SUCCEEDED")
        client.post("/api/feedback/process", json={"alpha": 0.2})

        # Failure (latency=12000 from timeout) -> latency must NOT change, availability = 0.2*0 + 0.8*1.0 = 0.8
        _insert_log(
            app,
            model_id=model_id,
            actual_latency_ms=12000.0,
            actual_cost=None,
            status="FAILED",
            error_code="PROVIDER_TIMEOUT",
        )
        client.post("/api/feedback/process", json={"alpha": 0.2})

        fb = client.get(f"/api/feedback/models/{model_id}").json()["categories"][0]
        assert fb["estimated_latency_ms"] == 500.0
        assert fb["availability_rate"] == 0.8
        assert fb["observation_count"] == 2


def test_missing_actual_latency_and_missing_actual_cost_do_not_fabricate(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        model_id = _register_model(client)
        _insert_log(
            app,
            model_id=model_id,
            actual_latency_ms=None,
            actual_input_tokens=None,
            actual_output_tokens=None,
            estimated_cost=0.009,
            actual_cost=None,
            status="SUCCEEDED",
        )

        res = client.post("/api/feedback/process")
        assert res.status_code == 200
        assert res.json()["valid_observations_processed"] == 1

        fb = client.get(f"/api/feedback/models/{model_id}").json()["categories"][0]
        # Latency was missing so it must remain None (never fabricated from estimates)
        assert fb["estimated_latency_ms"] is None
        assert fb["availability_rate"] == 1.0
        assert fb["observation_count"] == 1


def test_quality_preservation_and_explicit_quality_update(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        model_id = _register_model(client)
        client.put(
            f"/api/models/{model_id}/performance",
            json={
                "task_category": "coding",
                "estimated_latency_ms": 600.0,
                "estimated_quality_score": 0.85,
                "availability_rate": 0.99,
                "observation_count": 5,
            },
        )

        # Log without quality evaluation -> quality 0.85 must be preserved
        _insert_log(app, model_id=model_id, actual_latency_ms=500.0, status="SUCCEEDED")
        client.post("/api/feedback/process", json={"alpha": 0.2})

        fb1 = client.get(f"/api/feedback/models/{model_id}").json()["categories"][0]
        assert fb1["estimated_quality_score"] == 0.85

        # Log with explicit validated quality evaluation 0.95 -> 0.2*0.95 + 0.8*0.85 = 0.87
        exec_id = _insert_log(app, model_id=model_id, actual_latency_ms=500.0, status="SUCCEEDED")
        client.post(
            "/api/feedback/process",
            json={
                "alpha": 0.2,
                "quality_evaluations": [
                    {"execution_id": exec_id, "quality_score": 0.95}
                ],
            },
        )

        fb2 = client.get(f"/api/feedback/models/{model_id}").json()["categories"][0]
        assert fb2["estimated_quality_score"] == 0.87


def test_idempotency_no_duplicate_processing_and_no_history(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        # Empty history
        empty_res = client.post("/api/feedback/process")
        assert empty_res.status_code == 200
        assert empty_res.json()["total_logs_examined"] == 0
        assert empty_res.json()["valid_observations_processed"] == 0

        model_id = _register_model(client)
        _insert_log(app, model_id=model_id, actual_latency_ms=400.0, status="SUCCEEDED")

        first = client.post("/api/feedback/process").json()
        assert first["valid_observations_processed"] == 1

        # Second run must NOT reprocess the same execution log
        second = client.post("/api/feedback/process").json()
        assert second["total_logs_examined"] == 0
        assert second["valid_observations_processed"] == 0

        summary = client.get("/api/feedback/summary").json()
        assert summary["total_execution_logs_examined"] == 1
        assert summary["valid_observations_processed"] == 1
        assert summary["models_updated"] == 1
        assert summary["task_categories_updated"] == 1
        assert summary["last_processing_timestamp"] is not None


def test_different_categories_multiple_models_and_inactive_model_skipped(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        m_active = _register_model(client, provider="google", provider_model_id="gem-1")
        m_other = _register_model(client, provider="groq", model_name="Groq", provider_model_id="groq-1")
        m_inactive = _register_model(
            client, provider="openrouter", model_name="Inactive", provider_model_id="or-1", is_active=False
        )

        _insert_log(app, model_id=m_active, task_category="coding", actual_latency_ms=300.0)
        _insert_log(app, model_id=m_active, task_category="reasoning", actual_latency_ms=900.0)
        _insert_log(app, model_id=m_other, task_category="coding", actual_latency_ms=200.0)
        _insert_log(app, model_id=m_inactive, task_category="coding", actual_latency_ms=100.0)
        _insert_log(app, model_id=None, task_category="coding", status="INFEASIBLE")

        res = client.post("/api/feedback/process").json()
        assert res["total_logs_examined"] == 5
        assert res["valid_observations_processed"] == 3
        assert res["observations_skipped"] == 2
        assert res["models_updated"] == 2
        assert res["task_categories_updated"] == 3

        fb_active = client.get(f"/api/feedback/models/{m_active}").json()["categories"]
        assert {c["task_category"]: c["estimated_latency_ms"] for c in fb_active} == {
            "coding": 300.0,
            "reasoning": 900.0,
        }
        assert client.get(f"/api/feedback/models/{m_inactive}").json()["categories"] == []
        assert client.get("/api/feedback/models/mdl_missing").status_code == 404


def test_concurrent_feedback_processing_and_transaction_rollback(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path, db_name="concurrent_fb.db")

    with TestClient(app) as client:
        model_id = _register_model(client)
        _insert_log(app, model_id=model_id, actual_latency_ms=450.0)
        _insert_log(app, model_id=model_id, actual_latency_ms=550.0)

        optimizer = AdaptiveOptimizer(app.state.db)

        async def run_concurrent():
            return await asyncio.gather(
                optimizer.process_feedback(FeedbackProcessRequest(alpha=0.2)),
                optimizer.process_feedback(FeedbackProcessRequest(alpha=0.2)),
            )

        results = asyncio.run(run_concurrent())
        total_processed = sum(r.valid_observations_processed for r in results)
        assert total_processed == 2

    # Transaction rollback verification
    app_rb = _build_test_app(tmp_path, db_name="rollback_fb.db")
    with TestClient(app_rb) as client_rb:
        model_rb = _register_model(client_rb)
        _insert_log(app_rb, model_id=model_rb, actual_latency_ms=500.0)

        conn = app_rb.state.db._require_conn()
        # Trigger an integrity failure mid-transaction via a temporary trigger on feedback_runs
        asyncio.run(
            conn.execute(
                """
                CREATE TRIGGER fail_feedback_runs
                BEFORE INSERT ON feedback_runs
                BEGIN
                    SELECT RAISE(ABORT, 'simulated failure');
                END;
                """
            )
        )
        asyncio.run(conn.commit())

        optimizer_rb = AdaptiveOptimizer(app_rb.state.db)
        with pytest.raises(Exception, match="simulated failure"):
            asyncio.run(optimizer_rb.process_feedback(FeedbackProcessRequest()))

        # model_performance and feedback_processed_logs must have rolled back completely
        assert client_rb.get(f"/api/feedback/models/{model_rb}").json()["categories"] == []
        unprocessed = asyncio.run(app_rb.state.db.list_unprocessed_execution_logs())
        assert len(unprocessed) == 1


def test_updated_estimates_affect_subsequent_evaluation_and_ranking_with_contract_immutability(
    tmp_path: Path,
) -> None:
    app = _build_test_app(tmp_path, db_name="e2e_adaptive.db")

    with TestClient(app) as client:
        app_id = client.post("/api/applications", json={"name": "Adaptive App"}).json()["application"]["id"]
        contract = client.post(
            "/api/contracts",
            json={
                "application_id": app_id,
                "contract_name": "Latency Sensitive Contract",
                "hard_constraints": {
                    "max_cost_per_request": 0.05,
                    "max_latency_ms": 1000.0,
                    "min_quality_score": 0.80,
                    "allowed_providers": ["google", "groq"],
                    "required_capabilities": ["chat"],
                    "privacy_requirements": [],
                },
                "soft_preferences": {
                    "cost_weight": 0.1,
                    "latency_weight": 0.8,
                    "quality_weight": 0.1,
                },
            },
        ).json()["contract"]

        m_gem = _register_model(client, provider="google", model_name="Gemini", provider_model_id="gem")
        m_groq = _register_model(client, provider="groq", model_name="Groq", provider_model_id="groq")

        # Initial estimates: Gemini faster (400ms) than Groq (700ms)
        client.put(
            f"/api/models/{m_gem}/performance",
            json={"task_category": "coding", "estimated_latency_ms": 400.0, "estimated_quality_score": 0.90, "availability_rate": 0.99, "observation_count": 1},
        )
        client.put(
            f"/api/models/{m_groq}/performance",
            json={"task_category": "coding", "estimated_latency_ms": 700.0, "estimated_quality_score": 0.90, "availability_rate": 0.99, "observation_count": 1},
        )

        r_before = client.post(
            "/api/rankings/models",
            json={"contract_id": contract["id"], "task_category": "coding", "estimated_input_tokens": 500, "estimated_output_tokens": 500},
        ).json()
        assert r_before["ranked_models"][0]["model_id"] == m_gem

        # Observe slow Gemini (2000ms) and fast Groq (200ms) with alpha=0.8
        _insert_log(app, contract_id=contract["id"], model_id=m_gem, actual_latency_ms=2000.0)
        _insert_log(app, contract_id=contract["id"], model_id=m_groq, actual_latency_ms=200.0)
        client.post("/api/feedback/process", json={"alpha": 0.8})

        # Gemini new latency: 0.8*2000 + 0.2*400 = 1680ms (> 1000ms max_latency_ms -> rejected by Milestone 3!)
        # Groq new latency: 0.8*200 + 0.2*700 = 300ms (eligible and ranked #1!)
        r_after = client.post(
            "/api/rankings/models",
            json={"contract_id": contract["id"], "task_category": "coding", "estimated_input_tokens": 500, "estimated_output_tokens": 500},
        ).json()
        assert r_after["status"] == "FEASIBLE"
        assert [m["model_id"] for m in r_after["ranked_models"]] == [m_groq]
        assert [m["model_id"] for m in r_after["rejected_models"]] == [m_gem]
        assert r_after["rejected_models"][0]["rejection_reasons"][0]["code"] == "MAX_LATENCY_EXCEEDED"

        # Contract remained completely immutable
        contract_after = client.get(f"/api/contracts/{contract['id']}").json()["contract"]
        assert contract_after == contract
