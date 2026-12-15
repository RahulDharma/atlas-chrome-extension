import asyncio
import time
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.providers.base import ProviderMetadata
from app.providers.gemini import GeminiProvider
from app.providers.registry import ProviderRegistry


class _FakeModels:
    def __init__(self, reply_text: str = "Mocked Gemini reply", delay: float = 0.0, error: Exception | None = None) -> None:
        self._reply_text = reply_text
        self._delay = delay
        self._error = error
        self.calls: list[dict[str, str]] = []

    def generate_content(self, *, model: str, contents: str) -> SimpleNamespace:
        self.calls.append({"model": model, "contents": contents})
        if self._delay > 0:
            time.sleep(self._delay)
        if self._error is not None:
            raise self._error
        return SimpleNamespace(text=self._reply_text)


class _FakeGenAIClient:
    def __init__(self, models: _FakeModels) -> None:
        self.models = models


def _build_mocked_app(tmp_path: Path, models: _FakeModels, timeout_seconds: float = 5.0):
    settings = Settings(
        GEMINI_API_KEY="mock-key",
        GEMINI_MODEL="gemini-2.5-flash",
        GEMINI_TIMEOUT_SECONDS=timeout_seconds,
        DATABASE_PATH=str(tmp_path / "chat.db"),
    )
    registry = ProviderRegistry(default_provider_id="gemini")
    registry.register(
        metadata=ProviderMetadata(
            id="gemini",
            name="Google Gemini",
            configured=True,
            default_model=settings.gemini_model,
            type="cloud",
        ),
        factory=lambda: GeminiProvider(
            api_key=settings.gemini_api_key,
            default_model=settings.gemini_model,
            timeout_seconds=settings.gemini_timeout_seconds,
            client=_FakeGenAIClient(models),
        ),
    )
    return create_app(settings=settings, registry=registry)


def test_chat_rejects_empty_message(tmp_path: Path) -> None:
    models = _FakeModels()
    app = _build_mocked_app(tmp_path, models)

    with TestClient(app) as client:
        response = client.post("/api/chat", json={"message": "   ", "conversation_id": None})

    assert response.status_code == 422
    assert response.json()["success"] is False
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert len(models.calls) == 0


def test_chat_missing_gemini_api_key_returns_503(tmp_path: Path) -> None:
    settings = Settings(
        GEMINI_API_KEY=None,
        GEMINI_MODEL="gemini-2.5-flash",
        DATABASE_PATH=str(tmp_path / "missing_key.db"),
    )
    app = create_app(settings=settings)

    with TestClient(app) as client:
        response = client.post(
            "/api/chat",
            json={"message": "Explain Python decorators", "conversation_id": None},
        )

    assert response.status_code == 503
    assert response.json() == {
        "success": False,
        "error": {
            "code": "PROVIDER_NOT_CONFIGURED",
            "message": "Google Gemini provider is not configured",
        },
    }


def test_chat_success_and_sqlite_persistence(tmp_path: Path) -> None:
    models = _FakeModels(reply_text="  Decorators wrap functions cleanly.  ")
    app = _build_mocked_app(tmp_path, models)

    with TestClient(app) as client:
        first = client.post(
            "/api/chat",
            json={"message": "Explain Python decorators", "conversation_id": None},
        )
        assert first.status_code == 200
        first_body = first.json()
        conv_id = first_body["conversation_id"]
        assert first_body == {
            "success": True,
            "provider": "gemini",
            "model": "gemini-2.5-flash",
            "conversation_id": conv_id,
            "response": "Decorators wrap functions cleanly.",
        }

        second = client.post(
            "/api/chat",
            json={"message": "Give a short example", "conversation_id": conv_id},
        )
        assert second.status_code == 200
        assert second.json()["conversation_id"] == conv_id

        stored_messages = asyncio.run(app.state.db.get_conversation_messages(conv_id))

    assert len(stored_messages) == 4
    assert [m["role"] for m in stored_messages] == ["user", "assistant", "user", "assistant"]
    assert stored_messages[0]["content"] == "Explain Python decorators"
    assert stored_messages[1]["content"] == "Decorators wrap functions cleanly."
    assert stored_messages[1]["provider"] == "gemini"
    assert stored_messages[1]["model"] == "gemini-2.5-flash"
    assert stored_messages[2]["content"] == "Give a short example"


def test_chat_provider_failure_returns_safe_502(tmp_path: Path) -> None:
    models = _FakeModels(error=RuntimeError("Internal upstream secret failure"))
    app = _build_mocked_app(tmp_path, models)

    with TestClient(app) as client:
        response = client.post(
            "/api/chat",
            json={"message": "Trigger error", "conversation_id": None},
        )

    assert response.status_code == 502
    assert response.json() == {
        "success": False,
        "error": {
            "code": "PROVIDER_ERROR",
            "message": "AI provider request failed",
        },
    }
    assert "Internal upstream secret failure" not in response.text
