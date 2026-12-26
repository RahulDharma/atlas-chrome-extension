from fastapi import APIRouter, Request

from app.db.database import Database
from app.schemas.ranking import ModelRankingRequest, ModelRankingResponse
from app.services.model_ranker import ModelRanker

router = APIRouter(tags=["rankings"])


@router.post("/rankings/models", response_model=ModelRankingResponse)
async def rank_models(
    payload: ModelRankingRequest,
    request: Request,
) -> ModelRankingResponse:
    db: Database = request.app.state.db
    ranker = ModelRanker(db)
    return await ranker.rank(payload)
