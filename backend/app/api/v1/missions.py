"""Phase 4 Deployment Authorization, Rescue Mission Lifecycle, Telemetry, and Completion Verification endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_phase4_operations_service
from app.auth.dependencies import require_any_capability, require_capability
from app.auth.types import AuthenticatedPrincipal
from app.schemas.phase4 import (
    DirectTeamMissionAssignRequest,
    MissionStatusTransitionRequest,
    MissionTelemetryIngestRequest,
    MissionVerifyCompleteRequest,
    Phase4MissionDetailResponse,
    Phase4MissionSummaryResponse,
    PlanDeploymentAuthorizeRequest,
    PlanDeploymentAuthorizeResponse,
    TeamLocationSnapshotResponse,
)
from app.services.phase4_operations_service import Phase4OperationsService

router = APIRouter(prefix="/missions", tags=["missions-phase4"])


@router.post(
    "/authorize-plan/{plan_id}",
    response_model=PlanDeploymentAuthorizeResponse,
    summary="Departmental human authorization: transactionally reserve resources and dispatch rescue missions",
)
def authorize_plan_deployment(
    plan_id: UUID,
    payload: PlanDeploymentAuthorizeRequest,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("mission:dispatch_department", "allocation:approve_department")
    ),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> PlanDeploymentAuthorizeResponse:
    return service.authorize_plan_deployment(
        plan_id=plan_id,
        principal=principal,
        payload=payload,
    )


@router.post(
    "/assign-team",
    response_model=Phase4MissionDetailResponse,
    status_code=201,
    summary="Departmental assignment: directly dispatch an own-department rescue team to an authorized incident",
)
def assign_rescue_team_mission(
    payload: DirectTeamMissionAssignRequest,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability(
            "mission:dispatch_department",
            "department:manage_teams",
            "allocation:approve_department",
        )
    ),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> Phase4MissionDetailResponse:
    return service.assign_rescue_team_mission(
        principal=principal,
        payload=payload,
    )


@router.get(
    "",
    response_model=list[Phase4MissionSummaryResponse],
    summary="List authorized missions scoped strictly to caller's department or rescue team",
)
def list_missions(
    status_filter: str | None = Query(default=None),
    incident_id: UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability(
            "mission:read_assigned",
            "mission:dispatch_department",
            "incident:read_department",
        )
    ),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> list[Phase4MissionSummaryResponse]:
    return service.list_missions(
        principal=principal,
        status_filter=status_filter,
        incident_id=incident_id,
        limit=limit,
    )


@router.get(
    "/{mission_id}",
    response_model=Phase4MissionDetailResponse,
    summary="Inspect authorized mission details, OSRM route geometry, team GPS location, and timeline updates",
)
def get_mission_detail(
    mission_id: UUID,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability(
            "mission:read_assigned",
            "mission:dispatch_department",
            "incident:read_department",
        )
    ),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> Phase4MissionDetailResponse:
    return service.get_mission_detail(mission_id=mission_id, principal=principal)


@router.post(
    "/{mission_id}/status",
    response_model=Phase4MissionDetailResponse,
    summary="Transition rescue mission lifecycle status (acknowledged -> en_route -> on_scene -> in_progress -> completed / unable_to_respond)",
)
def transition_mission_status(
    mission_id: UUID,
    payload: MissionStatusTransitionRequest,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("mission:update_assigned", "mission:dispatch_department")
    ),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> Phase4MissionDetailResponse:
    return service.transition_mission_status(
        mission_id=mission_id,
        principal=principal,
        payload=payload,
    )


@router.post(
    "/{mission_id}/verify-complete",
    response_model=Phase4MissionDetailResponse,
    summary="Departmental verification of completed mission and transactional resource release",
)
def verify_mission_completion(
    mission_id: UUID,
    payload: MissionVerifyCompleteRequest,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("mission:dispatch_department", "incident:verify")
    ),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> Phase4MissionDetailResponse:
    return service.verify_mission_completion(
        mission_id=mission_id,
        principal=principal,
        payload=payload,
    )


@router.post(
    "/{mission_id}/telemetry",
    response_model=TeamLocationSnapshotResponse,
    summary="Submit active rescue team GPS telemetry (automatically rejected after mission completion)",
)
def submit_mission_telemetry(
    mission_id: UUID,
    payload: MissionTelemetryIngestRequest,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("location:stream_own", "mission:dispatch_department")
    ),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> TeamLocationSnapshotResponse:
    return service.record_mission_telemetry(
        mission_id=mission_id,
        principal=principal,
        payload=payload,
    )
