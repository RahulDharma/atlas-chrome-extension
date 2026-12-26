from fastapi import APIRouter, Request

from app.db.database import Database
from app.providers.registry import ProviderRegistry
from app.schemas.routing import RoutingExecuteRequest, RoutingExecuteResponse
from app.services.routing_service import RoutingService

router = APIRouter(tags=["routing"])


@router.post("/routing/execute", response_model=RoutingExecuteResponse)
async def execute_routing(
    payload: RoutingExecuteRequest,
    request: Request,
) -> RoutingExecuteResponse:
    db: Database = request.app.state.db
    registry: ProviderRegistry = request.app.state.registry
    service = RoutingService(db=db, registry=registry)
    return await service.execute(payload)
