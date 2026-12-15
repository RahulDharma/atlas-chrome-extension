from fastapi import APIRouter

from app.schemas.chat import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def get_health() -> HealthResponse:
    return HealthResponse(
        success=True,
        service="atlas-backend",
        status="healthy",
    )
