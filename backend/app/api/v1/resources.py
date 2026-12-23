"""Phase 3 Resource Inventory & Incident Resource Demand endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import (
    get_allocation_service,
    get_phase4_operations_service,
    get_resource_service,
)
from app.auth.dependencies import require_any_capability, require_capability
from app.auth.types import AuthenticatedPrincipal
from app.schemas.common import ResourceStatus
from app.schemas.phase3 import (
    IncidentRequirementItemResponse,
    IncidentRequirementsUpdateRequest,
    ResourceCreatePhase3Request,
    ResourceInventoryItemResponse,
    ResourceUpdateRequest,
)
from app.schemas.phase4 import ResourceAvailabilityHistoryItem
from app.services.allocation_service import AllocationOptimizationService
from app.services.phase4_operations_service import Phase4OperationsService
from app.services.resource_service import ResourceInventoryService

router = APIRouter(prefix="/resources", tags=["resources-and-demands"])


@router.get(
    "",
    response_model=list[ResourceInventoryItemResponse],
    summary="List authorized departmental or cross-department available resources and capabilities",
)
def list_resources(
    department_id: UUID | None = Query(default=None),
    status_filter: ResourceStatus | None = Query(default=None),
    include_simulated: bool = Query(default=True),
    include_operational: bool = Query(default=True),
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability(
            "resource:read_department",
            "resource:read_all",
            "allocation:read_analytical",
            "rescue_team:read_own",
        )
    ),
    service: ResourceInventoryService = Depends(get_resource_service),
) -> list[ResourceInventoryItemResponse]:
    return service.list_resources(
        principal=principal,
        department_id=department_id,
        status_filter=status_filter,
        include_simulated=include_simulated,
        include_operational=include_operational,
    )


@router.post(
    "",
    response_model=ResourceInventoryItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a department-owned resource record with capability capacities",
)
def create_resource(
    payload: ResourceCreatePhase3Request,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("resource:manage_department", "resource:manage_all")
    ),
    service: ResourceInventoryService = Depends(get_resource_service),
) -> ResourceInventoryItemResponse:
    return service.create_resource(principal=principal, payload=payload)


@router.patch(
    "/{resource_id}",
    response_model=ResourceInventoryItemResponse,
    summary="Update own department resource availability, quantity, or location (triggers optional dynamic reoptimization)",
)
def update_resource(
    resource_id: UUID,
    payload: ResourceUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("resource:manage_department", "resource:manage_all")
    ),
    service: ResourceInventoryService = Depends(get_resource_service),
    allocation_service: AllocationOptimizationService = Depends(get_allocation_service),
) -> ResourceInventoryItemResponse:
    updated = service.update_resource(
        resource_id=resource_id,
        principal=principal,
        payload=payload,
    )
    if payload.trigger_reoptimization:
        allocation_service.try_coalesced_reoptimization(
            trigger_event=f"resource_updated:{updated.resource_code}:{updated.status.value}",
            principal=principal,
            include_simulated=True,
        )
    return updated


@router.get(
    "/{resource_id}/history",
    response_model=list[ResourceAvailabilityHistoryItem],
    summary="Retrieve reservation, deployment, and release history ledger for an own-department resource",
)
def list_resource_history(
    resource_id: UUID,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("resource:read_department", "resource:read_all")
    ),
    phase4_service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> list[ResourceAvailabilityHistoryItem]:
    return phase4_service.list_resource_history(resource_id=resource_id, principal=principal)


@router.get(
    "/incidents/{incident_id}/requirements",
    response_model=list[IncidentRequirementItemResponse],
    summary="List (and initialize provisional template defaults for) incident resource demands d_ik",
)
def list_incident_requirements(
    incident_id: UUID,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability(
            "incident:read_department",
            "incident:read_analytical",
            "incident:read_all",
        )
    ),
    service: ResourceInventoryService = Depends(get_resource_service),
) -> list[IncidentRequirementItemResponse]:
    return service.list_incident_requirements(incident_id=incident_id, principal=principal)


@router.put(
    "/incidents/{incident_id}/requirements",
    response_model=list[IncidentRequirementItemResponse],
    summary="Review and confirm/adjust incident capability resource requirements d_ik",
)
def update_incident_requirements(
    incident_id: UUID,
    payload: IncidentRequirementsUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("resource:manage_department", "resource:manage_all")
    ),
    service: ResourceInventoryService = Depends(get_resource_service),
    allocation_service: AllocationOptimizationService = Depends(get_allocation_service),
) -> list[IncidentRequirementItemResponse]:
    updated = service.update_incident_requirements(
        incident_id=incident_id,
        principal=principal,
        payload=payload,
    )
    if payload.trigger_reoptimization:
        allocation_service.try_coalesced_reoptimization(
            trigger_event=f"incident_demand_updated:{str(incident_id)[:8]}",
            principal=principal,
            include_simulated=True,
        )
    return updated
