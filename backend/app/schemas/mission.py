"""Rescue mission, field status update, and GPS telemetry API contracts."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.common import GeoPoint, MissionStatus, PRAVAHBaseSchema, PriorityLevel, UTCDatetime


class RescueMissionResponse(PRAVAHBaseSchema):
    id: UUID
    mission_code: str
    incident_id: UUID
    allocation_assignment_id: UUID | None = None
    department_id: UUID
    rescue_team_id: UUID | None = None
    lead_personnel_id: UUID | None = None
    mission_status: MissionStatus
    priority_level: PriorityLevel
    target_location: GeoPoint
    instructions: str | None = None
    dispatched_at: UTCDatetime | None = None
    arrived_at: UTCDatetime | None = None
    completed_at: UTCDatetime | None = None
    created_at: UTCDatetime
    updated_at: UTCDatetime


class MissionUpdateCreateRequest(PRAVAHBaseSchema):
    new_status: MissionStatus
    summary: str = Field(..., min_length=3, max_length=2000)
    casualties_assisted: int | None = Field(default=None, ge=0)
    field_notes: dict[str, Any] = Field(default_factory=dict)
    media_urls: list[str] = Field(default_factory=list, max_length=10)
    recorded_at: UTCDatetime | None = None


class MissionUpdateResponse(PRAVAHBaseSchema):
    id: UUID
    mission_id: UUID
    updated_by_profile_id: UUID | None = None
    previous_status: MissionStatus | None = None
    new_status: MissionStatus
    summary: str
    casualties_assisted: int | None = None
    field_notes: dict[str, Any] = Field(default_factory=dict)
    media_urls: list[str] = Field(default_factory=list)
    recorded_at: UTCDatetime


class LocationUpdateCreateRequest(PRAVAHBaseSchema):
    rescue_team_id: UUID | None = None
    rescue_personnel_id: UUID | None = None
    mission_id: UUID | None = None
    resource_id: UUID | None = None
    location: GeoPoint
    heading_deg: float | None = Field(default=None, ge=0.0, le=360.0)
    speed_mps: float | None = Field(default=None, ge=0.0)
    accuracy_m: float | None = Field(default=None, ge=0.0)
    recorded_at: UTCDatetime | None = None

    @model_validator(mode="after")
    def _validate_subject(self) -> "LocationUpdateCreateRequest":
        if not any((self.rescue_team_id, self.rescue_personnel_id, self.resource_id)):
            raise ValueError(
                "At least one of rescue_team_id, rescue_personnel_id, or resource_id must be provided."
            )
        return self


class LocationUpdateResponse(PRAVAHBaseSchema):
    id: UUID
    rescue_team_id: UUID | None = None
    rescue_personnel_id: UUID | None = None
    mission_id: UUID | None = None
    resource_id: UUID | None = None
    location: GeoPoint
    heading_deg: float | None = None
    speed_mps: float | None = None
    accuracy_m: float | None = None
    recorded_at: UTCDatetime
