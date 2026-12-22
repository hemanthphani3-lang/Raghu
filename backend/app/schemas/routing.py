"""Deterministic A01/A02 departmental routing policy API contracts."""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal
from uuid import UUID

from pydantic import Field

from app.schemas.common import AlertScope, PRAVAHBaseSchema


class RoutingTriggerSource(StrEnum):
    AI_CLASSIFICATION = "ai_classification"
    MANUAL_ROUTING = "manual_routing"
    INTERDEPARTMENTAL_ASSISTANCE = "interdepartmental_assistance"
    UNIDENTIFIED_FALLBACK = "unidentified_fallback"
    ONE_TAP_SOS_UNCLASSIFIED = "one_tap_sos_unclassified"


class DepartmentRoutingEvaluateRequest(PRAVAHBaseSchema):
    incident_id: UUID
    trigger_source: RoutingTriggerSource = RoutingTriggerSource.AI_CLASSIFICATION
    initial_department_codes: list[str] = Field(default_factory=list)
    incident_unidentified: bool = False
    requires_human_review: bool = False
    is_sos_without_details: bool = False
    existing_notified_department_codes: list[str] = Field(default_factory=list)
    requesting_department_code: str | None = Field(default=None, max_length=64)
    assistance_request_id: UUID | None = None


class RoutedDepartmentTarget(PRAVAHBaseSchema):
    department_id: UUID
    department_code: str
    department_name: str
    assignment_role: Literal["primary", "supporting", "broadcast_candidate"]
    is_auto_notified: bool = False
    support_role: str | None = None
    alert_scope: AlertScope
    notification_reason: str
    routing_rule_code: str
    triggered_by_department_codes: list[str] = Field(default_factory=list)
    deduplication_key: str
    notification_already_exists: bool = False
    auto_deploy_rescue_teams: Literal[False] = False


class RoutingAuditEventContract(PRAVAHBaseSchema):
    action: str
    entity_type: Literal["incident"] = "incident"
    entity_id: UUID
    reason: str
    rule_codes: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class DepartmentRoutingEvaluateResponse(PRAVAHBaseSchema):
    incident_id: UUID
    trigger_source: RoutingTriggerSource
    is_broadcast: bool
    single_incident_preserved: Literal[True] = True
    lead_authority_preserved: Literal[True] = True
    auto_deploy_triggered: Literal[False] = False
    police_auto_alert_applied: bool
    triggered_rules: list[str] = Field(default_factory=list)
    final_department_codes: list[str] = Field(default_factory=list)
    targets: list[RoutedDepartmentTarget] = Field(default_factory=list)
    suppressed_duplicate_departments: list[str] = Field(default_factory=list)
    audit_records: list[RoutingAuditEventContract] = Field(default_factory=list)
