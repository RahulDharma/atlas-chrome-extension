from fastapi import APIRouter, Request

from app.providers.registry import ProviderRegistry
from app.schemas.chat import ProviderItem, ProvidersResponse

router = APIRouter(tags=["providers"])


@router.get("/providers", response_model=ProvidersResponse)
async def get_providers(request: Request) -> ProvidersResponse:
    registry: ProviderRegistry = request.app.state.registry
    providers = [
        ProviderItem(
            id=item.id,
            name=item.name,
            configured=item.configured,
            default_model=item.default_model,
            type=item.type,
        )
        for item in registry.list_providers()
    ]
    return ProvidersResponse(success=True, providers=providers)
