from fastapi import APIRouter, Body, Request

from app.db.database import Database
from app.schemas.feedback import (
    FeedbackModelResponse,
    FeedbackProcessRequest,
    FeedbackProcessResponse,
    FeedbackSummaryResponse,
)
from app.services.adaptive_optimizer import AdaptiveOptimizer

router = APIRouter(tags=["feedback"])


@router.post("/feedback/process", response_model=FeedbackProcessResponse)
async def process_feedback(
    request: Request,
    payload: FeedbackProcessRequest | None = Body(default=None),
) -> FeedbackProcessResponse:
    db: Database = request.app.state.db
    optimizer = AdaptiveOptimizer(db)
    return await optimizer.process_feedback(payload or FeedbackProcessRequest())


@router.get("/feedback/summary", response_model=FeedbackSummaryResponse)
async def get_feedback_summary(request: Request) -> FeedbackSummaryResponse:
    db: Database = request.app.state.db
    optimizer = AdaptiveOptimizer(db)
    return await optimizer.get_summary()


@router.get("/feedback/models/{model_id}", response_model=FeedbackModelResponse)
async def get_model_feedback(
    model_id: str,
    request: Request,
) -> FeedbackModelResponse:
    db: Database = request.app.state.db
    optimizer = AdaptiveOptimizer(db)
    return await optimizer.get_model_feedback(model_id)
