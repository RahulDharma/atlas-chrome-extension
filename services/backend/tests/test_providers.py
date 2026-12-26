from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.providers.base import ProviderMetadata
from app.providers.registry import ProviderRegistry


def test_providers_lists_all_four_unconfigured_by_default(tmp_path: Path) -> None:
    settings = Settings(
        GEMINI_API_KEY=None,
        NVIDIA_API_KEY=None,
        OPENROUTER_API_KEY=None,
        GROQ_API_KEY=None,
        GEMINI_MODEL="gemini-2.5-flash",
        DATABASE_PATH=str(tmp_path / "providers_unconfigured.db"),
    )
    app = create_app(settings=settings)

    with TestClient(app) as client:
        response = client.get("/api/providers")

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert [p["id"] for p in body["providers"]] == [
        "gemini",
        "nvidia",
        "openrouter",
        "groq",
    ]
    for provider in body["providers"]:
        assert provider["configured"] is False
        assert provider["adapter_status"] == "not_configured"
        assert isinstance(provider["supported_features"], list)


def test_providers_when_configured_never_exposes_keys(tmp_path: Path) -> None:
    secrets = {
        "GEMINI_API_KEY": "gem-secret-do-not-leak",
        "NVIDIA_API_KEY": "nvapi-secret-do-not-leak",
        "OPENROUTER_API_KEY": "or-secret-do-not-leak",
        "GROQ_API_KEY": "gsk-secret-do-not-leak",
    }
    settings = Settings(
        **secrets,
        GEMINI_MODEL="gemini-2.5-flash",
        DATABASE_PATH=str(tmp_path / "providers_configured.db"),
    )
    app = create_app(settings=settings)

    with TestClient(app) as client:
        response = client.get("/api/providers")

    assert response.status_code == 200
    body = response.json()
    assert all(p["configured"] is True for p in body["providers"])
    assert all(p["adapter_status"] == "configured" for p in body["providers"])
    for secret in secrets.values():
        assert secret not in response.text


def test_registry_prevents_duplicate_registration() -> None:
    registry = ProviderRegistry()
    meta = ProviderMetadata(
        id="gemini",
        name="Google Gemini",
        configured=False,
        default_model="gemini-2.5-flash",
        type="cloud",
    )
    registry.register(meta)

    with pytest.raises(ValueError, match="already registered"):
        registry.register(meta)


def test_provider_test_endpoint_rejects_unconfigured_and_unknown_providers(tmp_path: Path) -> None:
    settings = Settings(
        GEMINI_API_KEY=None,
        NVIDIA_API_KEY=None,
        OPENROUTER_API_KEY=None,
        GROQ_API_KEY=None,
        DATABASE_PATH=str(tmp_path / "provider_test_unconfigured.db"),
    )
    app = create_app(settings=settings)

    with TestClient(app) as client:
        unconfigured = client.post("/api/providers/nvidia/test")
        assert unconfigured.status_code == 503
        assert unconfigured.json()["error"]["code"] == "PROVIDER_NOT_CONFIGURED"

        unknown = client.post("/api/providers/unknown_provider/test")
        assert unknown.status_code == 404
        assert unknown.json()["error"]["code"] == "PROVIDER_NOT_FOUND"
