from pydantic import BaseModel, Field, field_validator


def _validate_non_empty_string(value: str, field_name: str) -> str:
    trimmed = value.strip()
    if not trimmed:
        raise ValueError(f"{field_name} cannot be empty")
    return trimmed


def _validate_capabilities(values: list[str]) -> list[str]:
    cleaned: list[str] = []
    for item in values:
        trimmed = item.strip()
        if not trimmed:
            raise ValueError("supported_capabilities cannot contain empty values")
        cleaned.append(trimmed)
    return cleaned


class ModelCreateRequest(BaseModel):
    provider: str = Field(..., max_length=64)
    model_name: str = Field(..., max_length=160)
    provider_model_id: str = Field(..., max_length=160)
    supported_capabilities: list[str] = Field(default_factory=list)
    context_window: int | None = Field(default=None, gt=0)
    input_price_per_million_tokens: float = Field(..., ge=0.0)
    output_price_per_million_tokens: float = Field(..., ge=0.0)
    is_active: bool = True

    @field_validator("provider")
    @classmethod
    def validate_provider(cls, value: str) -> str:
        return _validate_non_empty_string(value, "provider").lower()

    @field_validator("model_name")
    @classmethod
    def validate_model_name(cls, value: str) -> str:
        return _validate_non_empty_string(value, "model_name")

    @field_validator("provider_model_id")
    @classmethod
    def validate_provider_model_id(cls, value: str) -> str:
        return _validate_non_empty_string(value, "provider_model_id")

    @field_validator("supported_capabilities")
    @classmethod
    def validate_supported_capabilities(cls, values: list[str]) -> list[str]:
        return _validate_capabilities(values)


class ModelUpdateRequest(BaseModel):
    provider: str | None = Field(default=None, max_length=64)
    model_name: str = Field(..., max_length=160)
    provider_model_id: str = Field(..., max_length=160)
    supported_capabilities: list[str] = Field(default_factory=list)
    context_window: int | None = Field(default=None, gt=0)
    input_price_per_million_tokens: float = Field(..., ge=0.0)
    output_price_per_million_tokens: float = Field(..., ge=0.0)

    @field_validator("provider")
    @classmethod
    def validate_provider(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_non_empty_string(value, "provider").lower()

    @field_validator("model_name")
    @classmethod
    def validate_model_name(cls, value: str) -> str:
        return _validate_non_empty_string(value, "model_name")

    @field_validator("provider_model_id")
    @classmethod
    def validate_provider_model_id(cls, value: str) -> str:
        return _validate_non_empty_string(value, "provider_model_id")

    @field_validator("supported_capabilities")
    @classmethod
    def validate_supported_capabilities(cls, values: list[str]) -> list[str]:
        return _validate_capabilities(values)


class ModelStatusUpdateRequest(BaseModel):
    is_active: bool


class ModelItem(BaseModel):
    id: str
    provider: str
    model_name: str
    provider_model_id: str
    supported_capabilities: list[str]
    context_window: int | None
    input_price_per_million_tokens: float
    output_price_per_million_tokens: float
    is_active: bool
    created_at: str
    updated_at: str


class ModelResponse(BaseModel):
    success: bool = True
    model: ModelItem


class ModelListResponse(BaseModel):
    success: bool = True
    models: list[ModelItem]


class ModelPerformanceUpsertRequest(BaseModel):
    task_category: str = Field(..., max_length=100)
    estimated_latency_ms: float | None = Field(default=None, gt=0.0)
    estimated_quality_score: float | None = Field(default=None, ge=0.0, le=1.0)
    availability_rate: float | None = Field(default=None, ge=0.0, le=1.0)
    observation_count: int = Field(default=0, ge=0)

    @field_validator("task_category")
    @classmethod
    def validate_task_category(cls, value: str) -> str:
        return _validate_non_empty_string(value, "task_category").lower()


class ModelPerformanceItem(BaseModel):
    model_id: str
    task_category: str
    estimated_latency_ms: float | None
    estimated_quality_score: float | None
    availability_rate: float | None
    observation_count: int
    last_updated: str


class ModelPerformanceResponse(BaseModel):
    success: bool = True
    performance: ModelPerformanceItem


class ModelPerformanceListResponse(BaseModel):
    success: bool = True
    performances: list[ModelPerformanceItem]
