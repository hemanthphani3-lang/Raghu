"""Shared Pydantic primitives, UTC timestamp handling, GeoPoint, and domain status enums."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Annotated, Generic, TypeVar
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


def _ensure_utc_datetime(dt: datetime) -> datetime:
    """Normalize datetimes to timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


UTCDatetime = Annotated[datetime, AfterValidator(_ensure_utc_datetime)]


class PRAVAHBaseSchema(BaseModel):
    """Base schema enforcing consistent ORM compatibility and UTC serialization."""

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
        str_strip_whitespace=True,
    )


class GeoPoint(PRAVAHBaseSchema):
    """WGS84 geographic coordinate point matching PostGIS SRID 4326."""

    latitude: float = Field(..., ge=-90.0, le=90.0, description="Latitude in decimal degrees")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Longitude in decimal degrees")


# ----------------------------------------------------------------------------
# Canonical Domain Status Enumerations (aligned 1:1 with PostgreSQL ENUMs)
# ----------------------------------------------------------------------------


class RoleScope(StrEnum):
    CIVILIAN = "civilian"
    RESCUE = "rescue"
    DEPARTMENT = "department"
    DEVELOPER = "developer"
    SYSTEM = "system"


class DepartmentCategory(StrEnum):
    LAW_ENFORCEMENT = "law_enforcement"
    FIRE_RESCUE = "fire_rescue"
    MEDICAL_HEALTH = "medical_health"
    TRANSPORT = "transport"
    POWER_UTILITY = "power_utility"
    # Legacy enum values preserved for historical record compatibility
    MUNICIPAL = "municipal"
    DISASTER_FORCE = "disaster_force"
    CIVIL_ADMINISTRATION = "civil_administration"
    COASTAL_INDUSTRIAL = "coastal_industrial"


class TeamStatus(StrEnum):
    STANDBY = "standby"
    MOBILIZING = "mobilizing"
    DEPLOYED = "deployed"
    RETURNING = "returning"
    OFF_DUTY = "off_duty"
    UNAVAILABLE = "unavailable"


class DutyStatus(StrEnum):
    AVAILABLE = "available"
    ON_MISSION = "on_mission"
    STANDBY = "standby"
    OFF_DUTY = "off_duty"
    UNAVAILABLE = "unavailable"


class ReportIngestionStatus(StrEnum):
    RECEIVED = "received"
    PROCESSING = "processing"
    CLASSIFIED = "classified"
    ASSOCIATED_WITH_INCIDENT = "associated_with_incident"
    ROUTED = "routed"
    MANUAL_REVIEW_REQUIRED = "manual_review_required"
    PROCESSING_FAILED_RECOVERABLE = "processing_failed_recoverable"
    QUEUED_FOR_CLASSIFICATION = "queued_for_classification"
    CLUSTERED = "clustered"
    REJECTED = "rejected"
    ARCHIVED = "archived"


class HazardType(StrEnum):
    FLOOD = "flood"
    CYCLONE = "cyclone"
    FIRE = "fire"
    LABORATORY_INDUSTRIAL_FIRE = "laboratory_industrial_fire"
    EXPLOSION = "explosion"
    CHEMICAL_HAZMAT = "chemical_hazmat"
    STRUCTURAL_COLLAPSE = "structural_collapse"
    MEDICAL_EMERGENCY = "medical_emergency"
    POWER_OUTAGE = "power_outage"
    LANDSLIDE = "landslide"
    MARINE_COASTAL = "marine_coastal"
    TRAFFIC_ACCIDENT = "traffic_accident"
    PUBLIC_SAFETY = "public_safety"
    TRANSPORT_EMERGENCY = "transport_emergency"
    OTHER = "other"


class SeverityLevel(StrEnum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    CRITICAL = "critical"
    EXTREME = "extreme"


class IncidentStatus(StrEnum):
    REPORTED = "reported"
    CLASSIFIED = "classified"
    AWAITING_CLAIM = "awaiting_claim"
    CLAIMED = "claimed"
    DISPATCHING = "dispatching"
    ACTIVE = "active"
    RESOLVED = "resolved"
    CLOSED = "closed"
    DUPLICATE_MERGED = "duplicate_merged"


class ReportLinkMethod(StrEnum):
    MANUAL = "manual"
    ST_DBSCAN = "st_dbscan"
    SPATIAL_TEMPORAL_RULE = "spatial_temporal_rule"
    INCIDENT_MERGE = "incident_merge"


class ClassificationModality(StrEnum):
    TEXT = "text"
    IMAGE = "image"
    MULTIMODAL = "multimodal"
    HUMAN_OVERRIDE = "human_override"


class ClaimStatus(StrEnum):
    ACTIVE = "active"
    RELEASED = "released"
    TRANSFERRED = "transferred"
    COMPLETED = "completed"


class SupportAssignmentStatus(StrEnum):
    REQUESTED = "requested"
    ACCEPTED = "accepted"
    ACTIVE = "active"
    DECLINED = "declined"
    COMPLETED = "completed"


class ResourceStatus(StrEnum):
    AVAILABLE = "available"
    RESERVED = "reserved"
    DEPLOYED = "deployed"
    MAINTENANCE = "maintenance"
    OFFLINE = "offline"
    DECOMMISSIONED = "decommissioned"


class AvailabilityState(StrEnum):
    AVAILABLE = "available"
    SOFT_RESERVED = "soft_reserved"
    COMMITTED_RESERVED = "committed_reserved"
    DEPLOYED = "deployed"
    MAINTENANCE = "maintenance"
    UNAVAILABLE = "unavailable"


class RequirementStatus(StrEnum):
    OPEN = "open"
    PARTIALLY_FULFILLED = "partially_fulfilled"
    FULFILLED = "fulfilled"
    CANCELLED = "cancelled"


class PriorityLevel(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class ResourceRequestStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    PARTIALLY_APPROVED = "partially_approved"
    REJECTED = "rejected"
    FULFILLED = "fulfilled"
    CANCELLED = "cancelled"


class ExternalAgencyType(StrEnum):
    STATE_AGENCY = "state_agency"
    CENTRAL_FORCE = "central_force"
    PORT_AUTHORITY = "port_authority"
    PRIVATE_CONTRACTOR = "private_contractor"
    NGO = "ngo"
    NEIGHBORING_DISTRICT = "neighboring_district"


class ExternalRequestStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    ACKNOWLEDGED = "acknowledged"
    APPROVED = "approved"
    EN_ROUTE = "en_route"
    FULFILLED = "fulfilled"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class AllocationScopeType(StrEnum):
    CITYWIDE = "citywide"
    INCIDENT_SCOPED = "incident_scoped"
    DEPARTMENT_SCOPED = "department_scoped"


class AllocationPlanStatus(StrEnum):
    DRAFT = "draft"
    PROPOSED = "proposed"
    APPROVED = "approved"
    EXECUTING = "executing"
    SUPERSEDED = "superseded"
    REJECTED = "rejected"
    COMPLETED = "completed"


class AssignmentChangeType(StrEnum):
    UNCHANGED = "unchanged"
    ADDED = "added"
    MODIFIED = "modified"
    REASSIGNED = "reassigned"
    REMOVED = "removed"


class AssignmentStatus(StrEnum):
    PLANNED = "planned"
    RESERVED = "reserved"
    DISPATCHED = "dispatched"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class MissionStatus(StrEnum):
    ASSIGNED = "assigned"
    ACKNOWLEDGED = "acknowledged"
    EN_ROUTE = "en_route"
    ON_SCENE = "on_scene"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ABORTED = "aborted"
    FAILED = "failed"


class ChannelType(StrEnum):
    INCIDENT_WAR_ROOM = "incident_war_room"
    INTERDEPARTMENTAL = "interdepartmental"
    DEPARTMENT_INTERNAL = "department_internal"
    MISSION_TACTICAL = "mission_tactical"
    BROADCAST = "broadcast"


class ChannelMemberRole(StrEnum):
    OWNER = "owner"
    MODERATOR = "moderator"
    MEMBER = "member"
    OBSERVER = "observer"


class MessageType(StrEnum):
    TEXT = "text"
    SYSTEM_EVENT = "system_event"
    RESOURCE_ALERT = "resource_alert"
    LOCATION_PIN = "location_pin"
    ATTACHMENT = "attachment"


class NotificationSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    HIGH = "high"
    CRITICAL = "critical"


class DeliveryChannel(StrEnum):
    IN_APP = "in_app"
    PUSH = "push"
    SMS = "sms"
    EMAIL = "email"
    REALTIME = "realtime"


class ClassificationReviewStatus(StrEnum):
    AUTO_ACCEPTED = "auto_accepted"
    UNCERTAIN_NEEDS_REVIEW = "uncertain_needs_review"
    HUMAN_VERIFIED = "human_verified"
    HUMAN_OVERRIDDEN = "human_overridden"


class AlertScope(StrEnum):
    TARGETED = "targeted"
    BROADCAST = "broadcast"
    CLAIM_NOTIFICATION = "claim_notification"
    RESOURCE_REQUEST = "resource_request"
    SYSTEM = "system"


# ----------------------------------------------------------------------------
# Standard Envelope & Pagination Models
# ----------------------------------------------------------------------------


class ErrorDetail(PRAVAHBaseSchema):
    field: str | None = None
    message: str
    issue_type: str = "error"


class ErrorBody(PRAVAHBaseSchema):
    code: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)


class ErrorResponse(PRAVAHBaseSchema):
    error: ErrorBody
    request_id: str | None = None
    timestamp: UTCDatetime


ItemT = TypeVar("ItemT")


class PaginationMeta(PRAVAHBaseSchema):
    total: int = Field(..., ge=0)
    limit: int = Field(..., ge=1, le=100)
    offset: int = Field(..., ge=0)


class PaginatedResponse(PRAVAHBaseSchema, Generic[ItemT]):
    items: list[ItemT]
    pagination: PaginationMeta


class AuditSummary(PRAVAHBaseSchema):
    id: UUID
    action: str
    entity_type: str
    entity_id: UUID | None = None
    occurred_at: UTCDatetime
