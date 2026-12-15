from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


def test_providers_when_gemini_is_unconfigured(tmp_path: Path) -> None:
    settings = Settings(
        GEMINI_API_KEY=None,
        GEMINI_MODEL="gemini-2.5-flash",
        DATABASE_PATH=str(tmp_path / "providers_unconfigured.db"),
    )
    app = create_app(settings=settings)

    with TestClient(app) as client:
        response = client.get("/api/providers")

    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "providers": [
            {
                "id": "gemini",
                "name": "Google Gemini",
                "configured": False,
                "default_model": "gemini-2.5-flash",
                "type": "cloud",
            }
        ],
    }


def test_providers_when_gemini_is_configured_never_exposes_key(tmp_path: Path) -> None:
    fake_secret = "test-secret-do-not-leak"
    settings = Settings(
        GEMINI_API_KEY=fake_secret,
        GEMINI_MODEL="gemini-2.5-flash",
        DATABASE_PATH=str(tmp_path / "providers_configured.db"),
    )
    app = create_app(settings=settings)

    with TestClient(app) as client:
        response = client.get("/api/providers")

    assert response.status_code == 200
    body = response.json()
    assert body["providers"][0]["configured"] is True
    assert fake_secret not in response.text
