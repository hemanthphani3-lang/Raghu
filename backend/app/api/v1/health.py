"""Version 1 database health endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response

from app.api.deps import get_health_service
from app.schemas.common import ErrorResponse
from app.schemas.health import DatabaseHealthResponse
from app.services.health_service import HealthService

router = APIRouter(prefix="/health", tags=["Health"])


@router.get(
    "/database",
    response_model=DatabaseHealthResponse,
    summary="Check PostgreSQL / Supabase database connectivity",
    description=(
        "Reports whether database connectivity is configured and reachable without exposing "
        "connection strings, hostnames, or credentials."
    ),
    responses={
        200: {"model": DatabaseHealthResponse, "description": "Database is unconfigured or healthy."},
        503: {"model": DatabaseHealthResponse, "description": "Database is configured but unreachable."},
        500: {"model": ErrorResponse, "description": "Internal server error."},
    },
)
def get_database_health(
    response: Response,
    health_service: HealthService = Depends(get_health_service),
) -> DatabaseHealthResponse:
    status_code, payload = health_service.get_database_health()
    response.status_code = status_code
    return payload
