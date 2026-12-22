"""Authentication and user profile API contracts."""

from __future__ import annotations

from uuid import UUID

from pydantic import Field

from app.schemas.common import PRAVAHBaseSchema, RoleScope, UTCDatetime
from app.schemas.department import DepartmentSummary


class RoleSummary(PRAVAHBaseSchema):
    id: UUID
    code: str
    name: str
    scope: RoleScope


class ProfileSummary(PRAVAHBaseSchema):
    id: UUID
    role: RoleSummary
    department: DepartmentSummary | None = None
    full_name: str = Field(..., min_length=1, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=255)
    avatar_url: str | None = None
    preferred_language: str = Field(default="en", min_length=2, max_length=16)
    is_active: bool = True
    created_at: UTCDatetime
    updated_at: UTCDatetime


class ProfileUpdateRequest(PRAVAHBaseSchema):
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    phone: str | None = Field(default=None, max_length=32)
    avatar_url: str | None = None
    preferred_language: str | None = Field(default=None, min_length=2, max_length=16)


class AuthTokenVerifyRequest(PRAVAHBaseSchema):
    access_token: str = Field(..., min_length=10)


class AuthContextResponse(PRAVAHBaseSchema):
    authenticated: bool
    profile: ProfileSummary
    permissions: list[str] = Field(default_factory=list)
    workspace_scope: RoleScope
    issued_at: UTCDatetime
    expires_at: UTCDatetime | None = None
