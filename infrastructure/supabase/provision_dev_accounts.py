"""Provision or reset development test accounts across all PRAVAH portals via Supabase Admin API.

Usage (no passwords are stored in the repository):
  PRAVAH_DEV_DEMO_PASSWORD="<StrongLocalPass>" ..\\backend\\.venv\\Scripts\\python.exe provision_dev_accounts.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from uuid import uuid4

from sqlalchemy import text

_BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.core.config import Settings  # noqa: E402
from app.db.session import get_engine  # noqa: E402
from supabase import create_client  # noqa: E402

from app.services.supabase_client import create_supabase_admin_client  # noqa: E402

DEV_ACCOUNTS = [
    ("dev@pravah.local", "PRAVAH Developer Analyst", "developer_analyst", None, None),
    ("police@pravah.local", "Inspector A. Rao (Police)", "department_officer", "police", None),
    ("fire@pravah.local", "Officer K. Verma (Fire)", "department_officer", "fire_rescue", None),
    ("medical@pravah.local", "Dr. S. Devi (Medical)", "department_officer", "medical_health", None),
    ("transport@pravah.local", "Officer R. Nair (Transport)", "department_officer", "transport", None),
    ("apepdcl@pravah.local", "Eng. P. Naidu (APEPDCL)", "department_officer", "power_epdcl", None),
    ("rescue.police@pravah.local", "SI M. Reddy (Police Squad)", "rescue_personnel", "police", "SIM-POL-TEAM-01"),
    ("rescue.fire@pravah.local", "Ldr. K. Srinivas (Fire Squad)", "rescue_personnel", "fire_rescue", "SIM-FIRE-TEAM-01"),
    ("rescue.medical@pravah.local", "EMT L. Kumari (Medical Squad)", "rescue_personnel", "medical_health", "SIM-MED-TEAM-01"),
    ("rescue.transport@pravah.local", "Crew T. Raju (Transport Squad)", "rescue_personnel", "transport", "SIM-TRN-TEAM-01"),
    ("rescue.apepdcl@pravah.local", "Lineman V. Prasad (APEPDCL Crew)", "rescue_personnel", "power_epdcl", "SIM-EPDCL-TEAM-01"),
    ("citizen@pravah.local", "Visakhapatnam Demo Citizen", "civilian", None, None),
]


def main() -> int:
    password = os.environ.get("PRAVAH_DEV_DEMO_PASSWORD", "").strip()
    if len(password) < 8:
        print("Error: set PRAVAH_DEV_DEMO_PASSWORD (min 8 chars) in environment before running.", file=sys.stderr)
        return 1

    settings = Settings()
    engine = get_engine(settings)
    if engine is None:
        print("Error: DATABASE_URL is not configured in backend/.env.", file=sys.stderr)
        return 1

    admin = create_supabase_admin_client(settings)

    with engine.begin() as conn:
        roles = {
            r["code"]: r["id"]
            for r in conn.execute(text("SELECT id, code FROM public.roles")).mappings().all()
        }
        depts = {
            d["code"]: d["id"]
            for d in conn.execute(text("SELECT id, code FROM public.departments")).mappings().all()
        }
        teams = {
            t["team_code"]: t["id"]
            for t in conn.execute(text("SELECT id, team_code FROM public.rescue_teams")).mappings().all()
        }
        existing_auth = {
            row["email"].lower(): row["id"]
            for row in conn.execute(text("SELECT id, email FROM auth.users WHERE email IS NOT NULL")).mappings().all()
        }

        for email, full_name, role_code, dept_code, team_code in DEV_ACCOUNTS:
            uid = existing_auth.get(email.lower())
            if uid is None:
                created = admin.auth.admin.create_user(
                    {
                        "email": email,
                        "password": password,
                        "email_confirm": True,
                        "user_metadata": {"full_name": full_name},
                    }
                )
                uid = created.user.id
            else:
                admin.auth.admin.update_user_by_id(
                    str(uid),
                    {
                        "password": password,
                        "email_confirm": True,
                        "user_metadata": {"full_name": full_name},
                    },
                )

            role_id = roles[role_code]
            dept_id = depts[dept_code] if dept_code else None
            conn.execute(
                text(
                    """
                    INSERT INTO public.profiles (id, email, full_name, role_id, department_id, is_active)
                    VALUES (:uid, :email, :fn, :rid, :did, TRUE)
                    ON CONFLICT (id) DO UPDATE
                    SET email = EXCLUDED.email,
                        full_name = EXCLUDED.full_name,
                        role_id = EXCLUDED.role_id,
                        department_id = EXCLUDED.department_id,
                        is_active = TRUE
                    """
                ),
                {"uid": uid, "email": email, "fn": full_name, "rid": role_id, "did": dept_id},
            )

            if team_code and dept_id:
                team_id = teams[team_code]
                conn.execute(
                    text(
                        """
                        INSERT INTO public.rescue_personnel (
                            profile_id, department_id, team_id, badge_number, rank_title, duty_status
                        )
                        VALUES (:uid, :did, :tid, :badge, 'Field Responder', 'standby')
                        ON CONFLICT (profile_id) DO UPDATE
                        SET department_id = EXCLUDED.department_id,
                            team_id = EXCLUDED.team_id,
                            duty_status = 'standby'
                        """
                    ),
                    {
                        "uid": uid,
                        "did": dept_id,
                        "tid": team_id,
                        "badge": f"SIM-{team_code}-{str(uuid4())[:4].upper()}",
                    },
                )

    print(f"Provisioned/updated {len(DEV_ACCOUNTS)} Supabase development accounts cleanly.")
    if os.environ.get("VERIFY_SIGNIN") == "1":
        if not settings.supabase_url or not settings.effective_supabase_client_key:
            raise RuntimeError(
                "SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY/SUPABASE_ANON_KEY must be set for VERIFY_SIGNIN."
            )
        backend_url = os.environ.get("VERIFY_BACKEND_URL", "").rstrip("/")
        import httpx

        for email, _, expected_role, expected_dept, expected_team in DEV_ACCOUNTS:
            c = create_client(settings.supabase_url, settings.effective_supabase_client_key)
            resp = c.auth.sign_in_with_password({"email": email, "password": password})
            assert resp.session and resp.session.access_token
            backend_summary = ""
            if backend_url:
                me_resp = httpx.get(
                    f"{backend_url}/api/v1/auth/me",
                    headers={"Authorization": f"Bearer {resp.session.access_token}"},
                    timeout=10.0,
                )
                assert me_resp.status_code == 200, (
                    f"/auth/me failed for {email}: {me_resp.status_code} {me_resp.text}"
                )
                me = me_resp.json()
                assert me["role"]["code"] == expected_role, f"Role mismatch for {email}: {me}"
                actual_dept = (me.get("profile", {}).get("department") or {}).get("code")
                assert actual_dept == expected_dept, f"Dept mismatch for {email}: {actual_dept}"
                actual_team = (me.get("assigned_rescue_team") or {}).get("team_code")
                assert actual_team == expected_team, f"Team mismatch for {email}: {actual_team}"
                backend_summary = " -> /auth/me OK"
            print(
                f"  Verified Supabase login: {email} "
                f"({expected_role} / {expected_dept or 'global'}{f' / {expected_team}' if expected_team else ''})"
                f"{backend_summary}"
            )
        if backend_url:
            guest_resp = httpx.post(f"{backend_url}/api/v1/auth/guest-session", timeout=10.0)
            assert guest_resp.status_code == 200, (
                f"/auth/guest-session failed: {guest_resp.status_code} {guest_resp.text}"
            )
            guest_data = guest_resp.json()
            assert guest_data.get("access_token") and guest_data.get("scope") == "guest"
            print("  Verified backend guest session: POST /api/v1/auth/guest-session -> 200 OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
