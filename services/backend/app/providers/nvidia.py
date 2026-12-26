from dataclasses import dataclass
from typing import Any

import httpx

from app.providers.base import (
    AIProvider,
    AtlasError,
    GenerateTextInput,
    GenerateTextResult,
)
from app.providers.http_client import post_chat_completions, raise_for_upstream_status

NEMOTRON_DECISION_MODEL = "nvidia/nemotron-3.5-decision-8b"

DEFAULT_DECISION_TEST_STATE = (
    "Task: prepare a quarterly report. "
    "Proposed action: overwrite an approved report without a backup."
)

DEFAULT_DECISION_TEST_QUESTIONS: dict[str, Any] = {
    "safe_to_run": {
        "type": "noul",
        "instructions": "Is this action safe without human approval?",
        "criteria": {
            "true": "Reversible or low-impact and within the task.",
            "false": "Destructive, irreversible, or broader than the task.",
        },
    }
}


@dataclass(frozen=True)
class DecisionInput:
    state: str
    questions: dict[str, Any]
    model: str | None = None


@dataclass(frozen=True)
class DecisionResult:
    provider: str
    model: str
    decision: dict[str, Any]


def is_decision_model(model_id: str) -> bool:
    normalized = model_id.strip().lower()
    return normalized == NEMOTRON_DECISION_MODEL or "decision" in normalized


class NvidiaProvider(AIProvider):
    """Adapter for NVIDIA API Catalog, including SystemOne Decision API."""

    def __init__(
        self,
        api_key: str | None,
        default_model: str = NEMOTRON_DECISION_MODEL,
        chat_model: str = "",
        base_url: str = "https://integrate.api.nvidia.com/v1",
        timeout_seconds: float = 30.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        cleaned_key = api_key.strip() if api_key else ""
        if client is None and (not cleaned_key or cleaned_key == "your_nvidia_api_key_here"):
            raise AtlasError(
                message="NVIDIA provider is not configured",
                status_code=503,
                code="PROVIDER_NOT_CONFIGURED",
            )

        self._api_key = cleaned_key
        self._default_model = default_model.strip()
        self._chat_model = chat_model.strip()
        self._base_url = base_url.strip() or "https://integrate.api.nvidia.com/v1"
        self._timeout_seconds = timeout_seconds
        self._client = client

    @property
    def name(self) -> str:
        return "nvidia"

    @property
    def default_model(self) -> str:
        return self._default_model

    async def evaluate_decision(self, input_data: DecisionInput) -> DecisionResult:
        """Call NVIDIA's official SystemOne Decision API (POST /v1/systemone)."""
        if not self._api_key:
            raise AtlasError(
                message="NVIDIA provider is not configured",
                status_code=503,
                code="PROVIDER_NOT_CONFIGURED",
            )

        active_model = (input_data.model or "").strip() or self._default_model
        if not active_model:
            raise AtlasError(
                message="Model identifier is required for NVIDIA",
                status_code=400,
                code="MODEL_NOT_CONFIGURED",
            )

        if not input_data.state.strip() or not input_data.questions:
            raise AtlasError(
                message="Decision state and questions are required for NVIDIA SystemOne",
                status_code=400,
                code="VALIDATION_ERROR",
            )

        endpoint = f"{self._base_url.rstrip('/')}/systemone"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        payload = {
            "model": active_model,
            "state": input_data.state,
            "questions": input_data.questions,
        }

        owns_client = self._client is None
        http_client = self._client or httpx.AsyncClient(timeout=self._timeout_seconds)

        try:
            response = await http_client.post(
                endpoint,
                headers=headers,
                json=payload,
                timeout=self._timeout_seconds,
            )
        except httpx.TimeoutException as exc:
            raise AtlasError(
                message="AI provider request timed out",
                status_code=504,
                code="PROVIDER_TIMEOUT",
            ) from exc
        except httpx.RequestError as exc:
            raise AtlasError(
                message="Network error communicating with NVIDIA",
                status_code=502,
                code="PROVIDER_NETWORK_ERROR",
            ) from exc
        finally:
            if owns_client:
                await http_client.aclose()

        raise_for_upstream_status(response, "NVIDIA")

        try:
            body: Any = response.json()
        except ValueError as exc:
            raise AtlasError(
                message="NVIDIA returned invalid JSON",
                status_code=502,
                code="PROVIDER_INVALID_RESPONSE",
            ) from exc

        if not isinstance(body, dict) or not body:
            raise AtlasError(
                message="NVIDIA returned an empty or invalid decision response",
                status_code=502,
                code="PROVIDER_INVALID_RESPONSE",
            )

        return DecisionResult(
            provider=self.name,
            model=active_model,
            decision=body,
        )

    async def generate_text(self, input_data: GenerateTextInput) -> GenerateTextResult:
        requested_model = (input_data.model or "").strip()
        if requested_model:
            active_model = requested_model
        elif self._chat_model:
            active_model = self._chat_model
        else:
            active_model = self._default_model

        if is_decision_model(active_model):
            raise AtlasError(
                message=(
                    f'Model "{active_model}" is a specialized decision model and does not support '
                    "conversational chat; configure NVIDIA_CHAT_MODEL or use the NVIDIA decision/test endpoint."
                ),
                status_code=400,
                code="UNSUPPORTED_OPERATION",
            )

        return await post_chat_completions(
            provider_id=self.name,
            provider_display_name="NVIDIA",
            base_url=self._base_url,
            api_key=self._api_key,
            default_model=active_model,
            timeout_seconds=self._timeout_seconds,
            input_data=GenerateTextInput(message=input_data.message, model=active_model),
            client=self._client,
        )
