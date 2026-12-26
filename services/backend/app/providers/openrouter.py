import httpx

from app.providers.base import (
    AIProvider,
    AtlasError,
    GenerateTextInput,
    GenerateTextResult,
)
from app.providers.http_client import post_chat_completions


class OpenRouterProvider(AIProvider):
    """Adapter for OpenRouter multi-model gateway (openrouter.ai)."""

    def __init__(
        self,
        api_key: str | None,
        default_model: str = "openai/gpt-4o-mini",
        base_url: str = "https://openrouter.ai/api/v1",
        timeout_seconds: float = 30.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        cleaned_key = api_key.strip() if api_key else ""
        if client is None and (not cleaned_key or cleaned_key == "your_openrouter_api_key_here"):
            raise AtlasError(
                message="OpenRouter provider is not configured",
                status_code=503,
                code="PROVIDER_NOT_CONFIGURED",
            )

        self._api_key = cleaned_key
        self._default_model = default_model.strip()
        self._base_url = base_url.strip() or "https://openrouter.ai/api/v1"
        self._timeout_seconds = timeout_seconds
        self._client = client

    @property
    def name(self) -> str:
        return "openrouter"

    async def generate_text(self, input_data: GenerateTextInput) -> GenerateTextResult:
        return await post_chat_completions(
            provider_id=self.name,
            provider_display_name="OpenRouter",
            base_url=self._base_url,
            api_key=self._api_key,
            default_model=self._default_model,
            timeout_seconds=self._timeout_seconds,
            input_data=input_data,
            extra_headers={
                "HTTP-Referer": "https://github.com/RahulDharma/atlas-chrome-extension",
                "X-Title": "ATLAS",
            },
            client=self._client,
        )
