"""Phase 3 MCDA Urgency Assessment, Ranking & Weight Simulation Sandbox API."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text

from app.api.deps import get_allocation_service, get_urgency_service
from app.auth.dependencies import require_any_capability, require_capability
from app.auth.types import AuthenticatedPrincipal
from app.core.exceptions import ForbiddenError, NotFoundError
from app.schemas.common import RoleScope
from app.schemas.phase3 import (
    DeveloperSimulationRequest,
    UrgencyAssessmentComputeRequest,
    UrgencyRankedIncidentItem,
    UrgencyRankingListResponse,
    UrgencyWeightSimulateRequest,
    UrgencyWeightSimulateResponse,
)
from app.services.allocation_service import AllocationOptimizationService
from app.services.urgency_service import DEFAULT_WEIGHTS, PROTOTYPE_URGENCY_DISCLAIMER, UrgencyAssessmentService

router = APIRouter(prefix="/urgency", tags=["urgency-mcda"])


@router.get(
    "/config",
    summary="Retrieve active MCDA Weighted Sum Model configuration and prototype bands",
)
def get_active_urgency_config(
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("incident:read_department", "incident:read_analytical", "incident:read_all")
    ),
    service: UrgencyAssessmentService = Depends(get_urgency_service),
) -> dict:
    engine = service._require_engine()
    with engine.connect() as conn:
        cfg = service.load_active_config(conn)
    return {
        "config_version": int(cfg["config_version"]),
        "name": str(cfg["name"]),
        "description": cfg.get("description"),
        "weights": dict(cfg.get("weights") or DEFAULT_WEIGHTS),
        "thresholds": dict(cfg.get("thresholds") or {}),
        "prototype_disclaimer": PROTOTYPE_URGENCY_DISCLAIMER,
    }


@router.get(
    "/rankings",
    response_model=UrgencyRankingListResponse,
    summary="List active incidents ranked by MCDA Weighted Sum urgency score",
)
def get_ranked_incidents(
    include_simulated: bool = Query(default=True),
    include_operational: bool = Query(default=True),
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("incident:read_department", "incident:read_analytical", "incident:read_all")
    ),
    service: UrgencyAssessmentService = Depends(get_urgency_service),
) -> UrgencyRankingListResponse:
    return service.list_ranked_incidents(
        principal=principal,
        include_simulated=include_simulated,
        include_operational=include_operational,
    )


@router.post(
    "/assess",
    response_model=UrgencyRankedIncidentItem,
    summary="Compute, persist, and optionally verify departmental 0-5 urgency assessment factors",
)
def compute_and_save_assessment(
    payload: UrgencyAssessmentComputeRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("urgency:assess")),
    service: UrgencyAssessmentService = Depends(get_urgency_service),
    allocation_service: AllocationOptimizationService = Depends(get_allocation_service),
) -> UrgencyRankedIncidentItem:
    item = service.upsert_assessment(principal=principal, payload=payload)
    if payload.trigger_reoptimization:
        allocation_service.try_coalesced_reoptimization(
            trigger_event=f"urgency_reassessed:{item.incident_code}",
            principal=principal,
            include_simulated=True,
        )
    return item


@router.get(
    "/incidents/{incident_id}/history",
    summary="Retrieve urgency score calculation history for an authorized incident",
)
def get_incident_urgency_history(
    incident_id: UUID,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("incident:read_department", "incident:read_analytical", "incident:read_all")
    ),
    service: UrgencyAssessmentService = Depends(get_urgency_service),
) -> list[dict]:
    engine = service._require_engine()
    with engine.connect() as conn:
        exists = conn.execute(
            text("SELECT id FROM public.incidents WHERE id = :iid"), {"iid": incident_id}
        ).first()
        if exists is None:
            raise NotFoundError("Incident not found.")
        if principal.scope == RoleScope.DEPARTMENT and principal.department_id is not None:
            ok = conn.execute(
                text("SELECT public.department_can_access_incident(:iid, :did)"),
                {"iid": incident_id, "did": principal.department_id},
            ).scalar_one()
            if not ok:
                raise ForbiddenError("Department lacks authorization for this incident.")

        rows = conn.execute(
            text(
                """
                SELECT u.id, u.urgency_score, u.priority_tier::text AS priority_tier,
                       u.raw_factors, u.normalized_factors, u.factor_weights,
                       u.weighted_contributions, u.verification_status,
                       u.assessment_source, u.is_complete, u.unknown_factors,
                       u.is_current, u.assessed_at, u.notes, uc.config_version
                FROM public.urgency_assessment_records u
                JOIN public.urgency_configurations uc ON uc.id = u.urgency_configuration_id
                WHERE u.incident_id = :iid
                ORDER BY u.assessed_at DESC
                """
            ),
            {"iid": incident_id},
        ).mappings().all()

    return [
        {
            "id": str(r["id"]),
            "urgency_score": float(r["urgency_score"]),
            "priority_tier": r["priority_tier"],
            "raw_factors": dict(r["raw_factors"] or {}),
            "normalized_factors": dict(r["normalized_factors"] or {}),
            "factor_weights": dict(r["factor_weights"] or {}),
            "weighted_contributions": dict(r["weighted_contributions"] or {}),
            "verification_status": r["verification_status"],
            "assessment_source": r["assessment_source"],
            "is_complete": bool(r["is_complete"]),
            "unknown_factors": list(r["unknown_factors"] or []),
            "is_current": bool(r["is_current"]),
            "config_version": int(r["config_version"]),
            "assessed_at": r["assessed_at"].isoformat(),
            "notes": r["notes"],
        }
        for r in rows
    ]


@router.post(
    "/simulate",
    response_model=UrgencyWeightSimulateResponse,
    summary="Interactive sandbox: normalize custom WSM weights and simulate ranking + allocation changes without modifying operational state",
)
def simulate_urgency_weights(
    payload: UrgencyWeightSimulateRequest,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("simulation:run", "allocation:read_analytical", "urgency:assess")
    ),
    service: UrgencyAssessmentService = Depends(get_urgency_service),
    allocation_service: AllocationOptimizationService = Depends(get_allocation_service),
) -> UrgencyWeightSimulateResponse:
    res = service.simulate_weights(principal=principal, payload=payload)
    if payload.run_simulated_allocation:
        sim_out = allocation_service.run_developer_sandbox_simulation(
            principal=principal,
            payload=DeveloperSimulationRequest(
                scenario_title="Urgency Weight Sensitivity Reallocation",
                weights=payload.weights,
                waiting_reference_minutes=payload.waiting_reference_minutes,
                include_existing_simulated_incidents=True,
                persist_sandbox_plan=False,
            ),
        )
        res.simulated_allocation_plan = sim_out.simulated_plan
    return res
