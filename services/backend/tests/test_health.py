from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_health_endpoint(tmp_path: Path) -> None:
    settings = Settings(
        GEMINI_API_KEY=None,
        DATABASE_PATH=str(tmp_path / "health.db"),
    )
    app = create_app(settings=settings)

    with TestClient(app) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "service": "atlas-backend",
        "status": "healthy",
    }
