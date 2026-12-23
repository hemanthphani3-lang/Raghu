"""Centralized, deterministic departmental routing policy (Amendments A01 & A02).

This module enforces mandatory Visakhapatnam departmental routing invariants
independently of LLM prompt adherence:
- A01: Any alert involving Fire and Emergency Services (`fire_rescue`) must also
  notify the Police Department (`police`) for the exact same `incident_id` as an
  automatically notified supporting department.
- A02: Any alert involving Transport Department (`transport`) must also notify
  the Police Department (`police`) for the exact same `incident_id` as an
  automatically notified supporting department.
- Combined Fire + Transport triggers produce ONLY ONE initial Police notification
  via deterministic deduplication keys (`uq_notifications_dedup_key`).
- Auto-notification NEVER deploys rescue teams (`auto_deploy_rescue_teams = False`)
  and preserves lead operational authority for atomic `incident_claims`.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.exceptions import ValidationFailedError
from app.schemas.common import AlertScope
from app.schemas.department import DepartmentResponse
from app.schemas.routing import (
    DepartmentRoutingEvaluateRequest,
    DepartmentRoutingEvaluateResponse,
    RoutedDepartmentTarget,
    RoutingAuditEventContract,
    RoutingTriggerSource,
)

POLICE_DEPARTMENT_CODE = "police"
FIRE_DEPARTMENT_CODE = "fire_rescue"
TRANSPORT_DEPARTMENT_CODE = "transport"

AUTO_POLICE_TRIGGER_CODES = frozenset({FIRE_DEPARTMENT_CODE, TRANSPORT_DEPARTMENT_CODE})

RULE_A01_FIRE_POLICE = "A01_FIRE_POLICE_ALERT"
RULE_A02_TRANSPORT_POLICE = "A02_TRANSPORT_POLICE_ALERT"
RULE_A01_A02_COMBINED_POLICE = "A01_A02_COMBINED_POLICE_ALERT"
RULE_PRIMARY_ROUTING = "PRIMARY_DEPARTMENT_ROUTING"
RULE_ASSISTANCE_ROUTING = "INTERDEPARTMENTAL_ASSISTANCE_ROUTING"
RULE_BROADCAST_UNIDENTIFIED = "FALLBACK_BROADCAST_ALL"
RULE_BROADCAST_SOS = "ONE_TAP_SOS_BROADCAST_ALL"


def build_notification_dedup_key(
    *,
    incident_id: UUID,
    department_id: UUID,
    stage: str = "initial_alert",
) -> str:
    """Build deterministic idempotency key matching uq_notifications_dedup_key."""
    return f"incident:{incident_id}:dept:{department_id}:{stage}"


class DepartmentalRoutingPolicyService:
    """Deterministic multi-department notification and supporting routing resolver."""

    def evaluate(
        self,
        request: DepartmentRoutingEvaluateRequest,
        *,
        active_departments: Sequence[DepartmentResponse],
    ) -> DepartmentRoutingEvaluateResponse:
        dept_by_code = {d.code: d for d in active_departments if d.is_active}
        if not dept_by_code:
            raise ValidationFailedError("No active departments available for routing evaluation.")

        already_notified = {c.strip() for c in request.existing_notified_department_codes if c.strip()}
        requested_codes: list[str] = []
        for raw_code in request.initial_department_codes:
            code = raw_code.strip()
            if not code:
                continue
            if code not in dept_by_code:
                raise ValidationFailedError(
                    f"Department code '{code}' is not an active PRAVAH department."
                )
            if code not in requested_codes:
                requested_codes.append(code)

        # Fallback broadcast path: unidentified incident, uncertain review, or unclassified One-Tap SOS
        is_broadcast = bool(
            request.incident_unidentified
            or request.requires_human_review
            or request.is_sos_without_details
            or request.trigger_source
            in {
                RoutingTriggerSource.UNIDENTIFIED_FALLBACK,
                RoutingTriggerSource.ONE_TAP_SOS_UNCLASSIFIED,
            }
            or len(requested_codes) == 0
        )

        targets: list[RoutedDepartmentTarget] = []
        suppressed: list[str] = []
        audit_records: list[RoutingAuditEventContract] = []
        triggered_rules: list[str] = []

        if is_broadcast:
            broadcast_rule = (
                RULE_BROADCAST_SOS
                if (
                    request.is_sos_without_details
                    or request.trigger_source == RoutingTriggerSource.ONE_TAP_SOS_UNCLASSIFIED
                )
                else RULE_BROADCAST_UNIDENTIFIED
            )
            broadcast_reason = (
                "One-Tap SOS without classifiable hazard details; broadcast to all active departments."
                if broadcast_rule == RULE_BROADCAST_SOS
                else "Unidentified or ambiguous incident requiring human triage; broadcast to all active departments."
            )
            triggered_rules.append(broadcast_rule)

            broadcast_depts = [
                d
                for d in sorted(dept_by_code.values(), key=lambda d: d.code)
                if getattr(d, "is_emergency_response_eligible", True)
            ]
            if not broadcast_depts:
                broadcast_depts = sorted(dept_by_code.values(), key=lambda d: d.code)

            for dept in broadcast_depts:
                dedup_key = build_notification_dedup_key(
                    incident_id=request.incident_id,
                    department_id=dept.id,
                    stage="initial_alert",
                )
                exists = dept.code in already_notified
                if exists:
                    suppressed.append(dept.code)
                targets.append(
                    RoutedDepartmentTarget(
                        department_id=dept.id,
                        department_code=dept.code,
                        department_name=dept.name,
                        assignment_role="broadcast_candidate",
                        is_auto_notified=False,
                        support_role=None,
                        alert_scope=AlertScope.BROADCAST,
                        notification_reason=broadcast_reason,
                        routing_rule_code=broadcast_rule,
                        triggered_by_department_codes=[],
                        deduplication_key=dedup_key,
                        notification_already_exists=exists,
                        auto_deploy_rescue_teams=False,
                    )
                )

            audit_records.append(
                RoutingAuditEventContract(
                    action="incident.routing_broadcast_evaluated",
                    entity_id=request.incident_id,
                    reason=broadcast_reason,
                    rule_codes=[broadcast_rule],
                    metadata={
                        "trigger_source": request.trigger_source.value,
                        "final_departments": [t.department_code for t in targets],
                        "auto_deploy_triggered": False,
                    },
                )
            )
            return DepartmentRoutingEvaluateResponse(
                incident_id=request.incident_id,
                trigger_source=request.trigger_source,
                is_broadcast=True,
                police_auto_alert_applied=False,
                triggered_rules=triggered_rules,
                final_department_codes=[t.department_code for t in targets],
                targets=targets,
                suppressed_duplicate_departments=suppressed,
                audit_records=audit_records,
            )

        # Targeted / Manual / Interdepartmental Assistance mode
        is_assistance = request.trigger_source == RoutingTriggerSource.INTERDEPARTMENTAL_ASSISTANCE
        base_rule = RULE_ASSISTANCE_ROUTING if is_assistance else RULE_PRIMARY_ROUTING
        triggered_rules.append(base_rule)

        fire_triggered = FIRE_DEPARTMENT_CODE in requested_codes
        transport_triggered = TRANSPORT_DEPARTMENT_CODE in requested_codes
        police_trigger_sources: list[str] = []
        if fire_triggered:
            police_trigger_sources.append(FIRE_DEPARTMENT_CODE)
        if transport_triggered:
            police_trigger_sources.append(TRANSPORT_DEPARTMENT_CODE)

        police_rule_code: str | None = None
        if fire_triggered and transport_triggered:
            police_rule_code = RULE_A01_A02_COMBINED_POLICE
            triggered_rules.extend([RULE_A01_FIRE_POLICE, RULE_A02_TRANSPORT_POLICE, RULE_A01_A02_COMBINED_POLICE])
        elif fire_triggered:
            police_rule_code = RULE_A01_FIRE_POLICE
            triggered_rules.append(RULE_A01_FIRE_POLICE)
        elif transport_triggered:
            police_rule_code = RULE_A02_TRANSPORT_POLICE
            triggered_rules.append(RULE_A02_TRANSPORT_POLICE)

        for code in requested_codes:
            dept = dept_by_code[code]
            dedup_key = build_notification_dedup_key(
                incident_id=request.incident_id,
                department_id=dept.id,
                stage="initial_alert",
            )
            exists = dept.code in already_notified
            if exists:
                suppressed.append(dept.code)

            co_triggered_police = code == POLICE_DEPARTMENT_CODE and bool(police_trigger_sources)
            reason = (
                f"Interdepartmental assistance request routed to {dept.name}."
                if is_assistance
                else f"Targeted hazard routing via {request.trigger_source.value} to {dept.name}."
            )
            if co_triggered_police:
                reason = (
                    f"{reason} Co-triggered once alongside {', '.join(police_trigger_sources)} "
                    f"under deduplicated policy ({police_rule_code}); zero duplicate Police alerts generated."
                )

            targets.append(
                RoutedDepartmentTarget(
                    department_id=dept.id,
                    department_code=dept.code,
                    department_name=dept.name,
                    assignment_role="supporting" if is_assistance else "primary",
                    is_auto_notified=False,
                    support_role="interdepartmental_assistance" if is_assistance else None,
                    alert_scope=AlertScope.RESOURCE_REQUEST if is_assistance else AlertScope.TARGETED,
                    notification_reason=reason,
                    routing_rule_code=police_rule_code if co_triggered_police and police_rule_code else base_rule,
                    triggered_by_department_codes=police_trigger_sources if co_triggered_police else [],
                    deduplication_key=dedup_key,
                    notification_already_exists=exists,
                    auto_deploy_rescue_teams=False,
                )
            )

        police_auto_added = False
        if police_trigger_sources and POLICE_DEPARTMENT_CODE in dept_by_code and police_rule_code is not None:
            police_dept = dept_by_code[POLICE_DEPARTMENT_CODE]
            trigger_labels = " & ".join(dept_by_code[c].name for c in police_trigger_sources)
            auto_reason = (
                f"Automatically notified {police_dept.name} as supporting agency because "
                f"incident involves {trigger_labels} ({police_rule_code}); "
                f"lead operational authority preserved and rescue teams NOT auto-deployed."
            )

            if POLICE_DEPARTMENT_CODE not in requested_codes:
                police_auto_added = True
                dedup_key = build_notification_dedup_key(
                    incident_id=request.incident_id,
                    department_id=police_dept.id,
                    stage="initial_alert",
                )
                exists = POLICE_DEPARTMENT_CODE in already_notified
                if exists:
                    suppressed.append(POLICE_DEPARTMENT_CODE)

                targets.append(
                    RoutedDepartmentTarget(
                        department_id=police_dept.id,
                        department_code=police_dept.code,
                        department_name=police_dept.name,
                        assignment_role="supporting",
                        is_auto_notified=True,
                        support_role="police_incident_coordination",
                        alert_scope=AlertScope.TARGETED,
                        notification_reason=auto_reason,
                        routing_rule_code=police_rule_code,
                        triggered_by_department_codes=police_trigger_sources,
                        deduplication_key=dedup_key,
                        notification_already_exists=exists,
                        auto_deploy_rescue_teams=False,
                    )
                )

            audit_records.append(
                RoutingAuditEventContract(
                    action="incident.auto_police_alert_recorded",
                    entity_id=request.incident_id,
                    reason=auto_reason,
                    rule_codes=list(dict.fromkeys([c for c in triggered_rules if c.startswith("A0")])),
                    metadata={
                        "trigger_source": request.trigger_source.value,
                        "triggered_by_departments": police_trigger_sources,
                        "police_role": "supporting" if police_auto_added else "primary_and_supporting_deduplicated",
                        "auto_deploy_triggered": False,
                        "lead_authority_preserved": True,
                        "requesting_department_code": request.requesting_department_code,
                        "assistance_request_id": str(request.assistance_request_id) if request.assistance_request_id else None,
                    },
                )
            )

        return DepartmentRoutingEvaluateResponse(
            incident_id=request.incident_id,
            trigger_source=request.trigger_source,
            is_broadcast=False,
            police_auto_alert_applied=bool(police_trigger_sources and POLICE_DEPARTMENT_CODE in dept_by_code),
            triggered_rules=list(dict.fromkeys(triggered_rules)),
            final_department_codes=[t.department_code for t in targets],
            targets=targets,
            suppressed_duplicate_departments=list(dict.fromkeys(suppressed)),
            audit_records=audit_records,
        )


def persist_routed_notifications_and_audit(
    conn: Connection,
    plan: DepartmentRoutingEvaluateResponse,
    *,
    incident_title: str = "Emergency Incident Alert",
    incident_category: str | None = None,
    incident_summary: str | None = None,
    location_metadata: dict | None = None,
    push_delivery_status: str = "in_app_realtime_only",
    upsert_department_states: bool = True,
    lead_department_id: UUID | None = None,
) -> dict[str, int]:
    """Persist evaluated routed notifications idempotently using PostgreSQL unique dedup index.

    Designed to be safe under concurrent requests and repeated routing evaluation:
    - Notifications insert with ON CONFLICT (deduplication_key) DO NOTHING.
    - Auto Police supporting assignments insert with ON CONFLICT DO NOTHING on
      uq_active_support_assignment.
    - incident_department_states tracks per-department lead/supporting/broadcast roles.
    - Audit trail records exact A01/A02 rule codes and trigger reasons.
    """
    inserted_notifications = 0
    suppressed_notifications = 0
    inserted_support = 0
    inserted_audits = 0

    for target in plan.targets:
        res = conn.execute(
            text(
                """
                INSERT INTO public.notifications (
                    recipient_department_id,
                    alert_scope,
                    notification_type,
                    severity,
                    title,
                    body,
                    entity_type,
                    entity_id,
                    notification_reason,
                    routing_rule_code,
                    deduplication_key,
                    auto_deploy_triggered,
                    delivery_channel,
                    incident_category,
                    incident_summary,
                    location_metadata,
                    push_delivery_status
                )
                VALUES (
                    :dept_id,
                    CAST(:alert_scope AS public.alert_scope),
                    'incident.routed_alert',
                    'high',
                    :title,
                    :body,
                    'incident',
                    :incident_id,
                    :reason,
                    :rule_code,
                    :dedup_key,
                    FALSE,
                    'realtime',
                    :incident_category,
                    :incident_summary,
                    CAST(:location_metadata AS jsonb),
                    :push_delivery_status
                )
                ON CONFLICT (deduplication_key) WHERE deduplication_key IS NOT NULL DO NOTHING
                """
            ),
            {
                "dept_id": target.department_id,
                "alert_scope": target.alert_scope.value,
                "title": f"{incident_title} — {target.department_name}",
                "body": target.notification_reason,
                "incident_id": plan.incident_id,
                "reason": target.notification_reason,
                "rule_code": target.routing_rule_code,
                "dedup_key": target.deduplication_key,
                "incident_category": incident_category,
                "incident_summary": incident_summary,
                "location_metadata": json.dumps(location_metadata) if location_metadata is not None else None,
                "push_delivery_status": push_delivery_status,
            },
        )
        if res.rowcount and res.rowcount > 0:
            inserted_notifications += int(res.rowcount)
        else:
            suppressed_notifications += 1

        if upsert_department_states:
            role_val = (
                "broadcast_candidate"
                if target.assignment_role == "broadcast_candidate"
                else ("primary" if target.assignment_role == "primary" else "supporting")
            )
            conn.execute(
                text(
                    """
                    INSERT INTO public.incident_department_states (
                        incident_id,
                        department_id,
                        responsibility_role,
                        is_lead,
                        is_auto_notified,
                        notification_reason,
                        routing_rule_code
                    )
                    VALUES (
                        :incident_id,
                        :dept_id,
                        :role_val,
                        :is_lead,
                        :is_auto_notified,
                        :reason,
                        :rule_code
                    )
                    ON CONFLICT (incident_id, department_id) DO NOTHING
                    """
                ),
                {
                    "incident_id": plan.incident_id,
                    "dept_id": target.department_id,
                    "role_val": role_val,
                    "is_lead": bool(lead_department_id and target.department_id == lead_department_id),
                    "is_auto_notified": target.is_auto_notified,
                    "reason": target.notification_reason,
                    "rule_code": target.routing_rule_code,
                },
            )

        if target.is_auto_notified and target.support_role:
            sup_res = conn.execute(
                text(
                    """
                    INSERT INTO public.supporting_department_assignments (
                        incident_id,
                        department_id,
                        support_role,
                        assignment_status,
                        is_auto_notified,
                        notification_reason,
                        routing_rule_code,
                        notes
                    )
                    VALUES (
                        :incident_id,
                        :dept_id,
                        :support_role,
                        'requested',
                        TRUE,
                        :reason,
                        :rule_code,
                        'Automatically added by deterministic routing policy (human claim/dispatch preserved).'
                    )
                    ON CONFLICT (incident_id, department_id, support_role)
                        WHERE assignment_status IN ('requested', 'accepted', 'active')
                    DO NOTHING
                    """
                ),
                {
                    "incident_id": plan.incident_id,
                    "dept_id": target.department_id,
                    "support_role": target.support_role,
                    "reason": target.notification_reason,
                    "rule_code": target.routing_rule_code,
                },
            )
            if sup_res.rowcount:
                inserted_support += int(sup_res.rowcount)

    for audit in plan.audit_records:
        conn.execute(
            text(
                """
                INSERT INTO public.audit_records (
                    action,
                    entity_type,
                    entity_id,
                    after_state,
                    metadata
                )
                VALUES (
                    :action,
                    :entity_type,
                    :entity_id,
                    CAST(:after_state AS jsonb),
                    CAST(:metadata AS jsonb)
                )
                """
            ),
            {
                "action": audit.action,
                "entity_type": audit.entity_type,
                "entity_id": audit.entity_id,
                "after_state": json.dumps(
                    {
                        "final_department_codes": plan.final_department_codes,
                        "police_auto_alert_applied": plan.police_auto_alert_applied,
                        "auto_deploy_triggered": False,
                    }
                ),
                "metadata": json.dumps({"reason": audit.reason, "rule_codes": audit.rule_codes, **audit.metadata}),
            },
        )
        inserted_audits += 1

    return {
        "inserted_notifications": inserted_notifications,
        "suppressed_notifications": suppressed_notifications,
        "inserted_support_assignments": inserted_support,
        "inserted_audit_records": inserted_audits,
    }
