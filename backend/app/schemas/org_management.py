"""Pydantic schemas for Dynamic Department, Employee, and Rescue Team Management."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from pydantic import ConfigDict, Field

from app.schemas.common import (
    DepartmentCategory,
    DutyStatus,
    GeoPoint,
    HazardType,
    PRAVAHBaseSchema,
    TeamStatus,
    UTCDatetime,
)
from app.schemas.department import DepartmentResponse

EmailAddress = Annotated[
    str,
    Field(
        min_length=5,
        max_length=254,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    ),
]


class DepartmentAdminAssignInput(PRAVAHBaseSchema):
    email: EmailAddress
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    phone: str | None = Field(default=None, max_length=32)


class DepartmentCreateRequest(PRAVAHBaseSchema):
    code: str = Field(..., pattern=r"^[a-z][a-z0-9_]{1,63}$")
    name: str = Field(..., min_length=2, max_length=140)
    short_name: str = Field(..., min_length=2, max_length=60)
    category: DepartmentCategory
    description: str | None = Field(default=None, max_length=1000)
    contact_phone: str | None = Field(default=None, max_length=32)
    contact_email: EmailAddress | None = None
    headquarters_address: str | None = Field(default=None, max_length=300)
    headquarters_location: GeoPoint | None = None
    assigned_hazard_categories: list[HazardType] = Field(default_factory=list)
    is_emergency_response_eligible: bool = True
    is_active: bool = True
    admin_user: DepartmentAdminAssignInput | None = None


class DepartmentUpdateRequest(PRAVAHBaseSchema):
    name: str | None = Field(default=None, min_length=2, max_length=140)
    short_name: str | None = Field(default=None, min_length=2, max_length=60)
    category: DepartmentCategory | None = None
    description: str | None = Field(default=None, max_length=1000)
    contact_phone: str | None = Field(default=None, max_length=32)
    contact_email: EmailAddress | None = None
    headquarters_address: str | None = Field(default=None, max_length=300)
    headquarters_location: GeoPoint | None = None
    assigned_hazard_categories: list[HazardType] | None = None
    is_emergency_response_eligible: bool | None = None
    is_active: bool | None = None
    admin_user: DepartmentAdminAssignInput | None = None


class DepartmentAdminBrief(PRAVAHBaseSchema):
    profile_id: UUID
    full_name: str
    email: str | None = None
    is_active: bool = True


class DepartmentAdminDetailResponse(DepartmentResponse):
    admins: list[DepartmentAdminBrief] = Field(default_factory=list)
    employee_count: int = 0
    active_team_count: int = 0


class EmployeeCreateRequest(PRAVAHBaseSchema):
    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    full_name: str = Field(..., min_length=2, max_length=120)
    employee_code: str = Field(..., min_length=2, max_length=64)
    email: EmailAddress
    password: str = Field(..., min_length=8, max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    designation: str | None = Field(default=None, max_length=100)
    role_code: str = Field(
        default="rescue_personnel",
        pattern=r"^(rescue_personnel|department_officer|department_dispatcher|department_admin)$",
    )
    capabilities: list[str] = Field(default_factory=list)
    availability_status: DutyStatus = DutyStatus.STANDBY


class EmployeeUpdateRequest(PRAVAHBaseSchema):
    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    employee_code: str | None = Field(default=None, min_length=2, max_length=64)
    phone: str | None = Field(default=None, max_length=32)
    designation: str | None = Field(default=None, max_length=100)
    role_code: str | None = Field(
        default=None,
        pattern=r"^(rescue_personnel|department_officer|department_dispatcher|department_admin)$",
    )
    capabilities: list[str] | None = None
    availability_status: DutyStatus | None = None
    is_active: bool | None = None
    reset_password: str | None = Field(default=None, min_length=8, max_length=128)


class EmployeeRecordResponse(PRAVAHBaseSchema):
    profile_id: UUID
    personnel_id: UUID | None = None
    department_id: UUID
    department_code: str
    department_name: str
    team_id: UUID | None = None
    team_code: str | None = None
    team_name: str | None = None
    employee_code: str
    full_name: str
    email: str | None = None
    phone: str | None = None
    designation: str | None = None
    role_code: str
    role_name: str
    capabilities: list[str] = Field(default_factory=list)
    availability_status: DutyStatus = DutyStatus.STANDBY
    is_team_lead: bool = False
    is_active: bool = True
    created_at: UTCDatetime


class RescueTeamCreateRequest(PRAVAHBaseSchema):
    team_code: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=140)
    capacity: int = Field(default=4, ge=1, le=50)
    member_profile_ids: list[UUID] = Field(default_factory=list)
    leader_profile_id: UUID | None = None
    capabilities: list[str] = Field(default_factory=list)
    status: TeamStatus = TeamStatus.STANDBY
    base_location: GeoPoint | None = None


class RescueTeamUpdateRequest(PRAVAHBaseSchema):
    name: str | None = Field(default=None, min_length=2, max_length=140)
    capacity: int | None = Field(default=None, ge=1, le=50)
    member_profile_ids: list[UUID] | None = None
    leader_profile_id: UUID | None = None
    capabilities: list[str] | None = None
    status: TeamStatus | None = None
    base_location: GeoPoint | None = None
    is_active: bool | None = None
    trigger_reoptimization: bool = True


class RescueTeamMemberBrief(PRAVAHBaseSchema):
    profile_id: UUID
    personnel_id: UUID
    employee_code: str
    full_name: str
    designation: str | None = None
    availability_status: DutyStatus
    is_team_lead: bool = False
    capabilities: list[str] = Field(default_factory=list)


class RescueTeamManagementResponse(PRAVAHBaseSchema):
    id: UUID
    department_id: UUID
    department_code: str
    department_name: str
    team_code: str
    name: str
    status: TeamStatus
    capacity: int
    active_available_members_count: int = 0
    linked_resource_id: UUID | None = None
    linked_resource_code: str | None = None
    leader_profile_id: UUID | None = None
    leader_name: str | None = None
    capabilities: list[str] = Field(default_factory=list)
    base_location: GeoPoint | None = None
    is_active: bool = True
    members: list[RescueTeamMemberBrief] = Field(default_factory=list)
    created_at: UTCDatetime
    updated_at: UTCDatetime
