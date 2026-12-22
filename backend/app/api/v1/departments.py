"""Version 1 department catalog endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_department_service
from app.schemas.common import DepartmentCategory, ErrorResponse
from app.schemas.department import DepartmentListResponse
from app.services.department_service import DepartmentService

router = APIRouter(prefix="/departments", tags=["Departments"])


@router.get(
    "",
    response_model=DepartmentListResponse,
    summary="List Visakhapatnam emergency response departments",
    description=(
        "Returns active Visakhapatnam emergency departments configured in the database "
        "(or the backend reference catalog until PostgreSQL connectivity is enabled in Subphase 1.2), "
        "with optional category filtering and pagination."
    ),
    responses={
        200: {"model": DepartmentListResponse},
        422: {"model": ErrorResponse, "description": "Invalid query parameter."},
    },
)
def list_departments(
    active_only: bool = Query(default=True, description="Filter to active departments only."),
    category: DepartmentCategory | None = Query(
        default=None, description="Optional department functional category filter."
    ),
    limit: int = Query(default=20, ge=1, le=100, description="Maximum items to return (1-100)."),
    offset: int = Query(default=0, ge=0, description="Zero-based pagination offset."),
    department_service: DepartmentService = Depends(get_department_service),
) -> DepartmentListResponse:
    return department_service.list_departments(
        active_only=active_only,
        category=category,
        limit=limit,
        offset=offset,
    )
