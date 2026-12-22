"""Civilian report, incident, multimodal classification, and atomic claim API contracts."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.common import (
    ClaimStatus,
    ClassificationModality,
    ClassificationReviewStatus,
    GeoPoint,
    HazardType,
    IncidentStatus,
    PRAVAHBaseSchema,
    ReportIngestionStatus,
    SeverityLevel,
    SupportAssignmentStatus,
    UTCDatetime,
)


class CivilianReportCreateRequest(PRAVAHBaseSchema):
    client_submission_id: UUID | None = None
    is_sos: bool = False
    incident_category: HazardType | None = None
    reported_hazard_hint: HazardType | None = None
    raw_title: str | None = Field(default=None, max_length=200)
    raw_description: str | None = Field(default=None, max_length=4000)
    photo_url: str | None = Field(default=None, max_length=2000)
    media_urls: list[str] = Field(default_factory=list, max_length=10)
    media_metadata: dict[str, Any] = Field(default_factory=dict)
    location: GeoPoint | None = None
    location_accuracy_m: float | None = Field(default=None, ge=0.0)
    location_captured_at: UTCDatetime | None = None
    location_source: str = Field(default="gps", max_length=64)
    is_last_known_location: bool = False
    location_unavailable: bool = False
    requires_location_assistance: bool = False
    location_uncertainty_note: str | None = Field(default=None, max_length=500)
    address_text: str | None = Field(default=None, max_length=500)
    ward_or_zone: str | None = Field(default=None, max_length=120)
    reported_at: UTCDatetime | None = None

    @model_validator(mode="after")
    def _normalize_and_validate_payload(self) -> "CivilianReportCreateRequest":
        if self.raw_description is not None and not self.raw_description.strip():
            self.raw_description = None
        if self.photo_url is not None and not self.photo_url.strip():
            self.photo_url = None
        if self.location_uncertainty_note is not None and not self.location_uncertainty_note.strip():
            self.location_uncertainty_note = None

        category = self.incident_category or self.reported_hazard_hint
        self.incident_category = category
        self.reported_hazard_hint = category

        if self.location is None:
            self.location_unavailable = True
            self.requires_location_assistance = True
        elif self.is_last_known_location:
            if not self.location_uncertainty_note:
                self.location_uncertainty_note = "Last known device location used; requires confirmation."

        if not self.is_sos and not any(
            (
                self.raw_description,
                self.photo_url,
                self.media_urls,
                category,
            )
        ):
            raise ValueError(
                "Non-SOS reports must include at least one of raw_description, photo_url, media_urls, or incident_category."
            )
        return self


class CivilianReportResponse(PRAVAHBaseSchema):
    id: UUID
    reporter_profile_id: UUID | None = None
    client_submission_id: UUID | None = None
    is_sos: bool = False
    is_guest_submission: bool = False
    guest_session_id: UUID | None = None
    incident_category: HazardType | None = None
    reported_hazard_hint: HazardType | None = None
    raw_title: str | None = None
    raw_description: str | None = None
    photo_url: str | None = None
    media_urls: list[str] = Field(default_factory=list)
    media_metadata: dict[str, Any] = Field(default_factory=dict)
    location: GeoPoint | None = None
    location_accuracy_m: float | None = None
    location_captured_at: UTCDatetime | None = None
    location_source: str | None = "gps"
    is_last_known_location: bool = False
    location_unavailable: bool = False
    requires_location_assistance: bool = False
    location_uncertainty_note: str | None = None
    address_text: str | None = None
    ward_or_zone: str | None = None
    ingestion_status: ReportIngestionStatus
    processing_error: str | None = None
    last_processed_at: UTCDatetime | None = None
    linked_incident_id: UUID | None = None
    duplicate_submission: bool = False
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
    secondary_categories: list[HazardType] = Field(default_factory=list)
    severity_level: SeverityLevel
    status: IncidentStatus
    initial_location: GeoPoint | None = None
    centroid_location: GeoPoint | None = None
    location_uncertain: bool = False
    location_uncertainty_m: float | None = None
    location_assistance_required: bool = False
    outside_city_boundary: bool = False
    city_boundary_status: str = "inside_approximate_boundary"
    is_all_department_broadcast: bool = False
    requires_verification: bool = False
    verified_by_profile_id: UUID | None = None
    verified_at: UTCDatetime | None = None
    verification_notes: str | None = None
    location_corrected_by_profile_id: UUID | None = None
    location_corrected_at: UTCDatetime | None = None
    location_correction_reason: str | None = None
    affected_radius_m: float = Field(..., gt=0.0)
    report_count: int = Field(..., ge=0)
    estimated_affected_people: int | None = Field(default=None, ge=0)
    first_reported_at: UTCDatetime
    last_reported_at: UTCDatetime
    resolved_at: UTCDatetime | None = None
    version: int = Field(..., ge=1)


class IncidentLocationCorrectionRequest(PRAVAHBaseSchema):
    corrected_location: GeoPoint
    correction_reason: str = Field(..., min_length=3, max_length=500)


class IncidentClassificationRequest(PRAVAHBaseSchema):
    incident_id: UUID | None = None
    civilian_report_id: UUID | None = None
    primary_category: HazardType | None = None
    hazard_type: HazardType | None = None
    secondary_categories: list[HazardType] = Field(default_factory=list)
    severity_level: SeverityLevel
    modality: ClassificationModality
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    model_name: str = Field(..., min_length=1, max_length=100)
    model_version: str = Field(..., min_length=1, max_length=64)
    supporting_evidence: dict[str, Any] = Field(default_factory=dict)
    recommended_departments: list[str] = Field(default_factory=list)
    review_status: ClassificationReviewStatus = ClassificationReviewStatus.AUTO_ACCEPTED
    requires_human_review: bool = False
    uncertainty_reason: str | None = Field(default=None, max_length=500)
    raw_labels: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _sync_primary_category(self) -> "IncidentClassificationRequest":
        resolved = self.primary_category or self.hazard_type
        if resolved is None:
            raise ValueError("Either primary_category or hazard_type must be provided.")
        self.primary_category = resolved
        self.hazard_type = resolved
        if self.review_status == ClassificationReviewStatus.UNCERTAIN_NEEDS_REVIEW:
            self.requires_human_review = True
        return self


class IncidentClassificationResponse(PRAVAHBaseSchema):
    id: UUID
    incident_id: UUID | None = None
    civilian_report_id: UUID | None = None
    primary_category: HazardType
    hazard_type: HazardType
    secondary_categories: list[HazardType] = Field(default_factory=list)
    severity_level: SeverityLevel
    modality: ClassificationModality
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    model_name: str
    model_version: str
    supporting_evidence: dict[str, Any] = Field(default_factory=dict)
    recommended_departments: list[str] = Field(default_factory=list)
    review_status: ClassificationReviewStatus = ClassificationReviewStatus.AUTO_ACCEPTED
    requires_human_review: bool = False
    uncertainty_reason: str | None = None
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


class SupportingDepartmentAssignmentRequest(PRAVAHBaseSchema):
    department_id: UUID
    support_role: str = Field(..., min_length=2, max_length=120)
    notes: str | None = Field(default=None, max_length=1000)


class SupportingDepartmentAssignmentResponse(PRAVAHBaseSchema):
    id: UUID
    incident_id: UUID
    department_id: UUID
    assigned_by_department_id: UUID | None = None
    assigned_by_profile_id: UUID | None = None
    support_role: str
    assignment_status: SupportAssignmentStatus
    is_auto_notified: bool = False
    notification_reason: str | None = None
    routing_rule_code: str | None = None
    notes: str | None = None
    assigned_at: UTCDatetime
    responded_at: UTCDatetime | None = None
    completed_at: UTCDatetime | None = None
