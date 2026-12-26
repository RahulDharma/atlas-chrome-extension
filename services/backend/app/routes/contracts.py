from fastapi import APIRouter, Request, status

from app.db.database import Database
from app.providers.base import AtlasError
from app.schemas.contract import (
    ContractCreateRequest,
    ContractItem,
    ContractListResponse,
    ContractResponse,
    ContractUpdateRequest,
)

router = APIRouter(tags=["contracts"])


@router.post(
    "/contracts",
    response_model=ContractResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_contract(
    payload: ContractCreateRequest,
    request: Request,
) -> ContractResponse:
    db: Database = request.app.state.db
    created = await db.create_contract(
        application_id=payload.application_id,
        contract_name=payload.contract_name,
        hard_constraints=payload.hard_constraints.model_dump(),
        soft_preferences=payload.soft_preferences.model_dump(),
    )
    return ContractResponse(
        success=True,
        contract=ContractItem(**created),
    )


@router.get("/contracts/{contract_id}", response_model=ContractResponse)
async def get_contract(contract_id: str, request: Request) -> ContractResponse:
    db: Database = request.app.state.db
    row = await db.get_contract(contract_id)
    if row is None:
        raise AtlasError(
            message=f'Contract "{contract_id}" not found',
            status_code=404,
            code="CONTRACT_NOT_FOUND",
        )
    return ContractResponse(
        success=True,
        contract=ContractItem(**row),
    )


@router.get(
    "/applications/{application_id}/contracts",
    response_model=ContractListResponse,
)
async def list_application_contracts(
    application_id: str,
    request: Request,
) -> ContractListResponse:
    db: Database = request.app.state.db
    rows = await db.list_application_contracts(application_id)
    return ContractListResponse(
        success=True,
        contracts=[ContractItem(**row) for row in rows],
    )


@router.put(
    "/contracts/{contract_id}",
    response_model=ContractResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_contract_version(
    contract_id: str,
    payload: ContractUpdateRequest,
    request: Request,
) -> ContractResponse:
    db: Database = request.app.state.db
    created = await db.create_contract_version(
        contract_id=contract_id,
        contract_name=payload.contract_name,
        hard_constraints=payload.hard_constraints.model_dump(),
        soft_preferences=payload.soft_preferences.model_dump(),
    )
    return ContractResponse(
        success=True,
        contract=ContractItem(**created),
    )
