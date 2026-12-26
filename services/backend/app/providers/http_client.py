import re
from typing import Any

import httpx

from app.providers.base import AtlasError, GenerateTextInput, GenerateTextResult

_SECRET_PATTERN = re.compile(
    r"(Bearer\s+\S+|nvapi-[A-Za-z0-9_-]+|AIza[A-Za-z0-9_-]+|sk-[A-Za-z0-9_-]+|gsk_[A-Za-z0-9_-]+)",
    re.IGNORECASE,
)


async def post_chat_completions(
    *,
    provider_id: str,
    provider_display_name: str,
    base_url: str,
    api_key: str | None,
    default_model: str,
    timeout_seconds: float,
    input_data: GenerateTextInput,
    extra_headers: dict[str, str] | None = None,
    client: httpx.AsyncClient | None = None,
) -> GenerateTextResult:
    """Shared OpenAI-compatible /chat/completions helper with normalized error handling."""
    cleaned_key = api_key.strip() if api_key else ""
    if not cleaned_key:
        raise AtlasError(
            message=f"{provider_display_name} provider is not configured",
            status_code=503,
            code="PROVIDER_NOT_CONFIGURED",
        )

    active_model = (input_data.model or "").strip() or default_model.strip()
    if not active_model:
        raise AtlasError(
            message=f"Model identifier is required for {provider_display_name}",
            status_code=400,
            code="MODEL_NOT_CONFIGURED",
        )

    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {cleaned_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        **(extra_headers or {}),
    }
    payload = {
        "model": active_model,
        "messages": [{"role": "user", "content": input_data.message}],
    }

    owns_client = client is None
    http_client = client or httpx.AsyncClient(timeout=timeout_seconds)

    try:
        response = await http_client.post(
            endpoint,
            headers=headers,
            json=payload,
            timeout=timeout_seconds,
        )
    except httpx.TimeoutException as exc:
        raise AtlasError(
            message="AI provider request timed out",
            status_code=504,
            code="PROVIDER_TIMEOUT",
        ) from exc
    except httpx.RequestError as exc:
        raise AtlasError(
            message=f"Network error communicating with {provider_display_name}",
            status_code=502,
            code="PROVIDER_NETWORK_ERROR",
        ) from exc
    finally:
        if owns_client:
            await http_client.aclose()

    _raise_for_upstream_status(response, provider_display_name)

    try:
        body: Any = response.json()
    except ValueError as exc:
        raise AtlasError(
            message=f"{provider_display_name} returned invalid JSON",
            status_code=502,
            code="PROVIDER_INVALID_RESPONSE",
        ) from exc

    content = _extract_completion_text(body)
    if not content:
        raise AtlasError(
            message=f"{provider_display_name} returned an empty or invalid response",
            status_code=502,
            code="PROVIDER_INVALID_RESPONSE",
        )

    # OpenRouter and some gateways return the actual underlying model used in body["model"].
    returned_model = body.get("model") if isinstance(body, dict) else None
    actual_model = (
        returned_model.strip()
        if isinstance(returned_model, str) and returned_model.strip()
        else active_model
    )

    usage = body.get("usage") if isinstance(body, dict) else None
    input_tokens = (
        usage.get("prompt_tokens")
        if isinstance(usage, dict) and isinstance(usage.get("prompt_tokens"), int)
        else None
    )
    output_tokens = (
        usage.get("completion_tokens")
        if isinstance(usage, dict) and isinstance(usage.get("completion_tokens"), int)
        else None
    )

    return GenerateTextResult(
        provider=provider_id,
        model=actual_model,
        response=content,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )


def raise_for_upstream_status(
    status_or_response: int | httpx.Response,
    provider_display_name: str,
) -> None:
    _raise_for_upstream_status(status_or_response, provider_display_name)


def _sanitize_upstream_detail(response: httpx.Response | None) -> str | None:
    if response is None:
        return None
    raw_detail: str | None = None
    try:
        data = response.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict) and isinstance(err.get("message"), str):
                raw_detail = err["message"]
            elif isinstance(err, str):
                raw_detail = err
            elif isinstance(data.get("detail"), str):
                raw_detail = data["detail"]
            elif isinstance(data.get("message"), str):
                raw_detail = data["message"]
            elif isinstance(data.get("title"), str):
                raw_detail = data["title"]
    except ValueError:
        text = response.text.strip()
        if text:
            raw_detail = text

    if not raw_detail:
        return None

    cleaned = _SECRET_PATTERN.sub("[REDACTED]", " ".join(raw_detail.split()))
    return cleaned[:200]


def _raise_for_upstream_status(
    status_or_response: int | httpx.Response,
    provider_display_name: str,
) -> None:
    if isinstance(status_or_response, httpx.Response):
        status_code = status_or_response.status_code
        response_obj: httpx.Response | None = status_or_response
    else:
        status_code = status_or_response
        response_obj = None

    if 200 <= status_code < 300:
        return

    detail = _sanitize_upstream_detail(response_obj)
    details: dict[str, object] = {"upstream_status": status_code}
    if detail:
        details["upstream_detail"] = detail

    if (
        provider_display_name == "NVIDIA"
        and detail
        and "degraded" in detail.lower()
        and ("cannot be invoked" in detail.lower() or "degraded function" in detail.lower())
    ):
        raise AtlasError(
            message="NVIDIA hosted function is currently degraded and unavailable",
            status_code=503,
            code="NVIDIA_FUNCTION_DEGRADED",
            details=details,
        )

    if status_code in (401, 403):
        raise AtlasError(
            message=f"Authentication failed for {provider_display_name} (HTTP {status_code})",
            status_code=401,
            code="PROVIDER_AUTH_ERROR",
            details=details,
        )
    if status_code in (400, 404, 422):
        raise AtlasError(
            message=f"Invalid request or unavailable model for {provider_display_name} (HTTP {status_code})",
            status_code=400,
            code="PROVIDER_INVALID_MODEL",
            details=details,
        )
    if status_code == 429:
        raise AtlasError(
            message=f"Rate limit exceeded for {provider_display_name} (HTTP 429)",
            status_code=429,
            code="PROVIDER_RATE_LIMITED",
            details=details,
        )
    if status_code >= 500:
        raise AtlasError(
            message=f"{provider_display_name} upstream server error (HTTP {status_code})",
            status_code=502,
            code="PROVIDER_SERVER_ERROR",
            details=details,
        )
    raise AtlasError(
        message=f"{provider_display_name} request failed (HTTP {status_code})",
        status_code=502,
        code="PROVIDER_ERROR",
        details=details,
    )


def _extract_completion_text(body: Any) -> str:
    if not isinstance(body, dict):
        return ""
    choices = body.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    first = choices[0]
    if not isinstance(first, dict):
        return ""
    message = first.get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    return ""
