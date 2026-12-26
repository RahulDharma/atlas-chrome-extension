from fastapi import APIRouter, Request

from app.db.database import Database
from app.schemas.evaluation import (
    ConstraintEvaluationRequest,
    ConstraintEvaluationResponse,
)
from app.services.constraint_evaluator import ConstraintEvaluator

router = APIRouter(tags=["evaluations"])


@router.post("/evaluations/constraints", response_model=ConstraintEvaluationResponse)
async def evaluate_constraints(
    payload: ConstraintEvaluationRequest,
    request: Request,
) -> ConstraintEvaluationResponse:
    db: Database = request.app.state.db
    evaluator = ConstraintEvaluator(db)
    return await evaluator.evaluate(payload)
