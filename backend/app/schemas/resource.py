"""Resource inventory, availability reservation, and resource request contracts."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import Field, model_validator

from app.schemas.common import (
    AvailabilityState,
    ExternalAgencyType,
    ExternalRequestStatus,
    GeoPoint,
    PRAVAHBaseSchema,
    PriorityLevel,
    ResourceRequestStatus,
    ResourceStatus,
    UTCDatetime,
)


class ResourceCapabilityResponse(PRAVAHBaseSchema):
    id: UUID
    capability_code: str = Field(..., min_length=1, max_length=64)
    capability_name: str = Field(..., min_length=1, max_length=150)
    proficiency_level: int = Field(default=1, ge=1, le=5)
    specifications: dict[str, Any] = Field(default_factory=dict)


class ResourceCreateRequest(PRAVAHBaseSchema):
    owner_department_id: UUID
    resource_code: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=150)
    resource_type: str = Field(..., min_length=2, max_length=64)
    total_quantity: int = Field(default=1, ge=0)
    available_quantity: int = Field(default=1, ge=0)
    unit_label: str = Field(default="unit", min_length=1, max_length=32)
    home_station_name: str | None = None
    home_location: GeoPoint | None = None
    current_location: GeoPoint | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_quantities(self) -> "ResourceCreateRequest":
        if self.available_quantity > self.total_quantity:
            raise ValueError("available_quantity cannot exceed total_quantity.")
        return self


class ResourceResponse(PRAVAHBaseSchema):
    id: UUID
    owner_department_id: UUID
    resource_code: str
    name: str
    resource_type: str
    status: ResourceStatus
    total_quantity: int = Field(..., ge=0)
    available_quantity: int = Field(..., ge=0)
    unit_label: str
    home_station_name: str | None = None
    home_location: GeoPoint | None = None
    current_location: GeoPoint | None = None
    capabilities: list[ResourceCapabilityResponse] = Field(default_factory=list)
    version: int = Field(..., ge=1)
    created_at: UTCDatetime
    updated_at: UTCDatetime


class ResourceAvailabilityCreateRequest(PRAVAHBaseSchema):
    resource_id: UUID
    allocation_plan_id: UUID | None = None
    incident_id: UUID | None = None
    availability_state: AvailabilityState
    quantity: int = Field(..., gt=0)
    valid_from: UTCDatetime | None = None
    valid_until: UTCDatetime | None = None
    reservation_token: UUID | None = None
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _validate_time_window(self) -> "ResourceAvailabilityCreateRequest":
        if self.valid_from and self.valid_until and self.valid_until <= self.valid_from:
            raise ValueError("valid_until must be later than valid_from.")
        return self


class ResourceAvailabilityResponse(PRAVAHBaseSchema):
    id: UUID
    resource_id: UUID
    allocation_plan_id: UUID | None = None
    incident_id: UUID | None = None
    availability_state: AvailabilityState
    quantity: int = Field(..., gt=0)
    valid_from: UTCDatetime
    valid_until: UTCDatetime | None = None
    reservation_token: UUID | None = None
    is_active: bool
    recorded_by_profile_id: UUID | None = None
    notes: str | None = None
    created_at: UTCDatetime


class ResourceRequestCreate(PRAVAHBaseSchema):
    incident_id: UUID
    requesting_department_id: UUID
    target_department_id: UUID
    requested_capability_code: str = Field(..., min_length=1, max_length=64)
    requested_quantity: int = Field(..., gt=0)
    priority_level: PriorityLevel = PriorityLevel.NORMAL
    justification: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _validate_distinct_departments(self) -> "ResourceRequestCreate":
        if self.requesting_department_id == self.target_department_id:
            raise ValueError("requesting_department_id and target_department_id must be distinct.")
        return self


class ResourceRequestDecisionRequest(PRAVAHBaseSchema):
    request_status: ResourceRequestStatus
    response_notes: str | None = Field(default=None, max_length=1000)


class ResourceRequestResponse(PRAVAHBaseSchema):
    id: UUID
    incident_id: UUID
    requesting_department_id: UUID
    target_department_id: UUID
    requested_by_profile_id: UUID
    reviewed_by_profile_id: UUID | None = None
    requested_capability_code: str
    requested_quantity: int = Field(..., gt=0)
    priority_level: PriorityLevel
    request_status: ResourceRequestStatus
    justification: str | None = None
    response_notes: str | None = None
    requested_at: UTCDatetime
    responded_at: UTCDatetime | None = None


class ExternalResourceRequestCreate(PRAVAHBaseSchema):
    incident_id: UUID
    requesting_department_id: UUID
    external_agency_name: str = Field(..., min_length=2, max_length=200)
    external_agency_type: ExternalAgencyType
    requested_capability_code: str = Field(..., min_length=1, max_length=64)
    requested_quantity: int = Field(..., gt=0)
    contact_details: dict[str, Any] = Field(default_factory=dict)
    estimated_arrival_at: UTCDatetime | None = None
    notes: str | None = Field(default=None, max_length=1000)


class ExternalResourceRequestResponse(PRAVAHBaseSchema):
    id: UUID
    incident_id: UUID
    requesting_department_id: UUID
    requested_by_profile_id: UUID
    external_agency_name: str
    external_agency_type: ExternalAgencyType
    requested_capability_code: str
    requested_quantity: int
    request_status: ExternalRequestStatus
    external_reference_code: str | None = None
    contact_details: dict[str, Any] = Field(default_factory=dict)
    estimated_arrival_at: UTCDatetime | None = None
    notes: str | None = None
    created_at: UTCDatetime
    updated_at: UTCDatetime
