"""Version 1 department catalog endpoint."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query

from app.api.deps import get_department_service, get_org_management_service
from app.auth.dependencies import require_any_capability, require_capability
from app.auth.types import AuthenticatedPrincipal
from app.schemas.common import DepartmentCategory, ErrorResponse
from app.schemas.department import DepartmentListResponse
from app.schemas.org_management import (
    DepartmentAdminDetailResponse,
    DepartmentCreateRequest,
    DepartmentUpdateRequest,
    EmployeeCreateRequest,
    EmployeeRecordResponse,
    EmployeeUpdateRequest,
    RescueTeamCreateRequest,
    RescueTeamManagementResponse,
    RescueTeamUpdateRequest,
)
from app.services.department_service import DepartmentService
from app.services.org_management_service import OrgManagementService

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


@router.get(
    "/admin/all",
    response_model=list[DepartmentAdminDetailResponse],
    summary="List all active and inactive departments with assigned admins and hazard categories",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
def list_departments_admin(
    _principal: AuthenticatedPrincipal = Depends(
        require_any_capability("admin:manage_departments", "department:read")
    ),
    org_service: OrgManagementService = Depends(get_org_management_service),
) -> list[DepartmentAdminDetailResponse]:
    return org_service.list_departments_admin()


@router.post(
    "",
    response_model=DepartmentAdminDetailResponse,
    status_code=201,
    summary="Create a new dynamic department and optionally assign/provision its admin",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
def create_department(
    payload: DepartmentCreateRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("admin:manage_departments")),
    org_service: OrgManagementService = Depends(get_org_management_service),
) -> DepartmentAdminDetailResponse:
    return org_service.create_department(principal=principal, payload=payload)


@router.get(
    "/employees",
    response_model=list[EmployeeRecordResponse],
    summary="List employees scoped to the caller's department",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
def list_department_employees(
    department_id: UUID | None = Query(
        default=None, description="Department filter (system_admin only; departmental admins are strictly scoped)."
    ),
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability(
            "department:manage_employees",
            "department:manage_teams",
            "resource:read_department",
        )
    ),
    org_service: OrgManagementService = Depends(get_org_management_service),
) -> list[EmployeeRecordResponse]:
    return org_service.list_employees(principal=principal, department_id=department_id)


@router.post(
    "/employees",
    response_model=EmployeeRecordResponse,
    status_code=201,
    summary="Register an employee and provision login credentials in the caller's department",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
def create_department_employee(
    payload: EmployeeCreateRequest,
    department_id: UUID | None = Query(default=None),
    principal: AuthenticatedPrincipal = Depends(require_capability("department:manage_employees")),
    org_service: OrgManagementService = Depends(get_org_management_service),
) -> EmployeeRecordResponse:
    return org_service.create_employee(
        principal=principal,
        payload=payload,
        department_id=department_id,
    )


@router.patch(
    "/employees/{profile_id}",
    response_model=EmployeeRecordResponse,
    summary="Update employee designation, capabilities, availability, or active status",
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def update_department_employee(
    profile_id: UUID,
    payload: EmployeeUpdateRequest,
    background_tasks: BackgroundTasks,
    principal: AuthenticatedPrincipal = Depends(require_capability("department:manage_employees")),
    org_service: OrgManagementService = Depends(get_org_management_service),
) -> EmployeeRecordResponse:
    return org_service.update_employee(
        profile_id=profile_id,
        principal=principal,
        payload=payload,
        background_tasks=background_tasks,
    )


@router.get(
    "/rescue-teams",
    response_model=list[RescueTeamManagementResponse],
    summary="List rescue teams and actual available personnel capacity for the caller's department",
    responses={401: {"model": ErrorResponse}, 403: {"model": ErrorResponse}},
)
def list_department_rescue_teams(
    department_id: UUID | None = Query(default=None),
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("department:manage_teams", "resource:read_department")
    ),
    org_service: OrgManagementService = Depends(get_org_management_service),
) -> list[RescueTeamManagementResponse]:
    return org_service.list_rescue_teams(principal=principal, department_id=department_id)


@router.post(
    "/rescue-teams",
    response_model=RescueTeamManagementResponse,
    status_code=201,
    summary="Create a rescue team, assign members/leader, and sync capacity with CP-SAT",
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def create_department_rescue_team(
    payload: RescueTeamCreateRequest,
    background_tasks: BackgroundTasks,
    department_id: UUID | None = Query(default=None),
    principal: AuthenticatedPrincipal = Depends(require_capability("department:manage_teams")),
    org_service: OrgManagementService = Depends(get_org_management_service),
) -> RescueTeamManagementResponse:
    return org_service.create_rescue_team(
        principal=principal,
        payload=payload,
        department_id=department_id,
        background_tasks=background_tasks,
    )


@router.patch(
    "/rescue-teams/{team_id}",
    response_model=RescueTeamManagementResponse,
    summary="Update a rescue team's size, members, leader, capabilities, availability, or active status",
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def update_department_rescue_team(
    team_id: UUID,
    payload: RescueTeamUpdateRequest,
    background_tasks: BackgroundTasks,
    principal: AuthenticatedPrincipal = Depends(require_capability("department:manage_teams")),
    org_service: OrgManagementService = Depends(get_org_management_service),
) -> RescueTeamManagementResponse:
    return org_service.update_rescue_team(
        team_id=team_id,
        principal=principal,
        payload=payload,
        background_tasks=background_tasks,
    )


@router.patch(
    "/{department_id}",
    response_model=DepartmentAdminDetailResponse,
    summary="Edit department details, hazard category assignments, active status, or assign an admin",
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
def update_department(
    department_id: UUID,
    payload: DepartmentUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("admin:manage_departments")),
    org_service: OrgManagementService = Depends(get_org_management_service),
) -> DepartmentAdminDetailResponse:
    return org_service.update_department(
        department_id=department_id,
        principal=principal,
        payload=payload,
    )
