from fastapi import APIRouter, Query, Request, status

from app.db.database import Database
from app.providers.base import AtlasError
from app.schemas.model import (
    ModelCreateRequest,
    ModelItem,
    ModelListResponse,
    ModelPerformanceItem,
    ModelPerformanceListResponse,
    ModelPerformanceResponse,
    ModelPerformanceUpsertRequest,
    ModelResponse,
    ModelStatusUpdateRequest,
    ModelUpdateRequest,
)

router = APIRouter(tags=["models"])


@router.post(
    "/models",
    response_model=ModelResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register_model(
    payload: ModelCreateRequest,
    request: Request,
) -> ModelResponse:
    db: Database = request.app.state.db
    created = await db.create_model(
        provider=payload.provider,
        model_name=payload.model_name,
        provider_model_id=payload.provider_model_id,
        supported_capabilities=payload.supported_capabilities,
        context_window=payload.context_window,
        input_price_per_million_tokens=payload.input_price_per_million_tokens,
        output_price_per_million_tokens=payload.output_price_per_million_tokens,
        is_active=payload.is_active,
    )
    return ModelResponse(success=True, model=ModelItem(**created))


@router.get("/models", response_model=ModelListResponse)
async def list_models(
    request: Request,
    provider: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
) -> ModelListResponse:
    db: Database = request.app.state.db
    rows = await db.list_models(provider=provider, is_active=is_active)
    return ModelListResponse(
        success=True,
        models=[ModelItem(**row) for row in rows],
    )


@router.get("/models/{model_id}", response_model=ModelResponse)
async def get_model(model_id: str, request: Request) -> ModelResponse:
    db: Database = request.app.state.db
    row = await db.get_model(model_id)
    if row is None:
        raise AtlasError(
            message=f'Model "{model_id}" not found',
            status_code=404,
            code="MODEL_NOT_FOUND",
        )
    return ModelResponse(success=True, model=ModelItem(**row))


@router.put("/models/{model_id}", response_model=ModelResponse)
async def update_model(
    model_id: str,
    payload: ModelUpdateRequest,
    request: Request,
) -> ModelResponse:
    db: Database = request.app.state.db
    updated = await db.update_model(
        model_id=model_id,
        provider=payload.provider,
        model_name=payload.model_name,
        provider_model_id=payload.provider_model_id,
        supported_capabilities=payload.supported_capabilities,
        context_window=payload.context_window,
        input_price_per_million_tokens=payload.input_price_per_million_tokens,
        output_price_per_million_tokens=payload.output_price_per_million_tokens,
    )
    return ModelResponse(success=True, model=ModelItem(**updated))


@router.patch("/models/{model_id}/status", response_model=ModelResponse)
async def update_model_status(
    model_id: str,
    payload: ModelStatusUpdateRequest,
    request: Request,
) -> ModelResponse:
    db: Database = request.app.state.db
    updated = await db.set_model_status(model_id=model_id, is_active=payload.is_active)
    return ModelResponse(success=True, model=ModelItem(**updated))


@router.put("/models/{model_id}/performance", response_model=ModelPerformanceResponse)
async def upsert_model_performance(
    model_id: str,
    payload: ModelPerformanceUpsertRequest,
    request: Request,
) -> ModelPerformanceResponse:
    db: Database = request.app.state.db
    perf = await db.upsert_model_performance(
        model_id=model_id,
        task_category=payload.task_category,
        estimated_latency_ms=payload.estimated_latency_ms,
        estimated_quality_score=payload.estimated_quality_score,
        availability_rate=payload.availability_rate,
        observation_count=payload.observation_count,
    )
    return ModelPerformanceResponse(
        success=True,
        performance=ModelPerformanceItem(**perf),
    )


@router.get("/models/{model_id}/performance", response_model=ModelPerformanceListResponse)
async def list_model_performance(
    model_id: str,
    request: Request,
) -> ModelPerformanceListResponse:
    db: Database = request.app.state.db
    rows = await db.list_model_performance(model_id=model_id)
    return ModelPerformanceListResponse(
        success=True,
        performances=[ModelPerformanceItem(**row) for row in rows],
    )


@router.get(
    "/models/{model_id}/performance/{task_category}",
    response_model=ModelPerformanceResponse,
)
async def get_model_performance_by_category(
    model_id: str,
    task_category: str,
    request: Request,
) -> ModelPerformanceResponse:
    db: Database = request.app.state.db
    row = await db.get_model_performance_by_category(
        model_id=model_id,
        task_category=task_category,
    )
    if row is None:
        raise AtlasError(
            message=f'Performance estimate for "{task_category}" not found on model "{model_id}"',
            status_code=404,
            code="PERFORMANCE_NOT_FOUND",
        )
    return ModelPerformanceResponse(
        success=True,
        performance=ModelPerformanceItem(**row),
    )
