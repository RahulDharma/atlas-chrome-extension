import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def _build_test_app(tmp_path: Path, db_name: str = "contracts_test.db"):
    settings = Settings(
        GEMINI_API_KEY=None,
        DATABASE_PATH=str(tmp_path / db_name),
    )
    return create_app(settings=settings)


def _valid_contract_payload(application_id: str, name: str = "Customer Support Contract") -> dict:
    return {
        "application_id": application_id,
        "contract_name": name,
        "hard_constraints": {
            "max_cost_per_request": 0.01,
            "max_latency_ms": 2000,
            "min_quality_score": 0.85,
            "allowed_providers": ["google", "openai"],
            "required_capabilities": ["chat"],
            "privacy_requirements": [],
        },
        "soft_preferences": {
            "cost_weight": 0.60,
            "latency_weight": 0.25,
            "quality_weight": 0.15,
        },
    }


def test_application_creation_and_retrieval(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        create_res = client.post(
            "/api/applications",
            json={
                "name": "Customer Support Assistant",
                "description": "Handles tier-1 support inquiries",
            },
        )
        assert create_res.status_code == 201
        created = create_res.json()["application"]
        assert created["id"].startswith("app_")
        assert created["name"] == "Customer Support Assistant"
        assert created["description"] == "Handles tier-1 support inquiries"
        assert created["created_at"]

        list_res = client.get("/api/applications")
        assert list_res.status_code == 200
        apps = list_res.json()["applications"]
        assert len(apps) == 1
        assert apps[0]["id"] == created["id"]

        get_res = client.get(f"/api/applications/{created['id']}")
        assert get_res.status_code == 200
        assert get_res.json()["application"] == created


def test_valid_contract_creation(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        app_id = client.post("/api/applications", json={"name": "Support App"}).json()["application"]["id"]
        res = client.post("/api/contracts", json=_valid_contract_payload(app_id))

        assert res.status_code == 201
        contract = res.json()["contract"]
        assert contract["id"].startswith("ctr_")
        assert contract["application_id"] == app_id
        assert contract["contract_name"] == "Customer Support Contract"
        assert contract["version"] == 1
        assert contract["hard_constraints"]["max_cost_per_request"] == 0.01
        assert contract["soft_preferences"]["cost_weight"] == 0.60


def test_invalid_negative_cost_rejected(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        app_id = client.post("/api/applications", json={"name": "Support App"}).json()["application"]["id"]
        payload = _valid_contract_payload(app_id)
        payload["hard_constraints"]["max_cost_per_request"] = -0.01

        res = client.post("/api/contracts", json=payload)
        assert res.status_code == 422
        assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_invalid_latency_rejected(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        app_id = client.post("/api/applications", json={"name": "Support App"}).json()["application"]["id"]

        for bad_latency in (0, -100):
            payload = _valid_contract_payload(app_id)
            payload["hard_constraints"]["max_latency_ms"] = bad_latency
            res = client.post("/api/contracts", json=payload)
            assert res.status_code == 422
            assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_quality_score_outside_range_rejected(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        app_id = client.post("/api/applications", json={"name": "Support App"}).json()["application"]["id"]

        for bad_quality in (-0.1, 1.05):
            payload = _valid_contract_payload(app_id)
            payload["hard_constraints"]["min_quality_score"] = bad_quality
            res = client.post("/api/contracts", json=payload)
            assert res.status_code == 422
            assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_negative_preference_weights_rejected(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        app_id = client.post("/api/applications", json={"name": "Support App"}).json()["application"]["id"]
        payload = _valid_contract_payload(app_id)
        payload["soft_preferences"] = {
            "cost_weight": -0.1,
            "latency_weight": 0.6,
            "quality_weight": 0.5,
        }

        res = client.post("/api/contracts", json=payload)
        assert res.status_code == 422
        assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_preference_weights_not_summing_to_one_rejected(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        app_id = client.post("/api/applications", json={"name": "Support App"}).json()["application"]["id"]
        payload = _valid_contract_payload(app_id)
        payload["soft_preferences"] = {
            "cost_weight": 0.50,
            "latency_weight": 0.25,
            "quality_weight": 0.15,
        }

        res = client.post("/api/contracts", json=payload)
        assert res.status_code == 422
        assert res.json()["error"]["code"] == "VALIDATION_ERROR"

        # Floating-point tolerance check (0.3333333 + 0.3333333 + 0.3333334 == 1.0)
        payload["soft_preferences"] = {
            "cost_weight": 0.3333333,
            "latency_weight": 0.3333333,
            "quality_weight": 0.3333334,
        }
        ok_res = client.post("/api/contracts", json=payload)
        assert ok_res.status_code == 201


def test_contract_versioning_preserves_historical_versions_and_lists_by_app(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        app_id = client.post("/api/applications", json={"name": "Support App"}).json()["application"]["id"]

        v1_res = client.post("/api/contracts", json=_valid_contract_payload(app_id))
        assert v1_res.status_code == 201
        v1 = v1_res.json()["contract"]
        assert v1["version"] == 1

        v2_res = client.put(
            f"/api/contracts/{v1['id']}",
            json={
                "hard_constraints": {
                    "max_cost_per_request": 0.02,
                    "max_latency_ms": 1500,
                    "min_quality_score": 0.90,
                    "allowed_providers": ["google", "openai"],
                    "required_capabilities": ["chat"],
                    "privacy_requirements": ["no_training"],
                },
                "soft_preferences": {
                    "cost_weight": 0.50,
                    "latency_weight": 0.30,
                    "quality_weight": 0.20,
                },
            },
        )
        assert v2_res.status_code == 201
        v2 = v2_res.json()["contract"]
        assert v2["id"] != v1["id"]
        assert v2["version"] == 2
        assert v2["contract_name"] == v1["contract_name"]
        assert v2["hard_constraints"]["max_cost_per_request"] == 0.02

        # Verify historical v1 is completely unchanged and independently retrievable
        v1_check = client.get(f"/api/contracts/{v1['id']}")
        assert v1_check.status_code == 200
        assert v1_check.json()["contract"]["version"] == 1
        assert v1_check.json()["contract"]["hard_constraints"]["max_cost_per_request"] == 0.01

        # Verify v2 is independently retrievable
        v2_check = client.get(f"/api/contracts/{v2['id']}")
        assert v2_check.status_code == 200
        assert v2_check.json()["contract"]["version"] == 2

        # Verify retrieval by application returns both versions in order
        by_app = client.get(f"/api/applications/{app_id}/contracts")
        assert by_app.status_code == 200
        contracts = by_app.json()["contracts"]
        assert [c["version"] for c in contracts] == [1, 2]
        assert [c["id"] for c in contracts] == [v1["id"], v2["id"]]


def test_nonexistent_application_and_contract_handling(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path)

    with TestClient(app) as client:
        missing_app = client.get("/api/applications/app_missing")
        assert missing_app.status_code == 404
        assert missing_app.json()["error"]["code"] == "APPLICATION_NOT_FOUND"

        missing_app_contracts = client.get("/api/applications/app_missing/contracts")
        assert missing_app_contracts.status_code == 404
        assert missing_app_contracts.json()["error"]["code"] == "APPLICATION_NOT_FOUND"

        create_for_missing = client.post(
            "/api/contracts",
            json=_valid_contract_payload("app_missing"),
        )
        assert create_for_missing.status_code == 404
        assert create_for_missing.json()["error"]["code"] == "APPLICATION_NOT_FOUND"

        missing_contract = client.get("/api/contracts/ctr_missing")
        assert missing_contract.status_code == 404
        assert missing_contract.json()["error"]["code"] == "CONTRACT_NOT_FOUND"

        update_missing = client.put(
            "/api/contracts/ctr_missing",
            json={
                "hard_constraints": _valid_contract_payload("app_missing")["hard_constraints"],
                "soft_preferences": _valid_contract_payload("app_missing")["soft_preferences"],
            },
        )
        assert update_missing.status_code == 404
        assert update_missing.json()["error"]["code"] == "CONTRACT_NOT_FOUND"


def test_concurrent_contract_version_creation_produces_unique_versions(tmp_path: Path) -> None:
    app = _build_test_app(tmp_path, db_name="concurrent.db")

    with TestClient(app) as client:
        app_id = client.post("/api/applications", json={"name": "Concurrent App"}).json()["application"]["id"]
        payload = _valid_contract_payload(app_id)

        async def create_three():
            return await asyncio.gather(
                app.state.db.create_contract(
                    application_id=app_id,
                    contract_name=payload["contract_name"],
                    hard_constraints=payload["hard_constraints"],
                    soft_preferences=payload["soft_preferences"],
                ),
                app.state.db.create_contract(
                    application_id=app_id,
                    contract_name=payload["contract_name"],
                    hard_constraints=payload["hard_constraints"],
                    soft_preferences=payload["soft_preferences"],
                ),
                app.state.db.create_contract(
                    application_id=app_id,
                    contract_name=payload["contract_name"],
                    hard_constraints=payload["hard_constraints"],
                    soft_preferences=payload["soft_preferences"],
                ),
            )

        results = asyncio.run(create_three())
        assert sorted(r["version"] for r in results) == [1, 2, 3]
