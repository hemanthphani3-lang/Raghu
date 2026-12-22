"""Resource management SQLAlchemy ORM models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, ForeignKey, Integer, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import Geography
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, _utc_now
from app.schemas.common import (
    AvailabilityState,
    ExternalAgencyType,
    ExternalRequestStatus,
    PriorityLevel,
    RequirementStatus,
    ResourceRequestStatus,
    ResourceStatus,
)


def _enum_values(enum_cls: Any) -> list[str]:
    return [member.value for member in enum_cls]


class Resource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resources"

    owner_department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    resource_code: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    resource_type: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ResourceStatus] = mapped_column(
        SAEnum(ResourceStatus, name="resource_status", values_callable=_enum_values),
        nullable=False,
        default=ResourceStatus.AVAILABLE,
    )
    total_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    available_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    unit_label: Mapped[str] = mapped_column(Text, nullable=False, default="unit")
    home_station_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    home_location: Mapped[str | None] = mapped_column(Geography("Point", 4326), nullable=True)
    current_location: Mapped[str | None] = mapped_column(Geography("Point", 4326), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, nullable=False, default=dict
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class ResourceCapability(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resource_capabilities"
    __table_args__ = (
        UniqueConstraint("resource_id", "capability_code", name="uq_resource_capability_code"),
    )

    resource_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("resources.id", ondelete="CASCADE"), nullable=False
    )
    capability_code: Mapped[str] = mapped_column(Text, nullable=False)
    capability_name: Mapped[str] = mapped_column(Text, nullable=False)
    proficiency_level: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    specifications: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class IncidentResourceRequirement(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "incident_resource_requirements"

    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    required_capability_code: Mapped[str] = mapped_column(Text, nullable=False)
    preferred_department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    required_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    fulfilled_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    priority_rank: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    requirement_status: Mapped[RequirementStatus] = mapped_column(
        SAEnum(RequirementStatus, name="requirement_status", values_callable=_enum_values),
        nullable=False,
        default=RequirementStatus.OPEN,
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )


class ResourceAvailabilityRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resource_availability_records"

    resource_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("resources.id", ondelete="CASCADE"), nullable=False
    )
    allocation_plan_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("allocation_plans.id", ondelete="SET NULL"), nullable=True
    )
    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True
    )
    availability_state: Mapped[AvailabilityState] = mapped_column(
        SAEnum(AvailabilityState, name="availability_state", values_callable=_enum_values),
        nullable=False,
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    valid_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reservation_token: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), unique=True, nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    recorded_by_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class ResourceRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "resource_requests"

    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    requesting_department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    target_department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    requested_by_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False
    )
    reviewed_by_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    requested_capability_code: Mapped[str] = mapped_column(Text, nullable=False)
    requested_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    priority_level: Mapped[PriorityLevel] = mapped_column(
        SAEnum(PriorityLevel, name="priority_level", values_callable=_enum_values),
        nullable=False,
        default=PriorityLevel.NORMAL,
    )
    request_status: Mapped[ResourceRequestStatus] = mapped_column(
        SAEnum(ResourceRequestStatus, name="resource_request_status", values_callable=_enum_values),
        nullable=False,
        default=ResourceRequestStatus.PENDING,
    )
    justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    response_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ExternalResourceRequest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "external_resource_requests"

    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    requesting_department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    requested_by_profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False
    )
    external_agency_name: Mapped[str] = mapped_column(Text, nullable=False)
    external_agency_type: Mapped[ExternalAgencyType] = mapped_column(
        SAEnum(ExternalAgencyType, name="external_agency_type", values_callable=_enum_values),
        nullable=False,
    )
    requested_capability_code: Mapped[str] = mapped_column(Text, nullable=False)
    requested_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    request_status: Mapped[ExternalRequestStatus] = mapped_column(
        SAEnum(ExternalRequestStatus, name="external_request_status", values_callable=_enum_values),
        nullable=False,
        default=ExternalRequestStatus.DRAFT,
    )
    external_reference_code: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact_details: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    estimated_arrival_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
