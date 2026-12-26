import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.schemas.evaluation import ConstraintEvaluationRequest
from app.services.constraint_evaluator import ConstraintEvaluator


def _build_test_app(tmp_path: Path, db_name: str = "eval_test.db"):
    settings = Settings(
        GEMINI_API_KEY=None,
        DATABASE_PATH=str(tmp_path / db_name),
    )
    return create_app(settings=settings)


def _create_app_and_contract(
    client: TestClient,
    *,
    max_cost: float = 0.01,
    max_latency_ms: float = 2000,
    min_quality: float = 0.85,
    allowed_providers: list[str] | None = None,
    required_capabilities: list[str] | None = None,
    privacy_requirements: list[str] | None = None,
) -> tuple[str, dict]:
    app_id = client.post("/api/applications", json={"name": "Eval App"}).json()["application"]["id"]
    contract_res = client.post(
        "/api/contracts",
        json={
            "application_id": app_id,
            "contract_name": "Eval Contract",
            "hard_constraints": {
                "max_cost_per_request": max_cost,
                "max_latency_ms": max_latency_ms,
                "min_quality_score": min_quality,
                "allowed_providers": allowed_providers if allowed_providers is not None else ["google", "openai"],
                "required_capabilities": required_capabilities if required_capabilities is not None else ["chat"],
                "privacy_requirements": privacy_requirements if privacy_requirements is not None else [],
            },
            "soft_preferences": {
                "cost_weight": 0.60,
                "latency_weight": 0.25,
                "quality_weight": 0.15,
            },
        },
    )
    assert contract_res.status_code == 201
    return app_id, contract_res.json()["contract"]


def _register_model_with_perf(
    client: TestClient,
    *,
    provider: str = "google",
    model_name: str = "Gemini 2.5 Flash",
    provider_model_id: str = "gemini-2.5-flash",
    capabilities: list[str] | None = None,
    input_price: float = 0.15,
    output_price: float = 0.60,
    is_active: bool = True,
    task_category: str | None = "coding",
    latency_ms: float | None = 800.0,
    quality_score: float | None = 0.90,
) -> str:
    res = client.post(
        "/api/models",
        json={
            "provider": provider,
            "model_name": model_name,
            "provider_model_id": provider_model_id,
            "supported_capabilities": capabilities if capabilities is not None else ["chat", "code"],
            "context_window": 128_000,
            "input_price_per_million_tokens": input_price,
            "output_price_per_million_tokens": output_price,
            "is_active": is_active,
        },
    )
    assert res.status_code == 201
    model_id = res.json()["model"]["id"]

    if task_category is not None:
        perf_res = client.put(
            f"/api/models/{model_id}/performance",
            json={
                "task_category": task_category,
                "estimated_latency_ms": latency_ms,
                "estimated_quality_score": quality_score,
                "availability_rate": 0.99,
                "observation_count": 10 if latency_ms is not None else 0,
            },
        )
        assert perf_res.status_code == 200
    return model_id


def test_model_passing_all_constraints_returns_feasible_and_expected_structure(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        _, contract = _create_app_and_contract(client)
        model_id = _register_model_with_perf(client)

        res = client.post(
            "/api/evaluations/constraints",
            json={
                "contract_id": contract["id"],
                "task_category": "coding",
                "estimated_input_tokens": 1000,
                "estimated_output_tokens": 500,
            },
        )

    assert res.status_code == 200
    body = res.json()
    assert body == {
        "success": True,
        "contract_id": contract["id"],
        "contract_name": "Eval Contract",
        "contract_version": 1,
        "task_category": "coding",
        "status": "FEASIBLE",
        "eligible_models": [
            {
                "model_id": model_id,
                "provider": "google",
                "model_name": "Gemini 2.5 Flash",
                # (1000 * 0.15 + 500 * 0.60) / 1_000_000 = 0.00045
                "estimated_cost": 0.00045,
                "estimated_latency_ms": 800.0,
                "estimated_quality_score": 0.90,
            }
        ],
        "rejected_models": [],
        "total_models_evaluated": 1,
    }


def test_individual_constraint_violations_and_infeasible_status(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        _, contract = _create_app_and_contract(
            client,
            max_cost=0.001,
            max_latency_ms=1000,
            min_quality=0.85,
            allowed_providers=["google"],
            required_capabilities=["chat", "vision"],
        )

        # Cost violation
        m_cost = _register_model_with_perf(
            client,
            provider_model_id="expensive-flash",
            capabilities=["chat", "vision"],
            input_price=5.0,
            output_price=10.0,
        )
        # Latency violation
        m_lat = _register_model_with_perf(
            client,
            provider_model_id="slow-flash",
            capabilities=["chat", "vision"],
            latency_ms=1500.0,
        )
        # Quality violation
        m_qual = _register_model_with_perf(
            client,
            provider_model_id="low-qual",
            capabilities=["chat", "vision"],
            quality_score=0.70,
        )
        # Missing capability
        m_cap = _register_model_with_perf(
            client,
            provider_model_id="no-vision",
            capabilities=["chat"],
        )
        # Disallowed provider
        m_prov = _register_model_with_perf(
            client,
            provider="openai",
            model_name="GPT-4o Mini",
            provider_model_id="gpt-4o-mini",
            capabilities=["chat", "vision"],
        )
        # Inactive model
        m_inactive = _register_model_with_perf(
            client,
            provider_model_id="inactive-flash",
            capabilities=["chat", "vision"],
            is_active=False,
        )

        res = client.post(
            "/api/evaluations/constraints",
            json={
                "contract_id": contract["id"],
                "task_category": "coding",
                "estimated_input_tokens": 1000,
                "estimated_output_tokens": 500,
            },
        )

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "INFEASIBLE"
    assert body["eligible_models"] == []
    assert body["total_models_evaluated"] == 6

    reasons_by_id = {
        m["model_id"]: [r["code"] for r in m["rejection_reasons"]]
        for m in body["rejected_models"]
    }
    assert reasons_by_id[m_cost] == ["MAX_COST_EXCEEDED"]
    assert reasons_by_id[m_lat] == ["MAX_LATENCY_EXCEEDED"]
    assert reasons_by_id[m_qual] == ["MIN_QUALITY_NOT_MET"]
    assert reasons_by_id[m_cap] == ["MISSING_REQUIRED_CAPABILITY"]
    assert reasons_by_id[m_prov] == ["DISALLOWED_PROVIDER"]
    assert reasons_by_id[m_inactive] == ["INACTIVE_MODEL"]


def test_multiple_simultaneous_violations_collect_all_reasons(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        _, contract = _create_app_and_contract(
            client,
            max_cost=0.0001,
            max_latency_ms=500,
            min_quality=0.95,
            allowed_providers=["google"],
            required_capabilities=["chat", "code"],
            privacy_requirements=["hipaa"],
        )
        model_id = _register_model_with_perf(
            client,
            provider="openai",
            model_name="Bad Fit",
            provider_model_id="bad-fit",
            capabilities=["chat"],
            input_price=10.0,
            output_price=20.0,
            is_active=False,
            latency_ms=2500.0,
            quality_score=0.50,
        )

        res = client.post(
            "/api/evaluations/constraints",
            json={
                "contract_id": contract["id"],
                "task_category": "coding",
                "estimated_input_tokens": 1000,
                "estimated_output_tokens": 1000,
            },
        )

    assert res.status_code == 200
    rejected = res.json()["rejected_models"]
    assert len(rejected) == 1
    assert rejected[0]["model_id"] == model_id
    codes = {r["code"] for r in rejected[0]["rejection_reasons"]}
    assert codes == {
        "INACTIVE_MODEL",
        "DISALLOWED_PROVIDER",
        "MAX_COST_EXCEEDED",
        "MAX_LATENCY_EXCEEDED",
        "MIN_QUALITY_NOT_MET",
        "MISSING_REQUIRED_CAPABILITY",
        "UNKNOWN_PRIVACY_ATTRIBUTE",
    }


def test_missing_latency_quality_and_privacy_never_pass(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        _, contract = _create_app_and_contract(
            client,
            privacy_requirements=["zero_data_retention"],
        )
        # Unmeasured latency and quality
        _register_model_with_perf(
            client,
            latency_ms=None,
            quality_score=None,
        )

        res = client.post(
            "/api/evaluations/constraints",
            json={
                "contract_id": contract["id"],
                "task_category": "coding",
                "estimated_input_tokens": 500,
                "estimated_output_tokens": 500,
            },
        )

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "INFEASIBLE"
    codes = {r["code"] for r in body["rejected_models"][0]["rejection_reasons"]}
    assert codes == {
        "LATENCY_ESTIMATE_UNAVAILABLE",
        "QUALITY_ESTIMATE_UNAVAILABLE",
        "UNKNOWN_PRIVACY_ATTRIBUTE",
    }


def test_missing_pricing_information_returns_cost_estimate_unavailable(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        _, contract = _create_app_and_contract(client)

        class _FakeDb:
            async def get_contract(self, contract_id: str):
                return contract

            async def list_models(self):
                return [
                    {
                        "id": "mdl_unpriced",
                        "provider": "google",
                        "model_name": "Unpriced Model",
                        "supported_capabilities": ["chat"],
                        "input_price_per_million_tokens": None,
                        "output_price_per_million_tokens": None,
                        "is_active": True,
                    }
                ]

            async def get_model_performance_by_category(self, model_id: str, task_category: str):
                return {
                    "estimated_latency_ms": 500.0,
                    "estimated_quality_score": 0.90,
                }

        evaluator = ConstraintEvaluator(_FakeDb())  # type: ignore[arg-type]
        result = asyncio.run(
            evaluator.evaluate(
                ConstraintEvaluationRequest(
                    contract_id=contract["id"],
                    task_category="coding",
                    estimated_input_tokens=1000,
                    estimated_output_tokens=500,
                )
            )
        )

    assert result.status == "INFEASIBLE"
    assert [r.code for r in result.rejected_models[0].rejection_reasons] == [
        "COST_ESTIMATE_UNAVAILABLE"
    ]


def test_no_models_registered_and_nonexistent_contract(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        _, contract = _create_app_and_contract(client)

        empty_res = client.post(
            "/api/evaluations/constraints",
            json={
                "contract_id": contract["id"],
                "task_category": "coding",
                "estimated_input_tokens": 100,
                "estimated_output_tokens": 100,
            },
        )
        assert empty_res.status_code == 200
        assert empty_res.json()["status"] == "INFEASIBLE"
        assert empty_res.json()["total_models_evaluated"] == 0
        assert empty_res.json()["eligible_models"] == []

        missing_res = client.post(
            "/api/evaluations/constraints",
            json={
                "contract_id": "ctr_does_not_exist",
                "task_category": "coding",
                "estimated_input_tokens": 100,
                "estimated_output_tokens": 100,
            },
        )
        assert missing_res.status_code == 404
        assert missing_res.json()["error"]["code"] == "CONTRACT_NOT_FOUND"


def test_exact_contract_version_evaluation_and_immutability(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        _, v1 = _create_app_and_contract(client, min_quality=0.80)
        v2 = client.put(
            f"/api/contracts/{v1['id']}",
            json={
                "hard_constraints": {
                    "max_cost_per_request": 0.01,
                    "max_latency_ms": 2000,
                    "min_quality_score": 0.95,
                    "allowed_providers": ["google"],
                    "required_capabilities": ["chat"],
                    "privacy_requirements": [],
                },
                "soft_preferences": v1["soft_preferences"],
            },
        ).json()["contract"]

        _register_model_with_perf(client, quality_score=0.88)

        eval_v1 = client.post(
            "/api/evaluations/constraints",
            json={
                "contract_id": v1["id"],
                "task_category": "coding",
                "estimated_input_tokens": 1000,
                "estimated_output_tokens": 500,
            },
        )
        assert eval_v1.status_code == 200
        assert eval_v1.json()["contract_version"] == 1
        assert eval_v1.json()["status"] == "FEASIBLE"

        eval_v2 = client.post(
            "/api/evaluations/constraints",
            json={
                "contract_id": v2["id"],
                "task_category": "coding",
                "estimated_input_tokens": 1000,
                "estimated_output_tokens": 500,
            },
        )
        assert eval_v2.status_code == 200
        assert eval_v2.json()["contract_version"] == 2
        assert eval_v2.json()["status"] == "INFEASIBLE"

        # Verify v1 remains immutable
        v1_after = client.get(f"/api/contracts/{v1['id']}").json()["contract"]
        assert v1_after["version"] == 1
        assert v1_after["hard_constraints"]["min_quality_score"] == 0.80


def test_empty_allowed_providers_allows_any_provider_and_separate_task_categories(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        _, contract = _create_app_and_contract(
            client,
            allowed_providers=[],
            max_latency_ms=1000,
            min_quality=0.85,
        )
        model_id = _register_model_with_perf(
            client,
            provider="groq",
            model_name="Llama 3.1 8B Instant",
            provider_model_id="llama-3.1-8b-instant",
            task_category="coding",
            latency_ms=400.0,
            quality_score=0.90,
        )
        # Add slower, lower-quality performance for reasoning on the same model
        client.put(
            f"/api/models/{model_id}/performance",
            json={
                "task_category": "reasoning",
                "estimated_latency_ms": 1800.0,
                "estimated_quality_score": 0.78,
                "availability_rate": 0.99,
                "observation_count": 5,
            },
        )

        coding_eval = client.post(
            "/api/evaluations/constraints",
            json={
                "contract_id": contract["id"],
                "task_category": "coding",
                "estimated_input_tokens": 500,
                "estimated_output_tokens": 500,
            },
        )
        assert coding_eval.status_code == 200
        assert coding_eval.json()["status"] == "FEASIBLE"

        reasoning_eval = client.post(
            "/api/evaluations/constraints",
            json={
                "contract_id": contract["id"],
                "task_category": "reasoning",
                "estimated_input_tokens": 500,
                "estimated_output_tokens": 500,
            },
        )
        assert reasoning_eval.status_code == 200
        assert reasoning_eval.json()["status"] == "INFEASIBLE"
        codes = {
            r["code"]
            for r in reasoning_eval.json()["rejected_models"][0]["rejection_reasons"]
        }
        assert codes == {"MAX_LATENCY_EXCEEDED", "MIN_QUALITY_NOT_MET"}
