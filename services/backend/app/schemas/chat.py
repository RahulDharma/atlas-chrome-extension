from pydantic import BaseModel, Field, field_validator

MAX_MESSAGE_LENGTH = 10_000
MAX_CONVERSATION_ID_LENGTH = 128
MAX_MODEL_LENGTH = 120


class ChatRequest(BaseModel):
    message: str = Field(..., max_length=MAX_MESSAGE_LENGTH)
    conversation_id: str | None = Field(default=None, max_length=MAX_CONVERSATION_ID_LENGTH)
    model: str | None = Field(default=None, max_length=MAX_MODEL_LENGTH)

    @field_validator("message")
    @classmethod
    def validate_non_empty_message(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Message cannot be empty")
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
    default_model: str
    type: str


class ProvidersResponse(BaseModel):
    success: bool = True
    providers: list[ProviderItem]
