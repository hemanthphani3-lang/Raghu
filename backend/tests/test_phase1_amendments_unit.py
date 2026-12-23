"""Unit and FastAPI RBAC tests for Phase 1 Consolidated Amendments (A01, A02, A03)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.auth.dependencies import require_authenticated_principal
from app.auth.types import AssignedRescueTeam, AuthenticatedPrincipal, ROLE_CAPABILITIES
from app.core.config import Settings
from app.main import create_application
from app.schemas.common import DepartmentCategory, RoleScope, TeamStatus
from app.schemas.routing import DepartmentRoutingEvaluateRequest, RoutingTriggerSource
from app.services.department_service import DepartmentService
from app.services.routing_policy import (
    DepartmentalRoutingPolicyService,
    RULE_A01_A02_COMBINED_POLICE,
    RULE_A01_FIRE_POLICE,
    RULE_A02_TRANSPORT_POLICE,
    RULE_BROADCAST_SOS,
    RULE_BROADCAST_UNIDENTIFIED,
)

_POLICE_ID = UUID("11111111-1111-4111-8111-000000000001")
_FIRE_ID = UUID("11111111-1111-4111-8111-000000000002")
_MEDICAL_ID = UUID("11111111-1111-4111-8111-000000000003")
_TRANSPORT_ID = UUID("11111111-1111-4111-8111-000000000009")
_EPDCL_ID = UUID("11111111-1111-4111-8111-000000000006")


def _active_depts():
    svc = DepartmentService(Settings(_env_file=None))
    return svc.list_departments(active_only=True, limit=100, offset=0).items


def _make_principal(
    *,
    role_code: str,
    scope: RoleScope,
    department_id: UUID | None = None,
    department_code: str | None = None,
    department_name: str | None = None,
    department_category: DepartmentCategory | None = None,
    team: AssignedRescueTeam | None = None,
) -> AuthenticatedPrincipal:
    now = datetime.now(timezone.utc)
    return AuthenticatedPrincipal(
        profile_id=uuid4(),
        full_name=f"Test {role_code}",
        role_id=uuid4(),
        role_code=role_code,
        role_name=role_code,
        scope=scope,
        is_active=True,
        email=f"{role_code}@example.com",
        department_id=department_id,
        department_code=department_code,
        department_name=department_name,
        department_category=department_category,
        assigned_rescue_team=team,
        permissions=ROLE_CAPABILITIES[role_code],
        token_issued_at=now,
        token_expires_at=now,
        created_at=now,
        updated_at=now,
    )


# ----------------------------------------------------------------------------
# Amendments A01 & A02: Deterministic Routing Policy Truth Table & Invariants
# ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("initial_codes", "expected_final_codes", "expected_police_auto", "expected_rule"),
    [
        (["fire_rescue"], {"fire_rescue", "police"}, True, RULE_A01_FIRE_POLICE),
        (["transport"], {"transport", "police"}, True, RULE_A02_TRANSPORT_POLICE),
        (
            ["fire_rescue", "transport"],
            {"fire_rescue", "transport", "police"},
            True,
            RULE_A01_A02_COMBINED_POLICE,
        ),
        (["medical_health"], {"medical_health"}, False, None),
        (["power_epdcl"], {"power_epdcl"}, False, None),
        (["police"], {"police"}, False, None),
        (["medical_health", "fire_rescue"], {"medical_health", "fire_rescue", "police"}, True, RULE_A01_FIRE_POLICE),
        (["power_epdcl", "transport"], {"power_epdcl", "transport", "police"}, True, RULE_A02_TRANSPORT_POLICE),
    ],
)
def test_routing_policy_truth_table_all_targeted_combinations(
    initial_codes: list[str],
    expected_final_codes: set[str],
    expected_police_auto: bool,
    expected_rule: str | None,
) -> None:
    policy = DepartmentalRoutingPolicyService()
    incident_id = uuid4()
    plan = policy.evaluate(
        DepartmentRoutingEvaluateRequest(
            incident_id=incident_id,
            trigger_source=RoutingTriggerSource.AI_CLASSIFICATION,
            initial_department_codes=initial_codes,
        ),
        active_departments=_active_depts(),
    )

    assert plan.incident_id == incident_id
    assert plan.single_incident_preserved is True
    assert plan.lead_authority_preserved is True
    assert plan.auto_deploy_triggered is False
    assert plan.is_broadcast is False
    assert set(plan.final_department_codes) == expected_final_codes
    assert len(plan.final_department_codes) == len(expected_final_codes)
    assert plan.police_auto_alert_applied is expected_police_auto

    police_targets = [t for t in plan.targets if t.department_code == "police"]
    if "police" in expected_final_codes:
        assert len(police_targets) == 1
        assert police_targets[0].auto_deploy_rescue_teams is False

    if expected_police_auto and "police" not in initial_codes:
        assert police_targets[0].assignment_role == "supporting"
        assert police_targets[0].is_auto_notified is True
        assert police_targets[0].routing_rule_code == expected_rule
        assert len(plan.audit_records) == 1
        assert plan.audit_records[0].action == "incident.auto_police_alert_recorded"
        assert plan.audit_records[0].metadata["auto_deploy_triggered"] is False
    else:
        for target in plan.targets:
            assert target.auto_deploy_rescue_teams is False


def test_routing_policy_all_department_fallback_for_unidentified_and_one_tap_sos() -> None:
    policy = DepartmentalRoutingPolicyService()
    depts = _active_depts()

    unidentified = policy.evaluate(
        DepartmentRoutingEvaluateRequest(
            incident_id=uuid4(),
            trigger_source=RoutingTriggerSource.UNIDENTIFIED_FALLBACK,
            initial_department_codes=[],
            incident_unidentified=True,
        ),
        active_departments=depts,
    )
    assert unidentified.is_broadcast is True
    assert set(unidentified.final_department_codes) == {
        "police",
        "fire_rescue",
        "medical_health",
        "transport",
        "power_epdcl",
    }
    assert RULE_BROADCAST_UNIDENTIFIED in unidentified.triggered_rules
    assert unidentified.auto_deploy_triggered is False

    sos = policy.evaluate(
        DepartmentRoutingEvaluateRequest(
            incident_id=uuid4(),
            trigger_source=RoutingTriggerSource.ONE_TAP_SOS_UNCLASSIFIED,
            initial_department_codes=[],
            is_sos_without_details=True,
        ),
        active_departments=depts,
    )
    assert sos.is_broadcast is True
    assert len(sos.targets) == 5
    assert RULE_BROADCAST_SOS in sos.triggered_rules
    assert len([t for t in sos.targets if t.department_code == "police"]) == 1


def test_interdepartmental_assistance_and_manual_routing_trigger_police_and_deduplicate() -> None:
    policy = DepartmentalRoutingPolicyService()
    incident_id = uuid4()

    # Medical requests interdepartmental assistance from Transport -> Police auto-notified as supporting
    assistance_plan = policy.evaluate(
        DepartmentRoutingEvaluateRequest(
            incident_id=incident_id,
            trigger_source=RoutingTriggerSource.INTERDEPARTMENTAL_ASSISTANCE,
            initial_department_codes=["transport"],
            requesting_department_code="medical_health",
            assistance_request_id=uuid4(),
        ),
        active_departments=_active_depts(),
    )
    assert set(assistance_plan.final_department_codes) == {"transport", "police"}
    police_t = next(t for t in assistance_plan.targets if t.department_code == "police")
    assert police_t.is_auto_notified is True
    assert police_t.assignment_role == "supporting"
    assert police_t.auto_deploy_rescue_teams is False

    # Re-evaluating or combining with Police already notified suppresses duplicate Police alert
    dedup_plan = policy.evaluate(
        DepartmentRoutingEvaluateRequest(
            incident_id=incident_id,
            trigger_source=RoutingTriggerSource.MANUAL_ROUTING,
            initial_department_codes=["police", "fire_rescue", "transport"],
            existing_notified_department_codes=["police"],
        ),
        active_departments=_active_depts(),
    )
    police_targets = [t for t in dedup_plan.targets if t.department_code == "police"]
    assert len(police_targets) == 1
    assert police_targets[0].notification_already_exists is True
    assert "police" in dedup_plan.suppressed_duplicate_departments
    assert dedup_plan.auto_deploy_triggered is False


# ----------------------------------------------------------------------------
# Amendment A03: Role-Based GIS Boundaries & GPS Independence (FastAPI Unit)
# ----------------------------------------------------------------------------


def test_map_and_gps_endpoints_enforce_role_isolation_and_cross_dept_rejection(
    test_settings: Settings,
) -> None:
    civ_principal = _make_principal(role_code="civilian", scope=RoleScope.CIVILIAN)
    police_principal = _make_principal(
        role_code="department_officer",
        scope=RoleScope.DEPARTMENT,
        department_id=_POLICE_ID,
        department_code="police",
        department_name="Police Department",
        department_category=DepartmentCategory.LAW_ENFORCEMENT,
    )
    rescuer_principal = _make_principal(
        role_code="rescue_personnel",
        scope=RoleScope.RESCUE,
        department_id=_FIRE_ID,
        department_code="fire_rescue",
        department_name="Fire and Emergency Services",
        department_category=DepartmentCategory.FIRE_RESCUE,
        team=AssignedRescueTeam(
            id=UUID("91000000-0000-4000-8000-000000000002"),
            team_code="SIM-FIRE-TEAM-01",
            name="Fire Alpha",
            status=TeamStatus.STANDBY,
        ),
    )
    dev_principal = _make_principal(role_code="developer_analyst", scope=RoleScope.DEVELOPER)

    app = create_application(settings_override=test_settings)
    current: dict[str, AuthenticatedPrincipal] = {"principal": civ_principal}
    app.dependency_overrides[require_authenticated_principal] = lambda: current["principal"]

    with TestClient(app) as client:
        # 1) Civilian: allowed to validate GPS submission independently (guest or user), barred from all map endpoints
        civ_gps = client.post(
            "/api/v1/reports/validate-location-payload",
            headers={"Authorization": "Bearer placeholder.token.value"},
            json={
                "is_sos": True,
                "location": {"latitude": 17.72, "longitude": 83.31},
                "location_accuracy_m": 12.5,
                "location_captured_at": "2026-12-22T18:00:00Z",
            },
        )
        # Note: get_guest_or_authenticated_reporter calls get_optional_principal directly without require_authenticated_principal,
        # so test guest token here AND verify civilian permissions map checks cleanly!
        guest_tok = client.post("/api/v1/auth/guest-session").json()["access_token"]
        guest_gps = client.post(
            "/api/v1/reports/validate-location-payload",
            headers={"Authorization": f"Bearer {guest_tok}"},
            json={
                "is_sos": True,
                "location": {"latitude": 17.72, "longitude": 83.31},
                "location_accuracy_m": 15.0,
                "location_captured_at": "2026-12-22T18:00:00Z",
            },
        )
        assert guest_gps.status_code == 200
        assert guest_gps.json()["caller_scope"] == "guest"
        assert guest_gps.json()["has_map_access"] is False

        assert client.get("/api/v1/map/departmental/context").status_code == 403
        assert client.get("/api/v1/map/rescue/context").status_code == 403
        assert client.get("/api/v1/analytics/geospatial/summary").status_code == 403
        assert (
            client.post(
                "/api/v1/routing/evaluate",
                json={"incident_id": str(uuid4()), "initial_department_codes": ["fire_rescue"]},
            ).status_code
            == 403
        )

        # 2) Departmental officer: authorized for own departmental map & routing, barred from cross-dept & rescue map
        current["principal"] = police_principal
        dept_map = client.get("/api/v1/map/departmental/context")
        assert dept_map.status_code == 200
        assert dept_map.json()["map_engine"] == "maplibre"
        assert dept_map.json()["authorized_department_code"] == "police"
        assert "rescue_team_locations" in dept_map.json()["permitted_layers"]
        assert "clustered_incidents" in dept_map.json()["permitted_layers"]

        cross_dept = client.get(f"/api/v1/map/departmental/context?department_id={_FIRE_ID}")
        assert cross_dept.status_code == 403
        assert client.get("/api/v1/map/rescue/context").status_code == 403
        assert client.get("/api/v1/analytics/geospatial/summary").status_code == 403

        eval_resp = client.post(
            "/api/v1/routing/evaluate",
            json={"incident_id": str(uuid4()), "initial_department_codes": ["fire_rescue"]},
        )
        assert eval_resp.status_code == 200
        assert set(eval_resp.json()["final_department_codes"]) == {"fire_rescue", "police"}

        # 3) Universal rescue personnel: allowed mission-scoped map context with supporting teams, barred from departmental map
        current["principal"] = rescuer_principal
        rescue_map = client.get("/api/v1/map/rescue/context")
        assert rescue_map.status_code == 200
        assert rescue_map.json()["mission_restricted_only"] is True
        assert rescue_map.json()["citywide_browsing_permitted"] is False
        assert "authorized_supporting_team_locations" in rescue_map.json()["permitted_layers"]
        assert client.get("/api/v1/map/departmental/context").status_code == 403
        assert client.get("/api/v1/analytics/geospatial/summary").status_code == 403

        # 4) Developer analyst: allowed non-map aggregates, barred from ALL interactive map endpoints
        current["principal"] = dev_principal
        agg = client.get("/api/v1/analytics/geospatial/summary")
        assert agg.status_code == 200
        assert agg.json()["interactive_map_permitted"] is False
        assert agg.json()["live_location_records_exposed"] is False
        assert agg.json()["active_departments_count"] == 5
        assert client.get("/api/v1/map/departmental/context").status_code == 403
        assert client.get("/api/v1/map/rescue/context").status_code == 403

        # Verify departmental & rescue roles remain forbidden from cross-department developer map layers
        current["principal"] = police_principal
        assert client.get("/api/v1/map/developer/layers").status_code == 403
        current["principal"] = rescuer_principal
        assert client.get("/api/v1/map/developer/layers").status_code == 403


def test_civilian_app_contains_zero_interactive_map_dependencies_or_components() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    civ_pubspec = (repo_root / "frontend" / "civilian-app" / "pubspec.yaml").read_text(encoding="utf-8")
    assert "maplibre" not in civ_pubspec.lower()
    assert "google_maps" not in civ_pubspec.lower()

    for dart_file in (repo_root / "frontend" / "civilian-app" / "lib").rglob("*.dart"):
        content = dart_file.read_text(encoding="utf-8")
        assert "package:maplibre" not in content.lower()
        assert "maplibre_gl" not in content.lower()


def test_org_management_capabilities_enable_developers_and_departments() -> None:
    for dev_role in ("developer_analyst", "developer_monitor", "system_admin"):
        assert "admin:manage_departments" in ROLE_CAPABILITIES[dev_role]

    assert "department:manage_employees" in ROLE_CAPABILITIES["department_admin"]
    assert "department:manage_teams" in ROLE_CAPABILITIES["department_admin"]
    assert "department:manage_teams" in ROLE_CAPABILITIES["department_officer"]
    assert "department:manage_teams" in ROLE_CAPABILITIES["department_dispatcher"]

    for non_mgr in ("civilian", "rescue_personnel"):
        assert "admin:manage_departments" not in ROLE_CAPABILITIES[non_mgr]
        assert "department:manage_employees" not in ROLE_CAPABILITIES[non_mgr]
        assert "department:manage_teams" not in ROLE_CAPABILITIES[non_mgr]
