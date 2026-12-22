"""Civilian report, incident, classification, and atomic claim API contracts."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import Field

from app.schemas.common import (
    ClaimStatus,
    ClassificationModality,
    GeoPoint,
    HazardType,
    IncidentStatus,
    PRAVAHBaseSchema,
    ReportIngestionStatus,
    SeverityLevel,
    UTCDatetime,
)


class CivilianReportCreateRequest(PRAVAHBaseSchema):
    client_submission_id: UUID | None = None
    raw_title: str | None = Field(default=None, max_length=200)
    raw_description: str = Field(..., min_length=5, max_length=4000)
    reported_hazard_hint: HazardType | None = None
    media_urls: list[str] = Field(default_factory=list, max_length=10)
    location: GeoPoint
    location_accuracy_m: float | None = Field(default=None, ge=0.0)
    address_text: str | None = Field(default=None, max_length=500)
    ward_or_zone: str | None = Field(default=None, max_length=120)
    reported_at: UTCDatetime | None = None


class CivilianReportResponse(PRAVAHBaseSchema):
    id: UUID
    reporter_profile_id: UUID | None = None
    client_submission_id: UUID | None = None
    raw_title: str | None = None
    raw_description: str
    reported_hazard_hint: HazardType | None = None
    media_urls: list[str] = Field(default_factory=list)
    location: GeoPoint
    location_accuracy_m: float | None = None
    address_text: str | None = None
    ward_or_zone: str | None = None
    ingestion_status: ReportIngestionStatus
    linked_incident_id: UUID | None = None
    reported_at: UTCDatetime
    created_at: UTCDatetime
    updated_at: UTCDatetime


class IncidentSummary(PRAVAHBaseSchema):
    id: UUID
    incident_code: str
    primary_department_id: UUID | None = None
    title: str
    summary: str | None = None
    hazard_type: HazardType
    severity_level: SeverityLevel
    status: IncidentStatus
    centroid_location: GeoPoint
    affected_radius_m: float = Field(..., gt=0.0)
    report_count: int = Field(..., ge=0)
    estimated_affected_people: int | None = Field(default=None, ge=0)
    first_reported_at: UTCDatetime
    last_reported_at: UTCDatetime
    resolved_at: UTCDatetime | None = None
    version: int = Field(..., ge=1)


class IncidentClassificationRequest(PRAVAHBaseSchema):
    incident_id: UUID | None = None
    civilian_report_id: UUID | None = None
    hazard_type: HazardType
    severity_level: SeverityLevel
    modality: ClassificationModality
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    model_name: str = Field(..., min_length=1, max_length=100)
    model_version: str = Field(..., min_length=1, max_length=64)
    raw_labels: dict[str, Any] = Field(default_factory=dict)


class IncidentClassificationResponse(PRAVAHBaseSchema):
    id: UUID
    incident_id: UUID | None = None
    civilian_report_id: UUID | None = None
    hazard_type: HazardType
    severity_level: SeverityLevel
    modality: ClassificationModality
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    model_name: str
    model_version: str
    raw_labels: dict[str, Any] = Field(default_factory=dict)
    is_current: bool = True
    classified_by_profile_id: UUID | None = None
    classified_at: UTCDatetime


class IncidentClaimRequest(PRAVAHBaseSchema):
    department_id: UUID
    claim_notes: str | None = Field(default=None, max_length=1000)


class IncidentClaimResponse(PRAVAHBaseSchema):
    id: UUID
    incident_id: UUID
    department_id: UUID
    claimed_by_profile_id: UUID
    claim_status: ClaimStatus
    claim_notes: str | None = None
    claimed_at: UTCDatetime
    released_at: UTCDatetime | None = None
