from pydantic import BaseModel, Field, field_validator


class QualityEvaluationInput(BaseModel):
    execution_id: str = Field(..., max_length=128)
    quality_score: float = Field(..., ge=0.0, le=1.0)

    @field_validator("execution_id")
    @classmethod
    def validate_execution_id(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("execution_id cannot be empty")
        return trimmed


class FeedbackProcessRequest(BaseModel):
    alpha: float = Field(default=0.2, gt=0.0, le=1.0)
    quality_evaluations: list[QualityEvaluationInput] = Field(default_factory=list)


class FeedbackProcessResponse(BaseModel):
    success: bool = True
    run_id: str
    alpha: float
    total_logs_examined: int
    valid_observations_processed: int
    observations_skipped: int
    models_updated: int
    task_categories_updated: int
    processed_at: str


class FeedbackSummaryResponse(BaseModel):
    success: bool = True
    total_execution_logs_examined: int
    valid_observations_processed: int
    observations_skipped: int
    models_updated: int
    task_categories_updated: int
    last_processing_timestamp: str | None


class FeedbackModelCategoryItem(BaseModel):
    task_category: str
    estimated_latency_ms: float | None
    availability_rate: float | None
    estimated_quality_score: float | None
    observation_count: int
    last_updated: str


class FeedbackModelResponse(BaseModel):
    success: bool = True
    model_id: str
    provider: str
    model_name: str
    is_active: bool
    categories: list[FeedbackModelCategoryItem]
