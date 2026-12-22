"""Phase 2 API contracts: LLM intelligence, clustering, departmental inbox, Phase 3 contract, and developer analytics."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import Field

from app.schemas.common import (
    ClassificationModality,
    ClassificationReviewStatus,
    GeoPoint,
    HazardType,
    IncidentStatus,
    PRAVAHBaseSchema,
    ReportIngestionStatus,
    ReportLinkMethod,
    SeverityLevel,
    UTCDatetime,
)
from app.schemas.incident import (
    CivilianReportResponse,
    IncidentClaimResponse,
    IncidentClassificationResponse,
    IncidentSummary,
    SupportingDepartmentAssignmentResponse,
)
from app.schemas.routing import DepartmentRoutingEvaluateResponse


class MultimodalClassificationResult(PRAVAHBaseSchema):
    primary_category: HazardType
    secondary_categories: list[HazardType] = Field(default_factory=list)
    severity_hint: SeverityLevel = SeverityLevel.MODERATE
    modality: ClassificationModality
    incident_summary: str
    observed_evidence: list[str] = Field(default_factory=list)
    evidence_conflicts: list[str] = Field(default_factory=list)
    suggested_capabilities: list[str] = Field(default_factory=list)
    suggested_departments: list[str] = Field(default_factory=list)
    uncertainty_indicator: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Heuristic model uncertainty indicator (not a statistically calibrated probability).",
    )
    uncertainty_reason: str | None = None
    requires_human_review: bool = False
    review_status: ClassificationReviewStatus = ClassificationReviewStatus.AUTO_ACCEPTED
    classification_source: str = "multimodal_llm"
    provider_name: str
    model_name: str
    is_mock_provider: bool = False
    fallback_used: bool = False
    latency_ms: int = Field(default=0, ge=0)
    processed_at: UTCDatetime
    error_detail: str | None = None


class GeospatialValidationResult(PRAVAHBaseSchema):
    has_coordinates: bool
    location: GeoPoint | None = None
    location_accuracy_m: float | None = None
    location_source: str | None = None
    is_last_known_location: bool = False
    location_unavailable: bool = False
    requires_location_assistance: bool = False
    location_uncertain: bool = False
    location_uncertainty_m: float | None = None
    outside_city_boundary: bool = False
    city_boundary_status: str = "inside_approximate_boundary"
    boundary_name: str = "Visakhapatnam Greater Metropolitan Approximate Prototype Boundary"
    is_approximate_boundary: bool = True


class ReportSubmissionOutcomeResponse(PRAVAHBaseSchema):
    report: CivilianReportResponse
    geospatial: GeospatialValidationResult
    classification: MultimodalClassificationResult | None = None
    incident: IncidentSummary | None = None
    clustering_decision: Literal[
        "created_new_incident",
        "associated_existing_incident",
        "deferred_recoverable",
        "duplicate_client_submission_returned",
    ]
    matched_candidate_distance_m: float | None = None
    routing_summary: DepartmentRoutingEvaluateResponse | None = None
    notifications_created_count: int = 0
    processing_status: ReportIngestionStatus
    auto_deploy_triggered: bool = False


class IncidentDepartmentStateResponse(PRAVAHBaseSchema):
    id: UUID
    incident_id: UUID
    department_id: UUID
    department_code: str
    department_name: str
    responsibility_role: str
    is_lead: bool = False
    is_auto_notified: bool = False
    notification_reason: str | None = None
    routing_rule_code: str | None = None
    acknowledged_at: UTCDatetime | None = None
    acknowledged_by_profile_id: UUID | None = None
    created_at: UTCDatetime
    updated_at: UTCDatetime


class IncidentProcessingEventResponse(PRAVAHBaseSchema):
    id: UUID
    incident_id: UUID | None = None
    civilian_report_id: UUID | None = None
    event_type: str
    actor_profile_id: UUID | None = None
    department_id: UUID | None = None
    provider_name: str | None = None
    is_mock_provider: bool = False
    latency_ms: int | None = None
    processing_status: str
    error_detail: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: UTCDatetime


class AssociatedReportDetail(PRAVAHBaseSchema):
    report: CivilianReportResponse
    link_method: ReportLinkMethod
    is_primary_report: bool
    is_active: bool
    confidence_score: float | None = None
    provenance_metadata: dict[str, Any] = Field(default_factory=dict)
    linked_at: UTCDatetime
    signed_photo_url: str | None = None


class IncidentInboxItem(PRAVAHBaseSchema):
    incident: IncidentSummary
    department_state: IncidentDepartmentStateResponse | None = None
    lead_department_id: UUID | None = None
    lead_department_code: str | None = None
    lead_department_name: str | None = None
    active_claim: IncidentClaimResponse | None = None
    current_classification: IncidentClassificationResponse | None = None
    notification_reason: str | None = None
    routing_rule_code: str | None = None
    is_auto_notified_to_viewer: bool = False
    requires_claim_action: bool = False
    report_count: int = 0
    acknowledged_by_viewer: bool = False


class IncidentInboxResponse(PRAVAHBaseSchema):
    items: list[IncidentInboxItem]
    total_count: int
    unclaimed_broadcast_count: int
    unacknowledged_count: int


class IncidentDetailResponse(PRAVAHBaseSchema):
    incident: IncidentSummary
    department_states: list[IncidentDepartmentStateResponse] = Field(default_factory=list)
    active_claim: IncidentClaimResponse | None = None
    supporting_assignments: list[SupportingDepartmentAssignmentResponse] = Field(default_factory=list)
    current_classification: IncidentClassificationResponse | None = None
    associated_reports: list[AssociatedReportDetail] = Field(default_factory=list)
    processing_events: list[IncidentProcessingEventResponse] = Field(default_factory=list)


class IncidentVerifyRequest(PRAVAHBaseSchema):
    verification_notes: str = Field(..., min_length=3, max_length=1000)
    severity_level: SeverityLevel | None = None
    estimated_affected_people: int | None = Field(default=None, ge=0, le=1000000)


class IncidentClassificationOverrideRequest(PRAVAHBaseSchema):
    primary_category: HazardType
    secondary_categories: list[HazardType] = Field(default_factory=list)
    severity_level: SeverityLevel
    reason: str = Field(..., min_length=3, max_length=1000)
    re_evaluate_routing: bool = True


class IncidentMergeRequest(PRAVAHBaseSchema):
    source_incident_ids: list[UUID] = Field(..., min_length=1, max_length=20)
    reason: str = Field(..., min_length=3, max_length=1000)


class IncidentSplitRequest(PRAVAHBaseSchema):
    report_ids: list[UUID] = Field(..., min_length=1, max_length=50)
    new_title: str | None = Field(default=None, max_length=200)
    new_primary_category: HazardType | None = None
    reason: str = Field(..., min_length=3, max_length=1000)


class IncidentReassociateRequest(PRAVAHBaseSchema):
    report_id: UUID
    target_incident_id: UUID
    reason: str = Field(..., min_length=3, max_length=1000)


class SupportingDepartmentNotifyRequest(PRAVAHBaseSchema):
    department_id: UUID
    support_role: str = Field(..., min_length=2, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)


class Phase3IncidentContractResponse(PRAVAHBaseSchema):
    contract_version: str = "v1"
    incident_id: UUID
    incident_code: str
    primary_category: HazardType
    secondary_categories: list[HazardType] = Field(default_factory=list)
    classification_state: Literal["verified", "provisional"]
    incident_location: GeoPoint | None = None
    location_uncertain: bool = False
    location_uncertainty_m: float | None = None
    location_assistance_required: bool = False
    outside_city_boundary: bool = False
    city_boundary_status: str = "inside_approximate_boundary"
    first_reported_at: UTCDatetime
    last_reported_at: UTCDatetime
    associated_report_ids: list[UUID] = Field(default_factory=list)
    supporting_evidence: dict[str, Any] = Field(default_factory=dict)
    lead_department_id: UUID | None = None
    lead_department_code: str | None = None
    supporting_departments: list[dict[str, Any]] = Field(default_factory=list)
    verification_state: Literal["verified", "requires_verification", "pending_review"]
    lifecycle_state: IncidentStatus
    human_reviewed_severity: SeverityLevel | None = None
    estimated_affected_people: int | None = None
    urgency_ready: bool = True
    note_no_phase3_scoring: str = (
        "Phase 2 operational contract only; urgency scoring and CP-SAT allocation run in Phase 3."
    )
    lifecycle_events: list[IncidentProcessingEventResponse] = Field(default_factory=list)


class CategoryMetricItem(PRAVAHBaseSchema):
    category: str
    count: int


class DepartmentNotificationMetricItem(PRAVAHBaseSchema):
    department_code: str
    department_name: str
    notifications_count: int
    auto_notified_count: int
    acknowledged_count: int


class Phase2AnalyticsSummaryResponse(PRAVAHBaseSchema):
    total_reports_received: int
    unique_incidents_created: int
    reports_consolidated_into_existing: int
    duplicate_report_reduction_pct: float
    unidentified_incidents_count: int
    claimed_incidents_count: int
    unclaimed_incidents_count: int
    manual_review_required_count: int
    processing_failures_count: int
    outside_boundary_incidents_count: int
    location_uncertain_incidents_count: int
    avg_ai_latency_ms: float | None = None
    mock_classifications_count: int
    real_llm_classifications_count: int
    classification_distribution: list[CategoryMetricItem] = Field(default_factory=list)
    uncertainty_distribution: list[CategoryMetricItem] = Field(default_factory=list)
    department_notifications: list[DepartmentNotificationMetricItem] = Field(default_factory=list)
    recent_clustering_events: list[IncidentProcessingEventResponse] = Field(default_factory=list)
    privacy_notice: str = (
        "Aggregate operational telemetry only; citizen photos, exact addresses, and personal identifiers are excluded."
    )
    evaluation_metrics_notice: str = (
        "Precision/Recall/F1 metrics are omitted because no verified benchmark evaluation dataset is attached."
    )
    generated_at: UTCDatetime


class AuditRecordResponse(PRAVAHBaseSchema):
    id: UUID
    actor_profile_id: UUID | None = None
    actor_department_id: UUID | None = None
    actor_role_code: str | None = None
    action: str
    entity_type: str
    entity_id: UUID | None = None
    request_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    occurred_at: UTCDatetime
