"""Phase 3 OSRM Travel Matrix, CP-SAT Optimization, Plan Comparison, Human Review, and Developer Sandbox API."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_allocation_service
from app.auth.dependencies import require_any_capability, require_capability
from app.auth.types import AuthenticatedPrincipal
from app.schemas.phase3 import (
    AllocationHumanReviewRequest,
    AllocationHumanReviewResponse,
    AllocationOptimizeRequest,
    AllocationPlanComparisonDetailResponse,
    AllocationPlanDetailResponse,
    DeveloperSimulationRequest,
    DeveloperSimulationResponse,
    Phase3AnalyticsSummaryResponse,
    TravelMatrixRefreshRequest,
    TravelMatrixResponse,
)
from app.services.allocation_service import AllocationOptimizationService

router = APIRouter(prefix="/allocations", tags=["allocations-cp-sat"])


@router.post(
    "/travel-matrix",
    response_model=TravelMatrixResponse,
    summary="Compute or refresh resource-to-incident driving travel matrix via OSRM (or labeled fallback)",
)
def refresh_travel_matrix(
    payload: TravelMatrixRefreshRequest,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("allocation:generate", "allocation:read_analytical", "routing:evaluate")
    ),
    service: AllocationOptimizationService = Depends(get_allocation_service),
) -> TravelMatrixResponse:
    return service.refresh_travel_matrix(principal=principal, payload=payload)


@router.post(
    "/optimize",
    response_model=AllocationPlanDetailResponse,
    summary="Run joint multi-incident Google OR-Tools CP-SAT lexicographic optimizer and persist versioned plan",
)
def generate_allocation_plan(
    payload: AllocationOptimizeRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("allocation:generate")),
    service: AllocationOptimizationService = Depends(get_allocation_service),
) -> AllocationPlanDetailResponse:
    return service.generate_allocation_plan(principal=principal, payload=payload)


@router.get(
    "/plans",
    response_model=list[AllocationPlanDetailResponse],
    summary="List versioned allocation plans",
)
def list_allocation_plans(
    include_simulations: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=100),
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("allocation:generate", "allocation:review", "allocation:read_analytical")
    ),
    service: AllocationOptimizationService = Depends(get_allocation_service),
) -> list[AllocationPlanDetailResponse]:
    return service.list_plans(
        principal=principal,
        include_simulations=include_simulations,
        limit=limit,
    )


@router.get(
    "/plans/{plan_id}",
    response_model=AllocationPlanDetailResponse,
    summary="Retrieve full allocation plan detail with constraint-derived explanations and unmet shortages",
)
def get_allocation_plan(
    plan_id: UUID,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("allocation:generate", "allocation:review", "allocation:read_analytical")
    ),
    service: AllocationOptimizationService = Depends(get_allocation_service),
) -> AllocationPlanDetailResponse:
    return service.get_plan(plan_id=plan_id, principal=principal)


@router.get(
    "/plans/{plan_id}/compare",
    response_model=AllocationPlanComparisonDetailResponse,
    summary="Compare candidate allocation plan version against its parent or explicit baseline plan",
)
def compare_allocation_plans(
    plan_id: UUID,
    baseline_plan_id: UUID | None = Query(default=None),
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("allocation:generate", "allocation:review", "allocation:read_analytical")
    ),
    service: AllocationOptimizationService = Depends(get_allocation_service),
) -> AllocationPlanComparisonDetailResponse:
    return service.compare_plans(
        candidate_plan_id=plan_id,
        baseline_plan_id=baseline_plan_id,
        principal=principal,
    )


@router.post(
    "/plans/{plan_id}/review",
    response_model=AllocationHumanReviewResponse,
    summary="Record departmental human review (accept for planning / reject / revision requested; zero auto-dispatch)",
)
def review_allocation_plan(
    plan_id: UUID,
    payload: AllocationHumanReviewRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("allocation:review")),
    service: AllocationOptimizationService = Depends(get_allocation_service),
) -> AllocationHumanReviewResponse:
    return service.review_allocation_plan(
        plan_id=plan_id,
        principal=principal,
        payload=payload,
    )


@router.post(
    "/sandbox/run",
    response_model=DeveloperSimulationResponse,
    summary="Execute isolated developer scenario simulation (new simulated incidents, resource overrides, weight changes)",
)
def run_developer_sandbox(
    payload: DeveloperSimulationRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("simulation:run")),
    service: AllocationOptimizationService = Depends(get_allocation_service),
) -> DeveloperSimulationResponse:
    return service.run_developer_sandbox_simulation(principal=principal, payload=payload)


@router.get(
    "/analytics/phase3",
    response_model=Phase3AnalyticsSummaryResponse,
    summary="Retrieve Phase 3 solver, OSRM, resource utilization, and review analytics for developer portal",
)
def get_phase3_analytics(
    principal: AuthenticatedPrincipal = Depends(require_capability("allocation:read_analytical")),
    service: AllocationOptimizationService = Depends(get_allocation_service),
) -> Phase3AnalyticsSummaryResponse:
    return service.get_phase3_analytics_summary(principal=principal)
