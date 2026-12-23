"""Incident intelligence SQLAlchemy ORM models."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, Float, ForeignKey, Integer, Numeric, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import Geography
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, _utc_now
from app.schemas.common import (
    ClaimStatus,
    ClassificationModality,
    ClassificationReviewStatus,
    HazardType,
    IncidentStatus,
    ReportIngestionStatus,
    ReportLinkMethod,
    SeverityLevel,
    SupportAssignmentStatus,
)


def _enum_values(enum_cls: Any) -> list[str]:
    return [member.value for member in enum_cls]


class CivilianReport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "civilian_reports"

    reporter_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    client_submission_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), unique=True, nullable=True
    )
    is_sos: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    raw_title: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    reported_hazard_hint: Mapped[HazardType | None] = mapped_column(
        SAEnum(HazardType, name="hazard_type", values_callable=_enum_values),
        nullable=True,
    )
    photo_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    media_urls: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    media_metadata: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    location: Mapped[str | None] = mapped_column(Geography("Point", 4326), nullable=True)
    location_accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_captured_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    location_source: Mapped[str | None] = mapped_column(Text, nullable=True, default="gps")
    is_last_known_location: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    location_unavailable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requires_location_assistance: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    location_uncertainty_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    address_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    ward_or_zone: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_guest_submission: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    guest_session_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    ingestion_status: Mapped[ReportIngestionStatus] = mapped_column(
        SAEnum(ReportIngestionStatus, name="report_ingestion_status", values_callable=_enum_values),
        nullable=False,
        default=ReportIngestionStatus.RECEIVED,
    )
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class Incident(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "incidents"

    incident_code: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    primary_department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    hazard_type: Mapped[HazardType] = mapped_column(
        SAEnum(HazardType, name="hazard_type", values_callable=_enum_values),
        nullable=False,
        default=HazardType.OTHER,
    )
    secondary_categories: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    supporting_evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    severity_level: Mapped[SeverityLevel] = mapped_column(
        SAEnum(SeverityLevel, name="severity_level", values_callable=_enum_values),
        nullable=False,
        default=SeverityLevel.MODERATE,
    )
    status: Mapped[IncidentStatus] = mapped_column(
        SAEnum(IncidentStatus, name="incident_status", values_callable=_enum_values),
        nullable=False,
        default=IncidentStatus.REPORTED,
    )
    initial_location: Mapped[str | None] = mapped_column(Geography("Point", 4326), nullable=True)
    centroid_location: Mapped[str | None] = mapped_column(Geography("Point", 4326), nullable=True)
    location_uncertain: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    location_uncertainty_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_assistance_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    outside_city_boundary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    city_boundary_status: Mapped[str] = mapped_column(
        Text, nullable=False, default="inside_approximate_boundary"
    )
    is_all_department_broadcast: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    requires_verification: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    verified_by_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    phase3_contract_version: Mapped[str] = mapped_column(Text, nullable=False, default="v1")
    location_corrected_by_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    location_corrected_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    location_correction_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    affected_radius_m: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    affected_area: Mapped[str | None] = mapped_column(Geography("Polygon", 4326), nullable=True)
    report_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    estimated_affected_people: Mapped[int | None] = mapped_column(Integer, nullable=True)
    first_reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    last_reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_by_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closure_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class IncidentReportAssociation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "incident_report_associations"

    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    civilian_report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("civilian_reports.id", ondelete="CASCADE"), nullable=False
    )
    merged_from_incident_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True
    )
    link_method: Mapped[ReportLinkMethod] = mapped_column(
        SAEnum(ReportLinkMethod, name="report_link_method", values_callable=_enum_values),
        nullable=False,
        default=ReportLinkMethod.SPATIAL_TEMPORAL_RULE,
    )
    is_primary_report: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    confidence_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 4), nullable=True)
    provenance_metadata: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    linked_by_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    linked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    unlinked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class IncidentClassification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "incident_classifications"

    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=True
    )
    civilian_report_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("civilian_reports.id", ondelete="CASCADE"), nullable=True
    )
    primary_category: Mapped[HazardType | None] = mapped_column(
        SAEnum(HazardType, name="hazard_type", values_callable=_enum_values),
        nullable=True,
    )
    hazard_type: Mapped[HazardType] = mapped_column(
        SAEnum(HazardType, name="hazard_type", values_callable=_enum_values),
        nullable=False,
    )
    secondary_categories: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    severity_level: Mapped[SeverityLevel] = mapped_column(
        SAEnum(SeverityLevel, name="severity_level", values_callable=_enum_values),
        nullable=False,
    )
    modality: Mapped[ClassificationModality] = mapped_column(
        SAEnum(ClassificationModality, name="classification_modality", values_callable=_enum_values),
        nullable=False,
    )
    confidence_score: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    model_name: Mapped[str] = mapped_column(Text, nullable=False)
    model_version: Mapped[str] = mapped_column(Text, nullable=False)
    incident_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    supporting_evidence: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    evidence_conflicts: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    suggested_capabilities: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    recommended_departments: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    review_status: Mapped[ClassificationReviewStatus] = mapped_column(
        SAEnum(
            ClassificationReviewStatus,
            name="classification_review_status",
            values_callable=_enum_values,
        ),
        nullable=False,
        default=ClassificationReviewStatus.AUTO_ACCEPTED,
    )
    requires_human_review: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    uncertainty_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    classification_source: Mapped[str] = mapped_column(
        Text, nullable=False, default="multimodal_llm"
    )
    provider_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_mock_provider: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fallback_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_labels: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    classified_by_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    classified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class IncidentClaim(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "incident_claims"

    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    claimed_by_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False
    )
    claim_status: Mapped[ClaimStatus] = mapped_column(
        SAEnum(ClaimStatus, name="claim_status", values_callable=_enum_values),
        nullable=False,
        default=ClaimStatus.ACTIVE,
    )
    claim_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    claimed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SupportingDepartmentAssignment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "supporting_department_assignments"

    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    assigned_by_department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    assigned_by_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    support_role: Mapped[str] = mapped_column(Text, nullable=False)
    assignment_status: Mapped[SupportAssignmentStatus] = mapped_column(
        SAEnum(
            SupportAssignmentStatus,
            name="support_assignment_status",
            values_callable=_enum_values,
        ),
        nullable=False,
        default=SupportAssignmentStatus.REQUESTED,
    )
    is_auto_notified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notification_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    routing_rule_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class IncidentDepartmentState(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "incident_department_states"

    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    responsibility_role: Mapped[str] = mapped_column(Text, nullable=False, default="primary")
    is_lead: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_auto_notified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notification_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    routing_rule_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_by_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )


class IncidentProcessingEvent(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "incident_processing_events"

    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=True
    )
    civilian_report_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("civilian_reports.id", ondelete="CASCADE"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    actor_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    provider_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_mock_provider: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    processing_status: Mapped[str] = mapped_column(Text, nullable=False, default="completed")
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class IntelligencePolicy(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "intelligence_policies"

    policy_version: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    min_cluster_size: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    boundary_name: Mapped[str] = mapped_column(Text, nullable=False)
    is_approximate_boundary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    boundary_geojson: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    category_tolerances: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
