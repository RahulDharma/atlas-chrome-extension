from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.config import Settings, get_settings
from app.db.database import Database
from app.providers.base import AtlasError
from app.providers.registry import ProviderRegistry, create_default_registry
from app.routes import applications, chat, contracts, evaluations, feedback, health, models, providers, rankings, routing


def create_app(
    settings: Settings | None = None,
    registry: ProviderRegistry | None = None,
) -> FastAPI:
    active_settings = settings or get_settings()
    active_registry = registry or create_default_registry(active_settings)
    database = Database(active_settings.database_path)

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI):
        app_instance.state.settings = active_settings
        app_instance.state.registry = active_registry
        app_instance.state.db = database
        await database.init()
        try:
            yield
        finally:
            await database.close()

    app = FastAPI(
        title="ATLAS Backend",
        version="0.1.0",
        description="ATLAS Python FastAPI Backend",
        lifespan=lifespan,
    )

    @app.exception_handler(AtlasError)
    async def atlas_error_handler(_request: Request, exc: AtlasError) -> JSONResponse:
        error_payload: dict[str, object] = {
            "code": exc.code,
            "message": exc.message,
        }
        if exc.details:
            error_payload["details"] = exc.details
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "error": error_payload,
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        first_error = exc.errors()[0] if exc.errors() else {}
        message = str(first_error.get("msg") or "Invalid request payload")
        return JSONResponse(
            status_code=422,
            content={
                "success": False,
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": message,
                },
            },
        )

    app.include_router(health.router, prefix="/api")
    app.include_router(providers.router, prefix="/api")
    app.include_router(chat.router, prefix="/api")
    app.include_router(applications.router, prefix="/api")
    app.include_router(contracts.router, prefix="/api")
    app.include_router(models.router, prefix="/api")
    app.include_router(evaluations.router, prefix="/api")
    app.include_router(rankings.router, prefix="/api")
    app.include_router(routing.router, prefix="/api")
    app.include_router(feedback.router, prefix="/api")

    return app


app = create_app()
