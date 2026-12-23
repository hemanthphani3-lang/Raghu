"""Developer monitoring portal analytics and scrubbed audit log endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_incident_intelligence_service, get_phase4_operations_service
from app.auth.dependencies import require_any_capability, require_capability
from app.auth.types import AuthenticatedPrincipal
from app.schemas.phase2 import AuditRecordResponse, Phase2AnalyticsSummaryResponse
from app.schemas.phase4 import Phase4AnalyticsSummaryResponse
from app.services.incident_pipeline import IncidentIntelligenceService
from app.services.phase4_operations_service import Phase4OperationsService

router = APIRouter(prefix="/analytics", tags=["developer-analytics"])


@router.get(
    "/phase2/summary",
    response_model=Phase2AnalyticsSummaryResponse,
    summary="Phase 2 aggregate incident intelligence, clustering, LLM latency, and routing metrics (no PII or map tiles)",
)
def get_phase2_analytics_summary(
    _principal: AuthenticatedPrincipal = Depends(
        require_capability("analytics:read_geospatial_aggregates")
    ),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> Phase2AnalyticsSummaryResponse:
    return service.get_phase2_analytics_summary()


@router.get(
    "/phase4",
    response_model=Phase4AnalyticsSummaryResponse,
    summary="Phase 4 aggregate operational metrics for missions, assistance transfers, external aid, approvals, and closure (no PII or maps)",
)
def get_phase4_analytics_summary(
    principal: AuthenticatedPrincipal = Depends(
        require_capability("analytics:read_geospatial_aggregates")
    ),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> Phase4AnalyticsSummaryResponse:
    return service.get_phase4_analytics_summary(principal=principal)


@router.get(
    "/audit-records",
    response_model=list[AuditRecordResponse],
    summary="Authorized non-PII operational audit records for developer monitoring & department commanders",
)
def list_audit_records(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("audit:read_analytical", "audit:read_department", "audit:read_all")
    ),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> list[AuditRecordResponse]:
    return service.list_audit_records(principal=principal, limit=limit, offset=offset)
