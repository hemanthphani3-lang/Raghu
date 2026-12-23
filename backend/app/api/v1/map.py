"""Role-based GIS foundation, analytics aggregates, and independent GPS payload endpoints (Amendment A03)."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_department_service, get_phase4_operations_service
from app.auth.dependencies import (
    get_guest_or_authenticated_reporter,
    require_capability,
)
from app.auth.types import AuthenticatedPrincipal, GuestPrincipal
from app.core.exceptions import ForbiddenError, ValidationFailedError
from app.schemas.auth import RescueTeamSummary
from app.schemas.common import ErrorDetail, GeoPoint, RoleScope
from app.schemas.incident import CivilianReportCreateRequest
from app.schemas.map import (
    CivilianGpsDraftValidationResponse,
    DepartmentMapContextResponse,
    GeospatialAnalyticsSummaryResponse,
    GeospatialCategoryAggregate,
    RescueMapContextResponse,
)
from app.schemas.phase4 import DepartmentalMapLayersResponse, RescueMissionMapResponse
from app.services.department_service import DepartmentService
from app.services.phase4_operations_service import Phase4OperationsService

router = APIRouter(tags=["gis-boundaries"])

_VISAKHAPATNAM_CENTER = GeoPoint(latitude=17.6868, longitude=83.2185)


@router.get(
    "/map/departmental/context",
    response_model=DepartmentMapContextResponse,
    summary="Departmental MapLibre GIS foundation context (departmental roles only)",
)
def get_departmental_map_context(
    department_id: UUID | None = Query(
        default=None,
        description="Optional department filter; must match the caller's authorized department.",
    ),
    principal: AuthenticatedPrincipal = Depends(require_capability("map:view_departmental")),
    department_service: DepartmentService = Depends(get_department_service),
) -> DepartmentMapContextResponse:
    if principal.scope != RoleScope.DEPARTMENT or principal.department_id is None:
        raise ForbiddenError("Department workspace membership is required for departmental map access.")

    if department_id is not None and department_id != principal.department_id:
        raise ForbiddenError("You are not authorized to access GIS data for another department.")

    active = department_service.list_departments(active_only=True, limit=100, offset=0).items
    anchor = next((d for d in active if d.id == principal.department_id), None)

    return DepartmentMapContextResponse(
        authorized_department_id=principal.department_id,
        authorized_department_code=principal.department_code or (anchor.code if anchor else ""),
        authorized_department_name=principal.department_name or (anchor.name if anchor else "Department"),
        viewport_center=anchor.headquarters_location if anchor and anchor.headquarters_location else _VISAKHAPATNAM_CENTER,
        permitted_layers=[
            "incident_locations",
            "clustered_incidents",
            "available_resources",
            "deployed_resources",
            "rescue_team_locations",
            "route_visualization",
            "travel_eta",
            "incident_distribution",
        ],
        department_anchor=anchor,
    )


@router.get(
    "/map/rescue/context",
    response_model=RescueMapContextResponse,
    summary="Universal Rescue MapLibre mission-scoped GIS context (rescue personnel only)",
)
def get_rescue_map_context(
    principal: AuthenticatedPrincipal = Depends(require_capability("map:view_rescue")),
    department_service: DepartmentService = Depends(get_department_service),
) -> RescueMapContextResponse:
    if (
        principal.scope != RoleScope.RESCUE
        or principal.department_id is None
        or principal.assigned_rescue_team is None
    ):
        raise ForbiddenError(
            "Verified rescue personnel with an assigned rescue team are required for mission map access."
        )

    active = department_service.list_departments(active_only=True, limit=100, offset=0).items
    anchor = next((d for d in active if d.id == principal.department_id), None)

    return RescueMapContextResponse(
        authorized_department_id=principal.department_id,
        authorized_department_code=principal.department_code or (anchor.code if anchor else None),
        authorized_department_name=principal.department_name or (anchor.name if anchor else "Department"),
        assigned_rescue_team=RescueTeamSummary(
            id=principal.assigned_rescue_team.id,
            team_code=principal.assigned_rescue_team.team_code,
            name=principal.assigned_rescue_team.name,
            status=principal.assigned_rescue_team.status,
        ),
        viewport_center=anchor.headquarters_location if anchor and anchor.headquarters_location else _VISAKHAPATNAM_CENTER,
        permitted_layers=[
            "assigned_incident_location",
            "own_team_location",
            "recommended_route",
            "travel_distance_and_eta",
            "authorized_supporting_team_locations",
            "mission_geographical_context",
        ],
    )


@router.get(
    "/analytics/geospatial/summary",
    response_model=GeospatialAnalyticsSummaryResponse,
    summary="Non-map geospatial aggregate statistics for developer monitoring portal",
)
def get_geospatial_analytics_summary(
    _principal: AuthenticatedPrincipal = Depends(
        require_capability("analytics:read_geospatial_aggregates")
    ),
    department_service: DepartmentService = Depends(get_department_service),
) -> GeospatialAnalyticsSummaryResponse:
    active = department_service.list_departments(active_only=True, limit=100, offset=0).items
    counts = Counter(str(d.category.value) for d in active)
    distribution = [
        GeospatialCategoryAggregate(category=cat, active_departments_count=cnt)
        for cat, cnt in sorted(counts.items())
    ]

    return GeospatialAnalyticsSummaryResponse(
        active_departments_count=len(active),
        category_distribution=distribution,
        generated_at=datetime.now(timezone.utc),
    )


@router.post(
    "/reports/validate-location-payload",
    response_model=CivilianGpsDraftValidationResponse,
    summary="Validate civilian/guest GPS report contract independently of map viewing permissions",
)
def validate_civilian_gps_payload(
    payload: CivilianReportCreateRequest,
    reporter: AuthenticatedPrincipal | GuestPrincipal = Depends(
        get_guest_or_authenticated_reporter
    ),
) -> CivilianGpsDraftValidationResponse:
    if isinstance(reporter, GuestPrincipal):
        caller_scope = "guest"
    else:
        if "location:submit_report" not in reporter.permissions and "report:submit" not in reporter.permissions:
            raise ForbiddenError("Account is not permitted to validate civilian report location drafts.")
        caller_scope = "civilian"

    if payload.location is None:
        raise ValidationFailedError(
            "Coordinates are required to validate a GPS payload.",
            details=[
                ErrorDetail(
                    field="location",
                    message="GPS latitude and longitude are required for GPS payload validation.",
                )
            ],
        )

    return CivilianGpsDraftValidationResponse(
        accepted_for_contract=True,
        caller_scope=caller_scope,
        latitude=payload.location.latitude,
        longitude=payload.location.longitude,
        location_accuracy_m=payload.location_accuracy_m,
        location_captured_at=payload.location_captured_at,
        is_sos=payload.is_sos,
    )


@router.get(
    "/map/departmental/layers",
    response_model=DepartmentalMapLayersResponse,
    summary="Interactive MapLibre GIS layers for authorized departmental portals",
)
def get_departmental_map_layers(
    hazard_type: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    status_filter: str | None = Query(default=None),
    principal: AuthenticatedPrincipal = Depends(require_capability("map:view_departmental")),
    phase4_service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> DepartmentalMapLayersResponse:
    return phase4_service.list_departmental_map_layers(
        principal=principal,
        hazard_type=hazard_type,
        severity=severity,
        status_filter=status_filter,
    )


@router.get(
    "/map/developer/layers",
    response_model=DepartmentalMapLayersResponse,
    summary="Cross-department interactive MapLibre GIS monitoring layers (developer/system_admin only)",
)
def get_developer_map_layers(
    department_id: UUID | None = Query(default=None),
    hazard_type: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    status_filter: str | None = Query(default=None),
    principal: AuthenticatedPrincipal = Depends(require_capability("analytics:read_geospatial_aggregates")),
    phase4_service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> DepartmentalMapLayersResponse:
    return phase4_service.list_developer_map_layers(
        principal=principal,
        department_id=department_id,
        hazard_type=hazard_type,
        severity=severity,
        status_filter=status_filter,
    )


@router.get(
    "/map/rescue/missions/{mission_id}",
    response_model=RescueMissionMapResponse,
    summary="Mission-scoped MapLibre GIS route & live team tracking payload for rescue app",
)
def get_rescue_mission_map(
    mission_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_capability("map:view_rescue")),
    phase4_service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> RescueMissionMapResponse:
    return phase4_service.get_rescue_mission_map(
        mission_id=mission_id,
        principal=principal,
    )
