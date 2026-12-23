"""Service layer for Dynamic Departments, Own-Department Employees, and CP-SAT-linked Rescue Teams."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from app.auth.types import AuthenticatedPrincipal
from app.core.config import Settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    ValidationFailedError,
)
from app.db.session import get_engine
from app.schemas.common import DutyStatus, GeoPoint, HazardType, RoleScope, TeamStatus
from app.schemas.org_management import (
    DepartmentAdminAssignInput,
    DepartmentAdminBrief,
    DepartmentAdminDetailResponse,
    DepartmentCreateRequest,
    DepartmentUpdateRequest,
    EmployeeCreateRequest,
    EmployeeRecordResponse,
    EmployeeUpdateRequest,
    RescueTeamCreateRequest,
    RescueTeamManagementResponse,
    RescueTeamMemberBrief,
    RescueTeamUpdateRequest,
)
from app.services.allocation_service import AllocationOptimizationService

logger = logging.getLogger("pravah.org_management")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _point_or_none(lat: float | None, lon: float | None) -> GeoPoint | None:
    if lat is None or lon is None:
        return None
    return GeoPoint(latitude=float(lat), longitude=float(lon))


class OrgManagementService:
    """Secure transactional administration for departments, employees, and rescue teams."""

    def __init__(self, settings: Settings, *, engine: Engine | None = None) -> None:
        self._settings = settings
        self._engine = engine
        self._alloc = AllocationOptimizationService(settings, engine=engine)

    def _require_engine(self) -> Engine:
        eng = self._engine or get_engine(self._settings)
        if eng is None:
            raise ServiceUnavailableError("Database connectivity is not configured.")
        return eng

    # -------------------------------------------------------------------------
    # Supabase Auth Admin User Provisioning (Server-Only Service Role Key)
    # -------------------------------------------------------------------------

    def _provision_or_resolve_supabase_user(
        self,
        *,
        email: str,
        full_name: str,
        password: str | None,
        role_code: str,
    ) -> UUID:
        base_url = self._settings.supabase_url
        secret_key = self._settings.effective_supabase_secret_key
        if not base_url or not secret_key:
            raise ServiceUnavailableError(
                "Supabase Auth Admin credentials (SUPABASE_URL & service role key) are not configured."
            )
        headers = {
            "apikey": secret_key,
            "Authorization": f"Bearer {secret_key}",
            "Content-Type": "application/json",
        }
        normalized_email = email.strip().lower()
        last_error_detail: str | None = None
        try:
            with httpx.Client(timeout=15.0) as client:
                if password:
                    resp = client.post(
                        f"{base_url}/auth/v1/admin/users",
                        headers=headers,
                        json={
                            "email": normalized_email,
                            "password": password,
                            "email_confirm": True,
                            "user_metadata": {"full_name": full_name, "role_code": role_code},
                        },
                    )
                    if resp.status_code in (200, 201):
                        uid = resp.json().get("id")
                        if uid:
                            return UUID(str(uid))
                    try:
                        err_body = resp.json()
                        last_error_detail = (
                            err_body.get("msg")
                            or err_body.get("message")
                            or err_body.get("error_description")
                            or err_body.get("error")
                        )
                    except Exception:
                        last_error_detail = resp.text[:200] if resp.text else None

                # If user already exists or password wasn't passed (existing account lookup across pages)
                for page_num in range(1, 6):
                    list_resp = client.get(
                        f"{base_url}/auth/v1/admin/users",
                        headers=headers,
                        params={"page": page_num, "per_page": 200},
                    )
                    if list_resp.status_code != 200:
                        break
                    users = list_resp.json().get("users", [])
                    for u in users:
                        if str(u.get("email", "")).lower() == normalized_email:
                            uid = str(u["id"])
                            if password:
                                client.put(
                                    f"{base_url}/auth/v1/admin/users/{uid}",
                                    headers=headers,
                                    json={
                                        "password": password,
                                        "email_confirm": True,
                                        "user_metadata": {"full_name": full_name, "role_code": role_code},
                                    },
                                )
                            return UUID(uid)
                    if len(users) < 200:
                        break
                if password:
                    detail_suffix = f" ({last_error_detail})" if last_error_detail else ""
                    raise ValidationFailedError(
                        f"Unable to provision Supabase Auth user for {normalized_email}{detail_suffix}."
                    )
                raise NotFoundError(
                    f"No existing Supabase Auth user found for '{normalized_email}'. Provide a password (min 8 chars) to create a new login."
                )
        except httpx.HTTPError as exc:
            raise ServiceUnavailableError(f"Supabase Auth Admin API error: {exc}") from exc

    def _update_supabase_user_state(
        self,
        *,
        user_id: UUID,
        is_active: bool | None = None,
        password: str | None = None,
    ) -> None:
        base_url = self._settings.supabase_url
        secret_key = self._settings.effective_supabase_secret_key
        if not base_url or not secret_key:
            return
        payload: dict[str, Any] = {}
        if password:
            payload["password"] = password
        if is_active is not None:
            payload["ban_duration"] = "none" if is_active else "876000h"
        if not payload:
            return
        headers = {
            "apikey": secret_key,
            "Authorization": f"Bearer {secret_key}",
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(timeout=10.0) as client:
                client.put(f"{base_url}/auth/v1/admin/users/{user_id}", headers=headers, json=payload)
        except httpx.HTTPError:
            logger.warning("Failed updating remote Supabase user %s state; DB active flag enforced cleanly.", user_id)

    def _ensure_department_admin(
        self,
        conn: Connection,
        *,
        department_id: UUID,
        admin_input: DepartmentAdminAssignInput,
    ) -> UUID:
        norm_email = str(admin_input.email).strip().lower()
        existing_prof = conn.execute(
            text(
                """
                SELECT p.id, r.scope::text AS scope
                FROM public.profiles p
                JOIN public.roles r ON r.id = p.role_id
                WHERE LOWER(p.email) = :em
                """
            ),
            {"em": norm_email},
        ).mappings().first()
        if existing_prof is not None and existing_prof["scope"] in ("system", "developer"):
            raise ConflictError(
                f"Account '{norm_email}' holds a system/developer scope and cannot be reassigned as a department admin."
            )

        uid = self._provision_or_resolve_supabase_user(
            email=norm_email,
            full_name=admin_input.full_name.strip(),
            password=admin_input.password,
            role_code="department_admin",
        )
        conn.execute(
            text(
                """
                INSERT INTO public.profiles (id, role_id, department_id, full_name, email, phone, is_active)
                SELECT :uid, r.id, :did, :fn, :em, :ph, TRUE
                FROM public.roles r
                WHERE r.code = 'department_admin'
                ON CONFLICT (id) DO UPDATE
                  SET role_id = EXCLUDED.role_id,
                      department_id = EXCLUDED.department_id,
                      full_name = EXCLUDED.full_name,
                      email = EXCLUDED.email,
                      phone = COALESCE(EXCLUDED.phone, public.profiles.phone),
                      is_active = TRUE
                """
            ),
            {
                "uid": uid,
                "did": department_id,
                "fn": admin_input.full_name.strip(),
                "em": norm_email,
                "ph": admin_input.phone,
            },
        )
        return uid

    # -------------------------------------------------------------------------
    # 1. Dynamic Department Administration (Developer Portal & System Admin)
    # -------------------------------------------------------------------------

    def list_departments_admin(self) -> list[DepartmentAdminDetailResponse]:
        engine = self._require_engine()
        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    """
                    SELECT d.id, d.code, d.name, d.short_name, d.category::text AS category,
                           d.description, d.contact_phone, d.contact_email, d.headquarters_address,
                           ST_Y(d.headquarters_location::geometry) AS hq_lat,
                           ST_X(d.headquarters_location::geometry) AS hq_lon,
                           d.is_active, d.is_emergency_response_eligible,
                           d.assigned_hazard_categories::text[] AS hazard_cats,
                           d.created_at, d.updated_at,
                           (SELECT COUNT(*) FROM public.profiles p WHERE p.department_id = d.id AND p.is_active = TRUE) AS emp_count,
                           (SELECT COUNT(*) FROM public.rescue_teams rt WHERE rt.department_id = d.id AND rt.is_active = TRUE) AS team_count
                    FROM public.departments d
                    ORDER BY d.is_active DESC, d.code ASC
                    """
                )
            ).mappings().all()

            admins_rows = conn.execute(
                text(
                    """
                    SELECT p.id, p.department_id, p.full_name, p.email, p.is_active
                    FROM public.profiles p
                    JOIN public.roles r ON r.id = p.role_id
                    WHERE p.department_id IS NOT NULL AND r.code = 'department_admin'
                    ORDER BY p.full_name ASC
                    """
                )
            ).mappings().all()
            admins_by_dept: dict[UUID, list[DepartmentAdminBrief]] = {}
            for a in admins_rows:
                admins_by_dept.setdefault(a["department_id"], []).append(
                    DepartmentAdminBrief(
                        profile_id=a["id"],
                        full_name=a["full_name"],
                        email=a["email"],
                        is_active=a["is_active"],
                    )
                )

            return [
                DepartmentAdminDetailResponse(
                    id=r["id"],
                    code=r["code"],
                    name=r["name"],
                    short_name=r["short_name"],
                    category=r["category"],
                    description=r["description"],
                    contact_phone=r["contact_phone"],
                    contact_email=r["contact_email"],
                    headquarters_address=r["headquarters_address"],
                    headquarters_location=_point_or_none(r["hq_lat"], r["hq_lon"]),
                    is_active=r["is_active"],
                    is_emergency_response_eligible=r["is_emergency_response_eligible"],
                    assigned_hazard_categories=[HazardType(c) for c in (r["hazard_cats"] or [])],
                    admin_emails=[ad.email for ad in admins_by_dept.get(r["id"], []) if ad.email and ad.is_active],
                    admins=admins_by_dept.get(r["id"], []),
                    employee_count=int(r["emp_count"]),
                    active_team_count=int(r["team_count"]),
                    created_at=r["created_at"],
                    updated_at=r["updated_at"],
                )
                for r in rows
            ]

    def create_department(
        self,
        *,
        principal: AuthenticatedPrincipal,
        payload: DepartmentCreateRequest,
    ) -> DepartmentAdminDetailResponse:
        engine = self._require_engine()
        with engine.begin() as conn:
            exists = conn.execute(
                text("SELECT id FROM public.departments WHERE code = :code"),
                {"code": payload.code.strip().lower()},
            ).first()
            if exists is not None:
                raise ConflictError(f"Department code '{payload.code}' already exists.")

            lat = payload.headquarters_location.latitude if payload.headquarters_location else 17.7215
            lon = payload.headquarters_location.longitude if payload.headquarters_location else 83.2850
            cat_strs = [c.value for c in payload.assigned_hazard_categories]
            dept_id = conn.execute(
                text(
                    """
                    INSERT INTO public.departments (
                        code, name, short_name, category, description,
                        contact_phone, contact_email, headquarters_address,
                        headquarters_location, is_active,
                        assigned_hazard_categories, is_emergency_response_eligible
                    )
                    VALUES (
                        :code, :name, :sname, CAST(:cat AS public.department_category), :desc,
                        :phone, :email, :addr,
                        ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                        :active,
                        CAST(:hcats AS public.hazard_type[]),
                        :eligible
                    )
                    RETURNING id
                    """
                ),
                {
                    "code": payload.code.strip().lower(),
                    "name": payload.name.strip(),
                    "sname": payload.short_name.strip(),
                    "cat": payload.category.value,
                    "desc": payload.description,
                    "phone": payload.contact_phone,
                    "email": str(payload.contact_email) if payload.contact_email else None,
                    "addr": payload.headquarters_address,
                    "lon": lon,
                    "lat": lat,
                    "active": payload.is_active,
                    "hcats": cat_strs,
                    "eligible": payload.is_emergency_response_eligible,
                },
            ).scalar_one()

            admin_uid: UUID | None = None
            if payload.admin_user is not None:
                admin_uid = self._ensure_department_admin(conn, department_id=dept_id, admin_input=payload.admin_user)

            # Seed default department internal coordination channel seamlessly
            dept_ch_id = conn.execute(
                text(
                    """
                    INSERT INTO public.communication_channels (channel_code, name, channel_type)
                    VALUES (:ccode, :cname, CAST('department_internal' AS public.channel_type))
                    ON CONFLICT (channel_code) DO UPDATE SET name = EXCLUDED.name
                    RETURNING id
                    """
                ),
                {"ccode": f"dept-{payload.code.strip().lower()}", "cname": f"{payload.short_name.strip()} Command Room"},
            ).scalar_one()

            if admin_uid is not None:
                conn.execute(
                    text(
                        """
                        INSERT INTO public.channel_memberships (channel_id, profile_id, department_id, member_role)
                        VALUES (:cid, :pid, :did, CAST('member' AS public.channel_member_role))
                        ON CONFLICT (channel_id, profile_id) DO NOTHING
                        """
                    ),
                    {"cid": dept_ch_id, "pid": admin_uid, "did": dept_id},
                )
                interdept_id = conn.execute(
                    text("SELECT id FROM public.communication_channels WHERE channel_code = 'PRAVAH-INTERDEPT-OPS'")
                ).scalar_one_or_none()
                if interdept_id is not None:
                    conn.execute(
                        text(
                            """
                            INSERT INTO public.channel_memberships (channel_id, profile_id, department_id, member_role)
                            VALUES (:cid, :pid, :did, CAST('member' AS public.channel_member_role))
                            ON CONFLICT (channel_id, profile_id) DO NOTHING
                            """
                        ),
                        {"cid": interdept_id, "pid": admin_uid, "did": dept_id},
                    )

        all_items = self.list_departments_admin()
        return next(d for d in all_items if d.id == dept_id)

    def update_department(
        self,
        *,
        department_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: DepartmentUpdateRequest,
    ) -> DepartmentAdminDetailResponse:
        engine = self._require_engine()
        with engine.begin() as conn:
            existing = conn.execute(
                text("SELECT id, code, is_active FROM public.departments WHERE id = :did FOR UPDATE"),
                {"did": department_id},
            ).mappings().first()
            if existing is None:
                raise NotFoundError("Department not found.")

            updates: list[str] = ["updated_at = TIMEZONE('UTC', NOW())"]
            params: dict[str, Any] = {"did": department_id}

            if payload.name is not None:
                updates.append("name = :name")
                params["name"] = payload.name.strip()
            if payload.short_name is not None:
                updates.append("short_name = :sname")
                params["sname"] = payload.short_name.strip()
            if payload.category is not None:
                updates.append("category = CAST(:cat AS public.department_category)")
                params["cat"] = payload.category.value
            if payload.description is not None:
                updates.append("description = :desc")
                params["desc"] = payload.description
            if payload.contact_phone is not None:
                updates.append("contact_phone = :phone")
                params["phone"] = payload.contact_phone
            if payload.contact_email is not None:
                updates.append("contact_email = :email")
                params["email"] = str(payload.contact_email)
            if payload.headquarters_address is not None:
                updates.append("headquarters_address = :addr")
                params["addr"] = payload.headquarters_address
            if payload.headquarters_location is not None:
                updates.append("headquarters_location = ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography")
                params["lon"] = payload.headquarters_location.longitude
                params["lat"] = payload.headquarters_location.latitude
            if payload.assigned_hazard_categories is not None:
                updates.append("assigned_hazard_categories = CAST(:hcats AS public.hazard_type[])")
                params["hcats"] = [c.value for c in payload.assigned_hazard_categories]
            if payload.is_emergency_response_eligible is not None:
                updates.append("is_emergency_response_eligible = :eligible")
                params["eligible"] = payload.is_emergency_response_eligible
            if payload.is_active is not None:
                if not payload.is_active:
                    # Preserve active operational missions cleanly
                    active_m = conn.execute(
                        text(
                            """
                            SELECT COUNT(*) FROM public.rescue_missions
                            WHERE department_id = :did
                              AND mission_status IN ('assigned', 'acknowledged', 'en_route', 'on_scene', 'in_progress')
                            """
                        ),
                        {"did": department_id},
                    ).scalar_one()
                    if int(active_m) > 0:
                        raise ConflictError(
                            f"Cannot deactivate department '{existing['code']}' while {active_m} active rescue missions are underway."
                        )
                updates.append("is_active = :active")
                params["active"] = payload.is_active

            conn.execute(
                text(f"UPDATE public.departments SET {', '.join(updates)} WHERE id = :did"),
                params,
            )

            if payload.admin_user is not None:
                self._ensure_department_admin(conn, department_id=department_id, admin_input=payload.admin_user)

        all_items = self.list_departments_admin()
        return next(d for d in all_items if d.id == department_id)

    # -------------------------------------------------------------------------
    # 2. Employee Management (Departmental Portal — Own Department Admin Only)
    # -------------------------------------------------------------------------

    def _resolve_target_department(self, principal: AuthenticatedPrincipal, department_id: UUID | None) -> UUID:
        if principal.role_code == "system_admin":
            if department_id is None:
                raise ValidationFailedError("department_id is required when system_admin operates cross-departmentally.")
            return department_id
        if principal.role_code != "department_admin" or principal.department_id is None:
            raise ForbiddenError("Only an authorized department_admin may manage departmental employees.")
        if department_id is not None and department_id != principal.department_id:
            raise ForbiddenError("Administrators may manage employees exclusively within their own department.")
        return principal.department_id

    def list_employees(
        self,
        *,
        principal: AuthenticatedPrincipal,
        department_id: UUID | None = None,
    ) -> list[EmployeeRecordResponse]:
        engine = self._require_engine()
        if principal.role_code != "system_admin":
            if department_id is not None and department_id != principal.department_id:
                raise ForbiddenError("Departments may only view employees belonging to their own department.")
        target_dept_id = (
            department_id
            if principal.role_code == "system_admin"
            else principal.department_id
        )
        if target_dept_id is None and principal.role_code != "system_admin":
            raise ForbiddenError("Department membership is required.")

        with engine.connect() as conn:
            where = ["p.department_id IS NOT NULL", "r.scope IN ('department', 'rescue')"]
            params: dict[str, Any] = {}
            if target_dept_id is not None:
                where.append("p.department_id = :did")
                params["did"] = target_dept_id

            rows = conn.execute(
                text(
                    f"""
                    SELECT p.id AS profile_id, p.department_id, p.full_name, p.email, p.phone,
                           p.is_active AS profile_active, p.created_at,
                           r.code AS role_code, r.name AS role_name,
                           d.code AS dept_code, d.name AS dept_name,
                           rp.id AS personnel_id, rp.team_id, rp.badge_number,
                           rp.rank_title, rp.specializations,
                           rp.duty_status::text AS duty_status,
                           rp.is_team_lead, rp.is_active AS rp_active,
                           rt.team_code, rt.name AS team_name
                    FROM public.profiles p
                    JOIN public.roles r ON r.id = p.role_id
                    JOIN public.departments d ON d.id = p.department_id
                    LEFT JOIN public.rescue_personnel rp ON rp.profile_id = p.id
                    LEFT JOIN public.rescue_teams rt ON rt.id = rp.team_id AND rt.is_active = TRUE
                    WHERE {' AND '.join(where)}
                    ORDER BY p.is_active DESC, p.full_name ASC
                    """
                ),
                params,
            ).mappings().all()

            return [
                EmployeeRecordResponse(
                    profile_id=r["profile_id"],
                    personnel_id=r["personnel_id"],
                    department_id=r["department_id"],
                    department_code=r["dept_code"],
                    department_name=r["dept_name"],
                    team_id=r["team_id"],
                    team_code=r["team_code"],
                    team_name=r["team_name"],
                    employee_code=r["badge_number"] or f"EMP-{str(r['profile_id'])[:6].upper()}",
                    full_name=r["full_name"],
                    email=r["email"],
                    phone=r["phone"],
                    designation=r["rank_title"],
                    role_code=r["role_code"],
                    role_name=r["role_name"],
                    capabilities=list(r["specializations"] or []),
                    availability_status=DutyStatus(r["duty_status"] or "standby"),
                    is_team_lead=bool(r["is_team_lead"]),
                    is_active=bool(r["profile_active"]) and (True if r["rp_active"] is None else bool(r["rp_active"])),
                    created_at=r["created_at"],
                )
                for r in rows
            ]

    def create_employee(
        self,
        *,
        principal: AuthenticatedPrincipal,
        payload: EmployeeCreateRequest,
        department_id: UUID | None = None,
    ) -> EmployeeRecordResponse:
        target_dept_id = self._resolve_target_department(principal, department_id)
        engine = self._require_engine()
        norm_email = str(payload.email).strip().lower()
        with engine.connect() as conn:
            existing_prof = conn.execute(
                text(
                    """
                    SELECT p.id, p.department_id, r.scope::text AS scope, p.is_active
                    FROM public.profiles p
                    JOIN public.roles r ON r.id = p.role_id
                    WHERE LOWER(p.email) = :em
                    """
                ),
                {"em": norm_email},
            ).mappings().first()
            if existing_prof is not None:
                if existing_prof["scope"] not in ("department", "rescue") or (
                    existing_prof["department_id"] is not None and existing_prof["department_id"] != target_dept_id
                ):
                    raise ConflictError(
                        f"Email '{norm_email}' already belongs to another department or portal workspace."
                    )
                if existing_prof["is_active"]:
                    raise ConflictError(
                        f"Employee '{norm_email}' is already registered in this department. Use Edit to modify details or reset password."
                    )

        uid = self._provision_or_resolve_supabase_user(
            email=norm_email,
            full_name=payload.full_name.strip(),
            password=payload.password,
            role_code=payload.role_code,
        )
        badge = payload.employee_code.strip().upper()
        caps = [c.strip() for c in payload.capabilities if c.strip()]

        with engine.begin() as conn:
            dup_badge = conn.execute(
                text(
                    "SELECT id FROM public.rescue_personnel WHERE department_id = :did AND badge_number = :b AND profile_id != :uid"
                ),
                {"did": target_dept_id, "b": badge, "uid": uid},
            ).first()
            if dup_badge is not None:
                raise ConflictError(f"Employee ID '{badge}' is already assigned inside this department.")

            conn.execute(
                text(
                    """
                    INSERT INTO public.profiles (id, role_id, department_id, full_name, email, phone, is_active)
                    SELECT :uid, r.id, :did, :fn, :em, :ph, TRUE
                    FROM public.roles r
                    WHERE r.code = :rcode
                    ON CONFLICT (id) DO UPDATE
                      SET role_id = EXCLUDED.role_id,
                          department_id = EXCLUDED.department_id,
                          full_name = EXCLUDED.full_name,
                          email = EXCLUDED.email,
                          phone = EXCLUDED.phone,
                          is_active = TRUE
                    """
                ),
                {
                    "uid": uid,
                    "did": target_dept_id,
                    "fn": payload.full_name.strip(),
                    "em": str(payload.email).strip().lower(),
                    "ph": payload.phone,
                    "rcode": payload.role_code,
                },
            )

            conn.execute(
                text(
                    """
                    INSERT INTO public.rescue_personnel (
                        profile_id, department_id, badge_number, rank_title,
                        specializations, duty_status, is_active
                    )
                    VALUES (
                        :uid, :did, :badge, :desig,
                        CAST(:caps AS text[]), CAST(:dstat AS public.duty_status), TRUE
                    )
                    ON CONFLICT (profile_id) DO UPDATE
                      SET department_id = EXCLUDED.department_id,
                          badge_number = EXCLUDED.badge_number,
                          rank_title = EXCLUDED.rank_title,
                          specializations = EXCLUDED.specializations,
                          duty_status = EXCLUDED.duty_status,
                          is_active = TRUE
                    """
                ),
                {
                    "uid": uid,
                    "did": target_dept_id,
                    "badge": badge,
                    "desig": payload.designation,
                    "caps": caps,
                    "dstat": payload.availability_status.value,
                },
            )

        return next(e for e in self.list_employees(principal=principal, department_id=target_dept_id) if e.profile_id == uid)

    def update_employee(
        self,
        *,
        profile_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: EmployeeUpdateRequest,
        background_tasks: Any = None,
    ) -> EmployeeRecordResponse:
        engine = self._require_engine()
        affected_team_id: UUID | None = None
        target_dept_id: UUID

        with engine.begin() as conn:
            row = conn.execute(
                text(
                    """
                    SELECT p.id, p.department_id, rp.team_id, rp.badge_number
                    FROM public.profiles p
                    LEFT JOIN public.rescue_personnel rp ON rp.profile_id = p.id
                    WHERE p.id = :pid
                    FOR UPDATE OF p
                    """
                ),
                {"pid": profile_id},
            ).mappings().first()
            if row is None or row["department_id"] is None:
                raise NotFoundError("Department employee not found.")
            target_dept_id = self._resolve_target_department(principal, row["department_id"])
            affected_team_id = row["team_id"]

            if payload.is_active is False and affected_team_id is not None:
                # Prevent breaking currently active deployed missions, otherwise detach cleanly on deactivation
                deployed = conn.execute(
                    text(
                        """
                        SELECT COUNT(*) FROM public.rescue_missions
                        WHERE rescue_team_id = :tid
                          AND mission_status IN ('assigned', 'acknowledged', 'en_route', 'on_scene', 'in_progress')
                        """
                    ),
                    {"tid": affected_team_id},
                ).scalar_one()
                if int(deployed) > 0:
                    raise ConflictError("Cannot deactivate employee while their assigned rescue team has an active mission.")

            p_updates = ["updated_at = TIMEZONE('UTC', NOW())"]
            p_params: dict[str, Any] = {"pid": profile_id}
            if payload.full_name is not None:
                p_updates.append("full_name = :fn")
                p_params["fn"] = payload.full_name.strip()
            if payload.phone is not None:
                p_updates.append("phone = :ph")
                p_params["ph"] = payload.phone
            if payload.is_active is not None:
                p_updates.append("is_active = :act")
                p_params["act"] = payload.is_active
            if payload.role_code is not None:
                rid = conn.execute(
                    text("SELECT id FROM public.roles WHERE code = :rc"),
                    {"rc": payload.role_code},
                ).scalar_one()
                p_updates.append("role_id = :rid")
                p_params["rid"] = rid
            conn.execute(text(f"UPDATE public.profiles SET {', '.join(p_updates)} WHERE id = :pid"), p_params)

            # Upsert / update rescue_personnel fields cleanly
            rp_exists = conn.execute(
                text("SELECT id FROM public.rescue_personnel WHERE profile_id = :pid"),
                {"pid": profile_id},
            ).first()
            if rp_exists is None:
                conn.execute(
                    text(
                        """
                        INSERT INTO public.rescue_personnel (profile_id, department_id, badge_number, rank_title, specializations, duty_status, is_active)
                        VALUES (:pid, :did, :badge, :desig, CAST(:caps AS text[]), CAST(:dstat AS public.duty_status), :act)
                        """
                    ),
                    {
                        "pid": profile_id,
                        "did": target_dept_id,
                        "badge": (payload.employee_code or f"EMP-{str(profile_id)[:6].upper()}").strip().upper(),
                        "desig": payload.designation,
                        "caps": [c.strip() for c in (payload.capabilities or []) if c.strip()],
                        "dstat": (payload.availability_status or DutyStatus.STANDBY).value,
                        "act": True if payload.is_active is None else payload.is_active,
                    },
                )
            else:
                rp_updates = ["updated_at = TIMEZONE('UTC', NOW())"]
                rp_params: dict[str, Any] = {"pid": profile_id}
                if payload.employee_code is not None:
                    rp_updates.append("badge_number = :badge")
                    rp_params["badge"] = payload.employee_code.strip().upper()
                if payload.designation is not None:
                    rp_updates.append("rank_title = :desig")
                    rp_params["desig"] = payload.designation
                if payload.capabilities is not None:
                    rp_updates.append("specializations = CAST(:caps AS text[])")
                    rp_params["caps"] = [c.strip() for c in payload.capabilities if c.strip()]
                if payload.availability_status is not None:
                    rp_updates.append("duty_status = CAST(:dstat AS public.duty_status)")
                    rp_params["dstat"] = payload.availability_status.value
                if payload.is_active is not None:
                    rp_updates.append("is_active = :act")
                    rp_params["act"] = payload.is_active
                    if not payload.is_active:
                        rp_updates.append("team_id = NULL")
                        rp_updates.append("is_team_lead = FALSE")
                conn.execute(text(f"UPDATE public.rescue_personnel SET {', '.join(rp_updates)} WHERE profile_id = :pid"), rp_params)

            if affected_team_id is not None:
                self._sync_team_resource_tx(conn, team_id=affected_team_id)

        if payload.is_active is not None or payload.reset_password is not None:
            self._update_supabase_user_state(
                user_id=profile_id,
                is_active=payload.is_active,
                password=payload.reset_password,
            )

        if affected_team_id is not None:
            self._dispatch_reoptimization(
                trigger_event=f"employee_availability_changed:{profile_id}",
                principal=principal,
                background_tasks=background_tasks,
            )

        return next(e for e in self.list_employees(principal=principal, department_id=target_dept_id) if e.profile_id == profile_id)

    def _dispatch_reoptimization(
        self,
        *,
        trigger_event: str,
        principal: AuthenticatedPrincipal,
        background_tasks: Any = None,
    ) -> None:
        if background_tasks is not None and hasattr(background_tasks, "add_task"):
            background_tasks.add_task(
                self._alloc.try_coalesced_reoptimization,
                trigger_event=trigger_event,
                principal=principal,
                include_simulated=True,
            )
            return
        self._alloc.try_coalesced_reoptimization(
            trigger_event=trigger_event,
            principal=principal,
            include_simulated=True,
        )

    # -------------------------------------------------------------------------
    # 3. Rescue Team Management & CP-SAT Capacity Synchronization
    # -------------------------------------------------------------------------

    def _sync_team_resource_tx(self, conn: Connection, *, team_id: UUID) -> UUID:
        """Keep linked public.resources & resource_capabilities synchronized with rescue team availability and actual headcount."""
        team = conn.execute(
            text(
                """
                SELECT rt.id, rt.department_id, rt.team_code, rt.name, rt.status::text AS status,
                       rt.capacity, rt.capabilities, rt.is_active,
                       ST_Y(COALESCE(rt.current_location, rt.base_location, d.headquarters_location)::geometry) AS lat,
                       ST_X(COALESCE(rt.current_location, rt.base_location, d.headquarters_location)::geometry) AS lon,
                       d.short_name AS dept_short
                FROM public.rescue_teams rt
                JOIN public.departments d ON d.id = rt.department_id
                WHERE rt.id = :tid
                FOR UPDATE OF rt
                """
            ),
            {"tid": team_id},
        ).mappings().first()
        assert team is not None

        avail_members = int(
            conn.execute(
                text(
                    """
                    SELECT COUNT(*) FROM public.rescue_personnel rp
                    JOIN public.profiles p ON p.id = rp.profile_id
                    WHERE rp.team_id = :tid
                      AND rp.is_active = TRUE
                      AND p.is_active = TRUE
                      AND rp.duty_status IN ('standby', 'available')
                    """
                ),
                {"tid": team_id},
            ).scalar_one()
        )
        effective_personnel = min(int(team["capacity"]), avail_members) if team["is_active"] else 0

        res_row = conn.execute(
            text("SELECT id, status::text AS status FROM public.resources WHERE rescue_team_id = :tid FOR UPDATE"),
            {"tid": team_id},
        ).mappings().first()

        # Derive mapped CP-SAT resource status and indivisible team unit availability
        lat = float(team["lat"] or 17.7215)
        lon = float(team["lon"] or 83.2850)
        if not team["is_active"] or team["status"] in ("off_duty", "unavailable"):
            res_status = "offline"
            avail_units = 0
        elif team["status"] == "deployed":
            res_status = "deployed"
            avail_units = 0
        elif effective_personnel <= 0:
            res_status = "offline"
            avail_units = 0
        else:
            res_status = "available"
            avail_units = 1

        if res_row is None:
            rcode = f"TEAM-{team['dept_short'][:3].upper()}-{team['team_code'].strip().upper()}"
            # Ensure code uniqueness gracefully
            dup = conn.execute(text("SELECT id FROM public.resources WHERE resource_code = :rc"), {"rc": rcode}).first()
            if dup is not None:
                rcode = f"TEAM-{str(team_id)[:4].upper()}-{team['team_code'].strip().upper()}"
            res_id = conn.execute(
                text(
                    """
                    INSERT INTO public.resources (
                        owner_department_id, rescue_team_id, resource_code, name, resource_type,
                        status, total_quantity, available_quantity, unit_label,
                        home_station_name, home_location, current_location,
                        operational_eligible, is_simulated, metadata
                    )
                    VALUES (
                        :did, :tid, :rc, :rname, 'rescue_team',
                        CAST(:rstat AS public.resource_status), 1, :aqty, 'team',
                        :rname, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                        ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                        TRUE, FALSE, CAST(:meta AS jsonb)
                    )
                    RETURNING id
                    """
                ),
                {
                    "did": team["department_id"],
                    "tid": team_id,
                    "rc": rcode,
                    "rname": f"Rescue Team {team['name']} ({team['team_code']})",
                    "rstat": res_status,
                    "aqty": avail_units,
                    "lon": lon,
                    "lat": lat,
                    "meta": f'{{"team_capacity": {int(team["capacity"])}, "available_personnel": {avail_members}}}',
                },
            ).scalar_one()
        else:
            res_id = res_row["id"]
            # Preserve actively deployed commitment if team is currently dispatched on a mission
            if res_row["status"] == "deployed" and team["is_active"] and team["status"] == "deployed":
                res_status = "deployed"
                avail_units = 0
            conn.execute(
                text(
                    """
                    UPDATE public.resources
                    SET name = :rname,
                        status = CAST(:rstat AS public.resource_status),
                        available_quantity = :aqty,
                        operational_eligible = :elig,
                        current_location = ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                        version = version + 1,
                        updated_at = TIMEZONE('UTC', NOW())
                    WHERE id = :rid
                    """
                ),
                {
                    "rid": res_id,
                    "rname": f"Rescue Team {team['name']} ({team['team_code']})",
                    "rstat": res_status,
                    "aqty": avail_units,
                    "elig": bool(team["is_active"]) and effective_personnel > 0,
                    "lon": lon,
                    "lat": lat,
                },
            )

        # Sync resource_capabilities with exact available_personnel headcount for CP-SAT capacity_per_unit
        caps = [c.strip() for c in (team["capabilities"] or []) if c.strip()]
        conn.execute(text("DELETE FROM public.resource_capabilities WHERE resource_id = :rid"), {"rid": res_id})
        cap_qty = max(1, effective_personnel)
        for cap_code in caps:
            conn.execute(
                text(
                    """
                    INSERT INTO public.resource_capabilities (
                        resource_id, capability_code, capability_name,
                        proficiency_level, capacity_per_unit, capacity_unit
                    )
                    VALUES (:rid, :ccode, :cname, 5, :cqty, 'responders')
                    """
                ),
                {
                    "rid": res_id,
                    "ccode": cap_code,
                    "cname": cap_code.replace("_", " ").title(),
                    "cqty": cap_qty,
                },
            )
        return res_id

    def _validate_and_assign_members_tx(
        self,
        conn: Connection,
        *,
        department_id: UUID,
        team_id: UUID,
        capacity: int,
        member_profile_ids: list[UUID],
        leader_profile_id: UUID | None,
    ) -> None:
        unique_members = list(dict.fromkeys(member_profile_ids))
        if len(unique_members) > capacity:
            raise ValidationFailedError(
                f"Selected {len(unique_members)} members exceeds configured team size ({capacity})."
            )
        if leader_profile_id is not None and leader_profile_id not in unique_members:
            unique_members.append(leader_profile_id)
            if len(unique_members) > capacity:
                raise ValidationFailedError("Adding team leader exceeds configured team size.")

        if unique_members:
            emp_rows = conn.execute(
                text(
                    """
                    SELECT p.id AS profile_id, p.full_name, p.department_id, p.is_active AS p_active,
                           rp.id AS rp_id, rp.team_id, rp.duty_status::text AS duty_status, rp.is_active AS rp_active,
                           rt.team_code AS current_team_code, rt.is_active AS current_team_active
                    FROM public.profiles p
                    LEFT JOIN public.rescue_personnel rp ON rp.profile_id = p.id
                    LEFT JOIN public.rescue_teams rt ON rt.id = rp.team_id
                    WHERE p.id = ANY(:pids)
                    FOR UPDATE OF p
                    """
                ),
                {"pids": unique_members},
            ).mappings().all()
            found_ids = {r["profile_id"] for r in emp_rows}
            if len(found_ids) != len(unique_members):
                raise NotFoundError("One or more selected employees were not found.")

            for er in emp_rows:
                if er["department_id"] != department_id:
                    raise ForbiddenError(f"Employee '{er['full_name']}' belongs to another department.")
                if not er["p_active"] or (er["rp_active"] is False):
                    raise ConflictError(f"Employee '{er['full_name']}' is inactive and cannot be assigned.")
                if (er["duty_status"] or "standby") not in ("standby", "available"):
                    raise ConflictError(
                        f"Employee '{er['full_name']}' is currently '{er['duty_status']}' and unavailable for team selection."
                    )
                if er["team_id"] is not None and er["team_id"] != team_id and er["current_team_active"]:
                    raise ConflictError(
                        f"Duplicate personnel commitment prevented: '{er['full_name']}' is already assigned to active team '{er['current_team_code']}'."
                    )

        # Detach members removed from this team and attach the new set transactionally
        conn.execute(
            text(
                "UPDATE public.rescue_personnel SET team_id = NULL, is_team_lead = FALSE WHERE team_id = :tid"
            ),
            {"tid": team_id},
        )
        for pid in unique_members:
            is_lead = leader_profile_id == pid
            conn.execute(
                text(
                    """
                    INSERT INTO public.rescue_personnel (
                        profile_id, department_id, team_id, badge_number, duty_status, is_team_lead, is_active
                    )
                    VALUES (
                        :pid, :did, :tid, :badge, CAST('standby' AS public.duty_status), :is_lead, TRUE
                    )
                    ON CONFLICT (profile_id) DO UPDATE
                      SET team_id = EXCLUDED.team_id,
                          is_team_lead = EXCLUDED.is_team_lead,
                          is_active = TRUE,
                          updated_at = TIMEZONE('UTC', NOW())
                    """
                ),
                {
                    "pid": pid,
                    "did": department_id,
                    "tid": team_id,
                    "badge": f"EMP-{str(pid)[:6].upper()}",
                    "is_lead": is_lead,
                },
            )

    def list_rescue_teams(
        self,
        *,
        principal: AuthenticatedPrincipal,
        department_id: UUID | None = None,
    ) -> list[RescueTeamManagementResponse]:
        engine = self._require_engine()
        if principal.role_code != "system_admin" and department_id is not None and department_id != principal.department_id:
            raise ForbiddenError("Departments may only view rescue teams belonging to their own department.")
        target_dept_id = department_id if principal.role_code == "system_admin" else principal.department_id
        if target_dept_id is None and principal.role_code != "system_admin":
            raise ForbiddenError("Department membership is required.")

        with engine.connect() as conn:
            where = ["1=1"]
            params: dict[str, Any] = {}
            if target_dept_id is not None:
                where.append("rt.department_id = :did")
                params["did"] = target_dept_id

            teams = conn.execute(
                text(
                    f"""
                    SELECT rt.id, rt.department_id, rt.team_code, rt.name, rt.status::text AS status,
                           rt.capacity, rt.leader_profile_id, rt.capabilities, rt.is_active,
                           rt.created_at, rt.updated_at,
                           ST_Y(COALESCE(rt.base_location, rt.current_location)::geometry) AS base_lat,
                           ST_X(COALESCE(rt.base_location, rt.current_location)::geometry) AS base_lon,
                           d.code AS dept_code, d.name AS dept_name,
                           lp.full_name AS leader_name,
                           r.id AS res_id, r.resource_code AS res_code
                    FROM public.rescue_teams rt
                    JOIN public.departments d ON d.id = rt.department_id
                    LEFT JOIN public.profiles lp ON lp.id = rt.leader_profile_id
                    LEFT JOIN public.resources r ON r.rescue_team_id = rt.id
                    WHERE {' AND '.join(where)}
                    ORDER BY rt.is_active DESC, rt.team_code ASC
                    """
                ),
                params,
            ).mappings().all()

            team_ids = [t["id"] for t in teams]
            members_map: dict[UUID, list[RescueTeamMemberBrief]] = {}
            if team_ids:
                mrows = conn.execute(
                    text(
                        """
                        SELECT rp.id AS personnel_id, rp.profile_id, rp.team_id,
                               rp.badge_number, rp.rank_title, rp.duty_status::text AS duty_status,
                               rp.is_team_lead, rp.specializations,
                               p.full_name, p.is_active AS p_active
                        FROM public.rescue_personnel rp
                        JOIN public.profiles p ON p.id = rp.profile_id
                        WHERE rp.team_id = ANY(:tids) AND rp.is_active = TRUE AND p.is_active = TRUE
                        ORDER BY rp.is_team_lead DESC, p.full_name ASC
                        """
                    ),
                    {"tids": team_ids},
                ).mappings().all()
                for mr in mrows:
                    members_map.setdefault(mr["team_id"], []).append(
                        RescueTeamMemberBrief(
                            profile_id=mr["profile_id"],
                            personnel_id=mr["personnel_id"],
                            employee_code=mr["badge_number"],
                            full_name=mr["full_name"],
                            designation=mr["rank_title"],
                            availability_status=DutyStatus(mr["duty_status"]),
                            is_team_lead=bool(mr["is_team_lead"]),
                            capabilities=list(mr["specializations"] or []),
                        )
                    )

            out: list[RescueTeamManagementResponse] = []
            for t in teams:
                members = members_map.get(t["id"], [])
                avail_count = sum(
                    1 for m in members if m.availability_status in (DutyStatus.STANDBY, DutyStatus.AVAILABLE)
                )
                out.append(
                    RescueTeamManagementResponse(
                        id=t["id"],
                        department_id=t["department_id"],
                        department_code=t["dept_code"],
                        department_name=t["dept_name"],
                        team_code=t["team_code"],
                        name=t["name"],
                        status=TeamStatus(t["status"]),
                        capacity=int(t["capacity"]),
                        active_available_members_count=avail_count,
                        linked_resource_id=t["res_id"],
                        linked_resource_code=t["res_code"],
                        leader_profile_id=t["leader_profile_id"],
                        leader_name=t["leader_name"],
                        capabilities=list(t["capabilities"] or []),
                        base_location=_point_or_none(t["base_lat"], t["base_lon"]),
                        is_active=bool(t["is_active"]),
                        members=members,
                        created_at=t["created_at"],
                        updated_at=t["updated_at"],
                    )
                )
            return out

    def create_rescue_team(
        self,
        *,
        principal: AuthenticatedPrincipal,
        payload: RescueTeamCreateRequest,
        department_id: UUID | None = None,
        background_tasks: Any = None,
    ) -> RescueTeamManagementResponse:
        if principal.role_code != "system_admin" and department_id is not None and department_id != principal.department_id:
            raise ForbiddenError("Departments may only create rescue teams within their own department.")
        target_dept_id = department_id if (principal.role_code == "system_admin" and department_id) else principal.department_id
        if target_dept_id is None:
            raise ForbiddenError("Department membership is required.")

        engine = self._require_engine()
        tcode = payload.team_code.strip().upper()
        caps = [c.strip() for c in payload.capabilities if c.strip()]
        with engine.begin() as conn:
            dup = conn.execute(
                text("SELECT id FROM public.rescue_teams WHERE department_id = :did AND team_code = :tc"),
                {"did": target_dept_id, "tc": tcode},
            ).first()
            if dup is not None:
                raise ConflictError(f"Rescue team code '{tcode}' already exists in this department.")

            dept_hq = conn.execute(
                text(
                    "SELECT ST_Y(headquarters_location::geometry) AS lat, ST_X(headquarters_location::geometry) AS lon FROM public.departments WHERE id = :did"
                ),
                {"did": target_dept_id},
            ).mappings().first()
            lat = payload.base_location.latitude if payload.base_location else float((dept_hq and dept_hq["lat"]) or 17.7215)
            lon = payload.base_location.longitude if payload.base_location else float((dept_hq and dept_hq["lon"]) or 83.2850)

            team_id = conn.execute(
                text(
                    """
                    INSERT INTO public.rescue_teams (
                        department_id, team_code, name, status,
                        base_location, current_location, capacity,
                        leader_profile_id, capabilities, is_active
                    )
                    VALUES (
                        :did, :tc, :name, CAST(:stat AS public.team_status),
                        ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                        ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                        :cap, :lpid, CAST(:caps AS text[]), TRUE
                    )
                    RETURNING id
                    """
                ),
                {
                    "did": target_dept_id,
                    "tc": tcode,
                    "name": payload.name.strip(),
                    "stat": payload.status.value,
                    "lon": lon,
                    "lat": lat,
                    "cap": payload.capacity,
                    "lpid": payload.leader_profile_id,
                    "caps": caps,
                },
            ).scalar_one()

            self._validate_and_assign_members_tx(
                conn,
                department_id=target_dept_id,
                team_id=team_id,
                capacity=payload.capacity,
                member_profile_ids=payload.member_profile_ids,
                leader_profile_id=payload.leader_profile_id,
            )
            self._sync_team_resource_tx(conn, team_id=team_id)

        self._dispatch_reoptimization(
            trigger_event=f"rescue_team_created:{tcode}",
            principal=principal,
            background_tasks=background_tasks,
        )
        return next(t for t in self.list_rescue_teams(principal=principal, department_id=target_dept_id) if t.id == team_id)

    def update_rescue_team(
        self,
        *,
        team_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: RescueTeamUpdateRequest,
        background_tasks: Any = None,
    ) -> RescueTeamManagementResponse:
        engine = self._require_engine()
        target_dept_id: UUID
        with engine.begin() as conn:
            existing = conn.execute(
                text(
                    "SELECT id, department_id, team_code, capacity, leader_profile_id FROM public.rescue_teams WHERE id = :tid FOR UPDATE"
                ),
                {"tid": team_id},
            ).mappings().first()
            if existing is None:
                raise NotFoundError("Rescue team not found.")
            target_dept_id = existing["department_id"]
            if principal.role_code != "system_admin" and target_dept_id != principal.department_id:
                raise ForbiddenError("Cannot modify rescue teams belonging to another department.")

            if payload.is_active is False:
                active_m = conn.execute(
                    text(
                        """
                        SELECT COUNT(*) FROM public.rescue_missions
                        WHERE rescue_team_id = :tid
                          AND mission_status IN ('assigned', 'acknowledged', 'en_route', 'on_scene', 'in_progress')
                        """
                    ),
                    {"tid": team_id},
                ).scalar_one()
                if int(active_m) > 0:
                    raise ConflictError("Cannot deactivate rescue team while active missions are underway.")

            updates = ["updated_at = TIMEZONE('UTC', NOW())"]
            params: dict[str, Any] = {"tid": team_id}
            if payload.name is not None:
                updates.append("name = :name")
                params["name"] = payload.name.strip()
            new_cap = payload.capacity if payload.capacity is not None else int(existing["capacity"])
            if payload.capacity is not None:
                updates.append("capacity = :cap")
                params["cap"] = new_cap
            if payload.status is not None:
                updates.append("status = CAST(:stat AS public.team_status)")
                params["stat"] = payload.status.value
            if payload.capabilities is not None:
                updates.append("capabilities = CAST(:caps AS text[])")
                params["caps"] = [c.strip() for c in payload.capabilities if c.strip()]
            if payload.base_location is not None:
                updates.append("base_location = ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography")
                updates.append("current_location = ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography")
                params["lon"] = payload.base_location.longitude
                params["lat"] = payload.base_location.latitude
            if payload.leader_profile_id is not None:
                updates.append("leader_profile_id = :lpid")
                params["lpid"] = payload.leader_profile_id
            if payload.is_active is not None:
                updates.append("is_active = :act")
                params["act"] = payload.is_active

            conn.execute(text(f"UPDATE public.rescue_teams SET {', '.join(updates)} WHERE id = :tid"), params)

            if payload.member_profile_ids is not None:
                self._validate_and_assign_members_tx(
                    conn,
                    department_id=target_dept_id,
                    team_id=team_id,
                    capacity=new_cap,
                    member_profile_ids=payload.member_profile_ids,
                    leader_profile_id=(
                        payload.leader_profile_id
                        if payload.leader_profile_id is not None
                        else existing["leader_profile_id"]
                    ),
                )
            elif payload.is_active is False:
                # Release personnel on clean deactivation
                conn.execute(
                    text("UPDATE public.rescue_personnel SET team_id = NULL, is_team_lead = FALSE WHERE team_id = :tid"),
                    {"tid": team_id},
                )

            self._sync_team_resource_tx(conn, team_id=team_id)

        if payload.trigger_reoptimization:
            self._dispatch_reoptimization(
                trigger_event=f"rescue_team_updated:{team_id}",
                principal=principal,
                background_tasks=background_tasks,
            )
        return next(t for t in self.list_rescue_teams(principal=principal, department_id=target_dept_id) if t.id == team_id)
