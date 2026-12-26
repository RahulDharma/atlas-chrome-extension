from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.evaluation import RejectedModel
from app.schemas.ranking import RankedModel

MAX_PROMPT_LENGTH = 10_000


class RoutingExecuteRequest(BaseModel):
    contract_id: str = Field(..., max_length=128)
    task_category: str = Field(..., max_length=100)
    prompt: str = Field(..., max_length=MAX_PROMPT_LENGTH)
    estimated_input_tokens: int | None = Field(default=None, gt=0)
    estimated_output_tokens: int | None = Field(default=None, gt=0)

    @field_validator("contract_id")
    @classmethod
    def validate_contract_id(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("contract_id cannot be empty")
        return trimmed

    @field_validator("task_category")
    @classmethod
    def validate_task_category(cls, value: str) -> str:
        trimmed = value.strip().lower()
        if not trimmed:
            raise ValueError("task_category cannot be empty")
        return trimmed

    @field_validator("prompt")
    @classmethod
    def validate_prompt(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("prompt cannot be empty")
        return trimmed


class SelectedModelSummary(BaseModel):
    model_id: str
    model_name: str
    provider: str
    provider_model_id: str
    rank: int


class FallbackAttempt(BaseModel):
    model_id: str
    provider: str
    provider_model_id: str
    rank: int
    error_code: str
    error_message: str
    latency_ms: float


class ExecutionMetrics(BaseModel):
    selected_provider: str | None = None
    selected_model: str | None = None
    actual_latency_ms: float | None = None
    estimated_input_tokens: int
    estimated_output_tokens: int
    actual_input_tokens: int | None = None
    actual_output_tokens: int | None = None
    estimated_cost: float | None = None
    actual_cost: float | None = None
    execution_status: Literal["SUCCEEDED", "INFEASIBLE", "FAILED"]
    fallback_attempts: int = 0
    error_code: str | None = None
    error_message: str | None = None


class RoutingExecuteResponse(BaseModel):
    success: bool
    execution_id: str
    contract_id: str
    contract_name: str
    contract_version: int
    task_category: str
    prompt: str
    routing_status: Literal["EXECUTED", "INFEASIBLE"]
    selected_model: SelectedModelSummary | None = None
    provider: str | None = None
    response: str | None = None
    ranking_score: float | None = None
    execution_metrics: ExecutionMetrics
    fallback_history: list[FallbackAttempt] = Field(default_factory=list)
    ranked_models: list[RankedModel] = Field(default_factory=list)
    rejected_models: list[RejectedModel] = Field(default_factory=list)
    total_models_evaluated: int
