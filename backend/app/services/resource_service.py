"""Foundational resource inventory and incident resource-demand management service."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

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
from app.schemas.common import GeoPoint, ResourceStatus, RoleScope
from app.schemas.phase3 import (
    IncidentRequirementItemResponse,
    IncidentRequirementsUpdateRequest,
    ResourceCapabilityDetailResponse,
    ResourceCreatePhase3Request,
    ResourceInventoryItemResponse,
    ResourceUpdateRequest,
)


def _point_from_coords(lat: float | None, lon: float | None) -> GeoPoint | None:
    if lat is None or lon is None:
        return None
    return GeoPoint(latitude=float(lat), longitude=float(lon))


class ResourceInventoryService:
    """Manages departmental resources, capabilities, availability toggles, and incident demands."""

    def __init__(self, settings: Settings, *, engine: Engine | None = None) -> None:
        self._settings = settings
        self._engine = engine

    def _require_engine(self) -> Engine:
        eng = self._engine or get_engine(self._settings)
        if eng is None:
            raise ServiceUnavailableError("Database connectivity is not configured.")
        return eng

    def ensure_requirements_from_templates(
        self,
        conn: Connection,
        *,
        incident_id: UUID,
        hazard_type: str,
        is_simulated: bool = False,
        actor_profile_id: UUID | None = None,
    ) -> int:
        """Seed provisional capability requirements from hazard_demand_templates if none exist."""
        existing_cnt = conn.execute(
            text("SELECT COUNT(*) FROM public.incident_resource_requirements WHERE incident_id = :iid"),
            {"iid": incident_id},
        ).scalar_one()
        if int(existing_cnt) > 0:
            return 0

        templates = conn.execute(
            text(
                """
                SELECT required_capability_code, preferred_department_id,
                       default_quantity, priority_rank, capability_weight, notes
                FROM public.hazard_demand_templates
                WHERE hazard_type = CAST(:ht AS public.hazard_type)
                  AND is_active = TRUE
                ORDER BY priority_rank ASC
                """
            ),
            {"ht": hazard_type},
        ).mappings().all()

        inserted = 0
        for tpl in templates:
            res = conn.execute(
                text(
                    """
                    INSERT INTO public.incident_resource_requirements (
                        incident_id, required_capability_code, preferred_department_id,
                        required_quantity, fulfilled_quantity, priority_rank,
                        requirement_status, source, capability_weight,
                        notes, is_simulated, created_by_profile_id
                    )
                    VALUES (
                        :iid, :cap, :pref_dept,
                        :qty, 0, :rank,
                        'open', 'template_provisional', :cweight,
                        :notes, :sim, :actor
                    )
                    ON CONFLICT (incident_id, required_capability_code) DO NOTHING
                    """
                ),
                {
                    "iid": incident_id,
                    "cap": tpl["required_capability_code"],
                    "pref_dept": tpl["preferred_department_id"],
                    "qty": int(tpl["default_quantity"]),
                    "rank": int(tpl["priority_rank"]),
                    "cweight": float(tpl["capability_weight"]),
                    "notes": tpl["notes"] or "Initialized from configurable hazard demand template (provisional).",
                    "sim": is_simulated,
                    "actor": actor_profile_id,
                },
            )
            inserted += res.rowcount or 0
        return inserted

    def list_resources(
        self,
        *,
        principal: AuthenticatedPrincipal,
        department_id: UUID | None = None,
        status_filter: ResourceStatus | None = None,
        include_simulated: bool = True,
        include_operational: bool = True,
    ) -> list[ResourceInventoryItemResponse]:
        if principal.scope == RoleScope.CIVILIAN:
            raise ForbiddenError("Civilian accounts cannot access operational departmental resources.")

        engine = self._require_engine()
        with engine.connect() as conn:
            where_clauses = ["1=1"]
            params: dict[str, Any] = {
                "inc_sim": include_simulated,
                "inc_op": include_operational,
            }
            where_clauses.append(
                "((:inc_sim = TRUE AND r.is_simulated = TRUE) OR (:inc_op = TRUE AND r.is_simulated = FALSE))"
            )

            if principal.scope == RoleScope.RESCUE:
                if principal.department_id is None:
                    raise ForbiddenError("Rescue account has no assigned department.")
                where_clauses.append("r.owner_department_id = :caller_dept")
                params["caller_dept"] = principal.department_id
            elif principal.scope == RoleScope.DEPARTMENT:
                if department_id is not None:
                    where_clauses.append("r.owner_department_id = :dept_filter")
                    params["dept_filter"] = department_id
                    if department_id != principal.department_id:
                        where_clauses.append("r.status = 'available'")
                elif principal.department_id is not None:
                    where_clauses.append(
                        "(r.owner_department_id = :caller_dept OR r.status = 'available')"
                    )
                    params["caller_dept"] = principal.department_id
            elif department_id is not None:
                where_clauses.append("r.owner_department_id = :dept_filter")
                params["dept_filter"] = department_id

            if status_filter is not None:
                where_clauses.append("r.status = CAST(:rstatus AS public.resource_status)")
                params["rstatus"] = status_filter.value

            where_sql = " AND ".join(where_clauses)
            rows = conn.execute(
                text(
                    f"""
                    SELECT r.id, r.owner_department_id, d.code AS owner_department_code,
                           d.name AS owner_department_name, r.resource_code, r.name,
                           r.resource_type, r.status::text AS status,
                           r.total_quantity, r.available_quantity, r.unit_label,
                           r.home_station_name,
                           ST_Y(r.home_location::geometry) AS home_lat,
                           ST_X(r.home_location::geometry) AS home_lon,
                           ST_Y(r.current_location::geometry) AS cur_lat,
                           ST_X(r.current_location::geometry) AS cur_lon,
                           r.location_updated_at, r.travel_constraints,
                           r.operational_eligible, r.is_simulated, r.version,
                           r.created_at, r.updated_at,
                           (
                             SELECT COUNT(*) FROM public.resource_availability_records rar
                             WHERE rar.resource_id = r.id
                               AND rar.is_active = TRUE
                               AND rar.availability_state IN ('committed_reserved', 'deployed')
                           ) AS active_commitments_count
                    FROM public.resources r
                    JOIN public.departments d ON d.id = r.owner_department_id
                    WHERE {where_sql}
                    ORDER BY d.code ASC, r.is_simulated ASC, r.resource_code ASC
                    """
                ),
                params,
            ).mappings().all()

            resource_ids = [row["id"] for row in rows]
            caps_by_res: dict[UUID, list[ResourceCapabilityDetailResponse]] = {}
            if resource_ids:
                cap_rows = conn.execute(
                    text(
                        """
                        SELECT id, resource_id, capability_code, capability_name,
                               proficiency_level, capacity_per_unit, capacity_unit, specifications
                        FROM public.resource_capabilities
                        WHERE resource_id = ANY(:rids)
                        ORDER BY capability_code ASC
                        """
                    ),
                    {"rids": resource_ids},
                ).mappings().all()
                for c in cap_rows:
                    caps_by_res.setdefault(c["resource_id"], []).append(
                        ResourceCapabilityDetailResponse(
                            id=c["id"],
                            capability_code=c["capability_code"],
                            capability_name=c["capability_name"],
                            proficiency_level=int(c["proficiency_level"]),
                            capacity_per_unit=int(c["capacity_per_unit"]),
                            capacity_unit=c["capacity_unit"],
                            specifications=dict(c["specifications"] or {}),
                        )
                    )

        return [
            ResourceInventoryItemResponse(
                id=r["id"],
                owner_department_id=r["owner_department_id"],
                owner_department_code=r["owner_department_code"],
                owner_department_name=r["owner_department_name"],
                resource_code=r["resource_code"],
                name=r["name"],
                resource_type=r["resource_type"],
                status=ResourceStatus(r["status"]),
                total_quantity=int(r["total_quantity"]),
                available_quantity=int(r["available_quantity"]),
                unit_label=r["unit_label"],
                home_station_name=r["home_station_name"],
                home_location=_point_from_coords(r["home_lat"], r["home_lon"]),
                current_location=_point_from_coords(r["cur_lat"], r["cur_lon"]),
                location_updated_at=r["location_updated_at"],
                travel_constraints=dict(r["travel_constraints"] or {}),
                operational_eligible=bool(r["operational_eligible"]),
                is_simulated=bool(r["is_simulated"]),
                active_commitments_count=int(r["active_commitments_count"] or 0),
                capabilities=caps_by_res.get(r["id"], []),
                version=int(r["version"]),
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    def create_resource(
        self,
        *,
        principal: AuthenticatedPrincipal,
        payload: ResourceCreatePhase3Request,
    ) -> ResourceInventoryItemResponse:
        if principal.role_code != "system_admin":
            if (
                principal.scope != RoleScope.DEPARTMENT
                or "resource:manage_department" not in principal.permissions
                or principal.department_id != payload.owner_department_id
            ):
                raise ForbiddenError(
                    "Departments may only create resource records belonging to their own department."
                )

        engine = self._require_engine()
        with engine.begin() as conn:
            dup = conn.execute(
                text("SELECT 1 FROM public.resources WHERE resource_code = :code"),
                {"code": payload.resource_code.strip()},
            ).first()
            if dup is not None:
                raise ConflictError(f"Resource code '{payload.resource_code}' already exists.")

            cur_loc = payload.current_location or payload.home_location
            res_id = conn.execute(
                text(
                    """
                    INSERT INTO public.resources (
                        owner_department_id, resource_code, name, resource_type, status,
                        total_quantity, available_quantity, unit_label, home_station_name,
                        home_location, current_location, travel_constraints,
                        operational_eligible, is_simulated, metadata
                    )
                    VALUES (
                        :dept_id, :code, :name, :rtype, 'available',
                        :tqty, :aqty, :ulabel, :station,
                        CASE WHEN CAST(:hlat AS double precision) IS NULL OR CAST(:hlon AS double precision) IS NULL THEN NULL
                             ELSE ST_SetSRID(ST_MakePoint(CAST(:hlon AS double precision), CAST(:hlat AS double precision)), 4326)::geography END,
                        CASE WHEN CAST(:clat AS double precision) IS NULL OR CAST(:clon AS double precision) IS NULL THEN NULL
                             ELSE ST_SetSRID(ST_MakePoint(CAST(:clon AS double precision), CAST(:clat AS double precision)), 4326)::geography END,
                        CAST(:tconst AS jsonb), :eligible, :sim, CAST(:meta AS jsonb)
                    )
                    RETURNING id
                    """
                ),
                {
                    "dept_id": payload.owner_department_id,
                    "code": payload.resource_code.strip(),
                    "name": payload.name.strip(),
                    "rtype": payload.resource_type.strip(),
                    "tqty": payload.total_quantity,
                    "aqty": payload.available_quantity,
                    "ulabel": payload.unit_label.strip(),
                    "station": payload.home_station_name,
                    "hlat": payload.home_location.latitude if payload.home_location else None,
                    "hlon": payload.home_location.longitude if payload.home_location else None,
                    "clat": cur_loc.latitude if cur_loc else None,
                    "clon": cur_loc.longitude if cur_loc else None,
                    "tconst": json.dumps(payload.travel_constraints),
                    "eligible": payload.operational_eligible,
                    "sim": payload.is_simulated,
                    "meta": json.dumps({"created_via": "phase3_inventory_api", "is_simulated": payload.is_simulated}),
                },
            ).scalar_one()

            for cap in payload.capabilities:
                conn.execute(
                    text(
                        """
                        INSERT INTO public.resource_capabilities (
                            resource_id, capability_code, capability_name,
                            proficiency_level, capacity_per_unit, capacity_unit, specifications
                        )
                        VALUES (
                            :rid, :code, :cname, :prof, :cpu, :cunit, CAST(:spec AS jsonb)
                        )
                        ON CONFLICT (resource_id, capability_code) DO UPDATE
                        SET capability_name = EXCLUDED.capability_name,
                            proficiency_level = EXCLUDED.proficiency_level,
                            capacity_per_unit = EXCLUDED.capacity_per_unit,
                            capacity_unit = EXCLUDED.capacity_unit
                        """
                    ),
                    {
                        "rid": res_id,
                        "code": cap.capability_code.strip(),
                        "cname": cap.capability_name.strip(),
                        "prof": cap.proficiency_level,
                        "cpu": cap.capacity_per_unit,
                        "cunit": cap.capacity_unit.strip(),
                        "spec": json.dumps({"is_simulated": payload.is_simulated}),
                    },
                )

            conn.execute(
                text(
                    """
                    INSERT INTO public.audit_records (
                        actor_profile_id, actor_role_code, actor_department_id,
                        action, entity_type, entity_id, metadata
                    )
                    VALUES (
                        :actor, :rc, :did, 'resource_created', 'resource', :rid,
                        CAST(:det AS jsonb)
                    )
                    """
                ),
                {
                    "actor": principal.profile_id,
                    "rc": principal.role_code,
                    "did": principal.department_id,
                    "rid": res_id,
                    "det": json.dumps({"outcome": "success", "resource_code": payload.resource_code, "is_simulated": payload.is_simulated}),
                },
            )

        items = self.list_resources(
            principal=principal,
            include_simulated=True,
            include_operational=True,
        )
        for item in items:
            if item.id == res_id:
                return item
        raise NotFoundError("Created resource could not be retrieved.")

    def update_resource(
        self,
        *,
        resource_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: ResourceUpdateRequest,
    ) -> ResourceInventoryItemResponse:
        engine = self._require_engine()
        with engine.begin() as conn:
            cur = conn.execute(
                text(
                    """
                    SELECT id, owner_department_id, resource_code, status::text AS status,
                           total_quantity, available_quantity, operational_eligible, travel_constraints
                    FROM public.resources
                    WHERE id = :rid
                    """
                ),
                {"rid": resource_id},
            ).mappings().first()
            if cur is None:
                raise NotFoundError("Resource not found.")

            if principal.role_code != "system_admin":
                if (
                    principal.scope != RoleScope.DEPARTMENT
                    or "resource:manage_department" not in principal.permissions
                    or principal.department_id != cur["owner_department_id"]
                ):
                    raise ForbiddenError(
                        "Cross-department resource mutation is denied; you can only modify your own department's resources."
                    )

            new_total = payload.total_quantity if payload.total_quantity is not None else int(cur["total_quantity"])
            new_avail = payload.available_quantity if payload.available_quantity is not None else int(cur["available_quantity"])
            new_status = payload.status.value if payload.status is not None else cur["status"]

            if payload.status in (ResourceStatus.OFFLINE, ResourceStatus.MAINTENANCE, ResourceStatus.DECOMMISSIONED):
                if payload.available_quantity is None:
                    new_avail = 0
            elif payload.status == ResourceStatus.AVAILABLE and payload.available_quantity is None and new_avail == 0:
                new_avail = max(1, new_total)

            if new_avail > new_total:
                raise ValidationFailedError("available_quantity cannot exceed total_quantity.")

            set_clauses = [
                "status = CAST(:status AS public.resource_status)",
                "total_quantity = :tqty",
                "available_quantity = :aqty",
                "version = version + 1",
            ]
            params: dict[str, Any] = {
                "rid": resource_id,
                "status": new_status,
                "tqty": new_total,
                "aqty": new_avail,
            }
            if payload.operational_eligible is not None:
                set_clauses.append("operational_eligible = :elig")
                params["elig"] = payload.operational_eligible
            if payload.travel_constraints is not None:
                set_clauses.append("travel_constraints = CAST(:tc AS jsonb)")
                params["tc"] = json.dumps(payload.travel_constraints)
            if payload.current_location is not None:
                set_clauses.append(
                    "current_location = ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography"
                )
                set_clauses.append("location_updated_at = TIMEZONE('UTC', NOW())")
                params["lat"] = payload.current_location.latitude
                params["lon"] = payload.current_location.longitude

            conn.execute(
                text(f"UPDATE public.resources SET {', '.join(set_clauses)} WHERE id = :rid"),
                params,
            )

            # Invalidate cached route estimates if resource moved
            if payload.current_location is not None:
                conn.execute(
                    text("UPDATE public.route_travel_estimates SET is_stale = TRUE WHERE resource_id = :rid"),
                    {"rid": resource_id},
                )

            if payload.capabilities is not None:
                conn.execute(
                    text("DELETE FROM public.resource_capabilities WHERE resource_id = :rid"),
                    {"rid": resource_id},
                )
                for cap in payload.capabilities:
                    conn.execute(
                        text(
                            """
                            INSERT INTO public.resource_capabilities (
                                resource_id, capability_code, capability_name,
                                proficiency_level, capacity_per_unit, capacity_unit
                            )
                            VALUES (:rid, :code, :cname, :prof, :cpu, :cunit)
                            """
                        ),
                        {
                            "rid": resource_id,
                            "code": cap.capability_code.strip(),
                            "cname": cap.capability_name.strip(),
                            "prof": cap.proficiency_level,
                            "cpu": cap.capacity_per_unit,
                            "cunit": cap.capacity_unit.strip(),
                        },
                    )

            conn.execute(
                text(
                    """
                    INSERT INTO public.audit_records (
                        actor_profile_id, actor_role_code, actor_department_id,
                        action, entity_type, entity_id, metadata
                    )
                    VALUES (
                        :actor, :rc, :did, 'resource_updated', 'resource', :rid,
                        CAST(:det AS jsonb)
                    )
                    """
                ),
                {
                    "actor": principal.profile_id,
                    "rc": principal.role_code,
                    "did": principal.department_id,
                    "rid": resource_id,
                    "det": json.dumps(
                        {
                            "outcome": "success",
                            "previous_status": cur["status"],
                            "new_status": new_status,
                            "available_quantity": new_avail,
                            "notes": payload.notes,
                        }
                    ),
                },
            )

        items = self.list_resources(
            principal=principal,
            include_simulated=True,
            include_operational=True,
        )
        for item in items:
            if item.id == resource_id:
                return item
        raise NotFoundError("Updated resource could not be found.")

    def list_incident_requirements(
        self,
        *,
        incident_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> list[IncidentRequirementItemResponse]:
        if principal.scope in (RoleScope.CIVILIAN, RoleScope.RESCUE):
            raise ForbiddenError("Incident resource demands are restricted to departmental and analytical personnel.")

        engine = self._require_engine()
        with engine.begin() as conn:
            inc = conn.execute(
                text("SELECT id, hazard_type::text AS hazard_type, is_simulated FROM public.incidents WHERE id = :iid"),
                {"iid": incident_id},
            ).mappings().first()
            if inc is None:
                raise NotFoundError("Incident not found.")

            if principal.scope == RoleScope.DEPARTMENT and principal.department_id is not None:
                ok = conn.execute(
                    text("SELECT public.department_can_access_incident(:iid, :did)"),
                    {"iid": incident_id, "did": principal.department_id},
                ).scalar_one()
                if not ok:
                    raise ForbiddenError("Department lacks authorization to view demands for this incident.")

            self.ensure_requirements_from_templates(
                conn,
                incident_id=incident_id,
                hazard_type=inc["hazard_type"],
                is_simulated=bool(inc["is_simulated"]),
            )
            rows = conn.execute(
                text(
                    """
                    SELECT irr.id, irr.incident_id, irr.required_capability_code,
                           irr.preferred_department_id, d.code AS preferred_department_code,
                           irr.required_quantity, irr.fulfilled_quantity,
                           irr.priority_rank, irr.requirement_status::text AS requirement_status,
                           irr.source, irr.capability_weight, irr.notes, irr.is_simulated
                    FROM public.incident_resource_requirements irr
                    LEFT JOIN public.departments d ON d.id = irr.preferred_department_id
                    WHERE irr.incident_id = :iid
                    ORDER BY irr.priority_rank ASC, irr.required_capability_code ASC
                    """
                ),
                {"iid": incident_id},
            ).mappings().all()

        return [
            IncidentRequirementItemResponse(
                id=r["id"],
                incident_id=r["incident_id"],
                required_capability_code=r["required_capability_code"],
                preferred_department_id=r["preferred_department_id"],
                preferred_department_code=r["preferred_department_code"],
                required_quantity=int(r["required_quantity"]),
                fulfilled_quantity=int(r["fulfilled_quantity"]),
                priority_rank=int(r["priority_rank"]),
                requirement_status=r["requirement_status"],
                source=r["source"],
                capability_weight=float(r["capability_weight"]),
                notes=r["notes"],
                is_simulated=bool(r["is_simulated"]),
            )
            for r in rows
        ]

    def update_incident_requirements(
        self,
        *,
        incident_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: IncidentRequirementsUpdateRequest,
    ) -> list[IncidentRequirementItemResponse]:
        if principal.role_code != "system_admin":
            if (
                principal.scope != RoleScope.DEPARTMENT
                or "resource:manage_department" not in principal.permissions
                or principal.department_id is None
            ):
                raise ForbiddenError("Only authorized departmental personnel may confirm or modify resource demands.")

        engine = self._require_engine()
        with engine.begin() as conn:
            inc = conn.execute(
                text("SELECT id, is_simulated FROM public.incidents WHERE id = :iid"),
                {"iid": incident_id},
            ).mappings().first()
            if inc is None:
                raise NotFoundError("Incident not found.")

            if principal.role_code != "system_admin":
                ok = conn.execute(
                    text("SELECT public.department_can_access_incident(:iid, :did)"),
                    {"iid": incident_id, "did": principal.department_id},
                ).scalar_one()
                if not ok:
                    raise ForbiddenError("Department lacks authorization for this incident.")

            conn.execute(
                text("DELETE FROM public.incident_resource_requirements WHERE incident_id = :iid"),
                {"iid": incident_id},
            )
            for req in payload.requirements:
                conn.execute(
                    text(
                        """
                        INSERT INTO public.incident_resource_requirements (
                            incident_id, required_capability_code, preferred_department_id,
                            required_quantity, fulfilled_quantity, priority_rank,
                            requirement_status, source, capability_weight, notes,
                            is_simulated, created_by_profile_id
                        )
                        VALUES (
                            :iid, :cap, :pref, :qty, 0, :rank,
                            'open', 'department_confirmed', :cw, :notes,
                            :sim, :actor
                        )
                        """
                    ),
                    {
                        "iid": incident_id,
                        "cap": req.required_capability_code.strip(),
                        "pref": req.preferred_department_id,
                        "qty": req.required_quantity,
                        "rank": req.priority_rank,
                        "cw": req.capability_weight,
                        "notes": req.notes or "Reviewed and confirmed by department officer.",
                        "sim": bool(inc["is_simulated"]),
                        "actor": principal.profile_id,
                    },
                )

            conn.execute(
                text(
                    """
                    INSERT INTO public.incident_processing_events (
                        incident_id, event_type, actor_profile_id, processing_status, payload
                    )
                    VALUES (
                        :iid, 'resource_demand_updated', :actor, 'completed', CAST(:payload AS jsonb)
                    )
                    """
                ),
                {
                    "iid": incident_id,
                    "actor": principal.profile_id,
                    "payload": json.dumps(
                        {
                            "requirements_count": len(payload.requirements),
                            "capabilities": [r.required_capability_code for r in payload.requirements],
                        }
                    ),
                },
            )

        return self.list_incident_requirements(incident_id=incident_id, principal=principal)
