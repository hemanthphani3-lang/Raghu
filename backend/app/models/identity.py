"""Identity and organization SQLAlchemy ORM models."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Boolean, Enum as SAEnum, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import Geography
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.schemas.common import DepartmentCategory, DutyStatus, HazardType, RoleScope, TeamStatus


def _enum_values(enum_cls: Any) -> list[str]:
    return [member.value for member in enum_cls]


class Role(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "roles"

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    scope: Mapped[RoleScope] = mapped_column(
        SAEnum(RoleScope, name="role_scope", values_callable=_enum_values),
        nullable=False,
    )
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Department(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "departments"

    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    short_name: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[DepartmentCategory] = mapped_column(
        SAEnum(DepartmentCategory, name="department_category", values_callable=_enum_values),
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact_email: Mapped[str | None] = mapped_column(Text, nullable=True)
    headquarters_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    headquarters_location: Mapped[str | None] = mapped_column(Geography("Point", 4326), nullable=True)
    jurisdiction_area: Mapped[str | None] = mapped_column(Geography("MultiPolygon", 4326), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    assigned_hazard_categories: Mapped[list[HazardType]] = mapped_column(
        ARRAY(SAEnum(HazardType, name="hazard_type", values_callable=_enum_values)),
        nullable=False,
        default=list,
    )
    is_emergency_response_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Profile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "profiles"

    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False
    )
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="SET NULL"), nullable=True
    )
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    phone: Mapped[str | None] = mapped_column(Text, nullable=True)
    email: Mapped[str | None] = mapped_column(Text, nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    preferred_language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class RescueTeam(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "rescue_teams"
    __table_args__ = (UniqueConstraint("department_id", "team_code", name="uq_rescue_teams_dept_code"),)

    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    team_code: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[TeamStatus] = mapped_column(
        SAEnum(TeamStatus, name="team_status", values_callable=_enum_values),
        nullable=False,
        default=TeamStatus.STANDBY,
    )
    base_location: Mapped[str | None] = mapped_column(Geography("Point", 4326), nullable=True)
    current_location: Mapped[str | None] = mapped_column(Geography("Point", 4326), nullable=True)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    leader_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
    capabilities: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_simulated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class RescuePersonnel(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "rescue_personnel"
    __table_args__ = (
        UniqueConstraint("department_id", "badge_number", name="uq_rescue_personnel_dept_badge"),
    )

    profile_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    team_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("rescue_teams.id", ondelete="SET NULL"), nullable=True
    )
    badge_number: Mapped[str] = mapped_column(Text, nullable=False)
    rank_title: Mapped[str | None] = mapped_column(Text, nullable=True)
    specializations: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, default=list)
    duty_status: Mapped[DutyStatus] = mapped_column(
        SAEnum(DutyStatus, name="duty_status", values_callable=_enum_values),
        nullable=False,
        default=DutyStatus.STANDBY,
    )
    is_team_lead: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
