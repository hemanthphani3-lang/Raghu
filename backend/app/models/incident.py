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
    raw_title: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_description: Mapped[str] = mapped_column(Text, nullable=False)
    reported_hazard_hint: Mapped[HazardType | None] = mapped_column(
        SAEnum(HazardType, name="hazard_type", values_callable=_enum_values),
        nullable=True,
    )
    media_urls: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    location: Mapped[str] = mapped_column(Geography("Point", 4326), nullable=False)
    location_accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    address_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    ward_or_zone: Mapped[str | None] = mapped_column(Text, nullable=True)
    ingestion_status: Mapped[ReportIngestionStatus] = mapped_column(
        SAEnum(ReportIngestionStatus, name="report_ingestion_status", values_callable=_enum_values),
        nullable=False,
        default=ReportIngestionStatus.RECEIVED,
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
    centroid_location: Mapped[str] = mapped_column(Geography("Point", 4326), nullable=False)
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
    hazard_type: Mapped[HazardType] = mapped_column(
        SAEnum(HazardType, name="hazard_type", values_callable=_enum_values),
        nullable=False,
    )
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
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
