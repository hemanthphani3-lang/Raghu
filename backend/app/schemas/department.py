"""Department record API contracts."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import Field

from app.schemas.common import DepartmentCategory, GeoPoint, HazardType, PaginationMeta, PRAVAHBaseSchema, UTCDatetime


class DepartmentSummary(PRAVAHBaseSchema):
    id: UUID
    code: str = Field(..., pattern=r"^[a-z][a-z0-9_]{1,63}$")
    name: str
    short_name: str
    category: DepartmentCategory
    is_active: bool = True
    is_emergency_response_eligible: bool = True
    assigned_hazard_categories: list[HazardType] = Field(default_factory=list)


class DepartmentResponse(DepartmentSummary):
    description: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    headquarters_address: str | None = None
    headquarters_location: GeoPoint | None = None
    admin_emails: list[str] = Field(default_factory=list)
    created_at: UTCDatetime
    updated_at: UTCDatetime


class DepartmentListResponse(PRAVAHBaseSchema):
    source: Literal["reference_catalog", "database"] = "reference_catalog"
    items: list[DepartmentResponse]
    pagination: PaginationMeta
