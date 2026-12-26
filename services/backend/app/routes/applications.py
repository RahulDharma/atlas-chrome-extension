from fastapi import APIRouter, Request, status

from app.db.database import Database
from app.providers.base import AtlasError
from app.schemas.application import (
    ApplicationCreateRequest,
    ApplicationItem,
    ApplicationListResponse,
    ApplicationResponse,
)

router = APIRouter(tags=["applications"])


@router.post(
    "/applications",
    response_model=ApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_application(
    payload: ApplicationCreateRequest,
    request: Request,
) -> ApplicationResponse:
    db: Database = request.app.state.db
    created = await db.create_application(
        name=payload.name,
        description=payload.description,
    )
    return ApplicationResponse(
        success=True,
        application=ApplicationItem(**created),
    )


@router.get("/applications", response_model=ApplicationListResponse)
async def list_applications(request: Request) -> ApplicationListResponse:
    db: Database = request.app.state.db
    rows = await db.list_applications()
    return ApplicationListResponse(
        success=True,
        applications=[ApplicationItem(**row) for row in rows],
    )


@router.get("/applications/{application_id}", response_model=ApplicationResponse)
async def get_application(application_id: str, request: Request) -> ApplicationResponse:
    db: Database = request.app.state.db
    row = await db.get_application(application_id)
    if row is None:
        raise AtlasError(
            message=f'Application "{application_id}" not found',
            status_code=404,
            code="APPLICATION_NOT_FOUND",
        )
    return ApplicationResponse(
        success=True,
        application=ApplicationItem(**row),
    )
