"""Phase 4 Operational Orchestration Service:
Deployment authorization, mission lifecycle, live GPS tracking, MapLibre GIS layers,
interdepartmental realtime comms, assistance transfers, external requests, incident closure,
developer Phase 4 analytics, and civilian lifecycle status.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from app.auth.types import AuthenticatedPrincipal, GuestPrincipal
from app.core.config import Settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    ValidationFailedError,
)
from app.db.session import get_engine
from app.schemas.common import (
    ChannelType,
    ExternalAgencyType,
    ExternalRequestStatus,
    GeoPoint,
    HazardType,
    MessageType,
    MissionStatus,
    PriorityLevel,
    ResourceRequestStatus,
    RoleScope,
    SeverityLevel,
)
from app.schemas.incident import CivilianReportResponse
from app.schemas.mission import MissionUpdateResponse
from app.schemas.phase4 import (
    AuthorizedMissionBrief,
    ChannelEnsureRequest,
    ChannelOverviewResponse,
    CivilianReportLifecycleResponse,
    DepartmentalMapLayersResponse,
    DirectTeamMissionAssignRequest,
    EnrichedMessageResponse,
    ExternalRequestConfirmRequest,
    ExternalRequestCreateRequest,
    ExternalRequestResponse,
    IncidentClosureRequest,
    IncidentClosureResponse,
    MapIncidentMarker,
    MapResourceMarker,
    MapRouteFeature,
    MissionStatusTransitionRequest,
    MissionTelemetryIngestRequest,
    MissionVerifyCompleteRequest,
    Phase4AnalyticsSummaryResponse,
    Phase4MissionDetailResponse,
    Phase4MissionSummaryResponse,
    PlanDeploymentAuthorizeRequest,
    PlanDeploymentAuthorizeResponse,
    RescueMissionMapResponse,
    ResourceAvailabilityHistoryItem,
    ResourceRequestCreateRequest,
    ResourceRequestRespondRequest,
    ResourceRequestResponse,
    StatusCountItem,
    TeamLocationSnapshotResponse,
)
from app.services.allocation_service import AllocationOptimizationService
from app.services.osrm_service import OSRMRoutingService

_STALE_GPS_SECONDS = 300
_ACTIVE_MISSION_STATES = ("assigned", "acknowledged", "en_route", "on_scene", "in_progress")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _point_or_none(lat: float | None, lon: float | None) -> GeoPoint | None:
    if lat is None or lon is None:
        return None
    return GeoPoint(latitude=float(lat), longitude=float(lon))


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class Phase4OperationsService:
    """Cohesive transactional operations layer built over existing Phase 1-3 engines."""

    def __init__(self, settings: Settings, *, engine: Engine | None = None) -> None:
        self._settings = settings
        self._engine = engine
        self._osrm = OSRMRoutingService(settings)
        self._alloc = AllocationOptimizationService(settings, engine=engine)

    def _require_engine(self) -> Engine:
        eng = self._engine or get_engine(self._settings)
        if eng is None:
            raise ServiceUnavailableError("Database connectivity is not configured.")
        return eng

    def _insert_notification(
        self,
        conn: Connection,
        *,
        recipient_dept_id: UUID | None = None,
        recipient_profile_id: UUID | None = None,
        alert_scope: str = "targeted",
        notification_type: str,
        severity: str = "info",
        title: str,
        body: str,
        entity_type: str | None = None,
        entity_id: UUID | None = None,
        reason: str | None = None,
        triggered_by_dept_id: UUID | None = None,
        dedup_key: str | None = None,
    ) -> None:
        if recipient_dept_id is None and recipient_profile_id is None:
            return
        conn.execute(
            text(
                """
                INSERT INTO public.notifications (
                    recipient_department_id, recipient_profile_id,
                    alert_scope, notification_type, severity, title, body,
                    entity_type, entity_id, notification_reason,
                    triggered_by_department_id, deduplication_key,
                    auto_deploy_triggered, delivery_channel, push_delivery_status
                )
                VALUES (
                    :rdept, :rprof,
                    CAST(:scope AS public.alert_scope), :ntype,
                    CAST(:sev AS public.notification_severity), :title, :body,
                    :etype, :eid, :reason,
                    :tdept, :dkey,
                    FALSE, 'in_app', 'in_app_realtime_only'
                )
                ON CONFLICT (deduplication_key) WHERE deduplication_key IS NOT NULL DO NOTHING
                """
            ),
            {
                "rdept": recipient_dept_id,
                "rprof": recipient_profile_id,
                "scope": alert_scope,
                "ntype": notification_type,
                "sev": severity,
                "title": title,
                "body": body,
                "etype": entity_type,
                "eid": entity_id,
                "reason": reason,
                "tdept": triggered_by_dept_id,
                "dkey": dedup_key,
            },
        )

    def _insert_audit(
        self,
        conn: Connection,
        *,
        principal: AuthenticatedPrincipal | None,
        action: str,
        entity_type: str,
        entity_id: UUID | None,
        metadata: dict[str, Any],
    ) -> None:
        conn.execute(
            text(
                """
                INSERT INTO public.audit_records (
                    actor_profile_id, actor_role_code, actor_department_id,
                    action, entity_type, entity_id, metadata
                )
                VALUES (
                    :actor, :rc, :did, :act, :etype, :eid, CAST(:meta AS jsonb)
                )
                """
            ),
            {
                "actor": principal.profile_id if principal else None,
                "rc": principal.role_code if principal else "system",
                "did": principal.department_id if principal else None,
                "act": action,
                "etype": entity_type,
                "eid": entity_id,
                "meta": json.dumps(metadata, default=str),
            },
        )

    def _department_has_incident_access(
        self, conn: Connection, *, incident_id: UUID, department_id: UUID
    ) -> bool:
        row = conn.execute(
            text(
                """
                SELECT 1
                FROM public.incidents i
                WHERE i.id = :iid
                  AND (
                      i.primary_department_id = :did
                      OR i.is_all_department_broadcast = TRUE
                      OR EXISTS (
                          SELECT 1 FROM public.incident_claims ic
                          WHERE ic.incident_id = i.id AND ic.department_id = :did AND ic.claim_status = 'active'
                      )
                      OR EXISTS (
                          SELECT 1 FROM public.supporting_department_assignments sda
                          WHERE sda.incident_id = i.id AND sda.department_id = :did
                            AND sda.assignment_status IN ('requested', 'accepted', 'active')
                      )
                      OR EXISTS (
                          SELECT 1 FROM public.incident_department_states ids
                          WHERE ids.incident_id = i.id AND ids.department_id = :did
                      )
                      OR EXISTS (
                          SELECT 1 FROM public.rescue_missions rm
                          WHERE rm.incident_id = i.id AND rm.department_id = :did
                      )
                  )
                """
            ),
            {"iid": incident_id, "did": department_id},
        ).first()
        return row is not None

    def _latest_team_location(
        self, conn: Connection, *, rescue_team_id: UUID | None, mission_id: UUID | None = None
    ) -> TeamLocationSnapshotResponse | None:
        if rescue_team_id is None and mission_id is None:
            return None
        conds = []
        params: dict[str, Any] = {}
        if rescue_team_id is not None:
            conds.append("lu.rescue_team_id = :tid")
            params["tid"] = rescue_team_id
        if mission_id is not None:
            conds.append("lu.mission_id = :mid")
            params["mid"] = mission_id
        row = conn.execute(
            text(
                f"""
                SELECT lu.rescue_team_id, rt.team_code, rt.name AS team_name,
                       lu.mission_id,
                       ST_Y(lu.location::geometry) AS lat,
                       ST_X(lu.location::geometry) AS lon,
                       lu.accuracy_m, lu.heading_deg, lu.speed_mps, lu.recorded_at
                FROM public.location_updates lu
                LEFT JOIN public.rescue_teams rt ON rt.id = lu.rescue_team_id
                WHERE {" AND ".join(conds)}
                ORDER BY lu.recorded_at DESC
                LIMIT 1
                """
            ),
            params,
        ).mappings().first()
        if row is not None:
            rec_at = _ensure_utc(row["recorded_at"])
            age_s = max(0, int((_utc_now() - rec_at).total_seconds()))
            return TeamLocationSnapshotResponse(
                rescue_team_id=row["rescue_team_id"],
                team_code=row["team_code"],
                team_name=row["team_name"],
                mission_id=row["mission_id"],
                location=GeoPoint(latitude=float(row["lat"]), longitude=float(row["lon"])),
                accuracy_m=row["accuracy_m"],
                heading_deg=row["heading_deg"],
                speed_mps=row["speed_mps"],
                recorded_at=rec_at,
                age_seconds=age_s,
                is_stale=age_s > _STALE_GPS_SECONDS,
            )

        if rescue_team_id is not None:
            trow = conn.execute(
                text(
                    """
                    SELECT id, team_code, name, updated_at,
                           ST_Y(COALESCE(current_location, base_location)::geometry) AS lat,
                           ST_X(COALESCE(current_location, base_location)::geometry) AS lon
                    FROM public.rescue_teams
                    WHERE id = :tid
                    """
                ),
                {"tid": rescue_team_id},
            ).mappings().first()
            if trow and trow["lat"] is not None and trow["lon"] is not None:
                rec_at = _ensure_utc(trow["updated_at"])
                age_s = max(0, int((_utc_now() - rec_at).total_seconds()))
                return TeamLocationSnapshotResponse(
                    rescue_team_id=trow["id"],
                    team_code=trow["team_code"],
                    team_name=trow["name"],
                    mission_id=mission_id,
                    location=GeoPoint(latitude=float(trow["lat"]), longitude=float(trow["lon"])),
                    recorded_at=rec_at,
                    age_seconds=age_s,
                    is_stale=True,
                )
        return None

    # -------------------------------------------------------------------------
    # 1. Human Authorization -> Resource Reservation -> Mission Dispatch
    # -------------------------------------------------------------------------

    def authorize_plan_deployment(
        self,
        *,
        plan_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: PlanDeploymentAuthorizeRequest,
    ) -> PlanDeploymentAuthorizeResponse:
        if principal.role_code != "system_admin":
            if (
                principal.scope != RoleScope.DEPARTMENT
                or principal.department_id is None
                or (
                    "mission:dispatch_department" not in principal.permissions
                    and "allocation:approve_department" not in principal.permissions
                )
            ):
                raise ForbiddenError(
                    "Only authorized departmental commanders/dispatchers may authorize rescue deployment."
                )

        engine = self._require_engine()
        now = _utc_now()
        missions_created: list[AuthorizedMissionBrief] = []
        already_dispatched: list[UUID] = []
        skipped_conflicts: list[str] = []

        with engine.begin() as conn:
            plan = conn.execute(
                text(
                    """
                    SELECT id, plan_version, plan_status::text AS plan_status, is_simulation
                    FROM public.allocation_plans
                    WHERE id = :pid
                    FOR UPDATE
                    """
                ),
                {"pid": plan_id},
            ).mappings().first()
            if plan is None:
                raise NotFoundError("Allocation plan not found.")
            if plan["is_simulation"]:
                raise ValidationFailedError(
                    "Developer sandbox simulation plans cannot authorize operational rescue missions."
                )
            if plan["plan_status"] in ("rejected", "superseded"):
                raise ConflictError(
                    f"Allocation plan v{plan['plan_version']} is '{plan['plan_status']}' and no longer current."
                )

            query_sql = """
                SELECT aa.id, aa.incident_id, aa.resource_id, aa.assigned_department_id,
                       aa.assigned_quantity, aa.assignment_status::text AS assignment_status,
                       aa.estimated_travel_minutes, aa.estimated_travel_seconds,
                       aa.travel_distance_m, aa.travel_source,
                       i.incident_code, i.title AS incident_title, i.severity_level::text AS severity_level,
                       i.status::text AS incident_status,
                       ST_Y(COALESCE(i.centroid_location, i.initial_location)::geometry) AS inc_lat,
                       ST_X(COALESCE(i.centroid_location, i.initial_location)::geometry) AS inc_lon
                FROM public.allocation_assignments aa
                JOIN public.incidents i ON i.id = aa.incident_id
                WHERE aa.allocation_plan_id = :pid
            """
            params: dict[str, Any] = {"pid": plan_id}
            if principal.role_code != "system_admin":
                query_sql += " AND aa.assigned_department_id = :dept_id"
                params["dept_id"] = principal.department_id
            if payload.assignment_ids:
                query_sql += " AND aa.id = ANY(:aids)"
                params["aids"] = payload.assignment_ids

            assignments = conn.execute(text(query_sql), params).mappings().all()
            if not assignments:
                raise NotFoundError(
                    "No eligible allocation assignments belonging to your department were found in this plan."
                )

            for a in assignments:
                aid = a["id"]
                existing_mission = conn.execute(
                    text("SELECT id FROM public.rescue_missions WHERE allocation_assignment_id = :aid"),
                    {"aid": aid},
                ).first()
                if existing_mission is not None:
                    already_dispatched.append(aid)
                    continue

                if a["incident_status"] in ("closed", "duplicate_merged"):
                    skipped_conflicts.append(
                        f"{a['incident_code']}: incident is already '{a['incident_status']}'."
                    )
                    continue

                res_row = conn.execute(
                    text(
                        """
                        SELECT id, resource_code, name, owner_department_id,
                               status::text AS status, available_quantity, operational_eligible,
                               rescue_team_id,
                               ST_Y(COALESCE(current_location, home_location)::geometry) AS res_lat,
                               ST_X(COALESCE(current_location, home_location)::geometry) AS res_lon
                        FROM public.resources
                        WHERE id = :rid
                        FOR UPDATE
                        """
                    ),
                    {"rid": a["resource_id"]},
                ).mappings().first()
                if res_row is None:
                    skipped_conflicts.append(f"Resource {a['resource_id']} missing.")
                    continue
                if not res_row["operational_eligible"]:
                    skipped_conflicts.append(
                        f"{res_row['resource_code']}: marked ineligible for operational deployment."
                    )
                    continue
                req_qty = int(a["assigned_quantity"])
                avail_qty = int(res_row["available_quantity"])
                if res_row["status"] not in ("available", "reserved") or avail_qty < req_qty:
                    skipped_conflicts.append(
                        f"{res_row['resource_code']}: insufficient availability "
                        f"(status={res_row['status']}, available={avail_qty}, needed={req_qty})."
                    )
                    continue

                new_avail = avail_qty - req_qty
                next_res_status = "reserved" if new_avail <= 0 else res_row["status"]
                conn.execute(
                    text(
                        """
                        UPDATE public.resources
                        SET available_quantity = :navail,
                            status = CAST(:nstatus AS public.resource_status),
                            version = version + 1
                        WHERE id = :rid
                        """
                    ),
                    {"navail": new_avail, "nstatus": next_res_status, "rid": res_row["id"]},
                )

                conn.execute(
                    text(
                        """
                        INSERT INTO public.resource_availability_records (
                            resource_id, allocation_plan_id, incident_id,
                            availability_state, quantity, reservation_token,
                            is_active, recorded_by_profile_id, notes
                        )
                        VALUES (
                            :rid, :pid, :iid,
                            'committed_reserved', :qty, :tok,
                            TRUE, :actor, :notes
                        )
                        """
                    ),
                    {
                        "rid": res_row["id"],
                        "pid": plan_id,
                        "iid": a["incident_id"],
                        "qty": req_qty,
                        "tok": uuid.uuid4(),
                        "actor": principal.profile_id,
                        "notes": f"Committed by departmental authorization: {payload.decision_reason.strip()}",
                    },
                )

                team_row = None
                if res_row["rescue_team_id"] is not None:
                    team_row = conn.execute(
                        text(
                            """
                            SELECT rt.id, rt.team_code, rt.name,
                                   (SELECT rp.id FROM public.rescue_personnel rp
                                    WHERE rp.team_id = rt.id AND rp.is_active = TRUE
                                    ORDER BY rp.is_team_lead DESC LIMIT 1) AS lead_personnel_id
                            FROM public.rescue_teams rt
                            WHERE rt.id = :tid AND rt.is_active = TRUE
                            LIMIT 1
                            """
                        ),
                        {"tid": res_row["rescue_team_id"]},
                    ).mappings().first()
                if team_row is None:
                    team_row = conn.execute(
                        text(
                            """
                            SELECT rt.id, rt.team_code, rt.name,
                                   (SELECT rp.id FROM public.rescue_personnel rp
                                    WHERE rp.team_id = rt.id AND rp.is_active = TRUE
                                    ORDER BY rp.is_team_lead DESC LIMIT 1) AS lead_personnel_id
                            FROM public.rescue_teams rt
                            WHERE rt.department_id = :did AND rt.is_active = TRUE
                            ORDER BY (rt.status = 'standby') DESC, rt.created_at ASC
                            LIMIT 1
                            """
                        ),
                        {"did": a["assigned_department_id"]},
                    ).mappings().first()
                if team_row is not None:
                    conn.execute(
                        text("UPDATE public.rescue_teams SET status = 'deployed', updated_at = :now_ts WHERE id = :tid"),
                        {"tid": team_row["id"], "now_ts": now},
                    )

                inc_lat = float(a["inc_lat"] or 17.6868)
                inc_lon = float(a["inc_lon"] or 83.2185)
                res_lat = float(res_row["res_lat"] or 17.7118)
                res_lon = float(res_row["res_lon"] or 83.3025)

                route_info = self._osrm.get_route_geometry(
                    origin_lat=res_lat,
                    origin_lon=res_lon,
                    dest_lat=inc_lat,
                    dest_lon=inc_lon,
                )

                sev = str(a["severity_level"] or "moderate")
                prio = (
                    "critical"
                    if sev in ("critical", "extreme")
                    else ("high" if sev == "high" else "normal")
                )
                mission_code = f"MIS-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
                instructions = payload.instructions_override or (
                    f"Proceed to {a['incident_code']} ({a['incident_title']}) with "
                    f"{res_row['resource_code']} ({res_row['name']}). "
                    f"Authorization note: {payload.decision_reason.strip()}"
                )

                mission_id = conn.execute(
                    text(
                        """
                        INSERT INTO public.rescue_missions (
                            mission_code, incident_id, allocation_plan_id,
                            allocation_assignment_id, department_id, rescue_team_id,
                            lead_personnel_id, resource_id, mission_status, priority_level,
                            target_location, instructions, approved_by_profile_id, approved_at,
                            route_geometry, estimated_distance_m, estimated_duration_s,
                            route_source, dispatched_at
                        )
                        VALUES (
                            :mcode, :iid, :pid,
                            :aid, :did, :tid,
                            :lpid, :rid, 'assigned', CAST(:prio AS public.priority_level),
                            ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                            :instr, :actor, :now_ts,
                            CAST(:rgeom AS jsonb), :dist_m, :dur_s,
                            :rsrc, :now_ts
                        )
                        RETURNING id
                        """
                    ),
                    {
                        "mcode": mission_code,
                        "iid": a["incident_id"],
                        "pid": plan_id,
                        "aid": aid,
                        "did": a["assigned_department_id"],
                        "tid": team_row["id"] if team_row else None,
                        "lpid": team_row["lead_personnel_id"] if team_row else None,
                        "rid": res_row["id"],
                        "prio": prio,
                        "lon": inc_lon,
                        "lat": inc_lat,
                        "instr": instructions,
                        "actor": principal.profile_id,
                        "now_ts": now,
                        "rgeom": json.dumps(route_info["route_geometry"])
                        if route_info["route_geometry"]
                        else None,
                        "dist_m": route_info["travel_distance_m"],
                        "dur_s": route_info["travel_duration_s"],
                        "rsrc": route_info["route_source"],
                    },
                ).scalar_one()

                conn.execute(
                    text(
                        """
                        INSERT INTO public.mission_updates (
                            mission_id, updated_by_profile_id, previous_status, new_status,
                            summary, field_notes
                        )
                        VALUES (
                            :mid, :actor, NULL, 'assigned',
                            :summary, CAST(:fnotes AS jsonb)
                        )
                        """
                    ),
                    {
                        "mid": mission_id,
                        "actor": principal.profile_id,
                        "summary": f"Mission {mission_code} authorized by department officer using {res_row['resource_code']}.",
                        "fnotes": json.dumps({"allocation_plan_id": str(plan_id), "reason": payload.decision_reason}),
                    },
                )

                conn.execute(
                    text(
                        """
                        UPDATE public.allocation_assignments
                        SET assignment_status = 'dispatched', review_status = 'accepted_for_planning'
                        WHERE id = :aid
                        """
                    ),
                    {"aid": aid},
                )

                conn.execute(
                    text(
                        """
                        UPDATE public.incidents
                        SET status = CASE
                            WHEN status IN ('reported', 'classified', 'awaiting_claim', 'claimed')
                                THEN 'dispatching'::public.incident_status
                            ELSE status
                        END
                        WHERE id = :iid
                        """
                    ),
                    {"iid": a["incident_id"]},
                )

                if team_row is not None:
                    conn.execute(
                        text(
                            """
                            UPDATE public.rescue_teams
                            SET status = CASE
                                WHEN status = 'standby' THEN 'mobilizing'::public.team_status
                                ELSE status
                            END
                            WHERE id = :tid
                            """
                        ),
                        {"tid": team_row["id"]},
                    )
                    team_profiles = conn.execute(
                        text(
                            "SELECT profile_id FROM public.rescue_personnel WHERE team_id = :tid AND is_active = TRUE"
                        ),
                        {"tid": team_row["id"]},
                    ).scalars().all()
                    for prof_id in team_profiles:
                        self._insert_notification(
                            conn,
                            recipient_profile_id=prof_id,
                            alert_scope="targeted",
                            notification_type="mission_assigned",
                            severity="high",
                            title=f"Mission Assigned: {mission_code}",
                            body=f"{a['incident_code']} — {a['incident_title']}. Unit: {res_row['resource_code']}.",
                            entity_type="rescue_mission",
                            entity_id=mission_id,
                            reason=payload.decision_reason,
                            triggered_by_dept_id=a["assigned_department_id"],
                            dedup_key=f"mission:{mission_id}:profile:{prof_id}:assigned",
                        )

                self._insert_audit(
                    conn,
                    principal=principal,
                    action="rescue_mission_authorized_and_dispatched",
                    entity_type="rescue_mission",
                    entity_id=mission_id,
                    metadata={
                        "mission_code": mission_code,
                        "incident_id": str(a["incident_id"]),
                        "resource_id": str(res_row["id"]),
                        "allocation_plan_id": str(plan_id),
                        "reason": payload.decision_reason,
                    },
                )

                missions_created.append(
                    AuthorizedMissionBrief(
                        mission_id=mission_id,
                        mission_code=mission_code,
                        incident_id=a["incident_id"],
                        incident_code=a["incident_code"],
                        resource_id=res_row["id"],
                        resource_code=res_row["resource_code"],
                        rescue_team_id=team_row["id"] if team_row else None,
                        rescue_team_code=team_row["team_code"] if team_row else None,
                        mission_status=MissionStatus.ASSIGNED,
                        route_source=route_info["route_source"],
                        estimated_distance_m=route_info["travel_distance_m"],
                        estimated_duration_s=route_info["travel_duration_s"],
                    )
                )

            if missions_created:
                conn.execute(
                    text(
                        """
                        UPDATE public.allocation_plans
                        SET plan_status = 'executing',
                            review_status = 'accepted_for_planning',
                            approved_by_profile_id = COALESCE(approved_by_profile_id, :actor),
                            approved_at = COALESCE(approved_at, :now_ts)
                        WHERE id = :pid
                        """
                    ),
                    {"pid": plan_id, "actor": principal.profile_id, "now_ts": now},
                )

        reopt = False
        if missions_created:
            self._alloc.try_coalesced_reoptimization(
                trigger_event=f"deployment_authorized:{len(missions_created)}_missions",
                principal=principal,
                include_simulated=True,
            )
            reopt = True

        return PlanDeploymentAuthorizeResponse(
            allocation_plan_id=plan_id,
            authorized_by_profile_id=principal.profile_id,
            department_id=principal.department_id,
            missions_created=missions_created,
            already_dispatched_assignment_ids=already_dispatched,
            skipped_conflicts=skipped_conflicts,
            reoptimization_triggered=reopt,
            authorized_at=now,
        )

    def assign_rescue_team_mission(
        self,
        *,
        principal: AuthenticatedPrincipal,
        payload: DirectTeamMissionAssignRequest,
    ) -> Phase4MissionDetailResponse:
        if principal.role_code != "system_admin":
            if (
                principal.scope != RoleScope.DEPARTMENT
                or principal.department_id is None
                or (
                    "mission:dispatch_department" not in principal.permissions
                    and "department:manage_teams" not in principal.permissions
                    and "allocation:approve_department" not in principal.permissions
                )
            ):
                raise ForbiddenError(
                    "Only authorized departmental commanders or team dispatchers may assign rescue teams."
                )

        engine = self._require_engine()
        now = _utc_now()
        with engine.begin() as conn:
            team = conn.execute(
                text(
                    """
                    SELECT rt.id, rt.department_id, rt.team_code, rt.name, rt.status::text AS status,
                           rt.is_active,
                           ST_Y(COALESCE(rt.current_location, rt.base_location, d.headquarters_location)::geometry) AS team_lat,
                           ST_X(COALESCE(rt.current_location, rt.base_location, d.headquarters_location)::geometry) AS team_lon,
                           (SELECT rp.id FROM public.rescue_personnel rp
                            WHERE rp.team_id = rt.id AND rp.is_active = TRUE
                            ORDER BY rp.is_team_lead DESC LIMIT 1) AS lead_personnel_id
                    FROM public.rescue_teams rt
                    JOIN public.departments d ON d.id = rt.department_id
                    WHERE rt.id = :tid
                    FOR UPDATE OF rt
                    """
                ),
                {"tid": payload.rescue_team_id},
            ).mappings().first()
            if team is None:
                raise NotFoundError("Rescue team not found.")
            if principal.role_code != "system_admin" and team["department_id"] != principal.department_id:
                raise ForbiddenError(
                    "Departments can only assign missions to rescue teams belonging to their own department."
                )
            if not team["is_active"]:
                raise ConflictError(f"Rescue team '{team['team_code']}' is inactive and cannot be assigned.")
            if team["status"] in ("off_duty", "unavailable", "deployed"):
                raise ConflictError(
                    f"Rescue team '{team['team_code']}' is currently '{team['status']}' and unavailable for new dispatch."
                )

            active_mission = conn.execute(
                text(
                    """
                    SELECT id, mission_code, incident_id FROM public.rescue_missions
                    WHERE rescue_team_id = :tid
                      AND mission_status IN ('assigned', 'acknowledged', 'en_route', 'on_scene', 'in_progress')
                    LIMIT 1
                    """
                ),
                {"tid": team["id"]},
            ).mappings().first()
            if active_mission is not None:
                raise ConflictError(
                    f"Rescue team '{team['team_code']}' is already assigned to active mission '{active_mission['mission_code']}'."
                )

            inc = conn.execute(
                text(
                    """
                    SELECT id, incident_code, title, status::text AS status,
                           severity_level::text AS severity_level,
                           ST_Y(COALESCE(centroid_location, initial_location)::geometry) AS inc_lat,
                           ST_X(COALESCE(centroid_location, initial_location)::geometry) AS inc_lon
                    FROM public.incidents
                    WHERE id = :iid
                    FOR UPDATE
                    """
                ),
                {"iid": payload.incident_id},
            ).mappings().first()
            if inc is None:
                raise NotFoundError("Incident not found.")
            if inc["status"] in ("closed", "duplicate_merged"):
                raise ConflictError(f"Incident '{inc['incident_code']}' is already '{inc['status']}'.")
            if principal.role_code != "system_admin" and not self._department_has_incident_access(
                conn, incident_id=payload.incident_id, department_id=team["department_id"]
            ):
                raise ForbiddenError("Not authorized to dispatch a team to an incident outside your department.")

            linked_res = conn.execute(
                text(
                    """
                    SELECT id, resource_code, name, status::text AS status, available_quantity,
                           ST_Y(COALESCE(current_location, home_location)::geometry) AS res_lat,
                           ST_X(COALESCE(current_location, home_location)::geometry) AS res_lon
                    FROM public.resources
                    WHERE rescue_team_id = :tid
                    FOR UPDATE
                    """
                ),
                {"tid": team["id"]},
            ).mappings().first()

            if linked_res is not None and int(linked_res["available_quantity"]) > 0 and linked_res["status"] in ("available", "reserved"):
                new_avail = int(linked_res["available_quantity"]) - 1
                conn.execute(
                    text(
                        """
                        UPDATE public.resources
                        SET available_quantity = :navail,
                            status = CAST(:nstatus AS public.resource_status),
                            version = version + 1
                        WHERE id = :rid
                        """
                    ),
                    {
                        "navail": new_avail,
                        "nstatus": "deployed" if new_avail <= 0 else linked_res["status"],
                        "rid": linked_res["id"],
                    },
                )
                conn.execute(
                    text(
                        """
                        INSERT INTO public.resource_availability_records (
                            resource_id, incident_id, availability_state, quantity,
                            reservation_token, is_active, recorded_by_profile_id, notes
                        )
                        VALUES (
                            :rid, :iid, 'committed_reserved', 1,
                            :tok, TRUE, :actor, :notes
                        )
                        """
                    ),
                    {
                        "rid": linked_res["id"],
                        "iid": inc["id"],
                        "tok": uuid.uuid4(),
                        "actor": principal.profile_id,
                        "notes": f"Direct team assignment ({team['team_code']}): {payload.instructions.strip()}",
                    },
                )

            origin_lat = float((linked_res and linked_res["res_lat"]) or team["team_lat"] or 17.7118)
            origin_lon = float((linked_res and linked_res["res_lon"]) or team["team_lon"] or 83.3025)
            inc_lat = float(inc["inc_lat"] or 17.6868)
            inc_lon = float(inc["inc_lon"] or 83.2185)

            route_info = self._osrm.get_route_geometry(
                origin_lat=origin_lat,
                origin_lon=origin_lon,
                dest_lat=inc_lat,
                dest_lon=inc_lon,
            )

            sev = str(inc["severity_level"] or "moderate")
            prio = payload.priority_level.value if payload.priority_level is not None else (
                "critical" if sev in ("critical", "extreme") else ("high" if sev == "high" else "normal")
            )
            mission_code = f"MIS-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

            mission_id = conn.execute(
                text(
                    """
                    INSERT INTO public.rescue_missions (
                        mission_code, incident_id, department_id, rescue_team_id,
                        lead_personnel_id, resource_id, mission_status, priority_level,
                        target_location, instructions, approved_by_profile_id, approved_at,
                        route_geometry, estimated_distance_m, estimated_duration_s,
                        route_source, dispatched_at
                    )
                    VALUES (
                        :mcode, :iid, :did, :tid,
                        :lpid, :rid, 'assigned', CAST(:prio AS public.priority_level),
                        ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                        :instr, :actor, :now_ts,
                        CAST(:rgeom AS jsonb), :dist_m, :dur_s,
                        :rsrc, :now_ts
                    )
                    RETURNING id
                    """
                ),
                {
                    "mcode": mission_code,
                    "iid": inc["id"],
                    "did": team["department_id"],
                    "tid": team["id"],
                    "lpid": team["lead_personnel_id"],
                    "rid": linked_res["id"] if linked_res else None,
                    "prio": prio,
                    "lon": inc_lon,
                    "lat": inc_lat,
                    "instr": payload.instructions.strip(),
                    "actor": principal.profile_id,
                    "now_ts": now,
                    "rgeom": json.dumps(route_info["route_geometry"]) if route_info["route_geometry"] else None,
                    "dist_m": route_info["travel_distance_m"],
                    "dur_s": route_info["travel_duration_s"],
                    "rsrc": route_info["route_source"],
                },
            ).scalar_one()

            conn.execute(
                text(
                    """
                    INSERT INTO public.mission_updates (
                        mission_id, updated_by_profile_id, previous_status, new_status,
                        summary, field_notes
                    )
                    VALUES (
                        :mid, :actor, NULL, 'assigned',
                        :summary, CAST(:fnotes AS jsonb)
                    )
                    """
                ),
                {
                    "mid": mission_id,
                    "actor": principal.profile_id,
                    "summary": f"Mission {mission_code} directly assigned to Rescue Team {team['team_code']} ({team['name']}).",
                    "fnotes": json.dumps({"assignment_mode": "direct_team_dispatch", "rescue_team_id": str(team["id"])}),
                },
            )

            conn.execute(
                text(
                    """
                    UPDATE public.rescue_teams
                    SET status = 'deployed'::public.team_status,
                        updated_at = :now_ts
                    WHERE id = :tid
                    """
                ),
                {"tid": team["id"], "now_ts": now},
            )

            conn.execute(
                text(
                    """
                    UPDATE public.incidents
                    SET status = CASE
                        WHEN status IN ('reported', 'classified', 'awaiting_claim', 'claimed')
                            THEN 'dispatching'::public.incident_status
                        ELSE status
                    END
                    WHERE id = :iid
                    """
                ),
                {"iid": inc["id"]},
            )

            team_profiles = conn.execute(
                text(
                    "SELECT profile_id FROM public.rescue_personnel WHERE team_id = :tid AND is_active = TRUE"
                ),
                {"tid": team["id"]},
            ).scalars().all()
            for prof_id in team_profiles:
                self._insert_notification(
                    conn,
                    recipient_profile_id=prof_id,
                    alert_scope="targeted",
                    notification_type="mission_assigned",
                    severity="high",
                    title=f"Mission Assigned: {mission_code}",
                    body=f"{inc['incident_code']} — {inc['title']}. {payload.instructions.strip()}",
                    entity_type="rescue_mission",
                    entity_id=mission_id,
                    reason=f"Direct departmental assignment to team {team['team_code']}",
                    triggered_by_dept_id=team["department_id"],
                    dedup_key=f"mission:{mission_id}:profile:{prof_id}:assigned",
                )

            self._insert_audit(
                conn,
                principal=principal,
                action="rescue_team_direct_assigned",
                entity_type="rescue_mission",
                entity_id=mission_id,
                metadata={
                    "mission_code": mission_code,
                    "incident_id": str(inc["id"]),
                    "rescue_team_id": str(team["id"]),
                    "rescue_team_code": team["team_code"],
                    "instructions": payload.instructions.strip(),
                },
            )

        if payload.trigger_reoptimization:
            self._alloc.try_coalesced_reoptimization(
                trigger_event=f"direct_team_assigned:{team['team_code']}",
                principal=principal,
                include_simulated=True,
            )

        return self.get_mission_detail(mission_id=mission_id, principal=principal)

    # -------------------------------------------------------------------------
    # 2. Rescue Missions List, Detail, Lifecycle, Telemetry, Verification, Close
    # -------------------------------------------------------------------------

    def _hydrate_mission_row(
        self, conn: Connection, row: Any
    ) -> Phase4MissionSummaryResponse:
        latest_loc = self._latest_team_location(
            conn,
            rescue_team_id=row["rescue_team_id"],
            mission_id=row["id"],
        )
        return Phase4MissionSummaryResponse(
            id=row["id"],
            mission_code=row["mission_code"],
            incident_id=row["incident_id"],
            incident_code=row["incident_code"],
            incident_title=row["incident_title"],
            hazard_type=HazardType(row["hazard_type"]) if row["hazard_type"] else None,
            severity_level=SeverityLevel(row["severity_level"]) if row["severity_level"] else None,
            urgency_score=float(row["urgency_score"]) if row["urgency_score"] is not None else None,
            department_id=row["department_id"],
            department_code=row["department_code"],
            department_name=row["department_name"],
            rescue_team_id=row["rescue_team_id"],
            rescue_team_code=row["rescue_team_code"],
            rescue_team_name=row["rescue_team_name"],
            resource_id=row["resource_id"],
            resource_code=row["resource_code"],
            resource_name=row["resource_name"],
            allocation_plan_id=row["allocation_plan_id"],
            allocation_assignment_id=row["allocation_assignment_id"],
            mission_status=MissionStatus(row["mission_status"]),
            priority_level=PriorityLevel(row["priority_level"]),
            target_location=GeoPoint(
                latitude=float(row["target_lat"]),
                longitude=float(row["target_lon"]),
            ),
            instructions=row["instructions"],
            estimated_distance_m=row["estimated_distance_m"],
            estimated_duration_s=row["estimated_duration_s"],
            route_source=row["route_source"],
            completion_verified_at=row["completion_verified_at"],
            dispatched_at=row["dispatched_at"],
            arrived_at=row["arrived_at"],
            completed_at=row["completed_at"],
            created_at=row["created_at"],
            latest_team_location=latest_loc,
        )

    def _mission_select_sql(self) -> str:
        return """
            SELECT rm.id, rm.mission_code, rm.incident_id, rm.allocation_plan_id,
                   rm.allocation_assignment_id, rm.department_id, rm.rescue_team_id,
                   rm.resource_id, rm.mission_status::text AS mission_status,
                   rm.priority_level::text AS priority_level,
                   ST_Y(rm.target_location::geometry) AS target_lat,
                   ST_X(rm.target_location::geometry) AS target_lon,
                   rm.instructions, rm.route_geometry, rm.estimated_distance_m,
                   rm.estimated_duration_s, rm.route_source,
                   rm.completion_verified_at, rm.verification_notes,
                   rm.dispatched_at, rm.arrived_at, rm.completed_at, rm.created_at,
                   i.incident_code, i.title AS incident_title, i.summary AS incident_summary,
                   i.hazard_type::text AS hazard_type, i.severity_level::text AS severity_level,
                   uar.urgency_score,
                   d.code AS department_code, d.name AS department_name,
                   rt.team_code AS rescue_team_code, rt.name AS rescue_team_name,
                   r.resource_code, r.name AS resource_name
            FROM public.rescue_missions rm
            JOIN public.incidents i ON i.id = rm.incident_id
            JOIN public.departments d ON d.id = rm.department_id
            LEFT JOIN public.rescue_teams rt ON rt.id = rm.rescue_team_id
            LEFT JOIN public.resources r ON r.id = rm.resource_id
            LEFT JOIN public.urgency_assessment_records uar
              ON uar.incident_id = i.id AND uar.is_current = TRUE
        """

    def list_missions(
        self,
        *,
        principal: AuthenticatedPrincipal,
        status_filter: str | None = None,
        incident_id: UUID | None = None,
        limit: int = 50,
    ) -> list[Phase4MissionSummaryResponse]:
        if principal.scope not in (RoleScope.DEPARTMENT, RoleScope.RESCUE, RoleScope.SYSTEM):
            raise ForbiddenError("Mission records are restricted to departmental and rescue personnel.")

        engine = self._require_engine()
        with engine.connect() as conn:
            where = ["1=1"]
            params: dict[str, Any] = {"lim": limit}
            if principal.scope == RoleScope.RESCUE:
                if principal.assigned_rescue_team is None:
                    return []
                where.append("rm.rescue_team_id = :tid")
                params["tid"] = principal.assigned_rescue_team.id
            elif principal.scope == RoleScope.DEPARTMENT:
                if principal.department_id is None:
                    raise ForbiddenError("Department assignment required.")
                where.append(
                    """
                    (
                        rm.department_id = :did
                        OR i.primary_department_id = :did
                        OR EXISTS (
                            SELECT 1 FROM public.incident_claims ic
                            WHERE ic.incident_id = rm.incident_id AND ic.department_id = :did AND ic.claim_status = 'active'
                        )
                        OR EXISTS (
                            SELECT 1 FROM public.supporting_department_assignments sda
                            WHERE sda.incident_id = rm.incident_id AND sda.department_id = :did
                              AND sda.assignment_status IN ('requested', 'accepted', 'active')
                        )
                    )
                    """
                )
                params["did"] = principal.department_id

            if status_filter:
                where.append("rm.mission_status = CAST(:mstatus AS public.mission_status)")
                params["mstatus"] = status_filter
            if incident_id:
                where.append("rm.incident_id = :iid")
                params["iid"] = incident_id

            rows = conn.execute(
                text(
                    self._mission_select_sql()
                    + " WHERE "
                    + " AND ".join(where)
                    + " ORDER BY rm.created_at DESC LIMIT :lim"
                ),
                params,
            ).mappings().all()
            return [self._hydrate_mission_row(conn, row) for row in rows]

    def _assert_can_view_mission(
        self, conn: Connection, *, mission_row: Any, principal: AuthenticatedPrincipal
    ) -> None:
        if principal.role_code == "system_admin":
            return
        if principal.scope == RoleScope.RESCUE:
            if (
                principal.assigned_rescue_team is not None
                and mission_row["rescue_team_id"] == principal.assigned_rescue_team.id
            ):
                return
            raise ForbiddenError("You can access only missions assigned to your rescue team.")
        if principal.scope == RoleScope.DEPARTMENT and principal.department_id is not None:
            if mission_row["department_id"] == principal.department_id or self._department_has_incident_access(
                conn, incident_id=mission_row["incident_id"], department_id=principal.department_id
            ):
                return
        raise ForbiddenError("Insufficient permissions to view this mission.")

    def get_mission_detail(
        self, *, mission_id: UUID, principal: AuthenticatedPrincipal
    ) -> Phase4MissionDetailResponse:
        engine = self._require_engine()
        with engine.connect() as conn:
            row = conn.execute(
                text(self._mission_select_sql() + " WHERE rm.id = :mid"),
                {"mid": mission_id},
            ).mappings().first()
            if row is None:
                raise NotFoundError("Rescue mission not found.")
            self._assert_can_view_mission(conn, mission_row=row, principal=principal)

            base = self._hydrate_mission_row(conn, row)
            upd_rows = conn.execute(
                text(
                    """
                    SELECT id, mission_id, updated_by_profile_id,
                           previous_status::text AS previous_status,
                           new_status::text AS new_status,
                           summary, casualties_assisted, field_notes, media_urls, recorded_at
                    FROM public.mission_updates
                    WHERE mission_id = :mid
                    ORDER BY recorded_at DESC
                    LIMIT 50
                    """
                ),
                {"mid": mission_id},
            ).mappings().all()
            updates = [
                MissionUpdateResponse(
                    id=u["id"],
                    mission_id=u["mission_id"],
                    updated_by_profile_id=u["updated_by_profile_id"],
                    previous_status=MissionStatus(u["previous_status"]) if u["previous_status"] else None,
                    new_status=MissionStatus(u["new_status"]),
                    summary=u["summary"],
                    casualties_assisted=u["casualties_assisted"],
                    field_notes=dict(u["field_notes"] or {}),
                    media_urls=list(u["media_urls"] or []),
                    recorded_at=u["recorded_at"],
                )
                for u in upd_rows
            ]

            sup_rows = conn.execute(
                text(
                    """
                    SELECT DISTINCT rm.id AS mission_id, rm.rescue_team_id
                    FROM public.rescue_missions rm
                    WHERE rm.incident_id = :iid
                      AND rm.id <> :mid
                      AND rm.rescue_team_id IS NOT NULL
                      AND rm.mission_status IN ('assigned', 'acknowledged', 'en_route', 'on_scene', 'in_progress')
                    """
                ),
                {"iid": row["incident_id"], "mid": mission_id},
            ).mappings().all()
            supporting_teams: list[TeamLocationSnapshotResponse] = []
            for s in sup_rows:
                snap = self._latest_team_location(
                    conn, rescue_team_id=s["rescue_team_id"], mission_id=s["mission_id"]
                )
                if snap is not None:
                    supporting_teams.append(snap)

            return Phase4MissionDetailResponse(
                **base.model_dump(),
                incident_summary=row["incident_summary"],
                route_geometry=row["route_geometry"],
                verification_notes=row["verification_notes"],
                updates=updates,
                supporting_teams=supporting_teams,
            )

    def transition_mission_status(
        self,
        *,
        mission_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: MissionStatusTransitionRequest,
    ) -> Phase4MissionDetailResponse:
        raw_target = payload.new_status
        mapped_status = (
            "on_scene"
            if raw_target == "arrived"
            else ("aborted" if raw_target == "unable_to_respond" else raw_target)
        )
        notes = dict(payload.field_notes or {})
        if raw_target == "unable_to_respond":
            notes["unable_to_respond"] = True

        engine = self._require_engine()
        now = payload.recorded_at or _utc_now()
        should_reopt = False

        with engine.begin() as conn:
            m = conn.execute(
                text(
                    """
                    SELECT id, mission_code, incident_id, department_id, rescue_team_id,
                           resource_id, allocation_assignment_id,
                           mission_status::text AS mission_status
                    FROM public.rescue_missions
                    WHERE id = :mid
                    FOR UPDATE
                    """
                ),
                {"mid": mission_id},
            ).mappings().first()
            if m is None:
                raise NotFoundError("Rescue mission not found.")
            self._assert_can_view_mission(conn, mission_row=m, principal=principal)

            prev = m["mission_status"]
            if prev in ("completed", "aborted", "failed") and mapped_status != prev:
                raise ConflictError(f"Mission {m['mission_code']} is already '{prev}' and cannot transition.")

            conn.execute(
                text(
                    """
                    UPDATE public.rescue_missions
                    SET mission_status = CAST(:nstatus AS public.mission_status),
                        dispatched_at = CASE
                            WHEN :nstatus IN ('en_route', 'on_scene', 'in_progress') AND dispatched_at IS NULL
                                THEN :now_ts ELSE dispatched_at END,
                        arrived_at = CASE
                            WHEN :nstatus IN ('on_scene', 'in_progress') AND arrived_at IS NULL
                                THEN :now_ts ELSE arrived_at END,
                        completed_at = CASE
                            WHEN :nstatus = 'completed' AND completed_at IS NULL
                                THEN :now_ts ELSE completed_at END
                    WHERE id = :mid
                    """
                ),
                {"nstatus": mapped_status, "now_ts": now, "mid": mission_id},
            )

            conn.execute(
                text(
                    """
                    INSERT INTO public.mission_updates (
                        mission_id, updated_by_profile_id, previous_status, new_status,
                        summary, casualties_assisted, field_notes, recorded_at
                    )
                    VALUES (
                        :mid, :actor, CAST(:pstatus AS public.mission_status),
                        CAST(:nstatus AS public.mission_status),
                        :summary, :cas, CAST(:fnotes AS jsonb), :now_ts
                    )
                    """
                ),
                {
                    "mid": mission_id,
                    "actor": principal.profile_id,
                    "pstatus": prev,
                    "nstatus": mapped_status,
                    "summary": payload.summary.strip(),
                    "cas": payload.casualties_assisted,
                    "fnotes": json.dumps(notes, default=str),
                    "now_ts": now,
                },
            )

            if mapped_status in ("en_route", "on_scene", "in_progress"):
                if m["rescue_team_id"] is not None:
                    conn.execute(
                        text("UPDATE public.rescue_teams SET status = 'deployed' WHERE id = :tid"),
                        {"tid": m["rescue_team_id"]},
                    )
                if m["resource_id"] is not None:
                    conn.execute(
                        text(
                            """
                            UPDATE public.resource_availability_records
                            SET availability_state = 'deployed'
                            WHERE resource_id = :rid AND incident_id = :iid AND is_active = TRUE
                            """
                        ),
                        {"rid": m["resource_id"], "iid": m["incident_id"]},
                    )
                    conn.execute(
                        text(
                            """
                            UPDATE public.resources
                            SET status = CASE WHEN available_quantity = 0 THEN 'deployed'::public.resource_status ELSE status END
                            WHERE id = :rid
                            """
                        ),
                        {"rid": m["resource_id"]},
                    )
                conn.execute(
                    text(
                        """
                        UPDATE public.incidents
                        SET status = CASE
                            WHEN status IN ('reported', 'classified', 'awaiting_claim', 'claimed', 'dispatching')
                                THEN 'active'::public.incident_status
                            ELSE status
                        END
                        WHERE id = :iid
                        """
                    ),
                    {"iid": m["incident_id"]},
                )

            elif mapped_status == "aborted":
                # Inability to respond: release reservation and notify department for reoptimization
                if m["resource_id"] is not None:
                    rel_qty = conn.execute(
                        text(
                            """
                            WITH rel AS (
                                UPDATE public.resource_availability_records
                                SET is_active = FALSE, valid_until = :now_ts
                                WHERE resource_id = :rid AND incident_id = :iid AND is_active = TRUE
                                RETURNING quantity
                            )
                            SELECT COALESCE(SUM(quantity), 0) FROM rel
                            """
                        ),
                        {"rid": m["resource_id"], "iid": m["incident_id"], "now_ts": now},
                    ).scalar_one()
                    if int(rel_qty) > 0:
                        conn.execute(
                            text(
                                """
                                UPDATE public.resources
                                SET available_quantity = LEAST(total_quantity, available_quantity + :rqty),
                                    status = 'available'::public.resource_status,
                                    version = version + 1
                                WHERE id = :rid
                                """
                            ),
                            {"rqty": int(rel_qty), "rid": m["resource_id"]},
                        )
                if m["rescue_team_id"] is not None:
                    conn.execute(
                        text("UPDATE public.rescue_teams SET status = 'standby' WHERE id = :tid"),
                        {"tid": m["rescue_team_id"]},
                    )
                should_reopt = True

            notif_title = (
                f"Mission {m['mission_code']} Completed (Pending Verification)"
                if mapped_status == "completed"
                else (
                    f"Rescue Team Unable to Respond: {m['mission_code']}"
                    if raw_target == "unable_to_respond"
                    else f"Mission {m['mission_code']}: {mapped_status}"
                )
            )
            self._insert_notification(
                conn,
                recipient_dept_id=m["department_id"],
                alert_scope="targeted",
                notification_type="mission_status_changed",
                severity="critical" if raw_target == "unable_to_respond" else "info",
                title=notif_title,
                body=payload.summary.strip(),
                entity_type="rescue_mission",
                entity_id=mission_id,
                reason=f"Mission status updated to {raw_target}",
                triggered_by_dept_id=m["department_id"],
                dedup_key=f"mission:{mission_id}:status:{mapped_status}:{uuid.uuid4().hex[:6]}",
            )
            self._insert_audit(
                conn,
                principal=principal,
                action="rescue_mission_status_updated",
                entity_type="rescue_mission",
                entity_id=mission_id,
                metadata={
                    "previous_status": prev,
                    "new_status": mapped_status,
                    "raw_status": raw_target,
                    "summary": payload.summary.strip(),
                },
            )

        if should_reopt:
            self._alloc.try_coalesced_reoptimization(
                trigger_event=f"mission_unable_to_respond:{mission_id}",
                principal=principal,
                include_simulated=True,
            )

        return self.get_mission_detail(mission_id=mission_id, principal=principal)

    def verify_mission_completion(
        self,
        *,
        mission_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: MissionVerifyCompleteRequest,
    ) -> Phase4MissionDetailResponse:
        if principal.role_code != "system_admin":
            if (
                principal.scope != RoleScope.DEPARTMENT
                or principal.department_id is None
                or "mission:dispatch_department" not in principal.permissions
            ):
                raise ForbiddenError("Only authorized departmental personnel can verify mission completion.")

        engine = self._require_engine()
        now = _utc_now()
        with engine.begin() as conn:
            m = conn.execute(
                text(
                    """
                    SELECT id, mission_code, incident_id, department_id, rescue_team_id,
                           resource_id, allocation_assignment_id,
                           mission_status::text AS mission_status, completion_verified_at
                    FROM public.rescue_missions
                    WHERE id = :mid
                    FOR UPDATE
                    """
                ),
                {"mid": mission_id},
            ).mappings().first()
            if m is None:
                raise NotFoundError("Rescue mission not found.")
            if principal.role_code != "system_admin" and m["department_id"] != principal.department_id:
                raise ForbiddenError("Only the responsible department may verify mission completion.")
            if m["mission_status"] != "completed":
                raise ConflictError("Mission must be reported 'completed' before verification.")

            conn.execute(
                text(
                    """
                    UPDATE public.rescue_missions
                    SET completion_verified_by_profile_id = :actor,
                        completion_verified_at = COALESCE(completion_verified_at, :now_ts),
                        verification_notes = :vnotes
                    WHERE id = :mid
                    """
                ),
                {
                    "actor": principal.profile_id,
                    "now_ts": now,
                    "vnotes": payload.verification_notes.strip(),
                    "mid": mission_id,
                },
            )

            if payload.release_resources and m["resource_id"] is not None:
                rel_qty = conn.execute(
                    text(
                        """
                        WITH rel AS (
                            UPDATE public.resource_availability_records
                            SET is_active = FALSE, valid_until = :now_ts
                            WHERE resource_id = :rid AND incident_id = :iid AND is_active = TRUE
                            RETURNING quantity
                        )
                        SELECT COALESCE(SUM(quantity), 0) FROM rel
                        """
                    ),
                    {"rid": m["resource_id"], "iid": m["incident_id"], "now_ts": now},
                ).scalar_one()
                if int(rel_qty) > 0:
                    conn.execute(
                        text(
                            """
                            UPDATE public.resources
                            SET available_quantity = LEAST(total_quantity, available_quantity + :rqty),
                                status = 'available'::public.resource_status,
                                version = version + 1
                            WHERE id = :rid
                            """
                        ),
                        {"rqty": int(rel_qty), "rid": m["resource_id"]},
                    )

            if m["rescue_team_id"] is not None:
                conn.execute(
                    text("UPDATE public.rescue_teams SET status = 'standby' WHERE id = :tid"),
                    {"tid": m["rescue_team_id"]},
                )

            if m["allocation_assignment_id"] is not None:
                conn.execute(
                    text(
                        "UPDATE public.allocation_assignments SET assignment_status = 'completed' WHERE id = :aid"
                    ),
                    {"aid": m["allocation_assignment_id"]},
                )

            self._insert_audit(
                conn,
                principal=principal,
                action="rescue_mission_verified_and_released",
                entity_type="rescue_mission",
                entity_id=mission_id,
                metadata={
                    "mission_code": m["mission_code"],
                    "released_resources": payload.release_resources,
                    "verification_notes": payload.verification_notes.strip(),
                },
            )

        if payload.trigger_reoptimization:
            self._alloc.try_coalesced_reoptimization(
                trigger_event=f"mission_verified_resource_released:{mission_id}",
                principal=principal,
                include_simulated=True,
            )

        return self.get_mission_detail(mission_id=mission_id, principal=principal)

    def record_mission_telemetry(
        self,
        *,
        mission_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: MissionTelemetryIngestRequest,
    ) -> TeamLocationSnapshotResponse:
        if principal.scope not in (RoleScope.RESCUE, RoleScope.DEPARTMENT, RoleScope.SYSTEM):
            raise ForbiddenError("Telemetry transmission restricted to active rescue personnel.")

        engine = self._require_engine()
        rec_at = _ensure_utc(payload.recorded_at or _utc_now())

        with engine.begin() as conn:
            m = conn.execute(
                text(
                    """
                    SELECT rm.id, rm.mission_status::text AS mission_status,
                           rm.rescue_team_id, rm.resource_id,
                           rt.team_code, rt.name AS team_name
                    FROM public.rescue_missions rm
                    LEFT JOIN public.rescue_teams rt ON rt.id = rm.rescue_team_id
                    WHERE rm.id = :mid
                    """
                ),
                {"mid": mission_id},
            ).mappings().first()
            if m is None:
                raise NotFoundError("Rescue mission not found.")
            if principal.scope == RoleScope.RESCUE:
                if (
                    principal.assigned_rescue_team is None
                    or m["rescue_team_id"] != principal.assigned_rescue_team.id
                ):
                    raise ForbiddenError("Telemetry can only be transmitted for your assigned mission.")
            if m["mission_status"] not in _ACTIVE_MISSION_STATES:
                raise ConflictError(
                    f"Mission tracking stopped because status is '{m['mission_status']}'."
                )

            team_id = m["rescue_team_id"] or (
                principal.assigned_rescue_team.id if principal.assigned_rescue_team else None
            )
            pers_id = conn.execute(
                text("SELECT id FROM public.rescue_personnel WHERE profile_id = :pid LIMIT 1"),
                {"pid": principal.profile_id},
            ).scalar_one_or_none()

            conn.execute(
                text(
                    """
                    INSERT INTO public.location_updates (
                        rescue_team_id, rescue_personnel_id, mission_id, resource_id,
                        location, heading_deg, speed_mps, accuracy_m, recorded_at
                    )
                    VALUES (
                        :tid, :pers, :mid, :rid,
                        ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                        :hdg, :spd, :acc, :rec_at
                    )
                    """
                ),
                {
                    "tid": team_id,
                    "pers": pers_id,
                    "mid": mission_id,
                    "rid": m["resource_id"],
                    "lon": payload.location.longitude,
                    "lat": payload.location.latitude,
                    "hdg": payload.heading_deg,
                    "spd": payload.speed_mps,
                    "acc": payload.accuracy_m,
                    "rec_at": rec_at,
                },
            )
            if team_id is not None:
                conn.execute(
                    text(
                        """
                        UPDATE public.rescue_teams
                        SET current_location = ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
                        WHERE id = :tid
                        """
                    ),
                    {"lon": payload.location.longitude, "lat": payload.location.latitude, "tid": team_id},
                )
            if m["resource_id"] is not None:
                conn.execute(
                    text(
                        """
                        UPDATE public.resources
                        SET current_location = ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                            location_updated_at = :rec_at
                        WHERE id = :rid
                        """
                    ),
                    {
                        "lon": payload.location.longitude,
                        "lat": payload.location.latitude,
                        "rec_at": rec_at,
                        "rid": m["resource_id"],
                    },
                )

        age_s = max(0, int((_utc_now() - rec_at).total_seconds()))
        return TeamLocationSnapshotResponse(
            rescue_team_id=team_id,
            team_code=m["team_code"],
            team_name=m["team_name"],
            mission_id=mission_id,
            location=payload.location,
            accuracy_m=payload.accuracy_m,
            heading_deg=payload.heading_deg,
            speed_mps=payload.speed_mps,
            recorded_at=rec_at,
            age_seconds=age_s,
            is_stale=age_s > _STALE_GPS_SECONDS,
        )

    def close_incident(
        self,
        *,
        incident_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: IncidentClosureRequest,
    ) -> IncidentClosureResponse:
        if principal.role_code != "system_admin":
            if (
                principal.scope != RoleScope.DEPARTMENT
                or principal.department_id is None
                or "incident:verify" not in principal.permissions
            ):
                raise ForbiddenError("Department verification authorization required to close an incident.")

        engine = self._require_engine()
        now = _utc_now()
        released_count = 0

        with engine.begin() as conn:
            inc = conn.execute(
                text(
                    """
                    SELECT id, incident_code, primary_department_id, status::text AS status
                    FROM public.incidents
                    WHERE id = :iid
                    FOR UPDATE
                    """
                ),
                {"iid": incident_id},
            ).mappings().first()
            if inc is None:
                raise NotFoundError("Incident not found.")
            if inc["status"] == "closed":
                raise ConflictError(f"Incident {inc['incident_code']} is already closed.")
            if (
                principal.role_code != "system_admin"
                and (
                    principal.department_id is None
                    or not self._department_has_incident_access(
                        conn, incident_id=incident_id, department_id=principal.department_id
                    )
                )
            ):
                raise ForbiddenError("Your department does not have operational authority on this incident.")

            unresolved = conn.execute(
                text(
                    """
                    SELECT mission_code, mission_status::text AS mission_status, completion_verified_at
                    FROM public.rescue_missions
                    WHERE incident_id = :iid
                      AND (
                          mission_status IN ('assigned', 'acknowledged', 'en_route', 'on_scene', 'in_progress')
                          OR (mission_status = 'completed' AND completion_verified_at IS NULL)
                      )
                    """
                ),
                {"iid": incident_id},
            ).mappings().all()
            if unresolved:
                details = ", ".join(
                    f"{u['mission_code']} ({u['mission_status']}"
                    f"{', unverified' if u['mission_status'] == 'completed' and u['completion_verified_at'] is None else ''})"
                    for u in unresolved
                )
                raise ConflictError(
                    f"Cannot close incident {inc['incident_code']} while missions remain unresolved: {details}"
                )

            # Release any remaining active resource availability reservations linked to incident
            rel_rows = conn.execute(
                text(
                    """
                    UPDATE public.resource_availability_records
                    SET is_active = FALSE, valid_until = :now_ts
                    WHERE incident_id = :iid AND is_active = TRUE
                    RETURNING resource_id, quantity
                    """
                ),
                {"iid": incident_id, "now_ts": now},
            ).mappings().all()
            for r in rel_rows:
                released_count += 1
                conn.execute(
                    text(
                        """
                        UPDATE public.resources
                        SET available_quantity = LEAST(total_quantity, available_quantity + :qty),
                            status = 'available'::public.resource_status,
                            version = version + 1
                        WHERE id = :rid
                        """
                    ),
                    {"qty": int(r["quantity"]), "rid": r["resource_id"]},
                )

            conn.execute(
                text(
                    """
                    UPDATE public.resource_requests
                    SET transfer_status = 'released', released_at = :now_ts
                    WHERE incident_id = :iid AND transfer_status IN ('accepted', 'partially_accepted')
                    """
                ),
                {"iid": incident_id, "now_ts": now},
            )

            conn.execute(
                text(
                    """
                    UPDATE public.incidents
                    SET status = 'closed'::public.incident_status,
                        resolved_at = COALESCE(resolved_at, :now_ts),
                        closed_by_profile_id = :actor,
                        closed_at = :now_ts,
                        closure_notes = :cnotes,
                        version = version + 1
                    WHERE id = :iid
                    """
                ),
                {
                    "iid": incident_id,
                    "now_ts": now,
                    "actor": principal.profile_id,
                    "cnotes": payload.closure_notes.strip(),
                },
            )
            conn.execute(
                text(
                    "UPDATE public.incident_claims SET claim_status = 'completed' WHERE incident_id = :iid AND claim_status = 'active'"
                ),
                {"iid": incident_id},
            )
            conn.execute(
                text(
                    "UPDATE public.supporting_department_assignments SET assignment_status = 'completed' WHERE incident_id = :iid AND assignment_status IN ('accepted', 'active')"
                ),
                {"iid": incident_id},
            )

            self._insert_audit(
                conn,
                principal=principal,
                action="incident_closed_and_resources_released",
                entity_type="incident",
                entity_id=incident_id,
                metadata={
                    "incident_code": inc["incident_code"],
                    "closure_notes": payload.closure_notes.strip(),
                    "released_resources_count": released_count,
                },
            )

        if payload.trigger_reoptimization:
            self._alloc.try_coalesced_reoptimization(
                trigger_event=f"incident_closed:{inc['incident_code']}",
                principal=principal,
                include_simulated=True,
            )

        return IncidentClosureResponse(
            incident_id=incident_id,
            incident_code=inc["incident_code"],
            status="closed",
            closed_by_profile_id=principal.profile_id,
            closed_at=now,
            closure_notes=payload.closure_notes.strip(),
            released_resources_count=released_count,
            reoptimization_triggered=payload.trigger_reoptimization,
        )

    # -------------------------------------------------------------------------
    # 3. Interactive MapLibre GIS Layers (Amendment A03 Enforced)
    # -------------------------------------------------------------------------

    def list_departmental_map_layers(
        self,
        *,
        principal: AuthenticatedPrincipal,
        hazard_type: str | None = None,
        severity: str | None = None,
        status_filter: str | None = None,
    ) -> DepartmentalMapLayersResponse:
        if principal.scope != RoleScope.DEPARTMENT or principal.department_id is None:
            raise ForbiddenError("Departmental GIS layers require authorized departmental membership.")

        engine = self._require_engine()
        with engine.connect() as conn:
            dept_anchor = conn.execute(
                text(
                    """
                    SELECT ST_Y(headquarters_location::geometry) AS lat,
                           ST_X(headquarters_location::geometry) AS lon
                    FROM public.departments WHERE id = :did
                    """
                ),
                {"did": principal.department_id},
            ).mappings().first()
            center = (
                GeoPoint(latitude=float(dept_anchor["lat"]), longitude=float(dept_anchor["lon"]))
                if dept_anchor and dept_anchor["lat"] is not None
                else GeoPoint(latitude=17.6868, longitude=83.2185)
            )

            inc_where = [
                """
                (
                    i.primary_department_id = :did
                    OR i.is_all_department_broadcast = TRUE
                    OR EXISTS (SELECT 1 FROM public.incident_department_states dis WHERE dis.incident_id = i.id AND dis.department_id = :did)
                    OR EXISTS (SELECT 1 FROM public.incident_claims ic WHERE ic.incident_id = i.id AND ic.department_id = :did AND ic.claim_status = 'active')
                    OR EXISTS (SELECT 1 FROM public.supporting_department_assignments sda WHERE sda.incident_id = i.id AND sda.department_id = :did)
                )
                """,
                "i.status <> 'duplicate_merged'",
            ]
            params: dict[str, Any] = {"did": principal.department_id}
            if hazard_type:
                inc_where.append("i.hazard_type = CAST(:ht AS public.hazard_type)")
                params["ht"] = hazard_type
            if severity:
                inc_where.append("i.severity_level = CAST(:sev AS public.severity_level)")
                params["sev"] = severity
            if status_filter:
                inc_where.append("i.status = CAST(:st AS public.incident_status)")
                params["st"] = status_filter

            inc_rows = conn.execute(
                text(
                    f"""
                    SELECT i.id, i.incident_code, i.title, i.hazard_type::text AS hazard_type,
                           i.severity_level::text AS severity_level, i.status::text AS status,
                           i.report_count, i.outside_city_boundary,
                           ST_Y(COALESCE(i.centroid_location, i.initial_location)::geometry) AS lat,
                           ST_X(COALESCE(i.centroid_location, i.initial_location)::geometry) AS lon,
                           d.code AS dept_code,
                           uar.urgency_score
                    FROM public.incidents i
                    LEFT JOIN public.departments d ON d.id = i.primary_department_id
                    LEFT JOIN public.urgency_assessment_records uar
                      ON uar.incident_id = i.id AND uar.is_current = TRUE
                    WHERE {' AND '.join(inc_where)}
                    ORDER BY uar.urgency_score DESC NULLS LAST, i.last_reported_at DESC
                    LIMIT 150
                    """
                ),
                params,
            ).mappings().all()

            incidents = [
                MapIncidentMarker(
                    incident_id=r["id"],
                    incident_code=r["incident_code"],
                    title=r["title"],
                    hazard_type=HazardType(r["hazard_type"]),
                    severity_level=SeverityLevel(r["severity_level"]),
                    status=r["status"],
                    urgency_score=float(r["urgency_score"]) if r["urgency_score"] is not None else None,
                    report_count=int(r["report_count"]),
                    location=GeoPoint(latitude=float(r["lat"]), longitude=float(r["lon"])),
                    primary_department_code=r["dept_code"],
                    outside_city_boundary=bool(r["outside_city_boundary"]),
                )
                for r in inc_rows
                if r["lat"] is not None and r["lon"] is not None
            ]

            res_rows = conn.execute(
                text(
                    """
                    SELECT r.id, r.resource_code, r.name, r.resource_type, r.status::text AS status,
                           r.available_quantity, r.total_quantity, r.is_simulated,
                           d.code AS dept_code,
                           ST_Y(COALESCE(r.current_location, r.home_location)::geometry) AS lat,
                           ST_X(COALESCE(r.current_location, r.home_location)::geometry) AS lon
                    FROM public.resources r
                    JOIN public.departments d ON d.id = r.owner_department_id
                    WHERE (r.owner_department_id = :did OR r.status = 'available')
                      AND d.is_active = TRUE
                    """
                ),
                {"did": principal.department_id},
            ).mappings().all()
            resources = [
                MapResourceMarker(
                    resource_id=r["id"],
                    resource_code=r["resource_code"],
                    name=r["name"],
                    resource_type=r["resource_type"],
                    status=r["status"],
                    owner_department_code=r["dept_code"],
                    available_quantity=int(r["available_quantity"]),
                    total_quantity=int(r["total_quantity"]),
                    location=GeoPoint(latitude=float(r["lat"]), longitude=float(r["lon"])),
                    is_simulated=bool(r["is_simulated"]),
                )
                for r in res_rows
                if r["lat"] is not None and r["lon"] is not None
            ]

            team_rows = conn.execute(
                text(
                    """
                    SELECT DISTINCT rt.id
                    FROM public.rescue_teams rt
                    LEFT JOIN public.rescue_missions rm ON rm.rescue_team_id = rt.id
                    WHERE (rt.department_id = :did AND rt.is_active = TRUE)
                       OR (
                           rm.id IS NOT NULL
                           AND rm.mission_status IN ('assigned', 'acknowledged', 'en_route', 'on_scene', 'in_progress')
                           AND EXISTS (
                               SELECT 1 FROM public.incidents i
                               WHERE i.id = rm.incident_id
                                 AND (i.primary_department_id = :did
                                      OR EXISTS (SELECT 1 FROM public.supporting_department_assignments sda
                                                 WHERE sda.incident_id = i.id AND sda.department_id = :did))
                           )
                       )
                    """
                ),
                {"did": principal.department_id},
            ).scalars().all()
            teams = [
                snap
                for tid in team_rows
                if (snap := self._latest_team_location(conn, rescue_team_id=tid)) is not None
            ]

            route_rows = conn.execute(
                text(
                    """
                    SELECT rm.id AS mission_id, rm.mission_code, rm.incident_id,
                           rt.team_code AS rescue_team_code,
                           rm.mission_status::text AS mission_status,
                           rm.route_source, rm.estimated_distance_m,
                           rm.estimated_duration_s, rm.route_geometry
                    FROM public.rescue_missions rm
                    LEFT JOIN public.rescue_teams rt ON rt.id = rm.rescue_team_id
                    WHERE rm.department_id = :did
                       OR EXISTS (
                           SELECT 1 FROM public.supporting_department_assignments sda
                           WHERE sda.incident_id = rm.incident_id AND sda.department_id = :did
                       )
                    ORDER BY rm.created_at DESC
                    LIMIT 50
                    """
                ),
                {"did": principal.department_id},
            ).mappings().all()
            routes = [
                MapRouteFeature(
                    mission_id=r["mission_id"],
                    mission_code=r["mission_code"],
                    incident_id=r["incident_id"],
                    rescue_team_code=r["rescue_team_code"],
                    mission_status=MissionStatus(r["mission_status"]),
                    route_source=r["route_source"],
                    estimated_distance_m=r["estimated_distance_m"],
                    estimated_duration_s=r["estimated_duration_s"],
                    route_geometry=r["route_geometry"],
                )
                for r in route_rows
            ]

        return DepartmentalMapLayersResponse(
            viewport_center=center,
            incidents=incidents,
            resources=resources,
            rescue_teams=teams,
            routes=routes,
            generated_at=_utc_now(),
        )

    def list_developer_map_layers(
        self,
        *,
        principal: AuthenticatedPrincipal,
        department_id: UUID | None = None,
        hazard_type: str | None = None,
        severity: str | None = None,
        status_filter: str | None = None,
    ) -> DepartmentalMapLayersResponse:
        if principal.scope not in (RoleScope.DEVELOPER, RoleScope.SYSTEM):
            raise ForbiddenError("Cross-department GIS layers require developer or system admin authorization.")

        engine = self._require_engine()
        with engine.connect() as conn:
            center = GeoPoint(latitude=17.6868, longitude=83.2185)
            if department_id is not None:
                dept_anchor = conn.execute(
                    text(
                        """
                        SELECT ST_Y(headquarters_location::geometry) AS lat,
                               ST_X(headquarters_location::geometry) AS lon
                        FROM public.departments WHERE id = :did
                        """
                    ),
                    {"did": department_id},
                ).mappings().first()
                if dept_anchor and dept_anchor["lat"] is not None:
                    center = GeoPoint(latitude=float(dept_anchor["lat"]), longitude=float(dept_anchor["lon"]))

            inc_where = ["i.status <> 'duplicate_merged'"]
            params: dict[str, Any] = {}
            if department_id is not None:
                inc_where.append(
                    """
                    (
                        i.primary_department_id = :did
                        OR i.is_all_department_broadcast = TRUE
                        OR EXISTS (SELECT 1 FROM public.incident_department_states dis WHERE dis.incident_id = i.id AND dis.department_id = :did)
                        OR EXISTS (SELECT 1 FROM public.incident_claims ic WHERE ic.incident_id = i.id AND ic.department_id = :did AND ic.claim_status = 'active')
                        OR EXISTS (SELECT 1 FROM public.supporting_department_assignments sda WHERE sda.incident_id = i.id AND sda.department_id = :did)
                    )
                    """
                )
                params["did"] = department_id
            if hazard_type:
                inc_where.append("i.hazard_type = CAST(:ht AS public.hazard_type)")
                params["ht"] = hazard_type
            if severity:
                inc_where.append("i.severity_level = CAST(:sev AS public.severity_level)")
                params["sev"] = severity
            if status_filter:
                inc_where.append("i.status = CAST(:st AS public.incident_status)")
                params["st"] = status_filter

            inc_rows = conn.execute(
                text(
                    f"""
                    SELECT i.id, i.incident_code, i.title, i.hazard_type::text AS hazard_type,
                           i.severity_level::text AS severity_level, i.status::text AS status,
                           i.report_count, i.outside_city_boundary,
                           ST_Y(COALESCE(i.centroid_location, i.initial_location)::geometry) AS lat,
                           ST_X(COALESCE(i.centroid_location, i.initial_location)::geometry) AS lon,
                           d.code AS dept_code,
                           uar.urgency_score
                    FROM public.incidents i
                    LEFT JOIN public.departments d ON d.id = i.primary_department_id
                    LEFT JOIN public.urgency_assessment_records uar
                      ON uar.incident_id = i.id AND uar.is_current = TRUE
                    WHERE {' AND '.join(inc_where)}
                    ORDER BY uar.urgency_score DESC NULLS LAST, i.last_reported_at DESC
                    LIMIT 200
                    """
                ),
                params,
            ).mappings().all()

            incidents = [
                MapIncidentMarker(
                    incident_id=r["id"],
                    incident_code=r["incident_code"],
                    title=r["title"],
                    hazard_type=HazardType(r["hazard_type"]),
                    severity_level=SeverityLevel(r["severity_level"]),
                    status=r["status"],
                    urgency_score=float(r["urgency_score"]) if r["urgency_score"] is not None else None,
                    report_count=int(r["report_count"]),
                    location=GeoPoint(latitude=float(r["lat"]), longitude=float(r["lon"])),
                    primary_department_code=r["dept_code"],
                    outside_city_boundary=bool(r["outside_city_boundary"]),
                )
                for r in inc_rows
                if r["lat"] is not None and r["lon"] is not None
            ]

            res_where = ["d.is_active = TRUE"]
            if department_id is not None:
                res_where.append("r.owner_department_id = :did")
            res_rows = conn.execute(
                text(
                    f"""
                    SELECT r.id, r.resource_code, r.name, r.resource_type, r.status::text AS status,
                           r.available_quantity, r.total_quantity, r.is_simulated,
                           d.code AS dept_code,
                           ST_Y(COALESCE(r.current_location, r.home_location)::geometry) AS lat,
                           ST_X(COALESCE(r.current_location, r.home_location)::geometry) AS lon
                    FROM public.resources r
                    JOIN public.departments d ON d.id = r.owner_department_id
                    WHERE {' AND '.join(res_where)}
                    ORDER BY d.code ASC, r.resource_code ASC
                    LIMIT 250
                    """
                ),
                params,
            ).mappings().all()
            resources = [
                MapResourceMarker(
                    resource_id=r["id"],
                    resource_code=r["resource_code"],
                    name=r["name"],
                    resource_type=r["resource_type"],
                    status=r["status"],
                    owner_department_code=r["dept_code"],
                    available_quantity=int(r["available_quantity"]),
                    total_quantity=int(r["total_quantity"]),
                    location=GeoPoint(latitude=float(r["lat"]), longitude=float(r["lon"])),
                    is_simulated=bool(r["is_simulated"]),
                )
                for r in res_rows
                if r["lat"] is not None and r["lon"] is not None
            ]

            team_where = ["rt.is_active = TRUE"]
            if department_id is not None:
                team_where.append("rt.department_id = :did")
            team_ids = conn.execute(
                text(f"SELECT rt.id FROM public.rescue_teams rt WHERE {' AND '.join(team_where)} ORDER BY rt.team_code ASC"),
                params,
            ).scalars().all()
            teams = [
                snap
                for tid in team_ids
                if (snap := self._latest_team_location(conn, rescue_team_id=tid)) is not None
            ]

            route_where = ["1=1"]
            if department_id is not None:
                route_where.append("rm.department_id = :did")
            route_rows = conn.execute(
                text(
                    f"""
                    SELECT rm.id AS mission_id, rm.mission_code, rm.incident_id,
                           rt.team_code AS rescue_team_code,
                           rm.mission_status::text AS mission_status,
                           rm.route_source, rm.estimated_distance_m,
                           rm.estimated_duration_s, rm.route_geometry
                    FROM public.rescue_missions rm
                    LEFT JOIN public.rescue_teams rt ON rt.id = rm.rescue_team_id
                    WHERE {' AND '.join(route_where)}
                    ORDER BY rm.created_at DESC
                    LIMIT 100
                    """
                ),
                params,
            ).mappings().all()
            routes = [
                MapRouteFeature(
                    mission_id=r["mission_id"],
                    mission_code=r["mission_code"],
                    incident_id=r["incident_id"],
                    rescue_team_code=r["rescue_team_code"],
                    mission_status=MissionStatus(r["mission_status"]),
                    route_source=r["route_source"],
                    estimated_distance_m=r["estimated_distance_m"],
                    estimated_duration_s=r["estimated_duration_s"],
                    route_geometry=r["route_geometry"],
                )
                for r in route_rows
            ]

        return DepartmentalMapLayersResponse(
            viewport_center=center,
            incidents=incidents,
            resources=resources,
            rescue_teams=teams,
            routes=routes,
            generated_at=_utc_now(),
        )

    def get_rescue_mission_map(
        self, *, mission_id: UUID, principal: AuthenticatedPrincipal
    ) -> RescueMissionMapResponse:
        if principal.scope != RoleScope.RESCUE or principal.assigned_rescue_team is None:
            raise ForbiddenError("Mission-scoped rescue maps are restricted to assigned rescue teams.")
        detail = self.get_mission_detail(mission_id=mission_id, principal=principal)
        engine = self._require_engine()
        with engine.connect() as conn:
            own_loc = self._latest_team_location(
                conn,
                rescue_team_id=principal.assigned_rescue_team.id,
                mission_id=mission_id,
            )
        return RescueMissionMapResponse(
            mission=detail,
            own_team_location=own_loc,
            supporting_teams=detail.supporting_teams,
            generated_at=_utc_now(),
        )

    # -------------------------------------------------------------------------
    # 4. Interdepartmental & Mission Realtime Communication
    # -------------------------------------------------------------------------

    def _enroll_department_profiles(
        self,
        conn: Connection,
        *,
        channel_id: UUID,
        department_ids: list[UUID],
    ) -> None:
        clean_ids = [did for did in dict.fromkeys(department_ids) if did is not None]
        if not clean_ids:
            return
        conn.execute(
            text(
                """
                INSERT INTO public.channel_memberships (channel_id, profile_id, department_id, member_role)
                SELECT :cid, p.id, p.department_id, CAST('member' AS public.channel_member_role)
                FROM public.profiles p
                WHERE p.department_id = ANY(:dids)
                  AND p.is_active = TRUE
                ON CONFLICT (channel_id, profile_id) DO NOTHING
                """
            ),
            {"cid": channel_id, "dids": clean_ids},
        )

    def _ensure_department_internal_channel(
        self,
        conn: Connection,
        *,
        principal: AuthenticatedPrincipal,
        custom_name: str | None = None,
    ) -> UUID | None:
        if principal.department_id is None:
            return None

        dept_code = (principal.department_code or "").strip().lower()
        dept_short = principal.department_short_name or principal.department_name
        if not dept_code or not dept_short:
            drow = conn.execute(
                text("SELECT code, short_name, name FROM public.departments WHERE id = :did"),
                {"did": principal.department_id},
            ).mappings().first()
            if drow is not None:
                dept_code = dept_code or str(drow["code"]).strip().lower()
                dept_short = dept_short or str(drow["short_name"] or drow["name"])

        if not dept_code:
            dept_code = str(principal.department_id)[:8]
        label = (dept_short or dept_code.upper()).strip()
        channel_code = f"dept-{dept_code}"
        channel_name = custom_name or f"{label} Command & Dispatch Room"

        dept_ch_id = conn.execute(
            text(
                """
                INSERT INTO public.communication_channels (
                    channel_code, name, channel_type, created_by_profile_id
                )
                VALUES (
                    :ccode, :cname, CAST('department_internal' AS public.channel_type), :actor
                )
                ON CONFLICT (channel_code) DO NOTHING
                RETURNING id
                """
            ),
            {"ccode": channel_code, "cname": channel_name, "actor": principal.profile_id},
        ).scalar_one_or_none()
        if dept_ch_id is None:
            dept_ch_id = conn.execute(
                text("SELECT id FROM public.communication_channels WHERE channel_code = :ccode"),
                {"ccode": channel_code},
            ).scalar_one_or_none()
        if dept_ch_id is None:
            return None

        conn.execute(
            text(
                """
                INSERT INTO public.channel_memberships (channel_id, profile_id, department_id, member_role)
                VALUES (:cid, :pid, :did, CAST('member' AS public.channel_member_role))
                ON CONFLICT (channel_id, profile_id) DO NOTHING
                """
            ),
            {"cid": dept_ch_id, "pid": principal.profile_id, "did": principal.department_id},
        )
        self._enroll_department_profiles(conn, channel_id=dept_ch_id, department_ids=[principal.department_id])
        return dept_ch_id

    def _can_access_channel(
        self, conn: Connection, *, channel_row: Any, principal: AuthenticatedPrincipal
    ) -> bool:
        if principal.role_code == "system_admin":
            return True
        if principal.scope not in (RoleScope.DEPARTMENT, RoleScope.RESCUE):
            return False

        ccode = str(channel_row.get("channel_code") or "")
        ctype = channel_row["channel_type"]
        own_internal_code = (
            f"dept-{(principal.department_code or '').strip().lower()}"
            if principal.department_code
            else None
        )
        if ctype == "department_internal" and principal.department_id is not None:
            if own_internal_code and ccode.lower() == own_internal_code:
                return True

        if principal.scope == RoleScope.RESCUE and ctype == "interdepartmental":
            return False

        is_member = conn.execute(
            text(
                "SELECT 1 FROM public.channel_memberships WHERE channel_id = :cid AND profile_id = :pid"
            ),
            {"cid": channel_row["id"], "pid": principal.profile_id},
        ).first()
        if is_member is not None:
            return True

        if principal.scope == RoleScope.DEPARTMENT:
            if ctype == "department_internal" and principal.department_id is not None:
                dept_member = conn.execute(
                    text(
                        "SELECT 1 FROM public.channel_memberships WHERE channel_id = :cid AND department_id = :did LIMIT 1"
                    ),
                    {"cid": channel_row["id"], "did": principal.department_id},
                ).first()
                return dept_member is not None
            if ccode.startswith("DEPT-DM-"):
                if principal.department_id is None:
                    return False
                dept_member = conn.execute(
                    text(
                        "SELECT 1 FROM public.channel_memberships WHERE channel_id = :cid AND department_id = :did LIMIT 1"
                    ),
                    {"cid": channel_row["id"], "did": principal.department_id},
                ).first()
                return dept_member is not None
            if ctype in ("interdepartmental", "broadcast"):
                return True
            if ctype == "incident_war_room" and channel_row["incident_id"] and principal.department_id:
                return self._department_has_incident_access(
                    conn, incident_id=channel_row["incident_id"], department_id=principal.department_id
                )
            if ctype == "mission_tactical" and channel_row["mission_id"] and principal.department_id:
                mrow = conn.execute(
                    text("SELECT department_id FROM public.rescue_missions WHERE id = :mid"),
                    {"mid": channel_row["mission_id"]},
                ).first()
                return mrow is not None and mrow[0] == principal.department_id
        elif principal.scope == RoleScope.RESCUE and principal.assigned_rescue_team is not None:
            if ctype == "mission_tactical" and channel_row["mission_id"]:
                mrow = conn.execute(
                    text("SELECT rescue_team_id FROM public.rescue_missions WHERE id = :mid"),
                    {"mid": channel_row["mission_id"]},
                ).first()
                return mrow is not None and mrow[0] == principal.assigned_rescue_team.id
            if ctype == "incident_war_room" and channel_row["incident_id"]:
                mrow = conn.execute(
                    text(
                        """
                        SELECT 1 FROM public.rescue_missions
                        WHERE incident_id = :iid AND rescue_team_id = :tid
                        """
                    ),
                    {"iid": channel_row["incident_id"], "tid": principal.assigned_rescue_team.id},
                ).first()
                return mrow is not None
        return False

    def ensure_channel(
        self, *, principal: AuthenticatedPrincipal, payload: ChannelEnsureRequest
    ) -> ChannelOverviewResponse:
        if principal.scope not in (RoleScope.DEPARTMENT, RoleScope.RESCUE, RoleScope.SYSTEM):
            raise ForbiddenError("Communication channels are restricted to authorized departments and rescue teams.")

        engine = self._require_engine()
        enroll_depts: list[UUID] = []
        if principal.department_id is not None:
            enroll_depts.append(principal.department_id)

        with engine.begin() as conn:
            if payload.channel_type == ChannelType.INCIDENT_WAR_ROOM and payload.incident_id:
                if (
                    principal.scope == RoleScope.DEPARTMENT
                    and principal.department_id is not None
                    and not self._department_has_incident_access(
                        conn, incident_id=payload.incident_id, department_id=principal.department_id
                    )
                ):
                    raise ForbiddenError("Department cannot open chat for an unrelated incident.")
                channel_code = f"INC-ROOM-{str(payload.incident_id)}"
                inc = conn.execute(
                    text("SELECT incident_code, title, primary_department_id FROM public.incidents WHERE id = :iid"),
                    {"iid": payload.incident_id},
                ).mappings().first()
                ch_name = payload.name or (
                    f"{inc['incident_code']} Coordination" if inc else "Incident Coordination Room"
                )
                if inc and inc["primary_department_id"]:
                    enroll_depts.append(inc["primary_department_id"])
                extra_depts = conn.execute(
                    text(
                        """
                        SELECT DISTINCT department_id FROM public.incident_department_states WHERE incident_id = :iid
                        UNION
                        SELECT DISTINCT department_id FROM public.supporting_department_assignments WHERE incident_id = :iid
                        UNION
                        SELECT DISTINCT department_id FROM public.incident_claims WHERE incident_id = :iid AND claim_status = 'active'
                        """
                    ),
                    {"iid": payload.incident_id},
                ).scalars().all()
                enroll_depts.extend([d for d in extra_depts if d is not None])
            elif payload.channel_type == ChannelType.MISSION_TACTICAL and payload.mission_id:
                channel_code = f"MIS-TAC-{str(payload.mission_id)}"
                mis = conn.execute(
                    text(
                        "SELECT mission_code, incident_id, department_id, rescue_team_id FROM public.rescue_missions WHERE id = :mid"
                    ),
                    {"mid": payload.mission_id},
                ).mappings().first()
                if mis is None:
                    raise NotFoundError("Rescue mission not found.")
                if principal.scope == RoleScope.RESCUE:
                    if (
                        principal.assigned_rescue_team is None
                        or mis["rescue_team_id"] != principal.assigned_rescue_team.id
                    ) and mis["department_id"] != principal.department_id:
                        raise ForbiddenError("Rescue personnel can only access tactical channels for their assigned missions.")
                ch_name = payload.name or f"{mis['mission_code']} Tactical Radio"
                payload_inc_id = mis["incident_id"]
                if mis["department_id"]:
                    enroll_depts.append(mis["department_id"])
            elif payload.channel_type == ChannelType.DEPARTMENT_INTERNAL:
                if principal.department_id is None:
                    raise ForbiddenError("Department membership is required for department internal dispatch channels.")
                dept_code = (principal.department_code or "").strip().lower()
                dept_short = principal.department_short_name or principal.department_name
                if not dept_code or not dept_short:
                    drow = conn.execute(
                        text("SELECT code, short_name, name FROM public.departments WHERE id = :did"),
                        {"did": principal.department_id},
                    ).mappings().first()
                    if drow is not None:
                        dept_code = dept_code or str(drow["code"]).strip().lower()
                        dept_short = dept_short or str(drow["short_name"] or drow["name"])
                channel_code = f"dept-{dept_code or str(principal.department_id)[:8]}"
                ch_name = payload.name or f"{(dept_short or dept_code.upper()).strip()} Command & Dispatch Room"
                payload_inc_id = payload.incident_id
            elif payload.channel_type == ChannelType.INTERDEPARTMENTAL and payload.target_department_id and principal.department_id:
                if payload.target_department_id == principal.department_id:
                    raise ValidationFailedError("Select another active department for direct interdepartmental messaging.")
                dept_rows = conn.execute(
                    text("SELECT id, short_name, name FROM public.departments WHERE id = ANY(:dids) AND is_active = TRUE"),
                    {"dids": [principal.department_id, payload.target_department_id]},
                ).mappings().all()
                dept_map = {r["id"]: r for r in dept_rows}
                if payload.target_department_id not in dept_map:
                    raise NotFoundError("Target active department not found.")
                my_label = dept_map.get(principal.department_id, {}).get("short_name") or (principal.department_code or "DEPT")
                peer_label = dept_map[payload.target_department_id]["short_name"]
                pair = sorted([str(principal.department_id), str(payload.target_department_id)])
                channel_code = f"DEPT-DM-{pair[0][:8]}-{pair[1][:8]}"
                ch_name = payload.name or f"{my_label} <-> {peer_label}"
                payload_inc_id = payload.incident_id
                enroll_depts.append(payload.target_department_id)
            else:
                channel_code = "PRAVAH-INTERDEPT-OPS"
                ch_name = payload.name or "All Active Departments Ops Desk"
                payload_inc_id = payload.incident_id
                all_active_depts = conn.execute(
                    text("SELECT id FROM public.departments WHERE is_active = TRUE")
                ).scalars().all()
                enroll_depts.extend(all_active_depts)

            existing = conn.execute(
                text(
                    """
                    SELECT id, channel_code, name, channel_type::text AS channel_type,
                           incident_id, mission_id, created_at
                    FROM public.communication_channels WHERE channel_code = :cc
                    """
                ),
                {"cc": channel_code},
            ).mappings().first()

            if existing is None:
                cid = conn.execute(
                    text(
                        """
                        INSERT INTO public.communication_channels (
                            channel_code, name, channel_type, incident_id, mission_id, created_by_profile_id
                        )
                        VALUES (
                            :cc, :cname, CAST(:ctype AS public.channel_type), :iid, :mid, :actor
                        )
                        RETURNING id
                        """
                    ),
                    {
                        "cc": channel_code,
                        "cname": ch_name,
                        "ctype": payload.channel_type.value,
                        "iid": locals().get("payload_inc_id", payload.incident_id),
                        "mid": payload.mission_id,
                        "actor": principal.profile_id,
                    },
                ).scalar_one()
            else:
                cid = existing["id"]
                if existing["name"] == "Direct Interdepartmental Desk" and ch_name != existing["name"]:
                    conn.execute(
                        text("UPDATE public.communication_channels SET name = :cname WHERE id = :cid"),
                        {"cname": ch_name, "cid": cid},
                    )

            conn.execute(
                text(
                    """
                    INSERT INTO public.channel_memberships (channel_id, profile_id, department_id, member_role)
                    VALUES (:cid, :pid, :did, CAST('member' AS public.channel_member_role))
                    ON CONFLICT (channel_id, profile_id) DO NOTHING
                    """
                ),
                {"cid": cid, "pid": principal.profile_id, "did": principal.department_id},
            )
            self._enroll_department_profiles(conn, channel_id=cid, department_ids=enroll_depts)

            ch = conn.execute(
                text(
                    """
                    SELECT cc.id, cc.channel_code, cc.name, cc.channel_type::text AS channel_type,
                           cc.incident_id, cc.mission_id, cc.created_at,
                           ARRAY(
                               SELECT DISTINCT cm2.department_id
                               FROM public.channel_memberships cm2
                               WHERE cm2.channel_id = cc.id AND cm2.department_id IS NOT NULL
                           ) AS participant_depts
                    FROM public.communication_channels cc
                    WHERE cc.id = :cid
                    """
                ),
                {"cid": cid},
            ).mappings().one()

        part_depts = [UUID(str(d)) for d in (ch["participant_depts"] or []) if d is not None]
        peer_dept_id = (
            next((d for d in part_depts if d != principal.department_id), payload.target_department_id)
            if ch["channel_code"].startswith("DEPT-DM-")
            else None
        )
        return ChannelOverviewResponse(
            id=ch["id"],
            channel_code=ch["channel_code"],
            name=ch["name"],
            channel_type=ChannelType(ch["channel_type"]),
            incident_id=ch["incident_id"],
            mission_id=ch["mission_id"],
            peer_department_id=peer_dept_id,
            participant_department_ids=part_depts,
            unread_count=0,
            created_at=ch["created_at"],
        )

    def list_channels(self, *, principal: AuthenticatedPrincipal) -> list[ChannelOverviewResponse]:
        if principal.scope not in (RoleScope.DEPARTMENT, RoleScope.RESCUE, RoleScope.SYSTEM):
            raise ForbiddenError("Communication channels require departmental or rescue authorization.")

        engine = self._require_engine()
        with engine.begin() as conn:
            if principal.scope in (RoleScope.DEPARTMENT, RoleScope.RESCUE) and principal.department_id is not None:
                self._ensure_department_internal_channel(conn, principal=principal)

            # Ensure global interdepartmental ops room exists and caller is enrolled in org/DM channels
            if principal.scope == RoleScope.DEPARTMENT:
                existing_ops = conn.execute(
                    text("SELECT id FROM public.communication_channels WHERE channel_code = 'PRAVAH-INTERDEPT-OPS'")
                ).scalar_one_or_none()
                if existing_ops is None:
                    existing_ops = conn.execute(
                        text(
                            """
                            INSERT INTO public.communication_channels (
                                channel_code, name, channel_type, created_by_profile_id
                            )
                            VALUES ('PRAVAH-INTERDEPT-OPS', 'All Active Departments Ops Desk', CAST('interdepartmental' AS public.channel_type), :actor)
                            ON CONFLICT (channel_code) DO NOTHING
                            RETURNING id
                            """
                        ),
                        {"actor": principal.profile_id},
                    ).scalar_one_or_none()
                if existing_ops is not None:
                    conn.execute(
                        text(
                            """
                            INSERT INTO public.channel_memberships (channel_id, profile_id, department_id, member_role)
                            VALUES (:cid, :pid, :did, CAST('member' AS public.channel_member_role))
                            ON CONFLICT (channel_id, profile_id) DO NOTHING
                            """
                        ),
                        {"cid": existing_ops, "pid": principal.profile_id, "did": principal.department_id},
                    )
                if principal.department_id is not None:
                    conn.execute(
                        text(
                            """
                            INSERT INTO public.channel_memberships (channel_id, profile_id, department_id, member_role)
                            SELECT DISTINCT cm_other.channel_id, :pid, :did, CAST('member' AS public.channel_member_role)
                            FROM public.channel_memberships cm_other
                            JOIN public.communication_channels cc ON cc.id = cm_other.channel_id
                            WHERE cm_other.department_id = :did
                              AND cc.is_archived = FALSE
                            ON CONFLICT (channel_id, profile_id) DO NOTHING
                            """
                        ),
                        {"pid": principal.profile_id, "did": principal.department_id},
                    )
            elif principal.scope == RoleScope.RESCUE and principal.assigned_rescue_team is not None:
                active_missions = conn.execute(
                    text(
                        """
                        SELECT id, mission_code, incident_id, department_id
                        FROM public.rescue_missions
                        WHERE rescue_team_id = :tid
                          AND mission_status::text IN ('assigned', 'acknowledged', 'en_route', 'on_scene', 'in_progress')
                        ORDER BY COALESCE(dispatched_at, created_at) DESC
                        LIMIT 10
                        """
                    ),
                    {"tid": principal.assigned_rescue_team.id},
                ).mappings().all()
                for am in active_missions:
                    tcode = f"MIS-TAC-{am['id']}"
                    tname = f"{am['mission_code']} Tactical Radio"
                    tcid = conn.execute(
                        text(
                            """
                            INSERT INTO public.communication_channels (
                                channel_code, name, channel_type, incident_id, mission_id, created_by_profile_id
                            )
                            VALUES (
                                :cc, :cname, CAST('mission_tactical' AS public.channel_type), :iid, :mid, :actor
                            )
                            ON CONFLICT (channel_code) DO NOTHING
                            RETURNING id
                            """
                        ),
                        {
                            "cc": tcode,
                            "cname": tname,
                            "iid": am["incident_id"],
                            "mid": am["id"],
                            "actor": principal.profile_id,
                        },
                    ).scalar_one_or_none()
                    if tcid is None:
                        tcid = conn.execute(
                            text("SELECT id FROM public.communication_channels WHERE channel_code = :cc"),
                            {"cc": tcode},
                        ).scalar_one_or_none()
                    if tcid is not None:
                        conn.execute(
                            text(
                                """
                                INSERT INTO public.channel_memberships (channel_id, profile_id, department_id, member_role)
                                VALUES (:cid, :pid, :did, CAST('member' AS public.channel_member_role))
                                ON CONFLICT (channel_id, profile_id) DO NOTHING
                                """
                            ),
                            {"cid": tcid, "pid": principal.profile_id, "did": principal.department_id},
                        )
                        if am["department_id"]:
                            self._enroll_department_profiles(conn, channel_id=tcid, department_ids=[am["department_id"]])

            rows = conn.execute(
                text(
                    """
                    SELECT cc.id, cc.channel_code, cc.name, cc.channel_type::text AS channel_type,
                           cc.incident_id, cc.mission_id, cc.created_at,
                           cm.last_read_at,
                           (SELECT m.body FROM public.messages m WHERE m.channel_id = cc.id ORDER BY m.sent_at DESC LIMIT 1) AS last_body,
                           (SELECT m.sent_at FROM public.messages m WHERE m.channel_id = cc.id ORDER BY m.sent_at DESC LIMIT 1) AS last_sent,
                           ARRAY(
                               SELECT DISTINCT cm2.department_id
                               FROM public.channel_memberships cm2
                               WHERE cm2.channel_id = cc.id AND cm2.department_id IS NOT NULL
                           ) AS participant_depts
                    FROM public.communication_channels cc
                    LEFT JOIN public.channel_memberships cm
                      ON cm.channel_id = cc.id AND cm.profile_id = :pid
                    WHERE cc.is_archived = FALSE
                    ORDER BY COALESCE((SELECT MAX(sent_at) FROM public.messages m WHERE m.channel_id = cc.id), cc.created_at) DESC
                    LIMIT 100
                    """
                ),
                {"pid": principal.profile_id},
            ).mappings().all()

            items: list[ChannelOverviewResponse] = []
            for r in rows:
                if not self._can_access_channel(conn, channel_row=r, principal=principal):
                    continue
                last_read = r["last_read_at"]
                unread_sql = """
                    SELECT COUNT(*) FROM public.messages
                    WHERE channel_id = :cid
                      AND (sender_profile_id IS NULL OR sender_profile_id <> :pid)
                """
                unread_params: dict[str, Any] = {"cid": r["id"], "pid": principal.profile_id}
                if last_read is not None:
                    unread_sql += " AND sent_at > :lr"
                    unread_params["lr"] = last_read
                unread = conn.execute(text(unread_sql), unread_params).scalar_one()
                part_depts = [UUID(str(d)) for d in (r["participant_depts"] or []) if d is not None]
                peer_dept_id = (
                    next((d for d in part_depts if d != principal.department_id), None)
                    if str(r["channel_code"]).startswith("DEPT-DM-")
                    else None
                )
                items.append(
                    ChannelOverviewResponse(
                        id=r["id"],
                        channel_code=r["channel_code"],
                        name=r["name"],
                        channel_type=ChannelType(r["channel_type"]),
                        incident_id=r["incident_id"],
                        mission_id=r["mission_id"],
                        peer_department_id=peer_dept_id,
                        participant_department_ids=part_depts,
                        unread_count=int(unread),
                        last_message_preview=r["last_body"],
                        last_message_at=r["last_sent"],
                        created_at=r["created_at"],
                    )
                )
            return items

    def list_channel_messages(
        self,
        *,
        channel_id: UUID,
        principal: AuthenticatedPrincipal,
        since: datetime | None = None,
        limit: int = 100,
    ) -> list[EnrichedMessageResponse]:
        engine = self._require_engine()
        with engine.connect() as conn:
            ch = conn.execute(
                text(
                    "SELECT id, channel_code, name, channel_type::text AS channel_type, incident_id, mission_id FROM public.communication_channels WHERE id = :cid"
                ),
                {"cid": channel_id},
            ).mappings().first()
            if ch is None:
                raise NotFoundError("Channel not found.")
            if not self._can_access_channel(conn, channel_row=ch, principal=principal):
                raise ForbiddenError("Not authorized to read messages in this channel.")

            msg_params: dict[str, Any] = {"cid": channel_id, "lim": limit}
            since_clause = ""
            if since is not None:
                since_clause = "AND m.sent_at > :since"
                msg_params["since"] = since
            rows = conn.execute(
                text(
                    f"""
                    SELECT m.id, m.channel_id, m.sender_profile_id, m.sender_department_id,
                           m.reply_to_message_id, m.message_type::text AS message_type,
                           m.body, m.metadata, m.sent_at,
                           p.full_name AS sender_name,
                           d.code AS dept_code, d.name AS dept_name
                    FROM public.messages m
                    LEFT JOIN public.profiles p ON p.id = m.sender_profile_id
                    LEFT JOIN public.departments d ON d.id = m.sender_department_id
                    WHERE m.channel_id = :cid
                      {since_clause}
                    ORDER BY m.sent_at ASC
                    LIMIT :lim
                    """
                ),
                msg_params,
            ).mappings().all()

            return [
                EnrichedMessageResponse(
                    id=r["id"],
                    channel_id=r["channel_id"],
                    sender_profile_id=r["sender_profile_id"],
                    sender_name=r["sender_name"],
                    sender_department_id=r["sender_department_id"],
                    sender_department_code=r["dept_code"],
                    sender_department_name=r["dept_name"],
                    reply_to_message_id=r["reply_to_message_id"],
                    message_type=MessageType(r["message_type"]),
                    body=r["body"],
                    metadata=dict(r["metadata"] or {}),
                    sent_at=r["sent_at"],
                )
                for r in rows
            ]

    def send_channel_message(
        self,
        *,
        channel_id: UUID,
        principal: AuthenticatedPrincipal,
        body: str,
        message_type: MessageType = MessageType.TEXT,
        metadata: dict[str, Any] | None = None,
    ) -> EnrichedMessageResponse:
        engine = self._require_engine()
        now = _utc_now()
        clean_body = body.strip()
        with engine.begin() as conn:
            ch = conn.execute(
                text(
                    "SELECT id, channel_code, name, channel_type::text AS channel_type, incident_id, mission_id FROM public.communication_channels WHERE id = :cid"
                ),
                {"cid": channel_id},
            ).mappings().first()
            if ch is None:
                raise NotFoundError("Channel not found.")
            if not self._can_access_channel(conn, channel_row=ch, principal=principal):
                raise ForbiddenError("Not authorized to send messages in this channel.")

            conn.execute(
                text(
                    """
                    INSERT INTO public.channel_memberships (channel_id, profile_id, department_id, member_role, last_read_at)
                    VALUES (:cid, :pid, :did, CAST('member' AS public.channel_member_role), :now_ts)
                    ON CONFLICT (channel_id, profile_id) DO UPDATE SET last_read_at = :now_ts
                    """
                ),
                {"cid": channel_id, "pid": principal.profile_id, "did": principal.department_id, "now_ts": now},
            )

            msg_id = conn.execute(
                text(
                    """
                    INSERT INTO public.messages (
                        channel_id, sender_profile_id, sender_department_id,
                        message_type, body, metadata, sent_at
                    )
                    VALUES (
                        :cid, :pid, :did,
                        CAST(:mtype AS public.message_type), :body, CAST(:meta AS jsonb), :now_ts
                    )
                    RETURNING id
                    """
                ),
                {
                    "cid": channel_id,
                    "pid": principal.profile_id,
                    "did": principal.department_id,
                    "mtype": message_type.value,
                    "body": clean_body,
                    "meta": json.dumps(metadata or {}, default=str),
                    "now_ts": now,
                },
            ).scalar_one()

            # Deliver persistent & realtime notifications to recipient departments
            if ch["channel_code"] == "PRAVAH-INTERDEPT-OPS" or ch["channel_type"] == "broadcast":
                recipient_depts = conn.execute(
                    text("SELECT id FROM public.departments WHERE is_active = TRUE AND id <> :sender_did"),
                    {"sender_did": principal.department_id or UUID("00000000-0000-0000-0000-000000000000")},
                ).scalars().all()
                alert_scope = "broadcast"
            else:
                recipient_depts = conn.execute(
                    text(
                        """
                        SELECT DISTINCT cm.department_id
                        FROM public.channel_memberships cm
                        WHERE cm.channel_id = :cid
                          AND cm.department_id IS NOT NULL
                          AND cm.department_id <> :sender_did
                        """
                    ),
                    {
                        "cid": channel_id,
                        "sender_did": principal.department_id or UUID("00000000-0000-0000-0000-000000000000"),
                    },
                ).scalars().all()
                alert_scope = "targeted"

            if recipient_depts:
                self._enroll_department_profiles(conn, channel_id=channel_id, department_ids=list(recipient_depts))
                sender_label = principal.department_name or principal.full_name or "Department Dispatch"
                preview = clean_body if len(clean_body) <= 180 else f"{clean_body[:177]}..."
                for rdept in recipient_depts:
                    self._insert_notification(
                        conn,
                        recipient_dept_id=rdept,
                        alert_scope=alert_scope,
                        notification_type="interdepartmental_message",
                        severity="info",
                        title=f"Message from {sender_label}",
                        body=f"[{ch['name']}] {principal.full_name}: {preview}",
                        entity_type="communication_channel",
                        entity_id=channel_id,
                        reason=f"Interdepartmental communication in {ch['name']}",
                        triggered_by_dept_id=principal.department_id,
                        dedup_key=f"msg:{msg_id}:{rdept}",
                    )

        return EnrichedMessageResponse(
            id=msg_id,
            channel_id=channel_id,
            sender_profile_id=principal.profile_id,
            sender_name=principal.full_name,
            sender_department_id=principal.department_id,
            sender_department_code=principal.department_code,
            sender_department_name=principal.department_name,
            message_type=message_type,
            body=body.strip(),
            metadata=metadata or {},
            sent_at=now,
        )

    def mark_channel_read(self, *, channel_id: UUID, principal: AuthenticatedPrincipal) -> None:
        engine = self._require_engine()
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO public.channel_memberships (channel_id, profile_id, department_id, member_role, last_read_at)
                    VALUES (:cid, :pid, :did, CAST('member' AS public.channel_member_role), :now_ts)
                    ON CONFLICT (channel_id, profile_id) DO UPDATE SET last_read_at = :now_ts
                    """
                ),
                {
                    "cid": channel_id,
                    "pid": principal.profile_id,
                    "did": principal.department_id,
                    "now_ts": _utc_now(),
                },
            )

    # -------------------------------------------------------------------------
    # 5. Interdepartmental Assistance, Resource Transfers & External Assistance
    # -------------------------------------------------------------------------

    def list_resource_requests(self, *, principal: AuthenticatedPrincipal) -> list[ResourceRequestResponse]:
        if principal.scope != RoleScope.DEPARTMENT or principal.department_id is None:
            if principal.role_code != "system_admin":
                raise ForbiddenError("Department membership required to view assistance requests.")

        engine = self._require_engine()
        with engine.connect() as conn:
            where = "1=1" if principal.role_code == "system_admin" else "(rr.requesting_department_id = :did OR rr.target_department_id = :did)"
            rows = conn.execute(
                text(
                    f"""
                    SELECT rr.*, i.incident_code,
                           d1.code AS req_code, d1.name AS req_name,
                           d2.code AS tgt_code, d2.name AS tgt_name,
                           res.resource_code AS assigned_resource_code
                    FROM public.resource_requests rr
                    JOIN public.incidents i ON i.id = rr.incident_id
                    JOIN public.departments d1 ON d1.id = rr.requesting_department_id
                    JOIN public.departments d2 ON d2.id = rr.target_department_id
                    LEFT JOIN public.resources res ON res.id = rr.assigned_resource_id
                    WHERE {where}
                    ORDER BY rr.requested_at DESC
                    LIMIT 100
                    """
                ),
                {"did": principal.department_id},
            ).mappings().all()

            return [
                ResourceRequestResponse(
                    id=r["id"],
                    incident_id=r["incident_id"],
                    incident_code=r["incident_code"],
                    requesting_department_id=r["requesting_department_id"],
                    requesting_department_code=r["req_code"],
                    requesting_department_name=r["req_name"],
                    target_department_id=r["target_department_id"],
                    target_department_code=r["tgt_code"],
                    target_department_name=r["tgt_name"],
                    requested_capability_code=r["requested_capability_code"],
                    requested_quantity=int(r["requested_quantity"]),
                    approved_quantity=int(r["approved_quantity"]) if r["approved_quantity"] is not None else None,
                    assigned_resource_id=r["assigned_resource_id"],
                    assigned_resource_code=r["assigned_resource_code"],
                    priority_level=PriorityLevel(r["priority_level"]),
                    request_status=ResourceRequestStatus(r["request_status"]),
                    transfer_status=r["transfer_status"],
                    is_temporary_transfer=bool(r["is_temporary_transfer"]),
                    justification=r["justification"],
                    response_notes=r["response_notes"],
                    requested_at=r["requested_at"],
                    responded_at=r["responded_at"],
                    released_at=r["released_at"],
                )
                for r in rows
            ]

    def create_resource_request(
        self, *, principal: AuthenticatedPrincipal, payload: ResourceRequestCreateRequest
    ) -> ResourceRequestResponse:
        if principal.scope not in (RoleScope.DEPARTMENT, RoleScope.RESCUE) or principal.department_id is None:
            raise ForbiddenError("Departmental or rescue membership required to request backup resources.")

        engine = self._require_engine()
        with engine.begin() as conn:
            inc = conn.execute(
                text("SELECT id, incident_code FROM public.incidents WHERE id = :iid"),
                {"iid": payload.incident_id},
            ).mappings().first()
            if inc is None:
                raise NotFoundError("Incident not found.")

            req_id = conn.execute(
                text(
                    """
                    INSERT INTO public.resource_requests (
                        incident_id, requesting_department_id, target_department_id,
                        requested_by_profile_id, requested_capability_code,
                        requested_quantity, priority_level, request_status,
                        transfer_status, is_temporary_transfer, justification
                    )
                    VALUES (
                        :iid, :rdept, :tdept,
                        :actor, :cap,
                        :qty, CAST(:prio AS public.priority_level), 'pending',
                        'requested', TRUE, :just
                    )
                    RETURNING id
                    """
                ),
                {
                    "iid": payload.incident_id,
                    "rdept": principal.department_id,
                    "tdept": payload.target_department_id,
                    "actor": principal.profile_id,
                    "cap": payload.requested_capability_code.strip(),
                    "qty": payload.requested_quantity,
                    "prio": payload.priority_level.value,
                    "just": payload.justification.strip(),
                },
            ).scalar_one()

            self._insert_notification(
                conn,
                recipient_dept_id=payload.target_department_id,
                alert_scope="resource_request",
                notification_type="interdepartmental_resource_requested",
                severity="high",
                title=f"Resource Assistance Request ({inc['incident_code']})",
                body=f"Requested {payload.requested_quantity}x {payload.requested_capability_code}: {payload.justification.strip()}",
                entity_type="resource_request",
                entity_id=req_id,
                reason="Unmet capability demand or field backup escalation",
                triggered_by_dept_id=principal.department_id,
                dedup_key=f"resreq:{req_id}:requested",
            )
            self._insert_audit(
                conn,
                principal=principal,
                action="interdepartmental_resource_requested",
                entity_type="resource_request",
                entity_id=req_id,
                metadata={
                    "incident_id": str(payload.incident_id),
                    "target_department_id": str(payload.target_department_id),
                    "capability": payload.requested_capability_code,
                    "quantity": payload.requested_quantity,
                },
            )

        rows = [r for r in self.list_resource_requests(principal=principal) if r.id == req_id]
        return rows[0]

    def respond_resource_request(
        self,
        *,
        request_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: ResourceRequestRespondRequest,
    ) -> ResourceRequestResponse:
        if principal.role_code != "system_admin":
            if principal.scope != RoleScope.DEPARTMENT or principal.department_id is None:
                raise ForbiddenError("Department membership required to respond to assistance requests.")

        engine = self._require_engine()
        now = _utc_now()
        should_reopt = False

        with engine.begin() as conn:
            rr = conn.execute(
                text(
                    """
                    SELECT rr.*, i.incident_code
                    FROM public.resource_requests rr
                    JOIN public.incidents i ON i.id = rr.incident_id
                    WHERE rr.id = :rid
                    FOR UPDATE
                    """
                ),
                {"rid": request_id},
            ).mappings().first()
            if rr is None:
                raise NotFoundError("Resource request not found.")
            if principal.role_code != "system_admin" and rr["target_department_id"] != principal.department_id:
                raise ForbiddenError("Only the target lending department can approve or decline this request.")
            if rr["request_status"] != "pending":
                raise ConflictError(f"Request already resolved as '{rr['request_status']}'.")

            if payload.decision == "rejected":
                conn.execute(
                    text(
                        """
                        UPDATE public.resource_requests
                        SET request_status = 'rejected',
                            transfer_status = 'rejected',
                            approved_quantity = 0,
                            reviewed_by_profile_id = :actor,
                            response_notes = :notes,
                            responded_at = :now_ts
                        WHERE id = :rid
                        """
                    ),
                    {"actor": principal.profile_id, "notes": payload.response_notes.strip(), "now_ts": now, "rid": request_id},
                )
            else:
                res_row = conn.execute(
                    text(
                        """
                        SELECT id, owner_department_id, resource_code, status::text AS status, available_quantity
                        FROM public.resources
                        WHERE id = :res_id
                        FOR UPDATE
                        """
                    ),
                    {"res_id": payload.assigned_resource_id},
                ).mappings().first()
                if res_row is None:
                    raise NotFoundError("Assigned resource not found.")
                if res_row["owner_department_id"] != rr["target_department_id"]:
                    raise ForbiddenError("You can only lend resources owned by your department.")
                approve_qty = payload.approved_quantity or int(rr["requested_quantity"])
                if payload.decision == "partially_approved" and approve_qty > int(rr["requested_quantity"]):
                    approve_qty = int(rr["requested_quantity"])
                if approve_qty <= 0 or int(res_row["available_quantity"]) < approve_qty or res_row["status"] not in ("available", "reserved"):
                    raise ConflictError(
                        f"Resource {res_row['resource_code']} lacks {approve_qty} available units (available={res_row['available_quantity']})."
                    )

                new_avail = int(res_row["available_quantity"]) - approve_qty
                conn.execute(
                    text(
                        """
                        UPDATE public.resources
                        SET available_quantity = :navail,
                            status = CASE WHEN :navail <= 0 THEN 'reserved'::public.resource_status ELSE status END,
                            version = version + 1
                        WHERE id = :res_id
                        """
                    ),
                    {"navail": new_avail, "res_id": res_row["id"]},
                )
                conn.execute(
                    text(
                        """
                        INSERT INTO public.resource_availability_records (
                            resource_id, incident_id, availability_state, quantity,
                            reservation_token, is_active, recorded_by_profile_id, notes
                        )
                        VALUES (
                            :res_id, :iid, 'committed_reserved', :qty,
                            :tok, TRUE, :actor, :notes
                        )
                        """
                    ),
                    {
                        "res_id": res_row["id"],
                        "iid": rr["incident_id"],
                        "qty": approve_qty,
                        "tok": uuid.uuid4(),
                        "actor": principal.profile_id,
                        "notes": f"Temporary interdepartmental transfer to requesting dept ({rr['incident_code']})",
                    },
                )
                conn.execute(
                    text(
                        """
                        UPDATE public.resource_requests
                        SET request_status = CAST(:rstatus AS public.resource_request_status),
                            transfer_status = :tstatus,
                            approved_quantity = :aqty,
                            assigned_resource_id = :res_id,
                            reviewed_by_profile_id = :actor,
                            response_notes = :notes,
                            responded_at = :now_ts
                        WHERE id = :rid
                        """
                    ),
                    {
                        "rstatus": payload.decision,
                        "tstatus": "accepted" if payload.decision == "approved" else "partially_accepted",
                        "aqty": approve_qty,
                        "res_id": res_row["id"],
                        "actor": principal.profile_id,
                        "notes": payload.response_notes.strip(),
                        "now_ts": now,
                        "rid": request_id,
                    },
                )
                # Ensure requesting department has incident support record / access
                should_reopt = payload.trigger_reoptimization

            self._insert_notification(
                conn,
                recipient_dept_id=rr["requesting_department_id"],
                alert_scope="resource_request",
                notification_type="interdepartmental_resource_responded",
                severity="info",
                title=f"Resource Assistance {payload.decision.replace('_', ' ').title()} ({rr['incident_code']})",
                body=payload.response_notes.strip(),
                entity_type="resource_request",
                entity_id=request_id,
                reason=f"Target department decision: {payload.decision}",
                triggered_by_dept_id=rr["target_department_id"],
                dedup_key=f"resreq:{request_id}:responded",
            )
            self._insert_audit(
                conn,
                principal=principal,
                action="interdepartmental_resource_responded",
                entity_type="resource_request",
                entity_id=request_id,
                metadata={"decision": payload.decision, "notes": payload.response_notes.strip()},
            )

        if should_reopt:
            self._alloc.try_coalesced_reoptimization(
                trigger_event=f"interdept_transfer_{payload.decision}:{request_id}",
                principal=principal,
                include_simulated=True,
            )

        rows = [r for r in self.list_resource_requests(principal=principal) if r.id == request_id]
        return rows[0]

    def release_resource_transfer(
        self, *, request_id: UUID, principal: AuthenticatedPrincipal
    ) -> ResourceRequestResponse:
        engine = self._require_engine()
        now = _utc_now()
        with engine.begin() as conn:
            rr = conn.execute(
                text("SELECT * FROM public.resource_requests WHERE id = :rid FOR UPDATE"),
                {"rid": request_id},
            ).mappings().first()
            if rr is None:
                raise NotFoundError("Resource request not found.")
            if principal.role_code != "system_admin" and principal.department_id not in (
                rr["requesting_department_id"],
                rr["target_department_id"],
            ):
                raise ForbiddenError("Not authorized to release this loan.")
            if rr["transfer_status"] not in ("accepted", "partially_accepted"):
                raise ConflictError("Only active transfers can be released.")

            if rr["assigned_resource_id"] is not None:
                rel_qty = int(rr["approved_quantity"] or rr["requested_quantity"] or 0)
                conn.execute(
                    text(
                        """
                        UPDATE public.resource_availability_records
                        SET is_active = FALSE, valid_until = :now_ts
                        WHERE resource_id = :res_id AND incident_id = :iid AND is_active = TRUE
                        """
                    ),
                    {"res_id": rr["assigned_resource_id"], "iid": rr["incident_id"], "now_ts": now},
                )
                conn.execute(
                    text(
                        """
                        UPDATE public.resources
                        SET available_quantity = LEAST(total_quantity, available_quantity + :qty),
                            status = 'available'::public.resource_status,
                            version = version + 1
                        WHERE id = :res_id
                        """
                    ),
                    {"qty": rel_qty, "res_id": rr["assigned_resource_id"]},
                )

            conn.execute(
                text(
                    """
                    UPDATE public.resource_requests
                    SET transfer_status = 'released',
                        request_status = 'fulfilled',
                        released_at = :now_ts
                    WHERE id = :rid
                    """
                ),
                {"now_ts": now, "rid": request_id},
            )

        self._alloc.try_coalesced_reoptimization(
            trigger_event=f"resource_transfer_released:{request_id}",
            principal=principal,
            include_simulated=True,
        )
        rows = [r for r in self.list_resource_requests(principal=principal) if r.id == request_id]
        return rows[0]

    def list_external_requests(self, *, principal: AuthenticatedPrincipal) -> list[ExternalRequestResponse]:
        if principal.scope != RoleScope.DEPARTMENT or principal.department_id is None:
            if principal.role_code != "system_admin":
                raise ForbiddenError("Department membership required to view external assistance requests.")
        engine = self._require_engine()
        with engine.connect() as conn:
            where = "1=1" if principal.role_code == "system_admin" else "er.requesting_department_id = :did"
            rows = conn.execute(
                text(
                    f"""
                    SELECT er.*, i.incident_code, d.name AS dept_name
                    FROM public.external_resource_requests er
                    JOIN public.incidents i ON i.id = er.incident_id
                    JOIN public.departments d ON d.id = er.requesting_department_id
                    WHERE {where}
                    ORDER BY er.created_at DESC
                    LIMIT 100
                    """
                ),
                {"did": principal.department_id},
            ).mappings().all()
            return [
                ExternalRequestResponse(
                    id=r["id"],
                    incident_id=r["incident_id"],
                    incident_code=r["incident_code"],
                    requesting_department_id=r["requesting_department_id"],
                    requesting_department_name=r["dept_name"],
                    external_agency_name=r["external_agency_name"],
                    external_agency_type=ExternalAgencyType(r["external_agency_type"]),
                    requested_capability_code=r["requested_capability_code"],
                    requested_quantity=int(r["requested_quantity"]),
                    confirmed_quantity=int(r["confirmed_quantity"] or 0),
                    request_status=ExternalRequestStatus(r["request_status"]),
                    external_reference_code=r["external_reference_code"],
                    added_resource_id=r["added_resource_id"],
                    notes=r["notes"],
                    confirmed_at=r["confirmed_at"],
                    created_at=r["created_at"],
                )
                for r in rows
            ]

    def create_external_request(
        self, *, principal: AuthenticatedPrincipal, payload: ExternalRequestCreateRequest
    ) -> ExternalRequestResponse:
        if principal.scope != RoleScope.DEPARTMENT or principal.department_id is None:
            raise ForbiddenError("Department membership required to log external assistance.")

        engine = self._require_engine()
        with engine.begin() as conn:
            inc = conn.execute(
                text("SELECT id FROM public.incidents WHERE id = :iid"),
                {"iid": payload.incident_id},
            ).first()
            if inc is None:
                raise NotFoundError("Incident not found.")

            er_id = conn.execute(
                text(
                    """
                    INSERT INTO public.external_resource_requests (
                        incident_id, requesting_department_id, requested_by_profile_id,
                        external_agency_name, external_agency_type,
                        requested_capability_code, requested_quantity,
                        request_status, confirmed_quantity, notes
                    )
                    VALUES (
                        :iid, :did, :actor,
                        :aname, CAST(:atype AS public.external_agency_type),
                        :cap, :qty,
                        'submitted', 0, :notes
                    )
                    RETURNING id
                    """
                ),
                {
                    "iid": payload.incident_id,
                    "did": principal.department_id,
                    "actor": principal.profile_id,
                    "aname": payload.external_agency_name.strip(),
                    "atype": payload.external_agency_type.value,
                    "cap": payload.requested_capability_code.strip(),
                    "qty": payload.requested_quantity,
                    "notes": payload.notes.strip() if payload.notes else None,
                },
            ).scalar_one()
            self._insert_audit(
                conn,
                principal=principal,
                action="external_assistance_recorded",
                entity_type="external_resource_request",
                entity_id=er_id,
                metadata={
                    "agency": payload.external_agency_name,
                    "capability": payload.requested_capability_code,
                    "requested_quantity": payload.requested_quantity,
                },
            )
        return [r for r in self.list_external_requests(principal=principal) if r.id == er_id][0]

    def confirm_external_request(
        self,
        *,
        external_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: ExternalRequestConfirmRequest,
    ) -> ExternalRequestResponse:
        if principal.scope != RoleScope.DEPARTMENT or principal.department_id is None:
            if principal.role_code != "system_admin":
                raise ForbiddenError("Department authorization required to confirm external assistance.")

        engine = self._require_engine()
        now = _utc_now()
        with engine.begin() as conn:
            er = conn.execute(
                text("SELECT * FROM public.external_resource_requests WHERE id = :erid FOR UPDATE"),
                {"erid": external_id},
            ).mappings().first()
            if er is None:
                raise NotFoundError("External request not found.")
            if principal.role_code != "system_admin" and er["requesting_department_id"] != principal.department_id:
                raise ForbiddenError("Cannot confirm external request owned by another department.")

            # Create an operational auxiliary resource owned by requesting department for CP-SAT pool
            res_code = f"EXT-{uuid.uuid4().hex[:6].upper()}"
            dept_loc = conn.execute(
                text(
                    "SELECT ST_Y(headquarters_location::geometry) AS lat, ST_X(headquarters_location::geometry) AS lon FROM public.departments WHERE id = :did"
                ),
                {"did": er["requesting_department_id"]},
            ).mappings().first()
            lat = float(dept_loc["lat"]) if dept_loc and dept_loc["lat"] is not None else 17.7118
            lon = float(dept_loc["lon"]) if dept_loc and dept_loc["lon"] is not None else 83.3025

            added_res_id = conn.execute(
                text(
                    """
                    INSERT INTO public.resources (
                        owner_department_id, resource_code, name, resource_type, status,
                        total_quantity, available_quantity, unit_label, home_station_name,
                        home_location, current_location, operational_eligible, is_simulated
                    )
                    VALUES (
                        :did, :rcode, :rname, 'external_mutual_aid', 'available',
                        :qty, :qty, 'unit', :station,
                        ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                        ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                        TRUE, TRUE
                    )
                    RETURNING id
                    """
                ),
                {
                    "did": er["requesting_department_id"],
                    "rcode": res_code,
                    "rname": f"{er['external_agency_name']} ({er['requested_capability_code']})",
                    "qty": payload.confirmed_quantity,
                    "station": er["external_agency_name"],
                    "lon": lon,
                    "lat": lat,
                },
            ).scalar_one()

            conn.execute(
                text(
                    """
                    INSERT INTO public.resource_capabilities (
                        resource_id, capability_code, capability_name,
                        proficiency_level, capacity_per_unit, capacity_unit
                    )
                    VALUES (
                        :rid, :cap, :cname, 5, 1, 'unit'
                    )
                    """
                ),
                {
                    "rid": added_res_id,
                    "cap": er["requested_capability_code"],
                    "cname": er["requested_capability_code"].replace("_", " "),
                },
            )

            conn.execute(
                text(
                    """
                    UPDATE public.external_resource_requests
                    SET request_status = 'approved',
                        confirmed_quantity = :cqty,
                        confirmed_at = :now_ts,
                        confirmed_by_profile_id = :actor,
                        external_reference_code = COALESCE(:ref, external_reference_code),
                        added_resource_id = :arid,
                        notes = COALESCE(:notes, notes)
                    WHERE id = :erid
                    """
                ),
                {
                    "cqty": payload.confirmed_quantity,
                    "now_ts": now,
                    "actor": principal.profile_id,
                    "ref": payload.external_reference_code,
                    "arid": added_res_id,
                    "notes": payload.notes,
                    "erid": external_id,
                },
            )

            self._insert_audit(
                conn,
                principal=principal,
                action="external_assistance_confirmed",
                entity_type="external_resource_request",
                entity_id=external_id,
                metadata={
                    "confirmed_quantity": payload.confirmed_quantity,
                    "added_resource_code": res_code,
                },
            )

        if payload.trigger_reoptimization:
            self._alloc.try_coalesced_reoptimization(
                trigger_event=f"external_resource_confirmed:{external_id}",
                principal=principal,
                include_simulated=True,
            )

        return [r for r in self.list_external_requests(principal=principal) if r.id == external_id][0]

    def list_resource_history(
        self, *, resource_id: UUID, principal: AuthenticatedPrincipal
    ) -> list[ResourceAvailabilityHistoryItem]:
        if principal.scope != RoleScope.DEPARTMENT and principal.role_code != "system_admin":
            raise ForbiddenError("Department authorization required to inspect resource history.")
        engine = self._require_engine()
        with engine.connect() as conn:
            res = conn.execute(
                text("SELECT owner_department_id FROM public.resources WHERE id = :rid"),
                {"rid": resource_id},
            ).first()
            if res is None:
                raise NotFoundError("Resource not found.")
            if principal.role_code != "system_admin" and res[0] != principal.department_id:
                raise ForbiddenError("Cannot view usage ledger for another department's asset.")
            rows = conn.execute(
                text(
                    """
                    SELECT id, resource_id, incident_id, allocation_plan_id,
                           availability_state::text AS availability_state,
                           quantity, is_active, notes, valid_from, valid_until
                    FROM public.resource_availability_records
                    WHERE resource_id = :rid
                    ORDER BY valid_from DESC
                    LIMIT 50
                    """
                ),
                {"rid": resource_id},
            ).mappings().all()
            return [ResourceAvailabilityHistoryItem(**dict(r)) for r in rows]

    # -------------------------------------------------------------------------
    # 6. Developer Phase 4 Operational Analytics + Civilian Report Lifecycle
    # -------------------------------------------------------------------------

    def get_phase4_analytics_summary(
        self, *, principal: AuthenticatedPrincipal
    ) -> Phase4AnalyticsSummaryResponse:
        if "analytics:read_geospatial_aggregates" not in principal.permissions and principal.scope not in (
            RoleScope.DEVELOPER,
            RoleScope.SYSTEM,
        ):
            raise ForbiddenError("Developer analytics permissions required.")

        engine = self._require_engine()
        with engine.connect() as conn:
            mission_counts = conn.execute(
                text(
                    """
                    SELECT mission_status::text AS status, COUNT(*) AS cnt
                    FROM public.rescue_missions
                    GROUP BY mission_status
                    """
                )
            ).mappings().all()
            dist = [StatusCountItem(status=r["status"], count=int(r["cnt"])) for r in mission_counts]
            by_stat = {r["status"]: int(r["cnt"]) for r in mission_counts}

            active_cnt = sum(by_stat.get(s, 0) for s in _ACTIVE_MISSION_STATES)
            completed_cnt = by_stat.get("completed", 0)
            aborted_cnt = by_stat.get("aborted", 0) + by_stat.get("failed", 0)

            ver_cnt = int(
                conn.execute(
                    text("SELECT COUNT(*) FROM public.rescue_missions WHERE completion_verified_at IS NOT NULL")
                ).scalar_one()
            )
            dur_row = conn.execute(
                text(
                    """
                    SELECT AVG(EXTRACT(EPOCH FROM (arrived_at - dispatched_at)) / 60.0) AS avg_arr,
                           AVG(EXTRACT(EPOCH FROM (completed_at - dispatched_at)) / 60.0) AS avg_comp
                    FROM public.rescue_missions
                    WHERE dispatched_at IS NOT NULL
                    """
                )
            ).mappings().one()

            rr_tot = int(conn.execute(text("SELECT COUNT(*) FROM public.resource_requests")).scalar_one())
            rr_app = int(
                conn.execute(
                    text("SELECT COUNT(*) FROM public.resource_requests WHERE transfer_status IN ('accepted', 'partially_accepted', 'released')")
                ).scalar_one()
            )
            rr_rel = int(
                conn.execute(
                    text("SELECT COUNT(*) FROM public.resource_requests WHERE transfer_status = 'released'")
                ).scalar_one()
            )

            er_tot = int(conn.execute(text("SELECT COUNT(*) FROM public.external_resource_requests")).scalar_one())
            er_conf = int(
                conn.execute(
                    text("SELECT COUNT(*) FROM public.external_resource_requests WHERE request_status IN ('approved', 'en_route', 'fulfilled')")
                ).scalar_one()
            )

            rev_app = int(
                conn.execute(
                    text("SELECT COUNT(*) FROM public.allocation_human_reviews WHERE decision = 'accepted_for_planning'")
                ).scalar_one()
            )
            rev_rej = int(
                conn.execute(
                    text("SELECT COUNT(*) FROM public.allocation_human_reviews WHERE decision = 'rejected'")
                ).scalar_one()
            )
            inc_closed = int(
                conn.execute(
                    text("SELECT COUNT(*) FROM public.incidents WHERE status IN ('resolved', 'closed')")
                ).scalar_one()
            )

            return Phase4AnalyticsSummaryResponse(
                active_missions_count=active_cnt,
                completed_missions_count=completed_cnt,
                verified_missions_count=ver_cnt,
                aborted_unable_missions_count=aborted_cnt,
                mission_status_distribution=dist,
                avg_dispatch_to_arrival_minutes=(
                    round(float(dur_row["avg_arr"]), 2) if dur_row["avg_arr"] is not None else None
                ),
                avg_dispatch_to_completion_minutes=(
                    round(float(dur_row["avg_comp"]), 2) if dur_row["avg_comp"] is not None else None
                ),
                assistance_requests_total=rr_tot,
                approved_transfers_total=rr_app,
                released_transfers_total=rr_rel,
                external_requests_total=er_tot,
                confirmed_external_requests_total=er_conf,
                plan_reviews_approved_total=rev_app,
                plan_reviews_rejected_total=rev_rej,
                incidents_resolved_or_closed_total=inc_closed,
                generated_at=_utc_now(),
            )

    def list_civilian_reports_lifecycle(
        self,
        *,
        reporter: AuthenticatedPrincipal | GuestPrincipal,
        base_reports: list[CivilianReportResponse],
    ) -> list[CivilianReportLifecycleResponse]:
        if not base_reports:
            return []
        engine = self._require_engine()
        inc_ids = list({r.linked_incident_id for r in base_reports if r.linked_incident_id is not None})
        inc_map: dict[UUID, Any] = {}
        mission_stats: dict[UUID, Any] = {}

        if inc_ids:
            with engine.connect() as conn:
                for row in conn.execute(
                    text(
                        """
                        SELECT i.id, i.incident_code, i.status::text AS status, i.verified_at,
                               EXISTS (
                                   SELECT 1 FROM public.incident_department_alerts ida
                                   WHERE ida.incident_id = i.id AND ida.acknowledged_at IS NOT NULL
                               ) AS dept_acked
                        FROM public.incidents i
                        WHERE i.id = ANY(:iids)
                        """
                    ),
                    {"iids": inc_ids},
                ).mappings().all():
                    inc_map[row["id"]] = row

                for mrow in conn.execute(
                    text(
                        """
                        SELECT incident_id,
                               COUNT(*) FILTER (WHERE mission_status IN ('assigned', 'acknowledged', 'en_route', 'on_scene', 'in_progress')) AS active_cnt,
                               COUNT(*) FILTER (WHERE mission_status IN ('en_route', 'on_scene', 'in_progress')) AS prog_cnt,
                               MIN(estimated_duration_s) FILTER (WHERE mission_status IN ('assigned', 'acknowledged', 'en_route')) AS min_eta_s
                        FROM public.rescue_missions
                        WHERE incident_id = ANY(:iids)
                        GROUP BY incident_id
                        """
                    ),
                    {"iids": inc_ids},
                ).mappings().all():
                    mission_stats[mrow["incident_id"]] = mrow

        out: list[CivilianReportLifecycleResponse] = []
        for rep in base_reports:
            inc = inc_map.get(rep.linked_incident_id) if rep.linked_incident_id else None
            ms = mission_stats.get(rep.linked_incident_id) if rep.linked_incident_id else None
            stage = "report_received"
            label = "Report received"
            eta_min: int | None = None
            active_m = 0

            if inc is not None:
                ist = inc["status"]
                if ms is not None:
                    active_m = int(ms["active_cnt"] or 0)
                    if ms["min_eta_s"] is not None:
                        eta_min = max(1, int(round(float(ms["min_eta_s"]) / 60.0)))
                if ist in ("resolved", "closed"):
                    stage = "incident_resolved_or_closed"
                    label = "Incident resolved or closed"
                    eta_min = None
                elif ms is not None and int(ms["prog_cnt"] or 0) > 0:
                    stage = "response_in_progress"
                    label = "Response in progress"
                elif active_m > 0 or ist in ("dispatching", "active"):
                    stage = "response_assigned"
                    label = "Response assigned"
                elif inc["dept_acked"] or inc["verified_at"] is not None or ist == "claimed":
                    stage = "departmental_acknowledgement"
                    label = "Departmental acknowledgement"
                else:
                    stage = "incident_under_review"
                    label = "Incident under review"

            out.append(
                CivilianReportLifecycleResponse(
                    **rep.model_dump(),
                    linked_incident_code=inc["incident_code"] if inc else None,
                    linked_incident_status=inc["status"] if inc else None,
                    lifecycle_stage=stage,
                    lifecycle_label=label,
                    authorized_eta_minutes=eta_min,
                    active_missions_count=active_m,
                )
            )
        return out
