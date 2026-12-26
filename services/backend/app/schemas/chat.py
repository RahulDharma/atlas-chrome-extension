from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

MAX_MESSAGE_LENGTH = 10_000
MAX_CONVERSATION_ID_LENGTH = 128
MAX_MODEL_LENGTH = 160

ProviderName = Literal["gemini", "nvidia", "openrouter", "groq"]


class ChatRequest(BaseModel):
    message: str = Field(..., max_length=MAX_MESSAGE_LENGTH)
    conversation_id: str | None = Field(default=None, max_length=MAX_CONVERSATION_ID_LENGTH)
    provider: ProviderName | None = Field(default=None)
    model: str | None = Field(default=None, max_length=MAX_MODEL_LENGTH)

    @field_validator("message")
    @classmethod
    def validate_non_empty_message(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Message cannot be empty")
        return trimmed

    @field_validator("model")
    @classmethod
    def validate_optional_model(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Model cannot be empty")
        return trimmed


class ChatResponse(BaseModel):
    success: bool = True
    provider: str
    model: str
    conversation_id: str
    response: str


class HealthResponse(BaseModel):
    success: bool = True
    service: str = "atlas-backend"
    status: str = "healthy"


class ProviderItem(BaseModel):
    id: str
    name: str
    configured: bool
    adapter_status: str
    default_model: str
    type: str
    supported_features: list[str]


class ProvidersResponse(BaseModel):
    success: bool = True
    providers: list[ProviderItem]


class ProviderTestRequest(BaseModel):
    model: str | None = Field(default=None, max_length=MAX_MODEL_LENGTH)
    prompt: str = Field(default="Reply with OK.", max_length=500)
    state: str | None = Field(default=None, max_length=MAX_MESSAGE_LENGTH)
    questions: dict[str, Any] | None = Field(default=None)

    @field_validator("prompt")
    @classmethod
    def validate_prompt(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Test prompt cannot be empty")
        return trimmed


class ProviderTestResponse(BaseModel):
    success: bool = True
    provider: str
    model: str
    status: str = "ok"
    response: str
    decision: dict[str, Any] | None = None
