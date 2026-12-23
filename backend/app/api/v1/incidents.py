"""Departmental incident inbox, claiming, verification, correction, clustering merge/split, and Phase 3 contract endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.deps import (
    get_allocation_service,
    get_incident_intelligence_service,
    get_phase4_operations_service,
)
from app.auth.dependencies import require_any_capability, require_capability
from app.auth.types import AuthenticatedPrincipal
from app.schemas.incident import (
    IncidentClaimRequest,
    IncidentClaimResponse,
    IncidentLocationCorrectionRequest,
    IncidentSummary,
)
from app.schemas.phase2 import (
    IncidentClassificationOverrideRequest,
    IncidentDepartmentStateResponse,
    IncidentDetailResponse,
    IncidentInboxResponse,
    IncidentMergeRequest,
    IncidentReassociateRequest,
    IncidentSplitRequest,
    IncidentVerifyRequest,
    Phase3IncidentContractResponse,
    SupportingDepartmentNotifyRequest,
)
from app.schemas.phase4 import IncidentClosureRequest, IncidentClosureResponse
from app.services.allocation_service import AllocationOptimizationService
from app.services.incident_pipeline import IncidentIntelligenceService
from app.services.phase4_operations_service import Phase4OperationsService

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.get(
    "/inbox",
    response_model=IncidentInboxResponse,
    summary="List incidents visible to the caller's authorized department workspace",
)
def list_department_incident_inbox(
    status_filter: str | None = Query(default=None),
    unclaimed_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("incident:read_department", "incident:read_all")
    ),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> IncidentInboxResponse:
    return service.list_department_inbox(
        principal=principal,
        status_filter=status_filter,
        unclaimed_only=unclaimed_only,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{incident_id}",
    response_model=IncidentDetailResponse,
    summary="Get full consolidated incident detail with provenance, classifications, and signed private media URLs",
)
def get_incident_detail(
    incident_id: UUID,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("incident:read_department", "incident:read_all")
    ),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> IncidentDetailResponse:
    return service.get_incident_detail(incident_id=incident_id, principal=principal)


@router.post(
    "/{incident_id}/claim",
    response_model=IncidentClaimResponse,
    summary="Atomically claim operational lead ownership of an incident (concurrency-safe 409 on race)",
)
def claim_incident(
    incident_id: UUID,
    payload: IncidentClaimRequest | None = None,
    principal: AuthenticatedPrincipal = Depends(require_capability("incident:claim")),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> IncidentClaimResponse:
    return service.claim_incident(
        incident_id=incident_id,
        principal=principal,
        claim_notes=payload.claim_notes if payload else None,
    )


@router.post(
    "/{incident_id}/acknowledge",
    response_model=IncidentDepartmentStateResponse,
    summary="Acknowledge an incident alert on behalf of the caller's department",
)
def acknowledge_incident(
    incident_id: UUID,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("incident:read_department", "incident:read_all")
    ),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> IncidentDepartmentStateResponse:
    return service.acknowledge_incident(incident_id=incident_id, principal=principal)


@router.post(
    "/{incident_id}/verify",
    response_model=IncidentSummary,
    summary="Mark incident as human-verified with optional reviewed severity and affected population estimate",
)
def verify_incident(
    incident_id: UUID,
    payload: IncidentVerifyRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("incident:verify")),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> IncidentSummary:
    return service.verify_incident(incident_id=incident_id, principal=principal, payload=payload)


@router.patch(
    "/{incident_id}/location",
    response_model=IncidentSummary,
    summary="Correct incident geographical location with audit trail and dynamic reoptimization",
)
def correct_incident_location(
    incident_id: UUID,
    payload: IncidentLocationCorrectionRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("incident:correct_location")),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
    allocation_service: AllocationOptimizationService = Depends(get_allocation_service),
) -> IncidentSummary:
    updated = service.correct_incident_location(
        incident_id=incident_id,
        principal=principal,
        corrected_location=payload.corrected_location,
        correction_reason=payload.correction_reason,
    )
    allocation_service.try_coalesced_reoptimization(
        trigger_event=f"incident_location_corrected:{updated.incident_code}",
        principal=principal,
        include_simulated=True,
    )
    return updated


@router.patch(
    "/{incident_id}/classification",
    response_model=IncidentSummary,
    summary="Override incident hazard classification, re-evaluate A01/A02 routing, and trigger dynamic reoptimization",
)
def override_incident_classification(
    incident_id: UUID,
    payload: IncidentClassificationOverrideRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("incident:verify")),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
    allocation_service: AllocationOptimizationService = Depends(get_allocation_service),
) -> IncidentSummary:
    updated = service.override_incident_classification(
        incident_id=incident_id,
        principal=principal,
        payload=payload,
    )
    allocation_service.try_coalesced_reoptimization(
        trigger_event=f"incident_classification_changed:{updated.incident_code}",
        principal=principal,
        include_simulated=True,
    )
    return updated


@router.post(
    "/{incident_id}/supporting-departments",
    summary="Request an additional supporting department (applies A01/A02 Police auto-notification if Fire or Transport requested)",
)
def request_supporting_department(
    incident_id: UUID,
    payload: SupportingDepartmentNotifyRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("incident:manage_support")),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> dict:
    return service.request_supporting_department(
        incident_id=incident_id,
        principal=principal,
        payload=payload,
    )


@router.post(
    "/{target_incident_id}/merge",
    response_model=IncidentSummary,
    summary="Merge incorrectly separated source incidents into target incident preserving report provenance",
)
def merge_incidents(
    target_incident_id: UUID,
    payload: IncidentMergeRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("incident:merge_split")),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> IncidentSummary:
    return service.merge_incidents(
        target_incident_id=target_incident_id,
        principal=principal,
        payload=payload,
    )


@router.post(
    "/{source_incident_id}/split",
    response_model=IncidentSummary,
    summary="Split selected reports out of an incorrectly merged incident into a new incident",
)
def split_incident(
    source_incident_id: UUID,
    payload: IncidentSplitRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("incident:merge_split")),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> IncidentSummary:
    return service.split_incident(
        source_incident_id=source_incident_id,
        principal=principal,
        payload=payload,
    )


@router.post(
    "/reassociate-report",
    response_model=IncidentSummary,
    summary="Reassociate an active civilian report from one incident to another preserving link history",
)
def reassociate_report(
    payload: IncidentReassociateRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("incident:merge_split")),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> IncidentSummary:
    return service.reassociate_report(principal=principal, payload=payload)


@router.post(
    "/{incident_id}/close",
    response_model=IncidentClosureResponse,
    summary="Close incident once all missions are verified complete and release any remaining reservations",
)
def close_incident(
    incident_id: UUID,
    payload: IncidentClosureRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("incident:verify")),
    phase4_service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> IncidentClosureResponse:
    return phase4_service.close_incident(
        incident_id=incident_id,
        principal=principal,
        payload=payload,
    )


@router.get(
    "/{incident_id}/phase3-contract",
    response_model=Phase3IncidentContractResponse,
    summary="Expose Phase 3 urgency & CP-SAT resource optimization incident contract with lifecycle events",
)
def get_phase3_contract(
    incident_id: UUID,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability(
            "incident:read_department",
            "incident:read_analytical",
            "incident:read_all",
        )
    ),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> Phase3IncidentContractResponse:
    return service.get_phase3_contract(incident_id=incident_id, principal=principal)
