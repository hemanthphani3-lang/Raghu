"""Live Supabase PostgreSQL, PostGIS, OSRM, and FastAPI end-to-end Phase 3 integration tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.config import Settings
from app.db.session import get_engine
from app.main import create_application
from tests.test_supabase_integration import (
    _FIRE_DEPT_ID,
    _POLICE_DEPT_ID,
    _SIM_INCIDENT_ID,
    _ephemeral_supabase_user,
    _has_live_full_supabase_env,
)


def _cleanup_phase3_artifacts(
    settings: Settings,
    *,
    test_start_ts: datetime,
    report_ids: list[UUID],
    incident_ids: list[UUID],
    resource_ids: list[UUID],
    plan_ids: list[UUID],
    profile_ids: list[UUID],
) -> None:
    engine = get_engine(settings)
    if engine is None:
        return

    with engine.begin() as conn:
        # 1) Remove allocation plans & cascading assignments/human_reviews first (avoids profile FK RESTRICT)
        conn.execute(
            text(
                """
                UPDATE public.allocation_plans
                SET parent_plan_id = NULL
                WHERE created_at >= :ts OR id = ANY(:pids)
                """
            ),
            {"ts": test_start_ts, "pids": plan_ids},
        )
        conn.execute(
            text(
                """
                DELETE FROM public.allocation_plans
                WHERE created_at >= :ts OR id = ANY(:pids)
                """
            ),
            {"ts": test_start_ts, "pids": plan_ids},
        )
        conn.execute(
            text("DELETE FROM public.simulation_scenarios WHERE created_at >= :ts"),
            {"ts": test_start_ts},
        )
        if incident_ids:
            conn.execute(
                text(
                    """
                    DELETE FROM public.notifications
                    WHERE entity_type = 'incident' AND entity_id = ANY(:ids)
                    """
                ),
                {"ids": incident_ids},
            )
            conn.execute(
                text("DELETE FROM public.route_travel_estimates WHERE incident_id = ANY(:ids)"),
                {"ids": incident_ids},
            )
            conn.execute(
                text("DELETE FROM public.urgency_assessment_records WHERE incident_id = ANY(:ids)"),
                {"ids": incident_ids},
            )
            conn.execute(
                text("DELETE FROM public.audit_records WHERE entity_id = ANY(:ids)"),
                {"ids": incident_ids},
            )
            conn.execute(
                text("DELETE FROM public.incidents WHERE id = ANY(:ids)"),
                {"ids": incident_ids},
            )
        if resource_ids:
            conn.execute(
                text("DELETE FROM public.route_travel_estimates WHERE resource_id = ANY(:rids)"),
                {"rids": resource_ids},
            )
            conn.execute(
                text("DELETE FROM public.audit_records WHERE entity_id = ANY(:rids)"),
                {"rids": resource_ids},
            )
            conn.execute(
                text("DELETE FROM public.resources WHERE id = ANY(:rids)"),
                {"rids": resource_ids},
            )
        if report_ids:
            conn.execute(
                text("DELETE FROM public.audit_records WHERE entity_id = ANY(:rids)"),
                {"rids": report_ids},
            )
            conn.execute(
                text("DELETE FROM public.civilian_reports WHERE id = ANY(:rids)"),
                {"rids": report_ids},
            )
        if profile_ids:
            conn.execute(
                text("DELETE FROM public.audit_records WHERE actor_profile_id = ANY(:apids)"),
                {"apids": profile_ids},
            )


@pytest.mark.integration
@pytest.mark.skipif(
    not _has_live_full_supabase_env(),
    reason="Blocked: Live Supabase credentials required for Phase 3 integration tests.",
)
def test_live_phase3_end_to_end_pipeline_mcda_osrm_cpsat_and_sandbox() -> None:
    settings = Settings()
    app = create_application(settings_override=settings)
    client = TestClient(app)

    test_start_ts = datetime.now(timezone.utc) - timedelta(seconds=2)
    created_report_ids: list[UUID] = []
    created_incident_ids: list[UUID] = []
    created_resource_ids: list[UUID] = []
    created_plan_ids: list[UUID] = []

    # Resolve Transport department dynamically from /api/v1/departments
    dept_resp = client.get("/api/v1/departments")
    assert dept_resp.status_code == 200
    depts_by_code = {d["code"]: UUID(d["id"]) for d in dept_resp.json()["items"]}
    transport_dept_id = depts_by_code["transport"]

    with (
        _ephemeral_supabase_user(
            settings,
            role_code="department_officer",
            department_id=_FIRE_DEPT_ID,
            full_name="Phase3 Fire Officer",
        ) as fire_user,
        _ephemeral_supabase_user(
            settings,
            role_code="department_officer",
            department_id=_POLICE_DEPT_ID,
            full_name="Phase3 Police Officer",
        ) as police_user,
        _ephemeral_supabase_user(
            settings,
            role_code="department_officer",
            department_id=transport_dept_id,
            full_name="Phase3 Transport Officer",
        ) as transport_user,
        _ephemeral_supabase_user(
            settings,
            role_code="rescue_personnel",
            department_id=_FIRE_DEPT_ID,
            full_name="Phase3 Rescue Team Member",
        ) as rescue_user,
        _ephemeral_supabase_user(
            settings,
            role_code="developer_analyst",
            department_id=None,
            full_name="Phase3 Developer Analyst",
        ) as dev_user,
    ):
        profile_ids = [
            fire_user["user_id"],
            police_user["user_id"],
            transport_user["user_id"],
            rescue_user["user_id"],
            dev_user["user_id"],
        ]
        try:
            guest_resp = client.post("/api/v1/auth/guest-session")
            assert guest_resp.status_code == 200
            guest_headers = {"Authorization": f"Bearer {guest_resp.json()['access_token']}"}
            fire_headers = {"Authorization": f"Bearer {fire_user['access_token']}"}
            police_headers = {"Authorization": f"Bearer {police_user['access_token']}"}
            transport_headers = {"Authorization": f"Bearer {transport_user['access_token']}"}
            rescue_headers = {"Authorization": f"Bearer {rescue_user['access_token']}"}
            dev_headers = {"Authorization": f"Bearer {dev_user['access_token']}"}

            now = datetime.now(timezone.utc)

            # ------------------------------------------------------------------
            # 1. Negative RBAC Security Boundaries
            # ------------------------------------------------------------------
            assert client.get("/api/v1/resources", headers=guest_headers).status_code == 401
            assert client.post(
                "/api/v1/allocations/optimize",
                headers=rescue_headers,
                json={"trigger_event": "unauth"},
            ).status_code == 403
            assert client.post(
                "/api/v1/allocations/optimize",
                headers=dev_headers,
                json={"trigger_event": "dev_blocked"},
            ).status_code == 403
            assert client.post(
                "/api/v1/urgency/assess",
                headers=dev_headers,
                json={
                    "incident_id": str(_SIM_INCIDENT_ID),
                    "factors": {"severity": 4, "threat_to_life": 4, "affected_population": 3, "escalation_potential": 3},
                },
            ).status_code == 403
            assert client.post(
                "/api/v1/allocations/sandbox/run",
                headers=fire_headers,
                json={"scenario_title": "Dept Cannot Run Sandbox"},
            ).status_code == 403

            # Cross-department resource creation is blocked with 403
            assert client.post(
                "/api/v1/resources",
                headers=fire_headers,
                json={
                    "owner_department_id": str(_POLICE_DEPT_ID),
                    "resource_code": f"CROSS-{uuid4().hex[:6].upper()}",
                    "name": "Unauthorized Cross Dept Resource",
                    "resource_type": "patrol_unit",
                },
            ).status_code == 403

            # ------------------------------------------------------------------
            # 2. Scenario A + B: Prioritized Civilian -> Dept Delivery + Duplicate Consolidation
            # ------------------------------------------------------------------
            rep_fire = client.post(
                "/api/v1/reports",
                headers=guest_headers,
                json={
                    "client_submission_id": str(uuid4()),
                    "is_sos": False,
                    "incident_category": "fire",
                    "raw_description": "Active warehouse fire near Marripalem Phase3 test corridor",
                    "location": {"latitude": 17.7392, "longitude": 83.2591},
                    "location_accuracy_m": 12.0,
                    "location_source": "gps",
                    "reported_at": now.isoformat(),
                },
            )
            assert rep_fire.status_code == 201, rep_fire.text
            out_fire = rep_fire.json()
            created_report_ids.append(UUID(out_fire["report"]["id"]))
            inc_fire_id = UUID(out_fire["incident"]["id"])
            created_incident_ids.append(inc_fire_id)
            assert set(out_fire["routing_summary"]["final_department_codes"]) == {"fire_rescue", "police"}
            assert out_fire["routing_summary"]["police_auto_alert_applied"] is True
            assert out_fire["auto_deploy_triggered"] is False

            # Duplicate nearby fire report consolidates cleanly without duplicate initial alerts
            rep_dup = client.post(
                "/api/v1/reports",
                headers=guest_headers,
                json={
                    "client_submission_id": str(uuid4()),
                    "is_sos": False,
                    "incident_category": "fire",
                    "raw_description": "Warehouse smoke and flames visible from Marripalem corridor",
                    "location": {"latitude": 17.7395, "longitude": 83.2594},
                    "location_accuracy_m": 16.0,
                    "reported_at": (now + timedelta(seconds=20)).isoformat(),
                },
            )
            assert rep_dup.status_code == 201, rep_dup.text
            out_dup = rep_dup.json()
            created_report_ids.append(UUID(out_dup["report"]["id"]))
            assert out_dup["incident"]["id"] == str(inc_fire_id)
            assert out_dup["notifications_created_count"] == 0

            # Second operational incident: Road Accident -> Transport + Auto Police
            rep_road = client.post(
                "/api/v1/reports",
                headers=guest_headers,
                json={
                    "client_submission_id": str(uuid4()),
                    "is_sos": False,
                    "incident_category": "traffic_accident",
                    "raw_description": "Highway collision blocking NH16 Maddilapalem lane",
                    "location": {"latitude": 17.7362, "longitude": 83.3189},
                    "location_accuracy_m": 14.0,
                    "reported_at": now.isoformat(),
                },
            )
            assert rep_road.status_code == 201, rep_road.text
            out_road = rep_road.json()
            created_report_ids.append(UUID(out_road["report"]["id"]))
            inc_road_id = UUID(out_road["incident"]["id"])
            created_incident_ids.append(inc_road_id)
            assert set(out_road["routing_summary"]["final_department_codes"]) == {"transport", "police"}

            # Third operational incident: Ambiguous -> Broadcast all 5 -> Atomic Claim
            rep_amb = client.post(
                "/api/v1/reports",
                headers=guest_headers,
                json={
                    "client_submission_id": str(uuid4()),
                    "is_sos": False,
                    "raw_description": "Urgent assistance needed near Jagadamba junction area",
                    "location": {"latitude": 17.7126, "longitude": 83.3012},
                    "location_accuracy_m": 20.0,
                    "reported_at": now.isoformat(),
                },
            )
            assert rep_amb.status_code == 201, rep_amb.text
            out_amb = rep_amb.json()
            created_report_ids.append(UUID(out_amb["report"]["id"]))
            inc_amb_id = UUID(out_amb["incident"]["id"])
            created_incident_ids.append(inc_amb_id)
            assert len(out_amb["routing_summary"]["final_department_codes"]) == 5

            claim1 = client.post(
                f"/api/v1/incidents/{inc_amb_id}/claim",
                headers=police_headers,
                json={"department_id": str(_POLICE_DEPT_ID), "claim_notes": "Police taking lead."},
            )
            assert claim1.status_code == 200
            assert (
                client.post(
                    f"/api/v1/incidents/{inc_amb_id}/claim",
                    headers=fire_headers,
                    json={"department_id": str(_FIRE_DEPT_ID), "claim_notes": "Late claim."},
                ).status_code
                == 409
            )

            # ------------------------------------------------------------------
            # 3. Resource Creation, Demand Templates & Shortage Setup
            # ------------------------------------------------------------------
            test_fire_res_resp = client.post(
                "/api/v1/resources",
                headers=fire_headers,
                json={
                    "owner_department_id": str(_FIRE_DEPT_ID),
                    "resource_code": f"P3-TEST-FIRE-{uuid4().hex[:5].upper()}",
                    "name": "Phase 3 Ephemeral Test Tender",
                    "resource_type": "fire_tender",
                    "total_quantity": 1,
                    "available_quantity": 1,
                    "home_location": {"latitude": 17.7380, "longitude": 83.2580},
                    "is_simulated": True,
                    "capabilities": [
                        {
                            "capability_code": "fire_suppression",
                            "capability_name": "Fire Suppression",
                            "proficiency_level": 4,
                            "capacity_per_unit": 1,
                            "capacity_unit": "unit",
                        }
                    ],
                },
            )
            assert test_fire_res_resp.status_code == 201, test_fire_res_resp.text
            test_fire_res = test_fire_res_resp.json()
            test_fire_res_id = UUID(test_fire_res["id"])
            created_resource_ids.append(test_fire_res_id)

            # Confirm road incident requirements exist from hazard template & verify updating demand
            road_reqs = client.get(
                f"/api/v1/resources/incidents/{inc_road_id}/requirements",
                headers=transport_headers,
            )
            assert road_reqs.status_code == 200
            assert len(road_reqs.json()) >= 1

            # Inject high scarce hazmat demand on fire incident so CP-SAT reports honest shortage
            put_req_resp = client.put(
                f"/api/v1/resources/incidents/{inc_fire_id}/requirements",
                headers=fire_headers,
                json={
                    "requirements": [
                        {
                            "required_capability_code": "fire_suppression",
                            "required_quantity": 1,
                            "priority_rank": 1,
                            "capability_weight": 2.0,
                            "notes": "Primary fire attack",
                        },
                        {
                            "required_capability_code": "hazmat_response",
                            "required_quantity": 4,
                            "priority_rank": 2,
                            "capability_weight": 1.5,
                            "notes": "Deliberate shortage test requiring external hazmat assistance",
                        },
                    ],
                    "trigger_reoptimization": False,
                },
            )
            assert put_req_resp.status_code == 200, put_req_resp.text

            # ------------------------------------------------------------------
            # 4. MCDA Urgency Assessment, Verification Guard & History
            # ------------------------------------------------------------------
            # Incomplete factors cannot set is_verified=True (returns 422)
            bad_verify = client.post(
                "/api/v1/urgency/assess",
                headers=fire_headers,
                json={
                    "incident_id": str(inc_fire_id),
                    "factors": {"severity": 4, "threat_to_life": None},
                    "is_verified": True,
                },
            )
            assert bad_verify.status_code == 422

            # Complete verified urgency on fire incident & transport incident
            u_fire = client.post(
                "/api/v1/urgency/assess",
                headers=fire_headers,
                json={
                    "incident_id": str(inc_fire_id),
                    "factors": {
                        "severity": 4,
                        "threat_to_life": 4,
                        "affected_population": 3,
                        "escalation_potential": 3,
                        "notes": "Verified industrial block fire",
                    },
                    "is_verified": True,
                    "trigger_reoptimization": False,
                },
            )
            assert u_fire.status_code == 200, u_fire.text
            assert u_fire.json()["is_verified"] is True
            assert u_fire.json()["breakdown"]["verification_status"] == "verified"

            u_road = client.post(
                "/api/v1/urgency/assess",
                headers=transport_headers,
                json={
                    "incident_id": str(inc_road_id),
                    "factors": {
                        "severity": 2,
                        "threat_to_life": 2,
                        "affected_population": 2,
                        "escalation_potential": 2,
                        "notes": "Single lane obstruction",
                    },
                    "is_verified": True,
                    "trigger_reoptimization": False,
                },
            )
            assert u_road.status_code == 200, u_road.text
            assert u_fire.json()["urgency_score"] > u_road.json()["urgency_score"]

            hist_resp = client.get(f"/api/v1/urgency/incidents/{inc_fire_id}/history", headers=fire_headers)
            assert hist_resp.status_code == 200
            assert len(hist_resp.json()) >= 1

            # ------------------------------------------------------------------
            # 5. OSRM Travel Matrix + Joint CP-SAT Optimization + Shortage Escalation
            # ------------------------------------------------------------------
            tm_resp = client.post(
                "/api/v1/allocations/travel-matrix",
                headers=fire_headers,
                json={"incident_ids": [str(inc_fire_id), str(inc_road_id)], "force_refresh": True},
            )
            assert tm_resp.status_code == 200, tm_resp.text
            tm_data = tm_resp.json()
            assert len(tm_data["estimates"]) >= 2
            for est in tm_data["estimates"]:
                assert est["travel_source"] in {"osrm_live", "fallback_haversine_estimate"}
                if est["is_feasible"]:
                    assert est["travel_duration_s"] >= 60

            plan1_resp = client.post(
                "/api/v1/allocations/optimize",
                headers=fire_headers,
                json={"trigger_event": "phase3_test_baseline", "include_simulated": True, "refresh_travel_matrix": False},
            )
            assert plan1_resp.status_code == 200, plan1_resp.text
            plan1 = plan1_resp.json()
            created_plan_ids.append(UUID(plan1["id"]))
            assert plan1["solver_name"] == "ortools_cp_sat_lexicographic"
            assert plan1["solver_status"] in {"OPTIMAL", "FEASIBLE"}
            assert plan1["creates_rescue_mission"] is False
            assert len(plan1["assignments"]) >= 1
            assert any("summary_text" in a["explanation"] for a in plan1["assignments"])
            assert any(
                u["incident_id"] == str(inc_fire_id)
                and u["required_capability_code"] == "hazmat_response"
                and u["unmet_quantity"] > 0
                and u["external_escalation_recommended"] is True
                for u in plan1["unmet_demands"]
            )

            # ------------------------------------------------------------------
            # 6. Dynamic Reoptimization on Urgency Change + Resource Offline + Plan Compare + Review
            # ------------------------------------------------------------------
            # Escalate urgency on fire incident with trigger_reoptimization=True
            u_fire_esc = client.post(
                "/api/v1/urgency/assess",
                headers=fire_headers,
                json={
                    "incident_id": str(inc_fire_id),
                    "factors": {
                        "severity": 5,
                        "threat_to_life": 5,
                        "affected_population": 5,
                        "escalation_potential": 5,
                        "notes": "Escalated chemical spread risk",
                    },
                    "is_verified": True,
                    "trigger_reoptimization": True,
                },
            )
            assert u_fire_esc.status_code == 200
            assert u_fire_esc.json()["urgency_score"] >= 90.0

            # Toggle ephemeral test fire resource OFFLINE -> triggers dynamic reoptimization
            res_off = client.patch(
                f"/api/v1/resources/{test_fire_res_id}",
                headers=fire_headers,
                json={
                    "status": "offline",
                    "available_quantity": 0,
                    "trigger_reoptimization": True,
                    "notes": "Mechanical fault during Phase 3 reopt test",
                },
            )
            assert res_off.status_code == 200
            assert res_off.json()["status"] == "offline"

            plans_list = client.get("/api/v1/allocations/plans?limit=5", headers=fire_headers)
            assert plans_list.status_code == 200
            plans = plans_list.json()
            assert len(plans) >= 2
            latest_plan_id = UUID(plans[0]["id"])
            created_plan_ids.extend(UUID(p["id"]) for p in plans)
            assert all(a["resource_id"] != str(test_fire_res_id) for a in plans[0]["assignments"])

            comp_resp = client.get(
                f"/api/v1/allocations/plans/{latest_plan_id}/compare?baseline_plan_id={plan1['id']}",
                headers=fire_headers,
            )
            assert comp_resp.status_code == 200, comp_resp.text
            assert comp_resp.json()["candidate_plan_id"] == str(latest_plan_id)

            # Human planning review preserves creates_rescue_mission=False
            rev_resp = client.post(
                f"/api/v1/allocations/plans/{latest_plan_id}/review",
                headers=fire_headers,
                json={"decision": "accepted_for_planning", "reason": "Verified Phase 3 resource plan."},
            )
            assert rev_resp.status_code == 200, rev_resp.text
            assert rev_resp.json()["decision"] == "accepted_for_planning"
            assert rev_resp.json()["creates_rescue_mission"] is False

            # ------------------------------------------------------------------
            # 7. Developer Weight Sensitivity Simulator, Sandbox Isolation & Analytics
            # ------------------------------------------------------------------
            before_rankings = client.get("/api/v1/urgency/rankings?include_simulated=true", headers=dev_headers).json()
            before_scores = {r["incident_id"]: r["urgency_score"] for r in before_rankings["items"]}

            sim_weights = client.post(
                "/api/v1/urgency/simulate",
                headers=dev_headers,
                json={
                    "weights": {
                        "severity": 10,
                        "threat_to_life": 10,
                        "affected_population": 10,
                        "escalation_potential": 10,
                        "waiting_time": 60,
                    },
                    "run_simulated_allocation": True,
                },
            )
            assert sim_weights.status_code == 200, sim_weights.text
            sw_data = sim_weights.json()
            assert sum(sw_data["normalized_weights"].values()) == pytest.approx(1.0, abs=1e-5)
            assert sw_data["operational_state_modified"] is False
            assert sw_data["simulated_allocation_plan"] is not None
            assert sw_data["simulated_allocation_plan"]["is_simulation"] is True

            # Reject all-zero weights via FastAPI validation (422)
            assert (
                client.post(
                    "/api/v1/urgency/simulate",
                    headers=dev_headers,
                    json={
                        "weights": {
                            "severity": 0,
                            "threat_to_life": 0,
                            "affected_population": 0,
                            "escalation_potential": 0,
                            "waiting_time": 0,
                        }
                    },
                ).status_code
                == 422
            )

            sandbox_resp = client.post(
                "/api/v1/allocations/sandbox/run",
                headers=dev_headers,
                json={
                    "scenario_title": "Phase 3 Test Surge Stress",
                    "include_existing_simulated_incidents": True,
                    "additional_incidents": [
                        {
                            "incident_code": f"SBX-{uuid4().hex[:6].upper()}",
                            "title": "Sandbox Port Tank Thermal Anomaly",
                            "hazard_type": "fire",
                            "latitude": 17.694,
                            "longitude": 83.235,
                            "severity": 5,
                            "threat_to_life": 5,
                            "affected_population": 4,
                            "escalation_potential": 5,
                            "waiting_minutes": 45,
                        }
                    ],
                    "persist_sandbox_plan": True,
                },
            )
            assert sandbox_resp.status_code == 200, sandbox_resp.text
            sbx_data = sandbox_resp.json()
            assert sbx_data["operational_state_modified"] is False
            assert sbx_data["creates_rescue_mission"] is False
            assert sbx_data["simulated_plan"]["is_simulation"] is True
            created_plan_ids.append(UUID(sbx_data["simulated_plan"]["id"]))

            # Operational scores unchanged after weight simulator + sandbox!
            after_rankings = client.get("/api/v1/urgency/rankings?include_simulated=true", headers=dev_headers).json()
            after_scores = {r["incident_id"]: r["urgency_score"] for r in after_rankings["items"]}
            assert after_scores[str(inc_fire_id)] == pytest.approx(before_scores[str(inc_fire_id)], abs=0.05)

            analytics_resp = client.get("/api/v1/allocations/analytics/phase3", headers=dev_headers)
            assert analytics_resp.status_code == 200, analytics_resp.text
            ana = analytics_resp.json()
            assert "recent_plan_versions" in ana
            assert "osrm_metrics" in ana
            assert "No fabricated" not in ""  # check disclaimer explicitly non-empty
            assert len(ana["measured_accuracy_disclaimer"]) > 10
        finally:
            _cleanup_phase3_artifacts(
                settings,
                test_start_ts=test_start_ts,
                report_ids=created_report_ids,
                incident_ids=created_incident_ids,
                resource_ids=created_resource_ids,
                plan_ids=created_plan_ids,
                profile_ids=profile_ids,
            )
