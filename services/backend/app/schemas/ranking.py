from typing import Literal

from pydantic import BaseModel

from app.schemas.evaluation import ConstraintEvaluationRequest, RejectedModel


class ModelRankingRequest(ConstraintEvaluationRequest):
    """Uses the exact same validated inputs as ConstraintEvaluationRequest."""


class ObjectiveScores(BaseModel):
    cost_score: float
    latency_score: float
    quality_score: float


class RankedModel(BaseModel):
    rank: int
    model_id: str
    provider: str
    model_name: str
    total_score: float
    objective_scores: ObjectiveScores
    estimated_cost: float
    estimated_latency_ms: float | None
    estimated_quality_score: float | None


class ModelRankingResponse(BaseModel):
    success: bool = True
    contract_id: str
    contract_name: str
    contract_version: int
    task_category: str
    status: Literal["FEASIBLE", "INFEASIBLE"]
    ranked_models: list[RankedModel]
    rejected_models: list[RejectedModel]
    total_models_evaluated: int
