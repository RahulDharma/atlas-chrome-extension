import asyncio
from typing import Any

from google import genai

from app.providers.base import (
    AIProvider,
    AtlasError,
    GenerateTextInput,
    GenerateTextResult,
)


class GeminiProvider(AIProvider):
    def __init__(
        self,
        api_key: str | None,
        default_model: str = "gemini-2.5-flash",
        timeout_seconds: float = 30.0,
        client: Any | None = None,
    ) -> None:
        cleaned_key = api_key.strip() if api_key else ""
        if client is None and (not cleaned_key or cleaned_key == "your_gemini_api_key_here"):
            raise AtlasError(
                message="Gemini provider is not configured",
                status_code=503,
                code="PROVIDER_NOT_CONFIGURED",
            )

        self._default_model = default_model.strip() or "gemini-2.5-flash"
        self._timeout_seconds = timeout_seconds
        self._client = client if client is not None else genai.Client(api_key=cleaned_key)

    @property
    def name(self) -> str:
        return "gemini"

    async def generate_text(self, input_data: GenerateTextInput) -> GenerateTextResult:
        active_model = (input_data.model or "").strip() or self._default_model

        try:
            response = await asyncio.wait_for(
                asyncio.to_thread(
                    self._client.models.generate_content,
                    model=active_model,
                    contents=input_data.message,
                ),
                timeout=self._timeout_seconds,
            )
        except TimeoutError as exc:
            raise AtlasError(
                message="AI provider request timed out",
                status_code=504,
                code="PROVIDER_TIMEOUT",
            ) from exc
        except AtlasError:
            raise
        except Exception as exc:
            raise AtlasError(
                message="AI provider request failed",
                status_code=502,
                code="PROVIDER_ERROR",
            ) from exc

        raw_text = getattr(response, "text", None)
        normalized = raw_text.strip() if isinstance(raw_text, str) else ""
        if not normalized:
            raise AtlasError(
                message="AI provider returned an empty response",
                status_code=502,
                code="PROVIDER_EMPTY_RESPONSE",
            )

        usage_meta = getattr(response, "usage_metadata", None)
        prompt_tokens = getattr(usage_meta, "prompt_token_count", None)
        candidates_tokens = getattr(usage_meta, "candidates_token_count", None)

        return GenerateTextResult(
            provider=self.name,
            model=active_model,
            response=normalized,
            input_tokens=prompt_tokens if isinstance(prompt_tokens, int) else None,
            output_tokens=candidates_tokens if isinstance(candidates_tokens, int) else None,
        )
