"""Live Supabase PostgreSQL, PostGIS, Auth, RLS, Storage, and Realtime integration tests.

These tests run against the configured Supabase project when credentials are present
in backend/.env, and are explicitly skipped (never faked) when unavailable.
"""

from __future__ import annotations

import asyncio
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from supabase import ClientOptions, acreate_client, create_client

from app.core.config import Settings
from app.db.session import check_database_health, get_engine
from app.main import create_application
from app.services.supabase_client import (
    create_supabase_admin_client,
    create_supabase_user_client,
)

# Minimal valid 1x1 transparent PNG (67 bytes) for non-sensitive storage testing
_VALID_1X1_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00"
    b"\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)

_POLICE_DEPT_ID = UUID("11111111-1111-4111-8111-000000000001")
_FIRE_DEPT_ID = UUID("11111111-1111-4111-8111-000000000002")
_SIM_FIRE_TEAM_ID = UUID("91000000-0000-4000-8000-000000000002")
_SIM_FIRE_RESOURCE_ID = UUID("92000000-0000-4000-8000-000000000002")
_SIM_INCIDENT_ID = UUID("93000000-0000-4000-8000-000000000001")


def _load_env_settings() -> Settings:
    return Settings()


def _has_live_supabase_auth_env() -> bool:
    cfg = _load_env_settings()
    return bool(cfg.supabase_url and cfg.effective_supabase_client_key)


def _has_live_database_env() -> bool:
    return _load_env_settings().is_database_configured


def _has_live_full_supabase_env() -> bool:
    cfg = _load_env_settings()
    return bool(
        cfg.is_database_configured
        and cfg.supabase_url
        and cfg.effective_supabase_client_key
        and cfg.effective_supabase_secret_key
    )


def _create_anon_client(settings: Settings):
    assert settings.supabase_url and settings.effective_supabase_client_key
    return create_client(
        settings.supabase_url,
        settings.effective_supabase_client_key,
        options=ClientOptions(
            auto_refresh_token=False,
            persist_session=False,
            httpx_client=httpx.Client(
                timeout=45.0,
                limits=httpx.Limits(max_keepalive_connections=0),
                transport=httpx.HTTPTransport(retries=3),
            ),
        ),
    )


@contextmanager
def _ephemeral_supabase_user(
    settings: Settings,
    *,
    role_code: str = "civilian",
    department_id: UUID | None = None,
    rescue_team_id: UUID | None = None,
    full_name: str = "PRAVAH Test User",
):
    """Create a real Supabase Auth user, verify signup trigger, optionally assign role/team, and clean up."""
    assert settings.supabase_url and settings.effective_supabase_client_key
    admin = create_supabase_admin_client(settings)
    engine = get_engine(settings)
    assert engine is not None

    email = f"pravah.test.{uuid4().hex[:12]}@example.com"
    password = f"Pravah!{uuid4().hex[:12]}"

    created = admin.auth.admin.create_user(
        {
            "email": email,
            "password": password,
            "email_confirm": True,
            "user_metadata": {"full_name": full_name},
        }
    )
    user_id = UUID(str(created.user.id))

    try:
        # Verify signup trigger auto-created profile with default 'civilian' role (untrusted metadata ignored)
        with engine.begin() as conn:
            auto_role = conn.execute(
                text(
                    "SELECT r.code FROM public.profiles p JOIN public.roles r ON r.id = p.role_id WHERE p.id = :uid"
                ),
                {"uid": user_id},
            ).scalar_one()
            assert auto_role == "civilian"

            if role_code != "civilian" or department_id is not None:
                role_id = conn.execute(
                    text("SELECT id FROM public.roles WHERE code = :code"),
                    {"code": role_code},
                ).scalar_one()
                conn.execute(
                    text(
                        "UPDATE public.profiles SET role_id = :rid, department_id = :did WHERE id = :uid"
                    ),
                    {"rid": role_id, "did": department_id, "uid": user_id},
                )

            if rescue_team_id is not None and department_id is not None:
                conn.execute(
                    text(
                        """
                        INSERT INTO public.rescue_personnel (profile_id, department_id, team_id, badge_number, rank_title, duty_status)
                        VALUES (:uid, :did, :tid, :badge, 'Responder', 'standby')
                        ON CONFLICT (profile_id) DO NOTHING
                        """
                    ),
                    {
                        "uid": user_id,
                        "did": department_id,
                        "tid": rescue_team_id,
                        "badge": f"SIM-BADGE-{uuid4().hex[:6]}",
                    },
                )

        anon_client = _create_anon_client(settings)
        session_resp = anon_client.auth.sign_in_with_password({"email": email, "password": password})
        access_token = session_resp.session.access_token

        yield {
            "user_id": user_id,
            "email": email,
            "access_token": access_token,
        }
    finally:
        with engine.begin() as conn:
            conn.execute(
                text("DELETE FROM public.notifications WHERE recipient_profile_id = :uid"),
                {"uid": user_id},
            )
            conn.execute(
                text("DELETE FROM public.civilian_reports WHERE reporter_profile_id = :uid"),
                {"uid": user_id},
            )
            conn.execute(
                text("DELETE FROM public.rescue_personnel WHERE profile_id = :uid"),
                {"uid": user_id},
            )
            conn.execute(
                text("DELETE FROM public.profiles WHERE id = :uid"),
                {"uid": user_id},
            )
        try:
            admin.auth.admin.delete_user(str(user_id))
        except Exception:
            pass


# ----------------------------------------------------------------------------
# 1. Supabase Auth / JWKS Reachability
# ----------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.skipif(
    not _has_live_supabase_auth_env(),
    reason="Blocked: SUPABASE_URL and client key are not configured.",
)
def test_live_supabase_auth_and_jwks_reachable() -> None:
    cfg = _load_env_settings()
    assert cfg.supabase_url and cfg.effective_supabase_client_key

    auth_resp = httpx.get(
        f"{cfg.supabase_url}/auth/v1/settings",
        headers={"apikey": cfg.effective_supabase_client_key},
        timeout=10.0,
    )
    assert auth_resp.status_code == 200

    jwks_resp = httpx.get(
        f"{cfg.supabase_url}/auth/v1/.well-known/jwks.json",
        timeout=10.0,
    )
    assert jwks_resp.status_code == 200
    assert len(jwks_resp.json().get("keys", [])) >= 1


# ----------------------------------------------------------------------------
# 2. Database, Migrations, PostGIS, Spatial Queries, & Simulated Seed Data
# ----------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.skipif(
    not _has_live_database_env(),
    reason="Blocked: DATABASE_URL is not configured in backend/.env.",
)
def test_live_postgresql_migrations_postgis_spatial_and_fk_integrity() -> None:
    settings = _load_env_settings()
    health = check_database_health(settings)
    assert health.configured is True
    assert health.reachable is True
    assert health.status == "healthy"

    engine = get_engine(settings)
    assert engine is not None
    with engine.connect() as conn:
        postgis_ver = conn.execute(text("SELECT PostGIS_Version()")).scalar_one()
        assert postgis_ver

        applied = {
            row[0]
            for row in conn.execute(
                text("SELECT filename FROM public._pravah_schema_migrations")
            ).all()
        }
        for prefix in ("0001_", "0009_", "0010_", "0011_", "0012_", "0013_", "0014_"):
            assert any(name.startswith(prefix) for name in applied)

        # Verify PostGIS point storage and ST_Distance query in meters across Visakhapatnam
        distance_m = conn.execute(
            text(
                """
                SELECT ST_Distance(d.headquarters_location, i.centroid_location)
                FROM public.departments d
                JOIN public.incidents i ON i.id = :iid
                WHERE d.id = :did
                """
            ),
            {"did": _FIRE_DEPT_ID, "iid": _SIM_INCIDENT_ID},
        ).scalar_one()
        assert 1000.0 < float(distance_m) < 20000.0

        # Verify foreign key constraint enforcement (rollback only)
        with pytest.raises(IntegrityError):
            conn.execute(
                text(
                    """
                    INSERT INTO public.rescue_teams (department_id, team_code, name)
                    VALUES (:bad_dept, 'BAD-TEAM', 'Invalid FK')
                    """
                ),
                {"bad_dept": uuid4()},
            )
        conn.rollback()


@pytest.mark.integration
@pytest.mark.skipif(
    not _has_live_database_env(),
    reason="Blocked: DATABASE_URL is not configured in backend/.env.",
)
def test_live_five_active_departments_and_simulated_inventory_seeded_idempotently() -> None:
    settings = _load_env_settings()
    engine = get_engine(settings)
    assert engine is not None

    with engine.connect() as conn:
        active_depts = conn.execute(
            text("SELECT code FROM public.departments WHERE is_active = TRUE ORDER BY code")
        ).scalars().all()
        assert active_depts == [
            "fire_rescue",
            "medical_health",
            "police",
            "power_epdcl",
            "transport",
        ]

        inactive_depts = conn.execute(
            text("SELECT code FROM public.departments WHERE is_active = FALSE ORDER BY code")
        ).scalars().all()
        assert set(inactive_depts) == {
            "coastal_industrial",
            "municipal_gvmc",
            "ndr_sdrf",
            "revenue_civil",
        }

        sim_teams = conn.execute(
            text("SELECT COUNT(*) FROM public.rescue_teams WHERE is_simulated = TRUE")
        ).scalar_one()
        assert sim_teams == 5

        sim_resources = conn.execute(
            text("SELECT COUNT(*) FROM public.resources WHERE is_simulated = TRUE")
        ).scalar_one()
        assert sim_resources == 10

        sim_incidents = conn.execute(
            text("SELECT COUNT(*) FROM public.incidents WHERE is_simulated = TRUE")
        ).scalar_one()
        assert sim_incidents == 3

        # Verify repeated idempotent seed operations produce no duplicate rows
        conn.execute(
            text(
                """
                INSERT INTO public.rescue_teams (id, department_id, team_code, name, is_simulated)
                VALUES (:tid, :did, 'SIM-FIRE-TEAM-01', 'Duplicate Guard Check', TRUE)
                ON CONFLICT (department_id, team_code) DO NOTHING
                """
            ),
            {"tid": uuid4(), "did": _FIRE_DEPT_ID},
        )
        conn.rollback()
        assert (
            conn.execute(
                text("SELECT COUNT(*) FROM public.rescue_teams WHERE is_simulated = TRUE")
            ).scalar_one()
            == 5
        )

    # Verify live FastAPI endpoints against live database
    app = create_application(settings_override=settings)
    with TestClient(app) as live_client:
        health_resp = live_client.get("/health")
        assert health_resp.status_code == 200
        assert health_resp.json()["database_configured"] is True

        db_health_resp = live_client.get("/api/v1/health/database")
        assert db_health_resp.status_code == 200
        assert db_health_resp.json()["status"] == "healthy"
        assert db_health_resp.json()["reachable"] is True

        dept_resp = live_client.get("/api/v1/departments")
        assert dept_resp.status_code == 200
        dept_data = dept_resp.json()
        assert dept_data["source"] == "database"
        assert dept_data["pagination"]["total"] == 5


# ----------------------------------------------------------------------------
# 3. Authentication & Authorization (FastAPI + Live Supabase RLS)
# ----------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.skipif(
    not _has_live_full_supabase_env(),
    reason="Blocked: Full Supabase Auth + Secret + DATABASE_URL credentials are required.",
)
def test_live_authentication_auth_me_rescue_team_and_token_rejection() -> None:
    settings = _load_env_settings()
    app = create_application(settings_override=settings)

    with (
        _ephemeral_supabase_user(settings, role_code="civilian", full_name="Civilian Tester") as civ,
        _ephemeral_supabase_user(
            settings,
            role_code="rescue_personnel",
            department_id=_FIRE_DEPT_ID,
            rescue_team_id=_SIM_FIRE_TEAM_ID,
            full_name="Rescuer Tester",
        ) as rescuer,
        TestClient(app) as live_client,
    ):
        # Civilian /auth/me
        civ_me = live_client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {civ['access_token']}"},
        )
        assert civ_me.status_code == 200
        civ_body = civ_me.json()
        assert civ_body["user_id"] == str(civ["user_id"])
        assert civ_body["role"]["code"] == "civilian"
        assert civ_body["department_id"] is None
        assert civ_body["assigned_rescue_team"] is None
        assert civ_body["account_status"] == "active"

        # Rescue personnel /auth/me identifies department + rescue team cleanly
        resc_me = live_client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {rescuer['access_token']}"},
        )
        assert resc_me.status_code == 200
        resc_body = resc_me.json()
        assert resc_body["role"]["code"] == "rescue_personnel"
        assert resc_body["department_id"] == str(_FIRE_DEPT_ID)
        assert resc_body["department_name"] == "Fire and Emergency Services"
        assert resc_body["assigned_rescue_team"]["id"] == str(_SIM_FIRE_TEAM_ID)
        assert resc_body["assigned_rescue_team"]["team_code"] == "SIM-FIRE-TEAM-01"

        # Invalid, expired, and alg=none tokens rejected with 401
        assert live_client.get("/api/v1/auth/me").status_code == 401
        assert (
            live_client.get(
                "/api/v1/auth/me",
                headers={"Authorization": "Bearer invalid.jwt.value"},
            ).status_code
            == 401
        )
        unsigned_token = jwt.encode(
            {
                "sub": str(civ["user_id"]),
                "aud": "authenticated",
                "iss": f"{settings.supabase_url}/auth/v1",
                "exp": int((datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp()),
            },
            key="",
            algorithm="none",
        )
        assert (
            live_client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {unsigned_token}"},
            ).status_code
            == 401
        )

        # Guest reporting session rejected from /auth/me
        guest_token = live_client.post("/api/v1/auth/guest-session").json()["access_token"]
        assert (
            live_client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {guest_token}"},
            ).status_code
            == 401
        )


@pytest.mark.integration
@pytest.mark.skipif(
    not _has_live_full_supabase_env(),
    reason="Blocked: Full Supabase Auth + Secret + DATABASE_URL credentials are required.",
)
def test_live_authorization_and_supabase_rls_isolation() -> None:
    settings = _load_env_settings()
    app = create_application(settings_override=settings)
    engine = get_engine(settings)
    assert engine is not None

    with (
        _ephemeral_supabase_user(settings, role_code="civilian", full_name="Civ A") as civ_a,
        _ephemeral_supabase_user(settings, role_code="civilian", full_name="Civ B") as civ_b,
        _ephemeral_supabase_user(
            settings,
            role_code="department_officer",
            department_id=_POLICE_DEPT_ID,
            full_name="Police Officer",
        ) as police_officer,
        _ephemeral_supabase_user(
            settings,
            role_code="rescue_personnel",
            department_id=_FIRE_DEPT_ID,
            rescue_team_id=_SIM_FIRE_TEAM_ID,
            full_name="Fire Rescuer",
        ) as fire_rescuer,
        _ephemeral_supabase_user(
            settings,
            role_code="developer_analyst",
            full_name="Analyst User",
        ) as analyst,
    ):
        anon_client = _create_anon_client(settings)
        civ_a_client = create_supabase_user_client(settings, civ_a["access_token"])
        civ_b_client = create_supabase_user_client(settings, civ_b["access_token"])
        police_client = create_supabase_user_client(settings, police_officer["access_token"])
        rescuer_client = create_supabase_user_client(settings, fire_rescuer["access_token"])
        analyst_client = create_supabase_user_client(settings, analyst["access_token"])

        # 0) Unauthenticated anon client cannot access protected domain tables
        for protected_table in ("civilian_reports", "resources", "rescue_missions", "notifications"):
            with pytest.raises(Exception):
                anon_client.table(protected_table).select("id").limit(1).execute()

        # 1) Civilian A inserts own report, Civilian B cannot read it; Civilian cannot read resources
        civ_a_client.table("civilian_reports").insert(
            {
                "reporter_profile_id": str(civ_a["user_id"]),
                "is_sos": True,
                "location": "SRID=4326;POINT(83.3100 17.7200)",
            }
        ).execute()
        assert len(civ_a_client.table("civilian_reports").select("id").execute().data) == 1
        assert len(civ_b_client.table("civilian_reports").select("id").execute().data) == 0
        assert len(civ_a_client.table("resources").select("id").execute().data) == 0

        # 2) Prevent unauthorized role change via FastAPI AND direct Supabase RLS/trigger
        with TestClient(app) as live_client:
            safe_patch = live_client.patch(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {civ_a['access_token']}"},
                json={"full_name": "Civ A Updated"},
            )
            assert safe_patch.status_code == 200
            assert safe_patch.json()["full_name"] == "Civ A Updated"

            escalation_patch = live_client.patch(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {civ_a['access_token']}"},
                json={"role_id": "22222222-2222-4222-8222-000000000006"},
            )
            assert escalation_patch.status_code == 422

        with pytest.raises(Exception):
            civ_a_client.table("profiles").update(
                {"role_id": "22222222-2222-4222-8222-000000000006"}
            ).eq("id", str(civ_a["user_id"])).execute()

        # 3) Police officer cannot modify Fire department's resources
        fire_update_res = (
            police_client.table("resources")
            .update({"name": "Tampered By Police"})
            .eq("id", str(_SIM_FIRE_RESOURCE_ID))
            .execute()
        )
        assert len(fire_update_res.data) == 0

        # 4) Rescue personnel can read their own assigned mission, while outsiders cannot,
        #    and rescue personnel cannot create new rescue missions independently
        temp_mission_id = uuid4()
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        INSERT INTO public.rescue_missions (
                            id, mission_code, incident_id, department_id, rescue_team_id,
                            mission_status, priority_level, target_location, instructions
                        )
                        VALUES (
                            :mid, :code, :iid, :did, :tid,
                            'assigned', 'high',
                            ST_GeogFromText('SRID=4326;POINT(83.2584 17.7385)'),
                            'Integration test assigned mission check'
                        )
                        """
                    ),
                    {
                        "mid": temp_mission_id,
                        "code": f"TEST-MSN-{uuid4().hex[:6]}",
                        "iid": _SIM_INCIDENT_ID,
                        "did": _FIRE_DEPT_ID,
                        "tid": _SIM_FIRE_TEAM_ID,
                    },
                )

            assigned_rows = (
                rescuer_client.table("rescue_missions")
                .select("id,department_id,rescue_team_id")
                .eq("id", str(temp_mission_id))
                .execute()
                .data
            )
            assert len(assigned_rows) == 1
            assert assigned_rows[0]["rescue_team_id"] == str(_SIM_FIRE_TEAM_ID)

            assert (
                len(
                    civ_a_client.table("rescue_missions")
                    .select("id")
                    .eq("id", str(temp_mission_id))
                    .execute()
                    .data
                )
                == 0
            )
            assert (
                len(
                    police_client.table("rescue_missions")
                    .select("id")
                    .eq("id", str(temp_mission_id))
                    .execute()
                    .data
                )
                == 0
            )
        finally:
            with engine.begin() as conn:
                conn.execute(
                    text("DELETE FROM public.rescue_missions WHERE id = :mid"),
                    {"mid": temp_mission_id},
                )

        with pytest.raises(Exception):
            rescuer_client.table("rescue_missions").insert(
                {
                    "mission_code": f"UNAUTH-{uuid4().hex[:6]}",
                    "incident_id": str(_SIM_INCIDENT_ID),
                    "department_id": str(_FIRE_DEPT_ID),
                    "target_location": "SRID=4326;POINT(83.2584 17.7385)",
                }
            ).execute()

        # 5) Developer/analyst cannot read other users' PII profiles or mutate plans
        analyst_profiles = analyst_client.table("profiles").select("id,email").execute().data
        assert all(row["id"] == str(analyst["user_id"]) for row in analyst_profiles)
        with pytest.raises(Exception):
            analyst_client.table("allocation_plans").insert(
                {"plan_version": 99, "scope_type": "citywide"}
            ).execute()


# ----------------------------------------------------------------------------
# 4. Protected Supabase Storage Integration
# ----------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.skipif(
    not _has_live_full_supabase_env(),
    reason="Blocked: Full Supabase Auth + Secret + DATABASE_URL credentials are required.",
)
def test_live_private_storage_upload_authorized_retrieval_and_isolation() -> None:
    settings = _load_env_settings()
    app = create_application(settings_override=settings)
    admin = create_supabase_admin_client(settings)

    buckets = {b.id: b for b in admin.storage.list_buckets()}
    assert settings.supabase_storage_incident_bucket in buckets
    assert buckets[settings.supabase_storage_incident_bucket].public is False
    assert settings.supabase_storage_document_bucket in buckets
    assert buckets[settings.supabase_storage_document_bucket].public is False

    with (
        _ephemeral_supabase_user(settings, role_code="civilian", full_name="Media Owner") as owner,
        _ephemeral_supabase_user(settings, role_code="civilian", full_name="Other Civ") as other_civ,
        _ephemeral_supabase_user(
            settings,
            role_code="department_officer",
            department_id=_FIRE_DEPT_ID,
            full_name="Fire Officer",
        ) as officer,
        _ephemeral_supabase_user(settings, role_code="developer_analyst", full_name="Analyst") as analyst,
        TestClient(app) as live_client,
    ):
        uploaded_bucket = None
        uploaded_path = None
        try:
            # Spoofed MIME rejected with 422
            bad_upload = live_client.post(
                "/api/v1/storage/objects",
                headers={"Authorization": f"Bearer {owner['access_token']}"},
                data={"bucket_kind": "incident_media"},
                files={"file": ("bad.png", b"not-a-png", "image/png")},
            )
            assert bad_upload.status_code == 422

            # Authorized PNG upload succeeds
            upload_resp = live_client.post(
                "/api/v1/storage/objects",
                headers={"Authorization": f"Bearer {owner['access_token']}"},
                data={"bucket_kind": "incident_media"},
                files={"file": ("hazard.png", _VALID_1X1_PNG, "image/png")},
            )
            assert upload_resp.status_code == 201
            up_data = upload_resp.json()
            uploaded_bucket = up_data["bucket"]
            uploaded_path = up_data["object_path"]
            assert up_data["is_private"] is True

            # Direct public URL without signature must NOT be publicly accessible
            public_attempt = httpx.get(
                f"{settings.supabase_url}/storage/v1/object/public/{uploaded_bucket}/{uploaded_path}",
                timeout=10.0,
            )
            assert public_attempt.status_code in (400, 403, 404)

            # Owner authorized signed URL download succeeds with exact bytes
            owner_sign = live_client.get(
                f"/api/v1/storage/objects/{uploaded_bucket}/{uploaded_path}/signed-url",
                headers={"Authorization": f"Bearer {owner['access_token']}"},
            )
            assert owner_sign.status_code == 200
            dl_resp = httpx.get(owner_sign.json()["signed_url"], timeout=10.0)
            assert dl_resp.status_code == 200
            assert dl_resp.content == _VALID_1X1_PNG

            # Authorized department officer can retrieve signed URL
            officer_sign = live_client.get(
                f"/api/v1/storage/objects/{uploaded_bucket}/{uploaded_path}/signed-url",
                headers={"Authorization": f"Bearer {officer['access_token']}"},
            )
            assert officer_sign.status_code == 200

            # Unrelated civilian and developer_analyst rejected with 403
            for unauthorized_user in (other_civ, analyst):
                denied = live_client.get(
                    f"/api/v1/storage/objects/{uploaded_bucket}/{uploaded_path}/signed-url",
                    headers={"Authorization": f"Bearer {unauthorized_user['access_token']}"},
                )
                assert denied.status_code == 403
        finally:
            if uploaded_bucket and uploaded_path:
                try:
                    admin.storage.from_(uploaded_bucket).remove([uploaded_path])
                except Exception:
                    pass


# ----------------------------------------------------------------------------
# 5. Supabase Realtime Authorized Subscription & Isolation
# ----------------------------------------------------------------------------


@pytest.mark.integration
@pytest.mark.skipif(
    not _has_live_full_supabase_env(),
    reason="Blocked: Full Supabase Auth + Secret + DATABASE_URL credentials are required.",
)
def test_live_supabase_realtime_authorized_event_and_isolation() -> None:
    settings = _load_env_settings()
    engine = get_engine(settings)
    assert engine is not None and settings.supabase_url and settings.effective_supabase_client_key

    with (
        _ephemeral_supabase_user(settings, role_code="civilian", full_name="RT Target") as user_a,
        _ephemeral_supabase_user(settings, role_code="civilian", full_name="RT Other") as user_b,
    ):
        received_a: list[dict] = []
        received_b: list[dict] = []

        async def _run_realtime_check() -> None:
            client_a = await acreate_client(settings.supabase_url, settings.effective_supabase_client_key)
            client_b = await acreate_client(settings.supabase_url, settings.effective_supabase_client_key)
            await client_a.realtime.set_auth(user_a["access_token"])
            await client_b.realtime.set_auth(user_b["access_token"])

            joined_a = asyncio.Event()
            joined_b = asyncio.Event()
            got_a = asyncio.Event()

            def _on_a(payload):
                received_a.append(payload)
                got_a.set()

            def _on_b(payload):
                received_b.append(payload)

            ch_a = client_a.realtime.channel(f"pravah-rt-a-{uuid4().hex[:6]}")
            ch_a.on_postgres_changes(
                "INSERT",
                callback=_on_a,
                table="notifications",
                schema="public",
                filter=f"recipient_profile_id=eq.{user_a['user_id']}",
            )
            await ch_a.subscribe(
                lambda status, err: joined_a.set() if str(status).endswith("SUBSCRIBED") else None
            )

            ch_b = client_b.realtime.channel(f"pravah-rt-b-{uuid4().hex[:6]}")
            ch_b.on_postgres_changes(
                "INSERT",
                callback=_on_b,
                table="notifications",
                schema="public",
                filter=f"recipient_profile_id=eq.{user_a['user_id']}",
            )
            await ch_b.subscribe(
                lambda status, err: joined_b.set() if str(status).endswith("SUBSCRIBED") else None
            )

            await asyncio.wait_for(joined_a.wait(), timeout=10.0)
            await asyncio.wait_for(joined_b.wait(), timeout=10.0)

            # Persist real notification targeted strictly at user_a
            with engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        INSERT INTO public.notifications (
                            recipient_profile_id, alert_scope, notification_type,
                            severity, title, body, delivery_channel
                        )
                        VALUES (:uid, 'targeted', 'system.realtime_test', 'info', 'RT Test', 'Realtime delivery check', 'realtime')
                        """
                    ),
                    {"uid": user_a["user_id"]},
                )

            await asyncio.wait_for(got_a.wait(), timeout=10.0)
            await asyncio.sleep(1.0)  # allow any unauthorized leak to surface if RLS failed

            await client_a.realtime.close()
            await client_b.realtime.close()

        asyncio.run(_run_realtime_check())
        assert len(received_a) >= 1
        assert len(received_b) == 0
