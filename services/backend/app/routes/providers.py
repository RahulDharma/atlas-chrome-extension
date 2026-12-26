import json

from fastapi import APIRouter, Body, Request

from app.providers.base import GenerateTextInput
from app.providers.nvidia import (
    DEFAULT_DECISION_TEST_QUESTIONS,
    DEFAULT_DECISION_TEST_STATE,
    DecisionInput,
    NvidiaProvider,
    is_decision_model,
)
from app.providers.registry import ProviderRegistry
from app.schemas.chat import (
    ProviderItem,
    ProvidersResponse,
    ProviderTestRequest,
    ProviderTestResponse,
)

router = APIRouter(tags=["providers"])


@router.get("/providers", response_model=ProvidersResponse)
async def get_providers(request: Request) -> ProvidersResponse:
    registry: ProviderRegistry = request.app.state.registry
    providers = [
        ProviderItem(
            id=item.id,
            name=item.name,
            configured=item.configured,
            adapter_status=item.resolved_adapter_status(),
            default_model=item.default_model,
            type=item.type,
            supported_features=list(item.supported_features),
        )
        for item in registry.list_providers()
    ]
    return ProvidersResponse(success=True, providers=providers)


@router.post(
    "/providers/{provider_name}/test",
    response_model=ProviderTestResponse,
    response_model_exclude_none=True,
)
async def test_provider(
    provider_name: str,
    request: Request,
    payload: ProviderTestRequest | None = Body(default=None),
) -> ProviderTestResponse:
    registry: ProviderRegistry = request.app.state.registry
    provider = registry.get(provider_name.strip().lower())
    test_payload = payload or ProviderTestRequest()

    if isinstance(provider, NvidiaProvider):
        target_model = (test_payload.model or "").strip() or provider.default_model
        if (
            is_decision_model(target_model)
            or test_payload.state is not None
            or test_payload.questions is not None
        ):
            decision_result = await provider.evaluate_decision(
                DecisionInput(
                    state=test_payload.state or DEFAULT_DECISION_TEST_STATE,
                    questions=test_payload.questions or DEFAULT_DECISION_TEST_QUESTIONS,
                    model=test_payload.model,
                )
            )
            return ProviderTestResponse(
                success=True,
                provider=decision_result.provider,
                model=decision_result.model,
                status="ok",
                response=json.dumps(decision_result.decision),
                decision=decision_result.decision,
            )

    result = await provider.generate_text(
        GenerateTextInput(
            message=test_payload.prompt,
            model=test_payload.model,
        )
    )
    return ProviderTestResponse(
        success=True,
        provider=result.provider,
        model=result.model,
        status="ok",
        response=result.response,
    )
