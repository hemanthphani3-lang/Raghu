"""Phase 3 Pydantic API contracts for MCDA urgency, OSRM routing, CP-SAT optimization, human review, and sandbox simulation."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.common import (
    AllocationPlanStatus,
    AllocationScopeType,
    AssignmentChangeType,
    AssignmentStatus,
    GeoPoint,
    HazardType,
    PRAVAHBaseSchema,
    RequirementStatus,
    ResourceStatus,
    SeverityLevel,
    UTCDatetime,
)

UrgencyVerificationState = Literal["verified", "provisional", "incomplete"]
UrgencyAssessmentSource = Literal["department_verified", "provisional", "mixed_with_unknowns"]
TravelSourceType = Literal["osrm_live", "fallback_haversine_estimate"]
PlanReviewStatusType = Literal[
    "pending_review",
    "accepted_for_planning",
    "rejected",
    "revision_requested",
]
HumanReviewDecisionType = Literal[
    "accepted_for_planning",
    "rejected",
    "revision_requested",
]


class UrgencyFactorInputs(PRAVAHBaseSchema):
    severity: int | None = Field(default=None, ge=0, le=5)
    threat_to_life: int | None = Field(default=None, ge=0, le=5)
    affected_population: int | None = Field(default=None, ge=0, le=5)
    escalation_potential: int | None = Field(default=None, ge=0, le=5)
    notes: str | None = Field(default=None, max_length=1000)


class UrgencyAssessmentComputeRequest(PRAVAHBaseSchema):
    incident_id: UUID
    factors: UrgencyFactorInputs
    is_verified: bool = False
    waiting_reference_minutes: float | None = Field(default=None, gt=0.0, le=1440.0)
    trigger_reoptimization: bool = False


class UrgencyFactorBreakdownDetail(PRAVAHBaseSchema):
    raw_factors: dict[str, float | int | None] = Field(default_factory=dict)
    normalized_factors: dict[str, float | None] = Field(default_factory=dict)
    factor_weights: dict[str, float] = Field(default_factory=dict)
    weighted_contributions: dict[str, float] = Field(default_factory=dict)
    waiting_minutes_elapsed: float = Field(..., ge=0.0)
    waiting_reference_minutes: float = Field(..., gt=0.0)
    unknown_factors: list[str] = Field(default_factory=list)
    is_complete: bool
    verification_status: UrgencyVerificationState
    assessment_source: UrgencyAssessmentSource
    prototype_disclaimer: str


class UrgencyRankedIncidentItem(PRAVAHBaseSchema):
    incident_id: UUID
    incident_code: str
    title: str
    hazard_type: HazardType
    status: str
    primary_department_id: UUID | None = None
    primary_department_code: str | None = None
    urgency_score: float = Field(..., ge=0.0, le=100.0)
    priority_tier: SeverityLevel
    ranking_position: int = Field(..., ge=1)
    config_version: int = Field(..., ge=1)
    is_verified: bool
    is_simulated: bool = False
    first_reported_at: UTCDatetime
    assessed_at: UTCDatetime
    breakdown: UrgencyFactorBreakdownDetail


class UrgencyRankingListResponse(PRAVAHBaseSchema):
    config_version: int
    config_name: str
    weights: dict[str, float]
    thresholds: dict[str, Any]
    items: list[UrgencyRankedIncidentItem] = Field(default_factory=list)


class UrgencyWeightsInput(PRAVAHBaseSchema):
    severity: float = Field(..., ge=0.0, le=100.0)
    threat_to_life: float = Field(..., ge=0.0, le=100.0)
    affected_population: float = Field(..., ge=0.0, le=100.0)
    escalation_potential: float = Field(..., ge=0.0, le=100.0)
    waiting_time: float = Field(..., ge=0.0, le=100.0)

    @model_validator(mode="after")
    def _reject_all_zero(self) -> "UrgencyWeightsInput":
        total = (
            self.severity
            + self.threat_to_life
            + self.affected_population
            + self.escalation_potential
            + self.waiting_time
        )
        if total <= 0.0:
            raise ValueError("At least one urgency weight must be strictly greater than zero.")
        return self


class UrgencyWeightSimulateRequest(PRAVAHBaseSchema):
    weights: UrgencyWeightsInput
    waiting_reference_minutes: float | None = Field(default=None, gt=0.0, le=1440.0)
    include_simulated: bool = True
    include_operational: bool = True
    run_simulated_allocation: bool = False


class UrgencySimulationComparisonRow(PRAVAHBaseSchema):
    incident_id: UUID
    incident_code: str
    title: str
    is_simulated: bool
    original_score: float = Field(..., ge=0.0, le=100.0)
    simulated_score: float = Field(..., ge=0.0, le=100.0)
    score_delta: float
    original_rank: int = Field(..., ge=1)
    simulated_rank: int = Field(..., ge=1)
    rank_delta: int
    original_tier: SeverityLevel
    simulated_tier: SeverityLevel
    simulated_contributions: dict[str, float] = Field(default_factory=dict)


class ResourceCapabilityInput(PRAVAHBaseSchema):
    capability_code: str = Field(..., min_length=2, max_length=64)
    capability_name: str = Field(..., min_length=2, max_length=150)
    proficiency_level: int = Field(default=3, ge=1, le=5)
    capacity_per_unit: int = Field(default=1, ge=1, le=1000)
    capacity_unit: str = Field(default="unit", min_length=1, max_length=32)


class ResourceCapabilityDetailResponse(PRAVAHBaseSchema):
    id: UUID
    capability_code: str
    capability_name: str
    proficiency_level: int
    capacity_per_unit: int = 1
    capacity_unit: str = "unit"
    specifications: dict[str, Any] = Field(default_factory=dict)


class ResourceCreatePhase3Request(PRAVAHBaseSchema):
    owner_department_id: UUID
    resource_code: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=150)
    resource_type: str = Field(..., min_length=2, max_length=64)
    total_quantity: int = Field(default=1, ge=0)
    available_quantity: int = Field(default=1, ge=0)
    unit_label: str = Field(default="unit", min_length=1, max_length=32)
    home_station_name: str | None = Field(default=None, max_length=200)
    home_location: GeoPoint | None = None
    current_location: GeoPoint | None = None
    travel_constraints: dict[str, Any] = Field(default_factory=dict)
    operational_eligible: bool = True
    is_simulated: bool = False
    capabilities: list[ResourceCapabilityInput] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_qty(self) -> "ResourceCreatePhase3Request":
        if self.available_quantity > self.total_quantity:
            raise ValueError("available_quantity cannot exceed total_quantity.")
        return self


class ResourceUpdateRequest(PRAVAHBaseSchema):
    status: ResourceStatus | None = None
    total_quantity: int | None = Field(default=None, ge=0)
    available_quantity: int | None = Field(default=None, ge=0)
    current_location: GeoPoint | None = None
    operational_eligible: bool | None = None
    travel_constraints: dict[str, Any] | None = None
    capabilities: list[ResourceCapabilityInput] | None = None
    trigger_reoptimization: bool = False
    notes: str | None = Field(default=None, max_length=500)


class ResourceInventoryItemResponse(PRAVAHBaseSchema):
    id: UUID
    owner_department_id: UUID
    owner_department_code: str | None = None
    owner_department_name: str | None = None
    resource_code: str
    name: str
    resource_type: str
    status: ResourceStatus
    total_quantity: int
    available_quantity: int
    unit_label: str
    home_station_name: str | None = None
    home_location: GeoPoint | None = None
    current_location: GeoPoint | None = None
    location_updated_at: UTCDatetime
    travel_constraints: dict[str, Any] = Field(default_factory=dict)
    operational_eligible: bool = True
    is_simulated: bool = False
    active_commitments_count: int = 0
    capabilities: list[ResourceCapabilityDetailResponse] = Field(default_factory=list)
    version: int
    created_at: UTCDatetime
    updated_at: UTCDatetime


class IncidentRequirementItemResponse(PRAVAHBaseSchema):
    id: UUID
    incident_id: UUID
    required_capability_code: str
    preferred_department_id: UUID | None = None
    preferred_department_code: str | None = None
    required_quantity: int = Field(..., gt=0)
    fulfilled_quantity: int = Field(default=0, ge=0)
    priority_rank: int = Field(default=1, ge=1)
    requirement_status: RequirementStatus
    source: str = "template_provisional"
    capability_weight: float = Field(default=1.0, gt=0.0)
    notes: str | None = None
    is_simulated: bool = False


class IncidentRequirementUpsertItem(PRAVAHBaseSchema):
    required_capability_code: str = Field(..., min_length=2, max_length=64)
    preferred_department_id: UUID | None = None
    required_quantity: int = Field(..., gt=0, le=500)
    priority_rank: int = Field(default=1, ge=1, le=20)
    capability_weight: float = Field(default=1.0, gt=0.0, le=20.0)
    notes: str | None = Field(default=None, max_length=500)


class IncidentRequirementsUpdateRequest(PRAVAHBaseSchema):
    requirements: list[IncidentRequirementUpsertItem]
    trigger_reoptimization: bool = False


class TravelEstimateResponse(PRAVAHBaseSchema):
    incident_id: UUID
    incident_code: str | None = None
    resource_id: UUID
    resource_code: str | None = None
    travel_source: TravelSourceType
    provider_name: str
    osrm_profile: str = "driving"
    travel_distance_m: float | None = Field(default=None, ge=0.0)
    travel_duration_s: int | None = Field(default=None, ge=0)
    estimated_travel_minutes: float | None = Field(default=None, ge=0.0)
    is_feasible: bool
    infeasibility_reason: str | None = None
    estimated_at: UTCDatetime


class TravelMatrixRefreshRequest(PRAVAHBaseSchema):
    incident_ids: list[UUID] = Field(default_factory=list)
    resource_ids: list[UUID] = Field(default_factory=list)
    force_refresh: bool = False


class TravelMatrixResponse(PRAVAHBaseSchema):
    osrm_configured: bool
    osrm_reachable: bool
    osrm_base_url: str | None = None
    max_travel_seconds: int
    estimates: list[TravelEstimateResponse] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class CrossDepartmentSuggestion(PRAVAHBaseSchema):
    department_id: UUID
    department_code: str
    department_name: str
    available_resource_count: int
    available_capacity: int
    sample_resource_codes: list[str] = Field(default_factory=list)


class UnmetDemandDetailItem(PRAVAHBaseSchema):
    incident_id: UUID
    incident_code: str
    incident_title: str | None = None
    incident_urgency_score: float
    required_capability_code: str
    required_quantity: int
    served_quantity: int
    unmet_quantity: int
    capability_weight: float = 1.0
    shortage_severity: Literal["partial", "total"]
    cross_department_suggestions: list[CrossDepartmentSuggestion] = Field(default_factory=list)
    external_escalation_recommended: bool = False
    explanation: str


class AllocationAssignmentDetailResponse(PRAVAHBaseSchema):
    id: UUID
    allocation_plan_id: UUID
    incident_id: UUID
    incident_code: str | None = None
    incident_title: str | None = None
    incident_urgency_score: float | None = None
    resource_id: UUID
    resource_code: str | None = None
    resource_name: str | None = None
    requirement_id: UUID | None = None
    assigned_department_id: UUID
    assigned_department_code: str | None = None
    assigned_quantity: int
    served_capabilities: list[dict[str, Any]] = Field(default_factory=list)
    change_type: AssignmentChangeType
    previous_incident_id: UUID | None = None
    previous_quantity: int | None = None
    estimated_travel_seconds: int | None = None
    estimated_travel_minutes: float | None = None
    travel_distance_m: float | None = None
    travel_source: TravelSourceType | str = "fallback_haversine_estimate"
    assignment_score: float | None = None
    assignment_status: AssignmentStatus
    review_status: PlanReviewStatusType | str = "pending_review"
    explanation: dict[str, Any] = Field(default_factory=dict)


class AllocationOptimizeRequest(PRAVAHBaseSchema):
    trigger_event: str = Field(default="manual_optimize", min_length=2, max_length=120)
    scope_type: AllocationScopeType = AllocationScopeType.CITYWIDE
    incident_id: UUID | None = None
    department_id: UUID | None = None
    include_simulated: bool = True
    include_operational: bool = True
    refresh_travel_matrix: bool = True
    parent_plan_id: UUID | None = None
    plan_group_id: UUID | None = None


class AllocationPlanDetailResponse(PRAVAHBaseSchema):
    id: UUID
    plan_group_id: UUID
    plan_version: int = Field(..., ge=1)
    parent_plan_id: UUID | None = None
    scope_type: AllocationScopeType
    incident_id: UUID | None = None
    department_id: UUID | None = None
    plan_status: AllocationPlanStatus
    review_status: PlanReviewStatusType | str = "pending_review"
    review_notes: str | None = None
    reviewed_by_profile_id: UUID | None = None
    reviewed_at: UTCDatetime | None = None
    trigger_event: str | None = None
    incident_state_version: int = 1
    resource_state_version: int = 1
    urgency_config_version: int | None = None
    solver_name: str
    solver_status: str
    optimality_proven: bool = False
    time_limit_seconds: float | None = None
    solver_duration_ms: float | None = None
    objective_value: float | None = None
    z1_unmet_demand: float | None = None
    z2_travel_cost_seconds: float | None = None
    z3_churn_count: int | None = None
    baseline_metrics: dict[str, Any] = Field(default_factory=dict)
    projected_metrics: dict[str, Any] = Field(default_factory=dict)
    comparison_summary: dict[str, Any] = Field(default_factory=dict)
    explanation_summary: dict[str, Any] = Field(default_factory=dict)
    assignments: list[AllocationAssignmentDetailResponse] = Field(default_factory=list)
    unmet_demands: list[UnmetDemandDetailItem] = Field(default_factory=list)
    is_simulation: bool = False
    creates_rescue_mission: bool = False
    created_at: UTCDatetime
    updated_at: UTCDatetime


class AssignmentDiffRow(PRAVAHBaseSchema):
    incident_id: UUID
    incident_code: str
    resource_id: UUID
    resource_code: str
    change_type: AssignmentChangeType
    previous_incident_id: UUID | None = None
    previous_quantity: int | None = None
    new_quantity: int | None = None
    reason: str


class AllocationPlanComparisonDetailResponse(PRAVAHBaseSchema):
    baseline_plan_id: UUID | None = None
    candidate_plan_id: UUID
    baseline_version: int | None = None
    candidate_version: int
    added_count: int = 0
    removed_count: int = 0
    reassigned_count: int = 0
    unchanged_count: int = 0
    unmet_demand_delta: float = 0.0
    travel_seconds_delta: float = 0.0
    ranking_changes: list[dict[str, Any]] = Field(default_factory=list)
    assignment_diffs: list[AssignmentDiffRow] = Field(default_factory=list)
    summary_notes: list[str] = Field(default_factory=list)


class AllocationHumanReviewRequest(PRAVAHBaseSchema):
    decision: HumanReviewDecisionType
    reason: str = Field(..., min_length=3, max_length=1000)
    incident_id: UUID | None = None


class AllocationHumanReviewResponse(PRAVAHBaseSchema):
    id: UUID
    allocation_plan_id: UUID
    incident_id: UUID | None = None
    reviewer_profile_id: UUID
    reviewer_department_id: UUID | None = None
    decision: HumanReviewDecisionType
    reason: str
    creates_rescue_mission: bool = False
    reviewed_at: UTCDatetime


class UrgencyWeightSimulateResponse(PRAVAHBaseSchema):
    normalized_weights: dict[str, float]
    waiting_reference_minutes: float
    comparisons: list[UrgencySimulationComparisonRow] = Field(default_factory=list)
    simulated_allocation_plan: AllocationPlanDetailResponse | None = None
    operational_state_modified: bool = False
    prototype_disclaimer: str


class SandboxIncidentSpec(PRAVAHBaseSchema):
    incident_id: UUID | None = None
    incident_code: str = Field(..., min_length=2, max_length=48)
    title: str = Field(..., min_length=3, max_length=200)
    hazard_type: HazardType = HazardType.FIRE
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    severity: int = Field(default=3, ge=0, le=5)
    threat_to_life: int = Field(default=3, ge=0, le=5)
    affected_population: int = Field(default=2, ge=0, le=5)
    escalation_potential: int = Field(default=2, ge=0, le=5)
    waiting_minutes: float = Field(default=15.0, ge=0.0, le=1440.0)
    requirements: list[IncidentRequirementUpsertItem] = Field(default_factory=list)


class SandboxResourceOverrideSpec(PRAVAHBaseSchema):
    resource_id: UUID
    available_override: bool = True
    available_quantity_override: int | None = Field(default=None, ge=0)


class DeveloperSimulationRequest(PRAVAHBaseSchema):
    scenario_title: str = Field(default="Ad-hoc Phase 3 Sandbox Run", min_length=3, max_length=150)
    weights: UrgencyWeightsInput | None = None
    waiting_reference_minutes: float | None = Field(default=None, gt=0.0, le=1440.0)
    include_existing_simulated_incidents: bool = True
    additional_incidents: list[SandboxIncidentSpec] = Field(default_factory=list)
    factor_overrides: dict[str, UrgencyFactorInputs] = Field(default_factory=dict)
    resource_overrides: list[SandboxResourceOverrideSpec] = Field(default_factory=list)
    baseline_plan_id: UUID | None = None
    persist_sandbox_plan: bool = True


class DeveloperSimulationResponse(PRAVAHBaseSchema):
    scenario_title: str
    normalized_weights: dict[str, float]
    ranked_incidents: list[UrgencySimulationComparisonRow] = Field(default_factory=list)
    simulated_plan: AllocationPlanDetailResponse
    comparison_vs_baseline: AllocationPlanComparisonDetailResponse | None = None
    operational_state_modified: bool = False
    creates_rescue_mission: bool = False


class Phase3AnalyticsSummaryResponse(PRAVAHBaseSchema):
    urgency_band_distribution: list[dict[str, Any]] = Field(default_factory=list)
    latest_operational_plan: AllocationPlanDetailResponse | None = None
    latest_simulation_plan: AllocationPlanDetailResponse | None = None
    resource_utilization_by_department: list[dict[str, Any]] = Field(default_factory=list)
    osrm_metrics: dict[str, Any] = Field(default_factory=dict)
    recent_plan_versions: list[dict[str, Any]] = Field(default_factory=list)
    recent_human_reviews: list[AllocationHumanReviewResponse] = Field(default_factory=list)
    measured_accuracy_disclaimer: str
