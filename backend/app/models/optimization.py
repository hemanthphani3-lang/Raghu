"""Optimization and rescue deployment SQLAlchemy ORM models."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import Geography
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin, _utc_now
from app.schemas.common import (
    AllocationPlanStatus,
    AllocationScopeType,
    AssignmentChangeType,
    AssignmentStatus,
    MissionStatus,
    PriorityLevel,
    SeverityLevel,
)


def _enum_values(enum_cls: Any) -> list[str]:
    return [member.value for member in enum_cls]


class UrgencyConfiguration(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "urgency_configurations"

    config_version: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    weights: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    thresholds: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )


class UrgencyAssessmentRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "urgency_assessment_records"

    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    urgency_configuration_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("urgency_configurations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    urgency_score: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)
    priority_tier: Mapped[SeverityLevel] = mapped_column(
        SAEnum(SeverityLevel, name="severity_level", values_callable=_enum_values),
        nullable=False,
    )
    factor_breakdown: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    assessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class AllocationPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "allocation_plans"
    __table_args__ = (
        UniqueConstraint("plan_group_id", "plan_version", name="uq_allocation_plan_group_version"),
    )

    plan_group_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), nullable=False, default=uuid.uuid4
    )
    plan_version: Mapped[int] = mapped_column(Integer, nullable=False)
    parent_plan_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("allocation_plans.id", ondelete="SET NULL"), nullable=True
    )
    scope_type: Mapped[AllocationScopeType] = mapped_column(
        SAEnum(AllocationScopeType, name="allocation_scope_type", values_callable=_enum_values),
        nullable=False,
        default=AllocationScopeType.CITYWIDE,
    )
    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    plan_status: Mapped[AllocationPlanStatus] = mapped_column(
        SAEnum(AllocationPlanStatus, name="allocation_plan_status", values_callable=_enum_values),
        nullable=False,
        default=AllocationPlanStatus.DRAFT,
    )
    solver_name: Mapped[str] = mapped_column(Text, nullable=False, default="cp_sat_placeholder")
    solver_status: Mapped[str] = mapped_column(Text, nullable=False, default="not_executed")
    objective_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    projected_metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    comparison_summary: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    constraints_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_by_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    approved_by_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AllocationAssignment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "allocation_assignments"
    __table_args__ = (
        UniqueConstraint(
            "allocation_plan_id", "incident_id", "resource_id", name="uq_plan_incident_resource"
        ),
    )

    allocation_plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("allocation_plans.id", ondelete="CASCADE"), nullable=False
    )
    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    resource_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("resources.id", ondelete="RESTRICT"), nullable=False
    )
    requirement_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("incident_resource_requirements.id", ondelete="SET NULL"),
        nullable=True,
    )
    assigned_department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    assigned_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    change_type: Mapped[AssignmentChangeType] = mapped_column(
        SAEnum(AssignmentChangeType, name="assignment_change_type", values_callable=_enum_values),
        nullable=False,
        default=AssignmentChangeType.ADDED,
    )
    previous_incident_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True
    )
    previous_quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_travel_minutes: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    assignment_score: Mapped[Decimal | None] = mapped_column(Numeric(8, 4), nullable=True)
    assignment_status: Mapped[AssignmentStatus] = mapped_column(
        SAEnum(AssignmentStatus, name="assignment_status", values_callable=_enum_values),
        nullable=False,
        default=AssignmentStatus.PLANNED,
    )
    rationale: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)


class RescueMission(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "rescue_missions"

    mission_code: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )
    allocation_assignment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("allocation_assignments.id", ondelete="SET NULL"),
        nullable=True,
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    rescue_team_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rescue_teams.id", ondelete="SET NULL"), nullable=True
    )
    lead_personnel_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rescue_personnel.id", ondelete="SET NULL"), nullable=True
    )
    mission_status: Mapped[MissionStatus] = mapped_column(
        SAEnum(MissionStatus, name="mission_status", values_callable=_enum_values),
        nullable=False,
        default=MissionStatus.ASSIGNED,
    )
    priority_level: Mapped[PriorityLevel] = mapped_column(
        SAEnum(PriorityLevel, name="priority_level", values_callable=_enum_values),
        nullable=False,
        default=PriorityLevel.NORMAL,
    )
    target_location: Mapped[str] = mapped_column(Geography("Point", 4326), nullable=False)
    instructions: Mapped[str | None] = mapped_column(Text, nullable=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    arrived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MissionUpdate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "mission_updates"

    mission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rescue_missions.id", ondelete="CASCADE"), nullable=False
    )
    updated_by_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    previous_status: Mapped[MissionStatus | None] = mapped_column(
        SAEnum(MissionStatus, name="mission_status", values_callable=_enum_values),
        nullable=True,
    )
    new_status: Mapped[MissionStatus] = mapped_column(
        SAEnum(MissionStatus, name="mission_status", values_callable=_enum_values),
        nullable=False,
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    casualties_assisted: Mapped[int | None] = mapped_column(Integer, nullable=True)
    field_notes: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    media_urls: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, default=list)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class LocationUpdate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "location_updates"

    rescue_team_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rescue_teams.id", ondelete="CASCADE"), nullable=True
    )
    rescue_personnel_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rescue_personnel.id", ondelete="CASCADE"), nullable=True
    )
    mission_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rescue_missions.id", ondelete="SET NULL"), nullable=True
    )
    resource_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("resources.id", ondelete="SET NULL"), nullable=True
    )
    location: Mapped[str] = mapped_column(Geography("Point", 4326), nullable=False)
    heading_deg: Mapped[float | None] = mapped_column(Float, nullable=True)
    speed_mps: Mapped[float | None] = mapped_column(Float, nullable=True)
    accuracy_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
