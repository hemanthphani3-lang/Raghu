"""Urgency scoring and versioned allocation plan API contracts."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import Field

from app.schemas.common import (
    AllocationPlanStatus,
    AllocationScopeType,
    AssignmentChangeType,
    AssignmentStatus,
    PRAVAHBaseSchema,
    SeverityLevel,
    UTCDatetime,
)


class UrgencyConfigurationSummary(PRAVAHBaseSchema):
    id: UUID
    config_version: int = Field(..., ge=1)
    name: str
    description: str | None = None
    weights: dict[str, float]
    thresholds: dict[str, float]
    is_active: bool


class UrgencyAssessmentResponse(PRAVAHBaseSchema):
    id: UUID
    incident_id: UUID
    urgency_configuration_id: UUID
    urgency_score: float = Field(..., ge=0.0, le=100.0)
    priority_tier: SeverityLevel
    factor_breakdown: dict[str, float] = Field(default_factory=dict)
    is_current: bool = True
    assessed_at: UTCDatetime


class AllocationPlanCreateRequest(PRAVAHBaseSchema):
    plan_group_id: UUID | None = None
    parent_plan_id: UUID | None = None
    scope_type: AllocationScopeType = AllocationScopeType.CITYWIDE
    incident_id: UUID | None = None
    department_id: UUID | None = None
    constraints_snapshot: dict[str, Any] = Field(default_factory=dict)


class AllocationAssignmentResponse(PRAVAHBaseSchema):
    id: UUID
    allocation_plan_id: UUID
    incident_id: UUID
    resource_id: UUID
    requirement_id: UUID | None = None
    assigned_department_id: UUID
    assigned_quantity: int = Field(..., gt=0)
    change_type: AssignmentChangeType
    previous_incident_id: UUID | None = None
    previous_quantity: int | None = Field(default=None, ge=0)
    estimated_travel_minutes: float | None = Field(default=None, ge=0.0)
    assignment_score: float | None = None
    assignment_status: AssignmentStatus
    rationale: dict[str, Any] = Field(default_factory=dict)


class AllocationPlanResponse(PRAVAHBaseSchema):
    id: UUID
    plan_group_id: UUID
    plan_version: int = Field(..., ge=1)
    parent_plan_id: UUID | None = None
    scope_type: AllocationScopeType
    incident_id: UUID | None = None
    department_id: UUID | None = None
    plan_status: AllocationPlanStatus
    solver_name: str
    solver_status: str
    objective_value: float | None = None
    baseline_metrics: dict[str, Any] = Field(default_factory=dict)
    projected_metrics: dict[str, Any] = Field(default_factory=dict)
    comparison_summary: dict[str, Any] = Field(default_factory=dict)
    assignments: list[AllocationAssignmentResponse] = Field(default_factory=list)
    created_by_profile_id: UUID | None = None
    approved_by_profile_id: UUID | None = None
    approved_at: UTCDatetime | None = None
    created_at: UTCDatetime
    updated_at: UTCDatetime


class AllocationPlanComparisonResponse(PRAVAHBaseSchema):
    baseline_plan_id: UUID | None = None
    candidate_plan_id: UUID
    baseline_version: int | None = None
    candidate_version: int
    metric_deltas: dict[str, float] = Field(default_factory=dict)
    assignment_changes: list[AllocationAssignmentResponse] = Field(default_factory=list)
