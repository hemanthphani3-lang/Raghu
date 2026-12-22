"""Central FastAPI application entry point for PRAVAH."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.deps import get_health_service
from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, request_id_ctx_var
from app.schemas.health import AppHealthResponse
from app.services.health_service import HealthService

logger = logging.getLogger("pravah.app")


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    logger.info(
        "PRAVAH API starting (env=%s, version=%s, database_configured=%s)",
        settings.environment,
        settings.app_version,
        settings.is_database_configured,
    )
    yield
    logger.info("PRAVAH API shutting down")


def create_application(settings_override: Settings | None = None) -> FastAPI:
    """Create and configure a FastAPI application instance."""
    settings = settings_override or get_settings()
    configure_logging(log_level=settings.log_level, log_format=settings.log_format)

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "PRAVAH — Priority-based Resource Allocation through Visual Analysis of Hazards. "
            "Centralized emergency intelligence and constraint-based resource allocation API "
            "for Visakhapatnam."
        ),
        openapi_url=f"{settings.api_v1_prefix}/openapi.json",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=_lifespan,
    )
    app.state.settings = settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_origin_regex=settings.cors_allow_origin_regex,
        allow_credentials=settings.cors_allow_credentials,
        allow_methods=settings.cors_allow_methods,
        allow_headers=settings.cors_allow_headers,
    )

    @app.middleware("http")
    async def request_context_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = req_id
        token = request_id_ctx_var.set(req_id)
        started_at = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            duration_ms = round((time.perf_counter() - started_at) * 1000.0, 2)
            request_id_ctx_var.reset(token)

        response.headers["X-Request-ID"] = req_id
        logger.info(
            "Request completed",
            extra={
                "request_id": req_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response

    register_exception_handlers(app)

    @app.get(
        "/health",
        response_model=AppHealthResponse,
        tags=["Health"],
        summary="Application liveness health check",
    )
    def get_root_health(
        health_service: HealthService = Depends(get_health_service),
    ) -> AppHealthResponse:
        return health_service.get_app_health()

    app.include_router(api_v1_router, prefix=settings.api_v1_prefix)
    return app


app = create_application()
