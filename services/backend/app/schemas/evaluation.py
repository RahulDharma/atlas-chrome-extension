from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class ConstraintEvaluationRequest(BaseModel):
    contract_id: str = Field(..., max_length=128)
    task_category: str = Field(..., max_length=100)
    estimated_input_tokens: int = Field(..., gt=0)
    estimated_output_tokens: int = Field(..., gt=0)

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


class RejectionReason(BaseModel):
    code: str
    description: str
    actual_value: Any | None = None
    required_value: Any | None = None


class EligibleModel(BaseModel):
    model_id: str
    provider: str
    model_name: str
    estimated_cost: float
    estimated_latency_ms: float
    estimated_quality_score: float


class RejectedModel(BaseModel):
    model_id: str
    provider: str
    model_name: str
    rejection_reasons: list[RejectionReason]


class ConstraintEvaluationResponse(BaseModel):
    success: bool = True
    contract_id: str
    contract_name: str
    contract_version: int
    task_category: str
    status: Literal["FEASIBLE", "INFEASIBLE"]
    eligible_models: list[EligibleModel]
    rejected_models: list[RejectedModel]
    total_models_evaluated: int
