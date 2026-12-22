"""Live Supabase PostgreSQL, RLS, and FastAPI integration tests for Phase 1 Amendments (A01, A02, A03)."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.db.session import get_engine
from app.main import create_application
from app.schemas.routing import DepartmentRoutingEvaluateRequest, RoutingTriggerSource
from app.services.department_service import DepartmentService
from app.services.routing_policy import (
    DepartmentalRoutingPolicyService,
    persist_routed_notifications_and_audit,
)
from app.services.supabase_client import create_supabase_user_client
from tests.test_supabase_integration import (
    _FIRE_DEPT_ID,
    _POLICE_DEPT_ID,
    _SIM_FIRE_TEAM_ID,
    _ephemeral_supabase_user,
    _has_live_full_supabase_env,
)

_SIM_POLICE_TEAM_ID = UUID("91000000-0000-4000-8000-000000000001")
_SIM_MED_TEAM_ID = UUID("91000000-0000-4000-8000-000000000003")


@pytest.mark.integration
@pytest.mark.skipif(
    not _has_live_full_supabase_env(),
    reason="Blocked: Full Supabase credentials required for live amendment DB & RLS verification.",
)
def test_live_a01_a02_deduplication_claim_integrity_and_audit_trail() -> None:
    settings = Settings()
    engine = get_engine(settings)
    assert engine is not None

    active_depts = DepartmentService(settings).list_departments(active_only=True).items
    policy = DepartmentalRoutingPolicyService()

    temp_incident_id = uuid4()
    with (
        _ephemeral_supabase_user(
            settings,
            role_code="department_officer",
            department_id=_FIRE_DEPT_ID,
            full_name="Fire Claim Officer",
        ) as fire_officer,
    ):
        try:
            with engine.begin() as conn:
                # 1) Create single incident record for Fire + Transport incident
                conn.execute(
                    text(
                        """
                        INSERT INTO public.incidents (
                            id, incident_code, primary_department_id, title,
                            hazard_type, severity_level, status,
                            initial_location, centroid_location
                        )
                        VALUES (
                            :iid, :code, :fire_dept, 'Phase1 Amendment A01/A02 Test Incident',
                            'fire', 'high', 'awaiting_claim',
                            ST_GeogFromText('SRID=4326;POINT(83.2700 17.7300)'),
                            ST_GeogFromText('SRID=4326;POINT(83.2700 17.7300)')
                        )
                        """
                    ),
                    {
                        "iid": temp_incident_id,
                        "code": f"VSP-AMD-{uuid4().hex[:6]}",
                        "fire_dept": _FIRE_DEPT_ID,
                    },
                )

                # 2) Evaluate Fire + Transport and persist TWICE (idempotent dedup under repeated/concurrent calls)
                plan = policy.evaluate(
                    DepartmentRoutingEvaluateRequest(
                        incident_id=temp_incident_id,
                        trigger_source=RoutingTriggerSource.AI_CLASSIFICATION,
                        initial_department_codes=["fire_rescue", "transport"],
                    ),
                    active_departments=active_depts,
                )
                first_res = persist_routed_notifications_and_audit(conn, plan)
                second_res = persist_routed_notifications_and_audit(conn, plan)

                assert first_res["inserted_notifications"] == 3  # fire_rescue, transport, police (ONCE)
                assert second_res["inserted_notifications"] == 0
                assert second_res["suppressed_notifications"] == 3
                assert first_res["inserted_support_assignments"] == 1
                assert first_res["inserted_audit_records"] >= 1

                # Police must have strictly 1 notification and auto_deploy_triggered=FALSE
                police_notifs = conn.execute(
                    text(
                        """
                        SELECT id, routing_rule_code, auto_deploy_triggered
                        FROM public.notifications
                        WHERE entity_id = :iid AND recipient_department_id = :pol_dept
                        """
                    ),
                    {"iid": temp_incident_id, "pol_dept": _POLICE_DEPT_ID},
                ).all()
                assert len(police_notifs) == 1
                assert police_notifs[0][1] == "A01_A02_COMBINED_POLICE_ALERT"
                assert police_notifs[0][2] is False

                # Zero rescue missions automatically created by Police alert
                auto_missions = conn.execute(
                    text("SELECT COUNT(*) FROM public.rescue_missions WHERE incident_id = :iid"),
                    {"iid": temp_incident_id},
                ).scalar_one()
                assert auto_missions == 0

                # Lead department (Fire) still retains atomic claim capability cleanly
                conn.execute(
                    text(
                        """
                        INSERT INTO public.incident_claims (
                            incident_id, department_id, claimed_by_profile_id, claim_status
                        )
                        VALUES (:iid, :fire_dept, :uid, 'active')
                        """
                    ),
                    {"iid": temp_incident_id, "fire_dept": _FIRE_DEPT_ID, "uid": fire_officer["user_id"]},
                )

                # Concurrent second active claim by Police must fail via uq_active_incident_claim
                with pytest.raises(IntegrityError):
                    conn.execute(
                        text(
                            """
                            INSERT INTO public.incident_claims (
                                incident_id, department_id, claimed_by_profile_id, claim_status
                            )
                            VALUES (:iid, :pol_dept, :uid, 'active')
                            """
                        ),
                        {"iid": temp_incident_id, "pol_dept": _POLICE_DEPT_ID, "uid": fire_officer["user_id"]},
                    )
        finally:
            with engine.begin() as conn:
                conn.execute(
                    text("DELETE FROM public.audit_records WHERE entity_id = :iid"),
                    {"iid": temp_incident_id},
                )
                conn.execute(
                    text("DELETE FROM public.notifications WHERE entity_id = :iid"),
                    {"iid": temp_incident_id},
                )
                conn.execute(
                    text("DELETE FROM public.incidents WHERE id = :iid"),
                    {"iid": temp_incident_id},
                )


@pytest.mark.integration
@pytest.mark.skipif(
    not _has_live_full_supabase_env(),
    reason="Blocked: Full Supabase credentials required for live A03 RLS & endpoint testing.",
)
def test_live_a03_role_based_gis_endpoints_and_supabase_rls_restrictions() -> None:
    settings = Settings(db_connect_timeout_seconds=15)
    app = create_application(settings_override=settings)
    engine = get_engine(settings)
    assert engine is not None

    with (
        _ephemeral_supabase_user(
            settings,
            role_code="department_officer",
            department_id=_POLICE_DEPT_ID,
            full_name="A03 Police",
        ) as police,
        _ephemeral_supabase_user(
            settings,
            role_code="rescue_personnel",
            department_id=_FIRE_DEPT_ID,
            rescue_team_id=_SIM_FIRE_TEAM_ID,
            full_name="A03 Fire Rescuer",
        ) as fire_rescuer,
        _ephemeral_supabase_user(
            settings,
            role_code="developer_analyst",
            full_name="A03 Dev Analyst",
        ) as analyst,
        TestClient(app) as client,
    ):
        # 1) Restricted Civilian Guest can validate GPS payload independently of map access, and cannot call map APIs
        guest_token = client.post("/api/v1/auth/guest-session").json()["access_token"]
        guest_gps = client.post(
            "/api/v1/reports/validate-location-payload",
            headers={"Authorization": f"Bearer {guest_token}"},
            json={
                "is_sos": True,
                "location": {"latitude": 17.715, "longitude": 83.298},
                "location_accuracy_m": 10.0,
                "location_captured_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        assert guest_gps.status_code == 200
        assert guest_gps.json()["has_map_access"] is False
        assert (
            client.get(
                "/api/v1/map/departmental/context",
                headers={"Authorization": f"Bearer {guest_token}"},
            ).status_code
            == 401
        )
        assert (
            client.get(
                "/api/v1/map/rescue/context",
                headers={"Authorization": f"Bearer {guest_token}"},
            ).status_code
            == 401
        )

        # 2) Police officer authorized for own department map, blocked from Fire dept & rescue map
        assert (
            client.get(
                "/api/v1/map/departmental/context",
                headers={"Authorization": f"Bearer {police['access_token']}"},
            ).status_code
            == 200
        )
        assert (
            client.get(
                f"/api/v1/map/departmental/context?department_id={_FIRE_DEPT_ID}",
                headers={"Authorization": f"Bearer {police['access_token']}"},
            ).status_code
            == 403
        )
        assert (
            client.get(
                "/api/v1/map/rescue/context",
                headers={"Authorization": f"Bearer {police['access_token']}"},
            ).status_code
            == 403
        )

        # 3) Fire rescuer authorized for rescue map only
        assert (
            client.get(
                "/api/v1/map/rescue/context",
                headers={"Authorization": f"Bearer {fire_rescuer['access_token']}"},
            ).status_code
            == 200
        )
        assert (
            client.get(
                "/api/v1/map/departmental/context",
                headers={"Authorization": f"Bearer {fire_rescuer['access_token']}"},
            ).status_code
            == 403
        )

        # 4) Developer analyst gets aggregate geospatial metrics ONLY, blocked from all map APIs
        agg = client.get(
            "/api/v1/analytics/geospatial/summary",
            headers={"Authorization": f"Bearer {analyst['access_token']}"},
        )
        assert agg.status_code == 200
        assert agg.json()["interactive_map_permitted"] is False
        assert agg.json()["live_location_records_exposed"] is False
        assert (
            client.get(
                "/api/v1/map/departmental/context",
                headers={"Authorization": f"Bearer {analyst['access_token']}"},
            ).status_code
            == 403
        )
        assert (
            client.get(
                "/api/v1/map/rescue/context",
                headers={"Authorization": f"Bearer {analyst['access_token']}"},
            ).status_code
            == 403
        )

        # 5) Live PostgreSQL RLS verification:
        #    - Migration 0015 removes developer direct SELECT from location_updates, rescue_teams, rescue_missions
        #    - Authorized rescue team CAN see supporting team sharing same active incident, but NOT unrelated medical team
        analyst_sb = create_supabase_user_client(settings, analyst["access_token"])
        rescuer_sb = create_supabase_user_client(settings, fire_rescuer["access_token"])

        temp_inc = uuid4()
        m_fire = uuid4()
        m_pol = uuid4()
        loc_pol = uuid4()
        loc_med = uuid4()
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        INSERT INTO public.incidents (
                            id, incident_code, primary_department_id, title,
                            hazard_type, severity_level, status,
                            initial_location, centroid_location
                        )
                        VALUES (
                            :iid, :code, :fire_dept, 'A03 RLS Co-Support Check',
                            'fire', 'high', 'active',
                            ST_GeogFromText('SRID=4326;POINT(83.2600 17.7350)'),
                            ST_GeogFromText('SRID=4326;POINT(83.2600 17.7350)')
                        )
                        """
                    ),
                    {"iid": temp_inc, "code": f"VSP-A03-{uuid4().hex[:6]}", "fire_dept": _FIRE_DEPT_ID},
                )
                conn.execute(
                    text(
                        """
                        INSERT INTO public.rescue_missions (
                            id, mission_code, incident_id, department_id, rescue_team_id,
                            mission_status, priority_level, target_location
                        )
                        VALUES
                            (:mf, :mfc, :iid, :fd, :ft, 'en_route', 'high', ST_GeogFromText('SRID=4326;POINT(83.2600 17.7350)')),
                            (:mp, :mpc, :iid, :pd, :pt, 'assigned', 'high', ST_GeogFromText('SRID=4326;POINT(83.2600 17.7350)'))
                        """
                    ),
                    {
                        "mf": m_fire,
                        "mfc": f"MSN-F-{uuid4().hex[:6]}",
                        "mp": m_pol,
                        "mpc": f"MSN-P-{uuid4().hex[:6]}",
                        "iid": temp_inc,
                        "fd": _FIRE_DEPT_ID,
                        "ft": _SIM_FIRE_TEAM_ID,
                        "pd": _POLICE_DEPT_ID,
                        "pt": _SIM_POLICE_TEAM_ID,
                    },
                )
                conn.execute(
                    text(
                        """
                        INSERT INTO public.location_updates (id, rescue_team_id, mission_id, location)
                        VALUES
                            (:lp, :pt, :mp, ST_GeogFromText('SRID=4326;POINT(83.3025 17.7118)')),
                            (:lm, :mt, NULL, ST_GeogFromText('SRID=4326;POINT(83.3069 17.7077)'))
                        """
                    ),
                    {"lp": loc_pol, "pt": _SIM_POLICE_TEAM_ID, "mp": m_pol, "lm": loc_med, "mt": _SIM_MED_TEAM_ID},
                )

            # Developer analyst CANNOT read live unit coordinates via PostgREST RLS
            assert analyst_sb.table("location_updates").select("id").execute().data == []
            assert analyst_sb.table("rescue_teams").select("id").execute().data == []
            assert analyst_sb.table("rescue_missions").select("id").execute().data == []

            # Fire rescuer sees Fire + Police supporting team sharing same active incident, NOT unrelated Medical team
            visible_teams = {
                row["id"] for row in rescuer_sb.table("rescue_teams").select("id").execute().data
            }
            assert str(_SIM_FIRE_TEAM_ID) in visible_teams
            assert str(_SIM_POLICE_TEAM_ID) in visible_teams
            assert str(_SIM_MED_TEAM_ID) not in visible_teams

            visible_locs = {
                row["id"] for row in rescuer_sb.table("location_updates").select("id").execute().data
            }
            assert str(loc_pol) in visible_locs
            assert str(loc_med) not in visible_locs
        finally:
            with engine.begin() as conn:
                conn.execute(
                    text("DELETE FROM public.location_updates WHERE id IN (:lp, :lm)"),
                    {"lp": loc_pol, "lm": loc_med},
                )
                conn.execute(
                    text("DELETE FROM public.rescue_missions WHERE id IN (:mf, :mp)"),
                    {"mf": m_fire, "mp": m_pol},
                )
                conn.execute(text("DELETE FROM public.incidents WHERE id = :iid"), {"iid": temp_inc})
