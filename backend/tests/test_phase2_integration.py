"""Live Supabase PostgreSQL, Storage, and FastAPI end-to-end tests for Phase 2 Scenarios A-H."""

from __future__ import annotations

import io
import json
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import text

from app.core.config import Settings
from app.db.session import get_engine
from app.main import create_application
from app.services.incident_pipeline import IncidentIntelligenceService
from app.services.llm_provider import LLMProviderUnavailableError, MultimodalLLMProvider
from tests.test_supabase_integration import (
    _FIRE_DEPT_ID,
    _POLICE_DEPT_ID,
    _ephemeral_supabase_user,
    _has_live_full_supabase_env,
)

_POWER_DEPT_ID = UUID("11111111-1111-4111-8111-000000000006")


def _sample_png_bytes() -> bytes:
    img = Image.new("RGB", (64, 64), color=(210, 50, 20))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _cleanup_test_artifacts(
    settings: Settings,
    *,
    report_ids: list[UUID],
    incident_ids: list[UUID],
    storage_paths: list[str],
) -> None:
    engine = get_engine(settings)
    if engine is not None:
        with engine.begin() as conn:
            if incident_ids:
                conn.execute(
                    text("DELETE FROM public.notifications WHERE entity_type = 'incident' AND entity_id = ANY(:ids)"),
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
            if report_ids:
                conn.execute(
                    text("DELETE FROM public.audit_records WHERE entity_id = ANY(:ids)"),
                    {"ids": report_ids},
                )
                conn.execute(
                    text("DELETE FROM public.civilian_reports WHERE id = ANY(:ids)"),
                    {"ids": report_ids},
                )

    if storage_paths:
        try:
            from app.services.supabase_client import create_supabase_admin_client

            sb = create_supabase_admin_client(settings)
            sb.storage.from_(settings.supabase_storage_incident_bucket).remove(storage_paths)
        except Exception:
            pass


@pytest.mark.integration
@pytest.mark.skipif(
    not _has_live_full_supabase_env(),
    reason="Blocked: Live Supabase credentials required for Phase 2 integration tests.",
)
def test_live_phase2_scenarios_a_through_h_and_security() -> None:
    settings = Settings()
    app = create_application(settings_override=settings)
    client = TestClient(app)

    created_report_ids: list[UUID] = []
    created_incident_ids: list[UUID] = []
    uploaded_storage_paths: list[str] = []

    with (
        _ephemeral_supabase_user(
            settings,
            role_code="department_officer",
            department_id=_FIRE_DEPT_ID,
            full_name="Phase2 Fire Officer",
        ) as fire_user,
        _ephemeral_supabase_user(
            settings,
            role_code="department_officer",
            department_id=_POLICE_DEPT_ID,
            full_name="Phase2 Police Officer",
        ) as police_user,
        _ephemeral_supabase_user(
            settings,
            role_code="department_officer",
            department_id=_POWER_DEPT_ID,
            full_name="Phase2 APEPDCL Officer",
        ) as power_user,
        _ephemeral_supabase_user(
            settings,
            role_code="developer_analyst",
            department_id=None,
            full_name="Phase2 Developer Analyst",
        ) as dev_user,
    ):
        try:
            # Obtain a restricted guest reporting token just like the Civilian Mobile App
            guest_resp = client.post("/api/v1/auth/guest-session")
            assert guest_resp.status_code == 200
            guest_token = guest_resp.json()["access_token"]
            guest_headers = {"Authorization": f"Bearer {guest_token}"}
            fire_headers = {"Authorization": f"Bearer {fire_user['access_token']}"}
            police_headers = {"Authorization": f"Bearer {police_user['access_token']}"}
            power_headers = {"Authorization": f"Bearer {power_user['access_token']}"}
            dev_headers = {"Authorization": f"Bearer {dev_user['access_token']}"}

            # Negative auth: guest token cannot access departmental inbox or developer analytics
            assert client.get("/api/v1/incidents/inbox", headers=guest_headers).status_code == 401
            assert client.get("/api/v1/analytics/phase2/summary", headers=guest_headers).status_code == 401
            assert client.get("/api/v1/analytics/phase2/summary", headers=police_headers).status_code == 403

            now = datetime.now(timezone.utc)

            # ------------------------------------------------------------------
            # Scenario A: Laboratory Fire + Multipart Private Image Upload
            # ------------------------------------------------------------------
            scenario_a_csid = str(uuid4())
            payload_a = {
                "client_submission_id": scenario_a_csid,
                "is_sos": False,
                "raw_description": "Active laboratory fire with dark chemical smoke rising from east wing",
                "location": {"latitude": 17.7385, "longitude": 83.2584},
                "location_accuracy_m": 12.0,
                "location_captured_at": now.isoformat(),
                "reported_at": now.isoformat(),
            }
            resp_a = client.post(
                "/api/v1/reports",
                headers=guest_headers,
                data={"payload_json": json.dumps(payload_a)},
                files={"image": ("lab_fire.png", _sample_png_bytes(), "image/png")},
            )
            assert resp_a.status_code == 201, resp_a.text
            out_a = resp_a.json()
            rep_a_id = UUID(out_a["report"]["id"])
            inc_a_id = UUID(out_a["incident"]["id"])
            created_report_ids.append(rep_a_id)
            created_incident_ids.append(inc_a_id)
            obj_path = out_a["report"]["media_metadata"].get("object_path")
            assert obj_path
            uploaded_storage_paths.append(obj_path)

            assert out_a["classification"]["primary_category"] == "laboratory_industrial_fire"
            assert out_a["clustering_decision"] == "created_new_incident"
            assert set(out_a["routing_summary"]["final_department_codes"]) == {"fire_rescue", "police"}
            assert out_a["routing_summary"]["police_auto_alert_applied"] is True
            assert out_a["auto_deploy_triggered"] is False

            # Authorization check: Fire & Police can view Incident A + signed photo; APEPDCL gets 403!
            det_fire = client.get(f"/api/v1/incidents/{inc_a_id}", headers=fire_headers)
            assert det_fire.status_code == 200
            signed_url = det_fire.json()["associated_reports"][0]["signed_photo_url"]
            assert signed_url and "token=" in signed_url
            assert client.get(f"/api/v1/incidents/{inc_a_id}", headers=police_headers).status_code == 200
            assert client.get(f"/api/v1/incidents/{inc_a_id}", headers=power_headers).status_code == 403

            # ------------------------------------------------------------------
            # Scenario G: Offline Sync Retry Idempotency (same client_submission_id)
            # ------------------------------------------------------------------
            resp_g = client.post("/api/v1/reports", headers=guest_headers, json=payload_a)
            assert resp_g.status_code == 201
            assert resp_g.json()["clustering_decision"] == "duplicate_client_submission_returned"
            assert resp_g.json()["report"]["duplicate_submission"] is True
            assert resp_g.json()["report"]["id"] == str(rep_a_id)
            assert resp_g.json()["notifications_created_count"] == 0

            # ------------------------------------------------------------------
            # Scenario E: Second Report Clusters Into Incident A Without Duplicate Initial Alerts
            # ------------------------------------------------------------------
            payload_e = {
                "client_submission_id": str(uuid4()),
                "is_sos": False,
                "incident_category": "laboratory_industrial_fire",
                "raw_description": "Flames and thick black smoke visible from laboratory east wing block",
                "location": {"latitude": 17.7390, "longitude": 83.2588},
                "location_accuracy_m": 18.0,
                "reported_at": (now + timedelta(minutes=2)).isoformat(),
            }
            resp_e = client.post("/api/v1/reports", headers=guest_headers, json=payload_e)
            assert resp_e.status_code == 201, resp_e.text
            out_e = resp_e.json()
            created_report_ids.append(UUID(out_e["report"]["id"]))
            assert out_e["clustering_decision"] == "associated_existing_incident"
            assert out_e["incident"]["id"] == str(inc_a_id)
            assert out_e["incident"]["report_count"] == 2
            assert out_e["notifications_created_count"] == 0

            # ------------------------------------------------------------------
            # Scenario B: Road Accident -> Transport + Auto Police Notification
            # ------------------------------------------------------------------
            payload_b = {
                "client_submission_id": str(uuid4()),
                "is_sos": False,
                "raw_description": "Severe truck collision blocking highway lane near Madhavadhara",
                "location": {"latitude": 17.7445, "longitude": 83.2681},
                "reported_at": now.isoformat(),
            }
            resp_b = client.post("/api/v1/reports", headers=guest_headers, json=payload_b)
            assert resp_b.status_code == 201
            out_b = resp_b.json()
            inc_b_id = UUID(out_b["incident"]["id"])
            created_report_ids.append(UUID(out_b["report"]["id"]))
            created_incident_ids.append(inc_b_id)
            assert out_b["classification"]["primary_category"] == "traffic_accident"
            assert set(out_b["routing_summary"]["final_department_codes"]) == {"transport", "police"}
            assert out_b["routing_summary"]["police_auto_alert_applied"] is True

            # ------------------------------------------------------------------
            # Scenario F: Unrelated Nearby Incident (Medical Emergency 35m away -> SEPARATE!)
            # ------------------------------------------------------------------
            payload_f = {
                "client_submission_id": str(uuid4()),
                "is_sos": False,
                "raw_description": "Medical emergency elderly citizen collapsed and unconscious",
                "location": {"latitude": 17.7447, "longitude": 83.2683},
                "reported_at": (now + timedelta(minutes=1)).isoformat(),
            }
            resp_f = client.post("/api/v1/reports", headers=guest_headers, json=payload_f)
            assert resp_f.status_code == 201
            out_f = resp_f.json()
            inc_f_id = UUID(out_f["incident"]["id"])
            created_report_ids.append(UUID(out_f["report"]["id"]))
            created_incident_ids.append(inc_f_id)
            assert out_f["clustering_decision"] == "created_new_incident"
            assert inc_f_id != inc_b_id
            assert out_f["routing_summary"]["final_department_codes"] == ["medical_health"]

            # ------------------------------------------------------------------
            # Scenario C: Electrical Hazard -> APEPDCL Only
            # ------------------------------------------------------------------
            payload_c = {
                "client_submission_id": str(uuid4()),
                "is_sos": False,
                "raw_description": "Sparking high-voltage transformer pole near Seethammadhara substation",
                "location": {"latitude": 17.7413, "longitude": 83.3137},
                "reported_at": now.isoformat(),
            }
            resp_c = client.post("/api/v1/reports", headers=guest_headers, json=payload_c)
            assert resp_c.status_code == 201
            out_c = resp_c.json()
            created_report_ids.append(UUID(out_c["report"]["id"]))
            created_incident_ids.append(UUID(out_c["incident"]["id"]))
            assert out_c["classification"]["primary_category"] == "power_outage"
            assert out_c["routing_summary"]["final_department_codes"] == ["power_epdcl"]
            assert out_c["routing_summary"]["police_auto_alert_applied"] is False

            # ------------------------------------------------------------------
            # Scenario D: One-Tap SOS -> Broadcast All 5 -> Atomic Claim + 409 Race
            # ------------------------------------------------------------------
            payload_d = {
                "client_submission_id": str(uuid4()),
                "is_sos": True,
                "location_unavailable": True,
                "requires_location_assistance": True,
                "reported_at": now.isoformat(),
            }
            resp_d = client.post("/api/v1/reports", headers=guest_headers, json=payload_d)
            assert resp_d.status_code == 201
            out_d = resp_d.json()
            inc_d_id = UUID(out_d["incident"]["id"])
            created_report_ids.append(UUID(out_d["report"]["id"]))
            created_incident_ids.append(inc_d_id)
            assert out_d["incident"]["is_all_department_broadcast"] is True
            assert out_d["incident"]["location_assistance_required"] is True
            assert len(out_d["routing_summary"]["final_department_codes"]) == 5

            # Police claims first; simultaneous Fire claim MUST get 409 Conflict!
            claim_police = client.post(
                f"/api/v1/incidents/{inc_d_id}/claim",
                headers=police_headers,
                json={"department_id": str(_POLICE_DEPT_ID), "claim_notes": "Police assuming lead."},
            )
            assert claim_police.status_code == 200
            claim_fire = client.post(
                f"/api/v1/incidents/{inc_d_id}/claim",
                headers=fire_headers,
                json={"department_id": str(_FIRE_DEPT_ID), "claim_notes": "Attempt duplicate claim."},
            )
            assert claim_fire.status_code == 409

            # Verify notification feed for Fire shows initial broadcast + claim update!
            fire_notifs = client.get("/api/v1/notifications", headers=fire_headers)
            assert fire_notifs.status_code == 200
            fire_items = fire_notifs.json()["items"]
            assert any(n["entity_id"] == str(inc_d_id) and n["notification_type"] == "incident.claimed" for n in fire_items)

            # Verify Split operation on Incident A (split report E out cleanly preserving provenance)
            split_resp = client.post(
                f"/api/v1/incidents/{inc_a_id}/split",
                headers=fire_headers,
                json={
                    "report_ids": [out_e["report"]["id"]],
                    "new_title": "Split Laboratory Perimeter Incident",
                    "reason": "Operator separated secondary perimeter smoke report",
                },
            )
            assert split_resp.status_code == 200
            split_inc_id = UUID(split_resp.json()["id"])
            created_incident_ids.append(split_inc_id)
            assert split_resp.json()["report_count"] == 1

            # Verify Merge restores consolidated report count back to 2 cleanly
            merge_resp = client.post(
                f"/api/v1/incidents/{inc_a_id}/merge",
                headers=fire_headers,
                json={
                    "source_incident_ids": [str(split_inc_id)],
                    "reason": "Re-merging confirmed same origin",
                },
            )
            assert merge_resp.status_code == 200
            assert merge_resp.json()["report_count"] == 2

            # Verify Location Correction + Verification + Phase 3 Contract
            loc_fix = client.patch(
                f"/api/v1/incidents/{inc_d_id}/location",
                headers=police_headers,
                json={
                    "corrected_location": {"latitude": 17.7118, "longitude": 83.3025},
                    "correction_reason": "Caller landmark confirmed by patrol car",
                },
            )
            assert loc_fix.status_code == 200
            assert loc_fix.json()["location_uncertain"] is False

            ver_resp = client.post(
                f"/api/v1/incidents/{inc_d_id}/verify",
                headers=police_headers,
                json={
                    "verification_notes": "Situation verified by Sector-2 officer",
                    "severity_level": "critical",
                    "estimated_affected_people": 12,
                },
            )
            assert ver_resp.status_code == 200

            p3_resp = client.get(f"/api/v1/incidents/{inc_d_id}/phase3-contract", headers=police_headers)
            assert p3_resp.status_code == 200
            p3 = p3_resp.json()
            assert p3["verification_state"] == "verified"
            assert p3["human_reviewed_severity"] == "critical"
            assert p3["estimated_affected_people"] == 12
            assert any(ev["event_type"] == "incident_location_changed" for ev in p3["lifecycle_events"])

            # Verify Developer Monitoring Analytics + Privacy Safeguards
            analytics_resp = client.get("/api/v1/analytics/phase2/summary", headers=dev_headers)
            assert analytics_resp.status_code == 200
            an = analytics_resp.json()
            assert an["total_reports_received"] >= 6
            assert an["unique_incidents_created"] >= 5
            assert an["reports_consolidated_into_existing"] >= 1
            assert "signed_photo_url" not in analytics_resp.text

            # Developer gets Phase 3 contract WITHOUT exact location coordinates
            dev_p3 = client.get(f"/api/v1/incidents/{inc_d_id}/phase3-contract", headers=dev_headers)
            assert dev_p3.status_code == 200
            assert dev_p3.json()["incident_location"] is None

            # ------------------------------------------------------------------
            # Scenario H: LLM Unavailable Fallback (Direct Service Test Against Live DB)
            # ------------------------------------------------------------------
            class _BrokenLLM(MultimodalLLMProvider):
                provider_name = "broken-gemini"
                model_name = "gemini-2.5-flash"
                is_mock_provider = False

                def classify(self, payload):  # type: ignore[override]
                    raise LLMProviderUnavailableError("Simulated Gemini 503 outage")

            broken_svc = IncidentIntelligenceService(settings, llm_provider=_BrokenLLM())
            from app.auth.dependencies import GuestPrincipal
            from app.schemas.common import HazardType
            from app.schemas.incident import CivilianReportCreateRequest

            guest_p = GuestPrincipal(
                guest_session_id=uuid4(),
                expires_at=now + timedelta(hours=1),
            )
            h1 = broken_svc.submit_and_process_report(
                payload=CivilianReportCreateRequest(
                    client_submission_id=uuid4(),
                    incident_category=HazardType.POWER_OUTAGE,
                    raw_description="Transformer issue during LLM outage",
                    location={"latitude": 17.7501, "longitude": 83.3201},  # type: ignore[arg-type]
                ),
                reporter=guest_p,
            )
            created_report_ids.append(h1.report.id)
            assert h1.incident is not None
            created_incident_ids.append(h1.incident.id)
            assert h1.classification is not None
            assert h1.classification.fallback_used is True
            assert h1.classification.primary_category == HazardType.POWER_OUTAGE

            h2 = broken_svc.submit_and_process_report(
                payload=CivilianReportCreateRequest(
                    client_submission_id=uuid4(),
                    raw_description="Unclassified emergency during LLM outage",
                    location={"latitude": 17.7601, "longitude": 83.3301},  # type: ignore[arg-type]
                ),
                reporter=guest_p,
            )
            created_report_ids.append(h2.report.id)
            assert h2.incident is not None
            created_incident_ids.append(h2.incident.id)
            assert h2.incident.is_all_department_broadcast is True
            assert len(h2.routing_summary.final_department_codes) == 5  # type: ignore[union-attr]

        finally:
            _cleanup_test_artifacts(
                settings,
                report_ids=created_report_ids,
                incident_ids=created_incident_ids,
                storage_paths=uploaded_storage_paths,
            )
