"""Phase 4 Pydantic contracts for mission dispatch, live tracking, GIS layers, comms, transfers, closure, and analytics."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.common import (
    ChannelType,
    ExternalAgencyType,
    ExternalRequestStatus,
    GeoPoint,
    HazardType,
    MessageType,
    MissionStatus,
    PRAVAHBaseSchema,
    PriorityLevel,
    ResourceRequestStatus,
    SeverityLevel,
    UTCDatetime,
)
from app.schemas.incident import CivilianReportResponse
from app.schemas.mission import MissionUpdateResponse


class PlanDeploymentAuthorizeRequest(PRAVAHBaseSchema):
    """Departmental human authorization to reserve resources and dispatch rescue missions."""

    assignment_ids: list[UUID] = Field(
        default_factory=list,
        description="Optional subset of assignment IDs owned by caller's department; empty authorizes all eligible department assignments in the plan.",
    )
    decision_reason: str = Field(..., min_length=3, max_length=1000)
    instructions_override: str | None = Field(default=None, max_length=2000)


class AuthorizedMissionBrief(PRAVAHBaseSchema):
    mission_id: UUID
    mission_code: str
    incident_id: UUID
    incident_code: str | None = None
    resource_id: UUID | None = None
    resource_code: str | None = None
    rescue_team_id: UUID | None = None
    rescue_team_code: str | None = None
    mission_status: MissionStatus
    route_source: str | None = None
    estimated_distance_m: float | None = None
    estimated_duration_s: int | None = None


class PlanDeploymentAuthorizeResponse(PRAVAHBaseSchema):
    allocation_plan_id: UUID
    authorized_by_profile_id: UUID
    department_id: UUID | None = None
    missions_created: list[AuthorizedMissionBrief] = Field(default_factory=list)
    already_dispatched_assignment_ids: list[UUID] = Field(default_factory=list)
    skipped_conflicts: list[str] = Field(default_factory=list)
    reoptimization_triggered: bool = False
    authorized_at: UTCDatetime


class DirectTeamMissionAssignRequest(PRAVAHBaseSchema):
    incident_id: UUID
    rescue_team_id: UUID
    priority_level: PriorityLevel | None = None
    instructions: str = Field(..., min_length=3, max_length=1000)
    trigger_reoptimization: bool = True


class TeamLocationSnapshotResponse(PRAVAHBaseSchema):
    rescue_team_id: UUID | None = None
    team_code: str | None = None
    team_name: str | None = None
    mission_id: UUID | None = None
    location: GeoPoint
    accuracy_m: float | None = None
    heading_deg: float | None = None
    speed_mps: float | None = None
    recorded_at: UTCDatetime
    age_seconds: int = 0
    is_stale: bool = False


class Phase4MissionSummaryResponse(PRAVAHBaseSchema):
    id: UUID
    mission_code: str
    incident_id: UUID
    incident_code: str | None = None
    incident_title: str | None = None
    hazard_type: HazardType | None = None
    severity_level: SeverityLevel | None = None
    urgency_score: float | None = None
    department_id: UUID
    department_code: str | None = None
    department_name: str | None = None
    rescue_team_id: UUID | None = None
    rescue_team_code: str | None = None
    rescue_team_name: str | None = None
    resource_id: UUID | None = None
    resource_code: str | None = None
    resource_name: str | None = None
    allocation_plan_id: UUID | None = None
    allocation_assignment_id: UUID | None = None
    mission_status: MissionStatus
    priority_level: PriorityLevel
    target_location: GeoPoint
    instructions: str | None = None
    estimated_distance_m: float | None = None
    estimated_duration_s: int | None = None
    route_source: str | None = None
    completion_verified_at: UTCDatetime | None = None
    dispatched_at: UTCDatetime | None = None
    arrived_at: UTCDatetime | None = None
    completed_at: UTCDatetime | None = None
    created_at: UTCDatetime
    latest_team_location: TeamLocationSnapshotResponse | None = None


class Phase4MissionDetailResponse(Phase4MissionSummaryResponse):
    incident_summary: str | None = None
    route_geometry: dict[str, Any] | None = None
    verification_notes: str | None = None
    updates: list[MissionUpdateResponse] = Field(default_factory=list)
    supporting_teams: list[TeamLocationSnapshotResponse] = Field(default_factory=list)


class MissionStatusTransitionRequest(PRAVAHBaseSchema):
    new_status: Literal[
        "acknowledged",
        "en_route",
        "on_scene",
        "arrived",
        "in_progress",
        "completed",
        "aborted",
        "unable_to_respond",
    ]
    summary: str = Field(..., min_length=3, max_length=2000)
    casualties_assisted: int | None = Field(default=None, ge=0)
    field_notes: dict[str, Any] = Field(default_factory=dict)
    recorded_at: UTCDatetime | None = None


class MissionVerifyCompleteRequest(PRAVAHBaseSchema):
    verification_notes: str = Field(..., min_length=3, max_length=1000)
    release_resources: bool = True
    trigger_reoptimization: bool = True


class MissionTelemetryIngestRequest(PRAVAHBaseSchema):
    location: GeoPoint
    accuracy_m: float | None = Field(default=None, ge=0.0)
    heading_deg: float | None = Field(default=None, ge=0.0, le=360.0)
    speed_mps: float | None = Field(default=None, ge=0.0)
    recorded_at: UTCDatetime | None = None


class IncidentClosureRequest(PRAVAHBaseSchema):
    closure_notes: str = Field(..., min_length=3, max_length=2000)
    trigger_reoptimization: bool = True


class IncidentClosureResponse(PRAVAHBaseSchema):
    incident_id: UUID
    incident_code: str
    status: str
    closed_by_profile_id: UUID
    closed_at: UTCDatetime
    closure_notes: str
    released_resources_count: int = 0
    reoptimization_triggered: bool = False


class ChannelEnsureRequest(PRAVAHBaseSchema):
    channel_type: ChannelType = ChannelType.INTERDEPARTMENTAL
    incident_id: UUID | None = None
    mission_id: UUID | None = None
    target_department_id: UUID | None = None
    name: str | None = Field(default=None, min_length=2, max_length=120)

    @model_validator(mode="after")
    def _check_scope(self) -> "ChannelEnsureRequest":
        if (
            self.channel_type in {ChannelType.INCIDENT_WAR_ROOM, ChannelType.MISSION_TACTICAL}
            and self.incident_id is None
            and self.mission_id is None
        ):
            raise ValueError("incident_id or mission_id is required for tactical/incident channels.")
        return self


class ChannelOverviewResponse(PRAVAHBaseSchema):
    id: UUID
    channel_code: str
    name: str
    channel_type: ChannelType
    incident_id: UUID | None = None
    mission_id: UUID | None = None
    peer_department_id: UUID | None = None
    participant_department_ids: list[UUID] = Field(default_factory=list)
    unread_count: int = 0
    last_message_preview: str | None = None
    last_message_at: UTCDatetime | None = None
    created_at: UTCDatetime


class EnrichedMessageResponse(PRAVAHBaseSchema):
    id: UUID
    channel_id: UUID
    sender_profile_id: UUID | None = None
    sender_name: str | None = None
    sender_department_id: UUID | None = None
    sender_department_code: str | None = None
    sender_department_name: str | None = None
    reply_to_message_id: UUID | None = None
    message_type: MessageType = MessageType.TEXT
    body: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    sent_at: UTCDatetime


class ResourceRequestCreateRequest(PRAVAHBaseSchema):
    incident_id: UUID
    target_department_id: UUID
    requested_capability_code: str = Field(..., min_length=2, max_length=64)
    requested_quantity: int = Field(..., ge=1, le=100)
    priority_level: PriorityLevel = PriorityLevel.HIGH
    justification: str = Field(..., min_length=3, max_length=1000)


class ResourceRequestRespondRequest(PRAVAHBaseSchema):
    decision: Literal["approved", "partially_approved", "rejected"]
    approved_quantity: int | None = Field(default=None, ge=0, le=100)
    assigned_resource_id: UUID | None = None
    response_notes: str = Field(..., min_length=3, max_length=1000)
    trigger_reoptimization: bool = True

    @model_validator(mode="after")
    def _validate_decision(self) -> "ResourceRequestRespondRequest":
        if self.decision in {"approved", "partially_approved"} and self.assigned_resource_id is None:
            raise ValueError("assigned_resource_id is required when approving a resource transfer.")
        return self


class ResourceRequestResponse(PRAVAHBaseSchema):
    id: UUID
    incident_id: UUID
    incident_code: str | None = None
    requesting_department_id: UUID
    requesting_department_code: str | None = None
    requesting_department_name: str | None = None
    target_department_id: UUID
    target_department_code: str | None = None
    target_department_name: str | None = None
    requested_capability_code: str
    requested_quantity: int
    approved_quantity: int | None = None
    assigned_resource_id: UUID | None = None
    assigned_resource_code: str | None = None
    priority_level: PriorityLevel
    request_status: ResourceRequestStatus
    transfer_status: str
    is_temporary_transfer: bool = True
    justification: str | None = None
    response_notes: str | None = None
    requested_at: UTCDatetime
    responded_at: UTCDatetime | None = None
    released_at: UTCDatetime | None = None


class ExternalRequestCreateRequest(PRAVAHBaseSchema):
    incident_id: UUID
    external_agency_name: str = Field(..., min_length=2, max_length=150)
    external_agency_type: ExternalAgencyType
    requested_capability_code: str = Field(..., min_length=2, max_length=64)
    requested_quantity: int = Field(..., ge=1, le=500)
    notes: str | None = Field(default=None, max_length=1000)


class ExternalRequestConfirmRequest(PRAVAHBaseSchema):
    confirmed_quantity: int = Field(..., ge=1, le=500)
    external_reference_code: str | None = Field(default=None, max_length=100)
    notes: str | None = Field(default=None, max_length=1000)
    trigger_reoptimization: bool = True


class ExternalRequestResponse(PRAVAHBaseSchema):
    id: UUID
    incident_id: UUID
    incident_code: str | None = None
    requesting_department_id: UUID
    requesting_department_name: str | None = None
    external_agency_name: str
    external_agency_type: ExternalAgencyType
    requested_capability_code: str
    requested_quantity: int
    confirmed_quantity: int = 0
    request_status: ExternalRequestStatus
    external_reference_code: str | None = None
    added_resource_id: UUID | None = None
    notes: str | None = None
    confirmed_at: UTCDatetime | None = None
    created_at: UTCDatetime


class ResourceAvailabilityHistoryItem(PRAVAHBaseSchema):
    id: UUID
    resource_id: UUID
    incident_id: UUID | None = None
    allocation_plan_id: UUID | None = None
    availability_state: str
    quantity: int
    is_active: bool
    notes: str | None = None
    valid_from: UTCDatetime
    valid_until: UTCDatetime | None = None


class MapIncidentMarker(PRAVAHBaseSchema):
    incident_id: UUID
    incident_code: str
    title: str
    hazard_type: HazardType
    severity_level: SeverityLevel
    status: str
    urgency_score: float | None = None
    report_count: int = 1
    location: GeoPoint
    primary_department_code: str | None = None
    outside_city_boundary: bool = False


class MapResourceMarker(PRAVAHBaseSchema):
    resource_id: UUID
    resource_code: str
    name: str
    resource_type: str
    status: str
    owner_department_code: str
    available_quantity: int
    total_quantity: int
    location: GeoPoint
    is_simulated: bool = False


class MapRouteFeature(PRAVAHBaseSchema):
    mission_id: UUID
    mission_code: str
    incident_id: UUID
    rescue_team_code: str | None = None
    mission_status: MissionStatus
    route_source: str | None = None
    estimated_distance_m: float | None = None
    estimated_duration_s: int | None = None
    route_geometry: dict[str, Any] | None = None


class DepartmentalMapLayersResponse(PRAVAHBaseSchema):
    map_engine: Literal["maplibre"] = "maplibre"
    tile_attribution: str = "© OpenStreetMap contributors"
    viewport_center: GeoPoint
    incidents: list[MapIncidentMarker] = Field(default_factory=list)
    resources: list[MapResourceMarker] = Field(default_factory=list)
    rescue_teams: list[TeamLocationSnapshotResponse] = Field(default_factory=list)
    routes: list[MapRouteFeature] = Field(default_factory=list)
    generated_at: UTCDatetime


class RescueMissionMapResponse(PRAVAHBaseSchema):
    map_engine: Literal["maplibre"] = "maplibre"
    tile_attribution: str = "© OpenStreetMap contributors"
    mission: Phase4MissionDetailResponse
    own_team_location: TeamLocationSnapshotResponse | None = None
    supporting_teams: list[TeamLocationSnapshotResponse] = Field(default_factory=list)
    generated_at: UTCDatetime


class StatusCountItem(PRAVAHBaseSchema):
    status: str
    count: int


class Phase4AnalyticsSummaryResponse(PRAVAHBaseSchema):
    active_missions_count: int = 0
    completed_missions_count: int = 0
    verified_missions_count: int = 0
    aborted_unable_missions_count: int = 0
    mission_status_distribution: list[StatusCountItem] = Field(default_factory=list)
    avg_dispatch_to_arrival_minutes: float | None = None
    avg_dispatch_to_completion_minutes: float | None = None
    assistance_requests_total: int = 0
    approved_transfers_total: int = 0
    released_transfers_total: int = 0
    external_requests_total: int = 0
    confirmed_external_requests_total: int = 0
    plan_reviews_approved_total: int = 0
    plan_reviews_rejected_total: int = 0
    incidents_resolved_or_closed_total: int = 0
    privacy_notice: str = (
        "Aggregate operational telemetry only; live rescue GPS tracks, citizen PII, and private media remain restricted."
    )
    generated_at: UTCDatetime


class CivilianReportLifecycleResponse(CivilianReportResponse):
    """Enriched civilian-safe report view showing incident lifecycle stage & authorized ETA (no sensitive GPS/team PII)."""

    linked_incident_code: str | None = None
    linked_incident_status: str | None = None
    lifecycle_stage: Literal[
        "report_received",
        "incident_under_review",
        "departmental_acknowledgement",
        "response_assigned",
        "response_in_progress",
        "incident_resolved_or_closed",
    ] = "report_received"
    lifecycle_label: str = "Report received"
    authorized_eta_minutes: int | None = None
    active_missions_count: int = 0
