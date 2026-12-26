import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.schemas.evaluation import (
    ConstraintEvaluationResponse,
    EligibleModel,
)
from app.schemas.ranking import ModelRankingRequest
from app.services.model_ranker import ModelRanker


def _build_test_app(tmp_path: Path, db_name: str = "rank_test.db"):
    settings = Settings(
        GEMINI_API_KEY=None,
        DATABASE_PATH=str(tmp_path / db_name),
    )
    return create_app(settings=settings)


def _create_contract(
    client: TestClient,
    *,
    cost_weight: float = 0.60,
    latency_weight: float = 0.25,
    quality_weight: float = 0.15,
    max_cost: float = 0.05,
    max_latency_ms: float = 3000,
    min_quality: float = 0.70,
    allowed_providers: list[str] | None = None,
    application_id: str | None = None,
) -> dict:
    app_id = application_id or client.post("/api/applications", json={"name": "Rank App"}).json()["application"]["id"]
    res = client.post(
        "/api/contracts",
        json={
            "application_id": app_id,
            "contract_name": "Ranking Contract",
            "hard_constraints": {
                "max_cost_per_request": max_cost,
                "max_latency_ms": max_latency_ms,
                "min_quality_score": min_quality,
                "allowed_providers": allowed_providers if allowed_providers is not None else [],
                "required_capabilities": ["chat"],
                "privacy_requirements": [],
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
    input_price: float,
    output_price: float,
    task_category: str = "coding",
    latency_ms: float = 800.0,
    quality_score: float = 0.85,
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
    model_id = res.json()["model"]["id"]

    perf_res = client.put(
        f"/api/models/{model_id}/performance",
        json={
            "task_category": task_category,
            "estimated_latency_ms": latency_ms,
            "estimated_quality_score": quality_score,
            "availability_rate": 0.99,
            "observation_count": 10,
        },
    )
    assert perf_res.status_code == 200
    return model_id


def test_single_eligible_model_receives_100_on_all_objectives(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        contract = _create_contract(client)
        model_id = _register_model(
            client,
            provider="google",
            model_name="Gemini 2.5 Flash",
            provider_model_id="gemini-2.5-flash",
            input_price=0.15,
            output_price=0.60,
            latency_ms=700.0,
            quality_score=0.90,
        )

        res = client.post(
            "/api/rankings/models",
            json={
                "contract_id": contract["id"],
                "task_category": "coding",
                "estimated_input_tokens": 1000,
                "estimated_output_tokens": 500,
            },
        )

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "FEASIBLE"
    assert len(body["ranked_models"]) == 1
    top = body["ranked_models"][0]
    assert top["rank"] == 1
    assert top["model_id"] == model_id
    assert top["objective_scores"] == {
        "cost_score": 100.0,
        "latency_score": 100.0,
        "quality_score": 100.0,
    }
    assert top["total_score"] == 100.0


def test_multiple_eligible_models_and_hard_constraint_filtering(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        # Cost-heavy contract (0.60 cost, 0.25 latency, 0.15 quality)
        contract = _create_contract(client, max_cost=0.01)

        # Model A: cheapest (0.001), medium latency (600ms), medium quality (0.80)
        m_cheap = _register_model(
            client,
            provider="groq",
            model_name="Cheap Fast",
            provider_model_id="llama-3.1-8b-instant",
            input_price=0.5,
            output_price=1.0,
            latency_ms=600.0,
            quality_score=0.80,
        )
        # Model B: expensive (0.005), slowest (1000ms), highest quality (0.95)
        m_quality = _register_model(
            client,
            provider="openai",
            model_name="High Quality",
            provider_model_id="gpt-4o",
            input_price=2.5,
            output_price=5.0,
            latency_ms=1000.0,
            quality_score=0.95,
        )
        # Model C: violates max_cost (> 0.01) -> must be rejected, never ranked
        m_rejected = _register_model(
            client,
            provider="anthropic",
            model_name="Too Expensive",
            provider_model_id="claude-opus",
            input_price=15.0,
            output_price=30.0,
            latency_ms=200.0,
            quality_score=0.99,
        )

        res = client.post(
            "/api/rankings/models",
            json={
                "contract_id": contract["id"],
                "task_category": "coding",
                "estimated_input_tokens": 1000,
                "estimated_output_tokens": 500,
            },
        )

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "FEASIBLE"
    assert body["total_models_evaluated"] == 3
    assert [m["model_id"] for m in body["rejected_models"]] == [m_rejected]
    assert [m["model_id"] for m in body["ranked_models"]] == [m_cheap, m_quality]
    assert body["ranked_models"][0]["rank"] == 1
    assert body["ranked_models"][0]["total_score"] == 85.0  # 100*0.6 + 100*0.25 + 0*0.15
    assert body["ranked_models"][1]["rank"] == 2
    assert body["ranked_models"][1]["total_score"] == 15.0  # 0*0.6 + 0*0.25 + 100*0.15


def test_different_contract_weights_change_ranking_order(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        cost_contract = _create_contract(
            client, cost_weight=0.80, latency_weight=0.10, quality_weight=0.10
        )
        quality_contract = _create_contract(
            client,
            application_id=cost_contract["application_id"],
            cost_weight=0.10,
            latency_weight=0.10,
            quality_weight=0.80,
        )

        m_cheap = _register_model(
            client,
            provider="groq",
            model_name="Cheap",
            provider_model_id="cheap-1",
            input_price=0.1,
            output_price=0.1,
            latency_ms=500.0,
            quality_score=0.75,
        )
        m_qual = _register_model(
            client,
            provider="google",
            model_name="Quality",
            provider_model_id="qual-1",
            input_price=2.0,
            output_price=2.0,
            latency_ms=500.0,
            quality_score=0.95,
        )

        r1 = client.post(
            "/api/rankings/models",
            json={
                "contract_id": cost_contract["id"],
                "task_category": "coding",
                "estimated_input_tokens": 1000,
                "estimated_output_tokens": 1000,
            },
        ).json()
        r2 = client.post(
            "/api/rankings/models",
            json={
                "contract_id": quality_contract["id"],
                "task_category": "coding",
                "estimated_input_tokens": 1000,
                "estimated_output_tokens": 1000,
            },
        ).json()

    assert r1["ranked_models"][0]["model_id"] == m_cheap
    assert r2["ranked_models"][0]["model_id"] == m_qual


def test_equal_objective_values_and_zero_estimated_cost(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        contract = _create_contract(client)
        m1 = _register_model(
            client,
            provider="ollama",
            model_name="Local A",
            provider_model_id="local-a",
            input_price=0.0,
            output_price=0.0,
            latency_ms=400.0,
            quality_score=0.85,
        )
        m2 = _register_model(
            client,
            provider="ollama",
            model_name="Local B",
            provider_model_id="local-b",
            input_price=0.0,
            output_price=0.0,
            latency_ms=400.0,
            quality_score=0.85,
        )

        res = client.post(
            "/api/rankings/models",
            json={
                "contract_id": contract["id"],
                "task_category": "coding",
                "estimated_input_tokens": 1000,
                "estimated_output_tokens": 1000,
            },
        )

    assert res.status_code == 200
    ranked = res.json()["ranked_models"]
    assert len(ranked) == 2
    for item in ranked:
        assert item["estimated_cost"] == 0.0
        assert item["objective_scores"] == {
            "cost_score": 100.0,
            "latency_score": 100.0,
            "quality_score": 100.0,
        }
        assert item["total_score"] == 100.0
    # Deterministic tie-breaker: model_id ascending when all metrics are equal
    assert [item["model_id"] for item in ranked] == sorted([m1, m2])


def test_deterministic_tie_breaking_hierarchy(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        # Equal weights where total_score ties between two candidates
        contract = _create_contract(
            client, cost_weight=0.5, latency_weight=0.0, quality_weight=0.5
        )
        # Candidate A: cost=0.001 (cost_score=100), quality=0.80 (qual_score=0) -> total=50.0
        m_low_q = _register_model(
            client,
            provider="groq",
            model_name="LowQ",
            provider_model_id="low-q",
            input_price=1.0,
            output_price=1.0,
            latency_ms=300.0,
            quality_score=0.80,
        )
        # Candidate B: cost=0.002 (cost_score=0), quality=0.95 (qual_score=100) -> total=50.0
        m_high_q = _register_model(
            client,
            provider="google",
            model_name="HighQ",
            provider_model_id="high-q",
            input_price=2.0,
            output_price=2.0,
            latency_ms=900.0,
            quality_score=0.95,
        )

        res = client.post(
            "/api/rankings/models",
            json={
                "contract_id": contract["id"],
                "task_category": "coding",
                "estimated_input_tokens": 500,
                "estimated_output_tokens": 500,
            },
        )

    assert res.status_code == 200
    ranked = res.json()["ranked_models"]
    assert ranked[0]["total_score"] == ranked[1]["total_score"] == 50.0
    # Tie-breaker 1: higher quality_score wins
    assert [r["model_id"] for r in ranked] == [m_high_q, m_low_q]


def test_infeasible_evaluation_returns_empty_ranked_models(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        contract = _create_contract(client, min_quality=0.99)
        _register_model(
            client,
            provider="google",
            model_name="Flash",
            provider_model_id="flash",
            input_price=0.1,
            output_price=0.2,
            quality_score=0.80,
        )

        res = client.post(
            "/api/rankings/models",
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
    assert body["ranked_models"] == []
    assert len(body["rejected_models"]) == 1


def test_missing_ranking_metric_for_positive_weight_and_zero_weight_behavior(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        # Positive latency_weight=0.25 with missing latency on one candidate
        c_pos_lat = _create_contract(
            client, cost_weight=0.75, latency_weight=0.25, quality_weight=0.0
        )
        # Zero latency_weight=0.0 with missing latency
        c_zero_lat = _create_contract(
            client,
            application_id=c_pos_lat["application_id"],
            cost_weight=1.0,
            latency_weight=0.0,
            quality_weight=0.0,
        )

        class _FakeEvaluator:
            async def evaluate(self, req):
                return ConstraintEvaluationResponse.model_construct(
                    success=True,
                    contract_id=req.contract_id,
                    contract_name="Ranking Contract",
                    contract_version=1,
                    task_category=req.task_category,
                    status="FEASIBLE",
                    eligible_models=[
                        EligibleModel.model_construct(
                            model_id="mdl_missing_lat",
                            provider="google",
                            model_name="No Latency",
                            estimated_cost=0.001,
                            estimated_latency_ms=None,
                            estimated_quality_score=0.90,
                        )
                    ],
                    rejected_models=[],
                    total_models_evaluated=1,
                )

        ranker = ModelRanker(app.state.db, evaluator=_FakeEvaluator())  # type: ignore[arg-type]

        res_pos = asyncio.run(
            ranker.rank(
                ModelRankingRequest(
                    contract_id=c_pos_lat["id"],
                    task_category="coding",
                    estimated_input_tokens=500,
                    estimated_output_tokens=500,
                )
            )
        )
        assert res_pos.status == "INFEASIBLE"
        assert res_pos.ranked_models == []
        assert res_pos.rejected_models[0].rejection_reasons[0].code == "MISSING_RANKING_METRIC"

        res_zero = asyncio.run(
            ranker.rank(
                ModelRankingRequest(
                    contract_id=c_zero_lat["id"],
                    task_category="coding",
                    estimated_input_tokens=500,
                    estimated_output_tokens=500,
                )
            )
        )
        assert res_zero.status == "FEASIBLE"
        assert len(res_zero.ranked_models) == 1
        assert res_zero.ranked_models[0].total_score == 100.0


def test_different_task_categories_contract_versions_and_invalid_inputs(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        v1 = _create_contract(client, cost_weight=0.8, latency_weight=0.1, quality_weight=0.1)
        v2 = client.put(
            f"/api/contracts/{v1['id']}",
            json={
                "hard_constraints": v1["hard_constraints"],
                "soft_preferences": {
                    "cost_weight": 0.1,
                    "latency_weight": 0.1,
                    "quality_weight": 0.8,
                },
            },
        ).json()["contract"]

        m_cheap = _register_model(
            client,
            provider="groq",
            model_name="Cheap",
            provider_model_id="cheap-v",
            input_price=0.1,
            output_price=0.1,
            task_category="coding",
            latency_ms=400.0,
            quality_score=0.75,
        )
        m_qual = _register_model(
            client,
            provider="google",
            model_name="Quality",
            provider_model_id="qual-v",
            input_price=2.0,
            output_price=2.0,
            task_category="coding",
            latency_ms=400.0,
            quality_score=0.95,
        )
        # Add reasoning performance only for m_qual
        client.put(
            f"/api/models/{m_qual}/performance",
            json={
                "task_category": "reasoning",
                "estimated_latency_ms": 900.0,
                "estimated_quality_score": 0.96,
                "availability_rate": 0.99,
                "observation_count": 5,
            },
        )

        r_v1 = client.post(
            "/api/rankings/models",
            json={
                "contract_id": v1["id"],
                "task_category": "coding",
                "estimated_input_tokens": 1000,
                "estimated_output_tokens": 1000,
            },
        ).json()
        assert r_v1["contract_version"] == 1
        assert r_v1["ranked_models"][0]["model_id"] == m_cheap

        r_v2 = client.post(
            "/api/rankings/models",
            json={
                "contract_id": v2["id"],
                "task_category": "coding",
                "estimated_input_tokens": 1000,
                "estimated_output_tokens": 1000,
            },
        ).json()
        assert r_v2["contract_version"] == 2
        assert r_v2["ranked_models"][0]["model_id"] == m_qual

        r_reasoning = client.post(
            "/api/rankings/models",
            json={
                "contract_id": v1["id"],
                "task_category": "reasoning",
                "estimated_input_tokens": 1000,
                "estimated_output_tokens": 1000,
            },
        ).json()
        assert [r["model_id"] for r in r_reasoning["ranked_models"]] == [m_qual]

        # Nonexistent contract & invalid request values
        missing = client.post(
            "/api/rankings/models",
            json={
                "contract_id": "ctr_missing",
                "task_category": "coding",
                "estimated_input_tokens": 100,
                "estimated_output_tokens": 100,
            },
        )
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "CONTRACT_NOT_FOUND"

        bad_tokens = client.post(
            "/api/rankings/models",
            json={
                "contract_id": v1["id"],
                "task_category": "coding",
                "estimated_input_tokens": 0,
                "estimated_output_tokens": -5,
            },
        )
        assert bad_tokens.status_code == 422
        assert bad_tokens.json()["error"]["code"] == "VALIDATION_ERROR"
