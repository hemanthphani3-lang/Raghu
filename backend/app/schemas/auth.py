"""Authentication, rescue team identity, and restricted guest reporting contracts."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import ConfigDict, Field

from app.schemas.common import PRAVAHBaseSchema, RoleScope, TeamStatus, UTCDatetime
from app.schemas.department import DepartmentSummary


class RoleSummary(PRAVAHBaseSchema):
    id: UUID
    code: str
    name: str
    scope: RoleScope


class RescueTeamSummary(PRAVAHBaseSchema):
    id: UUID
    team_code: str
    name: str
    status: TeamStatus


class ProfileSummary(PRAVAHBaseSchema):
    id: UUID
    role: RoleSummary
    department: DepartmentSummary | None = None
    assigned_rescue_team: RescueTeamSummary | None = None
    full_name: str = Field(..., min_length=1, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=255)
    avatar_url: str | None = None
    preferred_language: str = Field(default="en", min_length=2, max_length=16)
    is_active: bool = True
    created_at: UTCDatetime
    updated_at: UTCDatetime


class ProfileUpdateRequest(PRAVAHBaseSchema):
    """Restricted self-update contract: rejects privileged fields like role_id or department_id."""

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
        str_strip_whitespace=True,
        extra="forbid",
    )

    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    avatar_url: str | None = None
    preferred_language: str | None = Field(default=None, min_length=2, max_length=16)


class AuthTokenVerifyRequest(PRAVAHBaseSchema):
    access_token: str = Field(..., min_length=10)


class AuthContextResponse(PRAVAHBaseSchema):
    authenticated: bool
    user_id: UUID
    full_name: str
    role: RoleSummary
    department_id: UUID | None = None
    department_name: str | None = None
    assigned_rescue_team: RescueTeamSummary | None = None
    account_status: Literal["active", "inactive"]
    authorized_capabilities: list[str] = Field(default_factory=list)
    profile: ProfileSummary
    permissions: list[str] = Field(default_factory=list)
    workspace_scope: RoleScope
    issued_at: UTCDatetime
    expires_at: UTCDatetime | None = None


class GuestSessionResponse(PRAVAHBaseSchema):
    guest_session_id: UUID
    token_type: Literal["Bearer"] = "Bearer"
    access_token: str
    scope: Literal["guest"] = "guest"
    authorized_capabilities: list[str]
    expires_at: UTCDatetime
