"""Google OR-Tools CP-SAT Lexicographic Resource Optimization Engine, Explainability, Reoptimization, and Sandbox."""

from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from ortools.sat.python import cp_model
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
from app.schemas.common import (
    AllocationPlanStatus,
    AllocationScopeType,
    AssignmentChangeType,
    AssignmentStatus,
    RoleScope,
    SeverityLevel,
)
from app.schemas.phase3 import (
    AllocationAssignmentDetailResponse,
    AllocationHumanReviewRequest,
    AllocationHumanReviewResponse,
    AllocationOptimizeRequest,
    AllocationPlanComparisonDetailResponse,
    AllocationPlanDetailResponse,
    AssignmentDiffRow,
    CrossDepartmentSuggestion,
    DeveloperSimulationRequest,
    DeveloperSimulationResponse,
    Phase3AnalyticsSummaryResponse,
    TravelMatrixRefreshRequest,
    TravelMatrixResponse,
    TravelEstimateResponse,
    UnmetDemandDetailItem,
    UrgencySimulationComparisonRow,
    UrgencyWeightsInput,
)
from app.services.osrm_service import OSRMRoutingService, TravelCostResult
from app.services.resource_service import ResourceInventoryService
from app.services.urgency_service import (
    DEFAULT_WEIGHTS,
    PROTOTYPE_URGENCY_DISCLAIMER,
    UrgencyAssessmentService,
    compute_wsm_urgency,
    normalize_urgency_weights,
)

logger = logging.getLogger("pravah.allocation")

_URGENCY_SCALE = 100
_CAP_WEIGHT_SCALE = 10


def _solve_lexicographic_cp_sat(
    *,
    incidents: list[dict[str, Any]],
    demands: list[dict[str, Any]],
    resources: list[dict[str, Any]],
    travel_matrix: dict[tuple[UUID, UUID], TravelCostResult],
    previous_assignments: dict[tuple[UUID, UUID], int],
    time_limit_seconds: float,
) -> dict[str, Any]:
    """
    Solve joint multi-incident resource allocation with strict lexicographic priorities:
      1. min Z1 = sum_{i,k} scale(U_i) * scale(p_k) * u_{ik}   (urgency-weighted unmet demand)
      2. min Z2 = sum_{i,j} t_{ij} * x_{ij}                     (road travel duration seconds)
      3. min Z3 = sum_{i,j} |x_{ij} - x^{prev}_{ij}|            (churn over uncommitted plans)
    Returns exact solver telemetry, assignments, served/unmet demand, and constraint explanations.
    """
    start_ts = time.perf_counter()

    if not incidents or not demands:
        return {
            "solver_status": "OPTIMAL",
            "optimality_proven": True,
            "solver_duration_ms": round((time.perf_counter() - start_ts) * 1000.0, 2),
            "z1_unmet_demand": 0.0,
            "z2_travel_cost_seconds": 0.0,
            "z3_churn_count": 0,
            "assignments": [],
            "unmet_demands": [],
            "diagnostic": "No active incident demands present to optimize.",
        }

    inc_by_id = {inc["id"]: inc for inc in incidents}
    res_by_id = {res["id"]: res for res in resources}

    model = cp_model.CpModel()
    x_vars: dict[tuple[UUID, UUID], cp_model.IntVar] = {}
    u_alloc_vars: dict[tuple[UUID, UUID, str], cp_model.IntVar] = {}
    served_vars: dict[tuple[UUID, str], cp_model.IntVar] = {}
    unmet_vars: dict[tuple[UUID, str], cp_model.IntVar] = {}

    # 1) Create demand variables s_{ik} + u_{ik} = d_{ik}
    for dem in demands:
        iid = dem["incident_id"]
        cap = dem["required_capability_code"]
        req_qty = int(dem["required_quantity"])
        s_var = model.NewIntVar(0, req_qty, f"s_{str(iid)[:8]}_{cap}")
        u_var = model.NewIntVar(0, req_qty, f"u_{str(iid)[:8]}_{cap}")
        model.Add(s_var + u_var == req_qty)
        served_vars[(iid, cap)] = s_var
        unmet_vars[(iid, cap)] = u_var

    # 2) Build eligible decision variables (i, j) & shared capability unit slots u_alloc[i,j,k]
    demands_by_inc: dict[UUID, list[dict[str, Any]]] = {}
    for dem in demands:
        demands_by_inc.setdefault(dem["incident_id"], []).append(dem)

    for res in resources:
        rid = res["id"]
        avail_qty = int(res["effective_available_quantity"])
        if avail_qty <= 0 or not res.get("operational_eligible", True):
            continue
        cap_map: dict[str, int] = res["capability_capacities"]
        if not cap_map:
            continue

        total_units_for_res: list[cp_model.IntVar] = []
        for inc in incidents:
            iid = inc["id"]
            inc_demands = demands_by_inc.get(iid, [])
            matching_caps = [d["required_capability_code"] for d in inc_demands if d["required_capability_code"] in cap_map]
            if not matching_caps:
                continue

            travel = travel_matrix.get((iid, rid))
            if travel is None or not travel.is_feasible or travel.travel_duration_s is None:
                continue

            x_ij = model.NewBoolVar(f"x_{str(iid)[:8]}_{str(rid)[:8]}")
            x_vars[(iid, rid)] = x_ij

            pair_unit_vars: list[cp_model.IntVar] = []
            for cap in matching_caps:
                u_ijk = model.NewIntVar(0, avail_qty, f"ua_{str(iid)[:8]}_{str(rid)[:8]}_{cap}")
                u_alloc_vars[(iid, rid, cap)] = u_ijk
                pair_unit_vars.append(u_ijk)
                total_units_for_res.append(u_ijk)

            # Link binary dispatch x_ij <-> at least one unit allocated to incident i
            model.Add(sum(pair_unit_vars) >= x_ij)
            model.Add(sum(pair_unit_vars) <= avail_qty * x_ij)

        # Indivisible availability + shared multi-capability capacity limit per physical unit pool
        if total_units_for_res:
            model.Add(sum(total_units_for_res) <= avail_qty)

    # 3) Link served demand s_{ik} <= sum_j c_{jk} * u_alloc[i,j,k]
    for dem in demands:
        iid = dem["incident_id"]
        cap = dem["required_capability_code"]
        s_var = served_vars[(iid, cap)]
        terms = []
        for res in resources:
            rid = res["id"]
            u_ijk = u_alloc_vars.get((iid, rid, cap))
            if u_ijk is not None:
                c_jk = int(res["capability_capacities"].get(cap, 1))
                terms.append(c_jk * u_ijk)
        if terms:
            model.Add(s_var <= sum(terms))
        else:
            model.Add(s_var == 0)

    # Objective expressions
    z1_terms = []
    for dem in demands:
        iid = dem["incident_id"]
        cap = dem["required_capability_code"]
        u_score = float(inc_by_id[iid]["urgency_score"])
        u_int = max(1, int(round(u_score * _URGENCY_SCALE)))
        p_int = max(1, int(round(float(dem.get("capability_weight", 1.0)) * _CAP_WEIGHT_SCALE)))
        z1_terms.append(u_int * p_int * unmet_vars[(iid, cap)])
    z1_expr = sum(z1_terms) if z1_terms else 0

    z2_terms = []
    for (iid, rid), x_var in x_vars.items():
        t_ij = int(travel_matrix[(iid, rid)].travel_duration_s or 60)
        z2_terms.append(t_ij * x_var)
    z2_expr = sum(z2_terms) if z2_terms else 0

    # Linearized |x_ij - prev_ij| plus fixed delta for previous pairs no longer in candidate pool
    z3_terms = []
    z3_fixed = 0
    for (iid, rid), prev_qty in previous_assignments.items():
        if prev_qty > 0 and (iid, rid) not in x_vars:
            z3_fixed += 1
    for (iid, rid), x_var in x_vars.items():
        if previous_assignments.get((iid, rid), 0) > 0:
            z3_terms.append(1 - x_var)
        else:
            z3_terms.append(x_var)
    z3_expr = (sum(z3_terms) if z3_terms else 0) + z3_fixed

    # Per-pass solver time allocation
    pass_timeout = max(0.5, float(time_limit_seconds) / 3.0)
    statuses: list[int] = []

    def _run_pass(minimize_expr: Any) -> tuple[cp_model.CpSolver, int]:
        model.Minimize(minimize_expr)
        slv = cp_model.CpSolver()
        slv.parameters.max_time_in_seconds = pass_timeout
        slv.parameters.num_search_workers = 4
        st = slv.Solve(model)
        return slv, st

    # Pass 1: Primary Objective Z1 (Unmet Urgency Demand)
    solver, status1 = _run_pass(z1_expr)
    statuses.append(status1)
    if status1 not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {
            "solver_status": solver.StatusName(status1),
            "optimality_proven": False,
            "solver_duration_ms": round((time.perf_counter() - start_ts) * 1000.0, 2),
            "z1_unmet_demand": None,
            "z2_travel_cost_seconds": None,
            "z3_churn_count": None,
            "assignments": [],
            "unmet_demands": [],
            "diagnostic": f"CP-SAT Pass 1 terminated with status {solver.StatusName(status1)}.",
        }
    z1_star = int(round(solver.ObjectiveValue()))
    if not isinstance(z1_expr, int):
        model.Add(z1_expr <= z1_star)

    # Pass 2: Secondary Objective Z2 (Road Travel Duration Seconds)
    if x_vars:
        solver2, status2 = _run_pass(z2_expr)
        statuses.append(status2)
        if status2 in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            solver = solver2
            z2_star = int(round(solver.ObjectiveValue()))
            model.Add(z2_expr <= z2_star)
        else:
            z2_star = int(sum(int(travel_matrix[k].travel_duration_s or 60) * solver.Value(v) for k, v in x_vars.items()))
    else:
        z2_star = 0

    # Pass 3: Tertiary Objective Z3 (Minimize Unnecessary Churn from Previous Plan)
    if x_vars:
        solver3, status3 = _run_pass(z3_expr)
        statuses.append(status3)
        if status3 in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            solver = solver3
            z3_star = int(round(solver.ObjectiveValue()))
        else:
            z3_star = z3_fixed
    else:
        z3_star = z3_fixed

    all_optimal = all(st == cp_model.OPTIMAL for st in statuses)
    overall_status = "OPTIMAL" if all_optimal else "FEASIBLE"

    # Extract assignments and constraint-grounded diagnostics
    raw_assignments: list[dict[str, Any]] = []
    for (iid, rid), x_var in x_vars.items():
        if solver.Value(x_var) != 1:
            continue
        inc = inc_by_id[iid]
        res = res_by_id[rid]
        travel = travel_matrix[(iid, rid)]

        served_caps = []
        total_units_assigned = 0
        for cap, c_jk in res["capability_capacities"].items():
            u_ijk = u_alloc_vars.get((iid, rid, cap))
            if u_ijk is None:
                continue
            units = int(solver.Value(u_ijk))
            if units > 0:
                total_units_assigned += units
                served_caps.append(
                    {
                        "capability_code": cap,
                        "units_allocated": units,
                        "capacity_per_unit": int(c_jk),
                        "capacity_contributed": units * int(c_jk),
                    }
                )
        if total_units_assigned <= 0:
            continue

        # Deterministic alternative classification for this incident-capability scope
        needed_caps = {s["capability_code"] for s in served_caps}
        alt_summary: list[dict[str, Any]] = []
        feasible_alternatives_durations: list[int] = []

        for other in resources:
            if other["id"] == rid:
                continue
            other_caps = set(other["capability_capacities"].keys())
            if not (needed_caps & other_caps):
                alt_reason = "ineligible_capability"
            elif other["is_committed_protected"]:
                alt_reason = "reserved_committed"
            elif other["effective_available_quantity"] <= 0 or not other.get("operational_eligible", True):
                alt_reason = "unavailable_status"
            else:
                otravel = travel_matrix.get((iid, other["id"]))
                if otravel is None or not otravel.is_feasible or otravel.travel_duration_s is None:
                    alt_reason = "route_infeasible"
                else:
                    feasible_alternatives_durations.append(int(otravel.travel_duration_s))
                    # Check if other unit was allocated elsewhere in joint solve
                    allocated_elsewhere = any(
                        solver.Value(ov) == 1
                        for (oi, orid), ov in x_vars.items()
                        if orid == other["id"] and oi != iid
                    )
                    alt_reason = (
                        "assigned_higher_urgency_or_joint_tradeoff"
                        if allocated_elsewhere
                        else "feasible_unselected_longer_travel_or_redundant"
                    )
            otravel_val = travel_matrix.get((iid, other["id"]))
            alt_summary.append(
                {
                    "resource_code": other["resource_code"],
                    "department_code": other["owner_department_code"],
                    "category": alt_reason,
                    "travel_seconds": otravel_val.travel_duration_s if otravel_val else None,
                    "travel_source": otravel_val.travel_source if otravel_val else None,
                }
            )

        is_fastest_feasible = bool(
            travel.travel_duration_s is not None
            and (
                not feasible_alternatives_durations
                or travel.travel_duration_s <= min(feasible_alternatives_durations)
            )
        )

        # Prior commitment / plan change type
        prev_qty = previous_assignments.get((iid, rid))
        had_prev_other = any(
            pi != iid and pr == rid and pq > 0 for (pi, pr), pq in previous_assignments.items()
        )
        if not previous_assignments:
            change_type = AssignmentChangeType.ADDED
            prev_inc = None
        elif prev_qty and prev_qty > 0:
            change_type = (
                AssignmentChangeType.UNCHANGED
                if prev_qty == total_units_assigned
                else AssignmentChangeType.MODIFIED
            )
            prev_inc = iid
        elif had_prev_other:
            change_type = AssignmentChangeType.REASSIGNED
            prev_inc = next(
                (pi for (pi, pr), pq in previous_assignments.items() if pr == rid and pq > 0),
                None,
            )
        else:
            change_type = AssignmentChangeType.ADDED
            prev_inc = None

        expl = {
            "incident_code": inc["incident_code"],
            "incident_urgency_score": inc["urgency_score"],
            "selected_resource_code": res["resource_code"],
            "resource_available_quantity": int(res["effective_available_quantity"]),
            "served_capabilities": served_caps,
            "estimated_travel_seconds": travel.travel_duration_s,
            "travel_source": travel.travel_source,
            "travel_distance_m": travel.travel_distance_m,
            "route_feasible": travel.is_feasible,
            "constraints_satisfied": True,
            "is_fastest_among_feasible_candidates": is_fastest_feasible,
            "solver_status": overall_status,
            "optimality_proven": all_optimal,
            "change_type": change_type.value,
            "previous_quantity": prev_qty,
            "alternatives_evaluated": alt_summary[:8],
            "summary_text": (
                f"Joint CP-SAT ({overall_status}) assigned {total_units_assigned} unit(s) of "
                f"{res['resource_code']} to {inc['incident_code']} (Urgency {inc['urgency_score']:.1f}) "
                f"satisfying availability, capability, capacity & route feasibility constraints; "
                f"travel estimate {round((travel.travel_duration_s or 0) / 60.0, 1)} min via {travel.travel_source}."
            ),
        }
        raw_assignments.append(
            {
                "incident_id": iid,
                "incident_code": inc["incident_code"],
                "incident_title": inc["title"],
                "incident_urgency_score": inc["urgency_score"],
                "resource_id": rid,
                "resource_code": res["resource_code"],
                "resource_name": res["name"],
                "assigned_department_id": res["owner_department_id"],
                "assigned_department_code": res["owner_department_code"],
                "assigned_quantity": total_units_assigned,
                "served_capabilities": served_caps,
                "change_type": change_type,
                "previous_incident_id": prev_inc,
                "previous_quantity": prev_qty,
                "estimated_travel_seconds": travel.travel_duration_s,
                "estimated_travel_minutes": round(float(travel.travel_duration_s or 0) / 60.0, 2),
                "travel_distance_m": travel.travel_distance_m,
                "travel_source": travel.travel_source,
                "assignment_score": round(float(inc["urgency_score"]), 4),
                "explanation": expl,
            }
        )

    # Extract unmet demands and shortage escalation options
    unmet_items: list[dict[str, Any]] = []
    for dem in demands:
        iid = dem["incident_id"]
        cap = dem["required_capability_code"]
        req_qty = int(dem["required_quantity"])
        s_val = int(solver.Value(served_vars[(iid, cap)]))
        u_val = int(solver.Value(unmet_vars[(iid, cap)]))
        if u_val > 0:
            inc = inc_by_id[iid]
            unmet_items.append(
                {
                    "incident_id": iid,
                    "incident_code": inc["incident_code"],
                    "incident_title": inc["title"],
                    "incident_urgency_score": float(inc["urgency_score"]),
                    "required_capability_code": cap,
                    "required_quantity": req_qty,
                    "served_quantity": s_val,
                    "unmet_quantity": u_val,
                    "capability_weight": float(dem.get("capability_weight", 1.0)),
                    "shortage_severity": "total" if s_val == 0 else "partial",
                }
            )

    return {
        "solver_status": overall_status,
        "optimality_proven": all_optimal,
        "solver_duration_ms": round((time.perf_counter() - start_ts) * 1000.0, 2),
        "z1_unmet_demand": round(z1_star / (_URGENCY_SCALE * _CAP_WEIGHT_SCALE), 4),
        "z2_travel_cost_seconds": float(z2_star),
        "z3_churn_count": int(z3_star),
        "assignments": raw_assignments,
        "unmet_demands": unmet_items,
        "diagnostic": (
            f"Solved strictly lexicographically (Z1 -> Z2 -> Z3) across {len(incidents)} incident(s) "
            f"and {len(resources)} resource record(s); status={overall_status}."
        ),
    }


class AllocationOptimizationService:
    """Orchestrates coherent snapshot loading, OSRM matrix generation, CP-SAT solve, comparison, review, and sandbox."""

    def __init__(self, settings: Settings, *, engine: Engine | None = None) -> None:
        self._settings = settings
        self._engine = engine
        self._urgency = UrgencyAssessmentService(settings, engine=engine)
        self._resources = ResourceInventoryService(settings, engine=engine)
        self._osrm = OSRMRoutingService(settings)

    def _require_engine(self) -> Engine:
        eng = self._engine or get_engine(self._settings)
        if eng is None:
            raise ServiceUnavailableError("Database connectivity is not configured.")
        return eng

    def _compute_shortage_suggestions(
        self,
        *,
        unmet_raw: list[dict[str, Any]],
        all_resources: list[dict[str, Any]],
        depts_by_id: dict[UUID, dict[str, Any]],
    ) -> list[UnmetDemandDetailItem]:
        enriched: list[UnmetDemandDetailItem] = []
        for u in unmet_raw:
            cap = u["required_capability_code"]
            by_dept: dict[UUID, dict[str, Any]] = {}
            for r in all_resources:
                if cap not in r["capability_capacities"]:
                    continue
                if r["effective_available_quantity"] <= 0 or not r.get("operational_eligible", True):
                    continue
                did = r["owner_department_id"]
                bucket = by_dept.setdefault(
                    did,
                    {
                        "department_id": did,
                        "department_code": r["owner_department_code"],
                        "department_name": r["owner_department_name"],
                        "available_resource_count": 0,
                        "available_capacity": 0,
                        "sample_resource_codes": [],
                    },
                )
                bucket["available_resource_count"] += 1
                bucket["available_capacity"] += int(r["effective_available_quantity"]) * int(
                    r["capability_capacities"][cap]
                )
                if len(bucket["sample_resource_codes"]) < 3:
                    bucket["sample_resource_codes"].append(r["resource_code"])

            suggestions = [CrossDepartmentSuggestion(**d) for d in by_dept.values()]
            ext_needed = u["unmet_quantity"] > sum(s.available_capacity for s in suggestions)
            enriched.append(
                UnmetDemandDetailItem(
                    incident_id=u["incident_id"],
                    incident_code=u["incident_code"],
                    incident_title=u["incident_title"],
                    incident_urgency_score=u["incident_urgency_score"],
                    required_capability_code=cap,
                    required_quantity=u["required_quantity"],
                    served_quantity=u["served_quantity"],
                    unmet_quantity=u["unmet_quantity"],
                    capability_weight=u["capability_weight"],
                    shortage_severity=u["shortage_severity"],
                    cross_department_suggestions=suggestions,
                    external_escalation_recommended=ext_needed,
                    explanation=(
                        f"Shortage of {u['unmet_quantity']} capacity unit(s) for '{cap}' at {u['incident_code']} "
                        f"({u['served_quantity']}/{u['required_quantity']} covered). "
                        + (
                            "No unallocated compatible resources remain in active pool; external agency request recommended."
                            if ext_needed
                            else "Compatible capacity exists in cross-department inventories; consider interdepartmental assistance request."
                        )
                    ),
                )
            )
        return enriched

    def _load_snapshot(
        self,
        conn: Connection,
        *,
        include_simulated: bool,
        include_operational: bool,
        scope_incident_id: UUID | None = None,
        scope_department_id: UUID | None = None,
    ) -> dict[str, Any]:
        # Ensure provisional urgency and demands are populated before snapshotting
        self._urgency.ensure_provisional_assessments(
            conn,
            include_simulated=include_simulated,
            include_operational=include_operational,
        )

        inc_filters = [
            "i.status NOT IN ('resolved', 'closed', 'duplicate_merged')",
            "((:inc_sim = TRUE AND i.is_simulated = TRUE) OR (:inc_op = TRUE AND i.is_simulated = FALSE))",
        ]
        params: dict[str, Any] = {
            "inc_sim": include_simulated,
            "inc_op": include_operational,
        }
        if scope_incident_id is not None:
            inc_filters.append("i.id = :scope_inc_id")
            params["scope_inc_id"] = scope_incident_id
        if scope_department_id is not None:
            inc_filters.append("public.department_can_access_incident(i.id, :scope_dept_id)")
            params["scope_dept_id"] = scope_department_id

        inc_rows = conn.execute(
            text(
                f"""
                SELECT i.id, i.incident_code, i.title, i.hazard_type::text AS hazard_type,
                       i.status::text AS status, i.primary_department_id,
                       i.first_reported_at, i.is_simulated, i.version,
                       ST_Y(i.centroid_location::geometry) AS latitude,
                       ST_X(i.centroid_location::geometry) AS longitude,
                       COALESCE(u.urgency_score, 25.0) AS urgency_score,
                       u.ranking_position,
                       COALESCE(u.raw_factors, '{{}}'::jsonb) AS raw_factors,
                       u.verification_status
                FROM public.incidents i
                LEFT JOIN public.urgency_assessment_records u
                       ON u.incident_id = i.id AND u.is_current = TRUE
                WHERE {' AND '.join(inc_filters)}
                ORDER BY COALESCE(u.urgency_score, 0) DESC, i.first_reported_at ASC
                """
            ),
            params,
        ).mappings().all()

        incidents = [dict(r) for r in inc_rows]
        inc_ids = [inc["id"] for inc in incidents]
        for inc in incidents:
            self._resources.ensure_requirements_from_templates(
                conn,
                incident_id=inc["id"],
                hazard_type=inc["hazard_type"],
                is_simulated=bool(inc["is_simulated"]),
            )

        demands: list[dict[str, Any]] = []
        if inc_ids:
            d_rows = conn.execute(
                text(
                    """
                    SELECT id, incident_id, required_capability_code, preferred_department_id,
                           GREATEST(required_quantity - fulfilled_quantity, 0) AS remaining_qty,
                           required_quantity, fulfilled_quantity, priority_rank,
                           source, capability_weight
                    FROM public.incident_resource_requirements
                    WHERE incident_id = ANY(:iids)
                      AND requirement_status IN ('open', 'partially_fulfilled')
                      AND required_quantity > fulfilled_quantity
                    ORDER BY priority_rank ASC
                    """
                ),
                {"iids": inc_ids},
            ).mappings().all()
            for r in d_rows:
                item = dict(r)
                item["required_quantity"] = int(item["remaining_qty"])
                demands.append(item)

        res_rows = conn.execute(
            text(
                """
                SELECT r.id, r.owner_department_id, d.code AS owner_department_code,
                       d.name AS owner_department_name, r.resource_code, r.name,
                       r.resource_type, r.status::text AS status,
                       r.total_quantity, r.available_quantity, r.travel_constraints,
                       r.operational_eligible, r.is_simulated, r.version,
                       ST_Y(COALESCE(r.current_location, r.home_location)::geometry) AS latitude,
                       ST_X(COALESCE(r.current_location, r.home_location)::geometry) AS longitude,
                       COALESCE(
                         (
                           SELECT SUM(rar.quantity) FROM public.resource_availability_records rar
                           WHERE rar.resource_id = r.id
                             AND rar.is_active = TRUE
                             AND rar.availability_state IN ('committed_reserved', 'deployed')
                         ), 0
                       ) AS committed_qty
                FROM public.resources r
                JOIN public.departments d ON d.id = r.owner_department_id
                WHERE d.is_active = TRUE
                  AND (
                    (:inc_sim = TRUE AND r.is_simulated = TRUE)
                    OR (:inc_op = TRUE AND r.is_simulated = FALSE)
                  )
                ORDER BY r.resource_code ASC
                """
            ),
            {"inc_sim": include_simulated, "inc_op": include_operational},
        ).mappings().all()

        res_ids = [r["id"] for r in res_rows]
        cap_by_res: dict[UUID, dict[str, int]] = {}
        if res_ids:
            c_rows = conn.execute(
                text(
                    """
                    SELECT resource_id, capability_code, capacity_per_unit
                    FROM public.resource_capabilities
                    WHERE resource_id = ANY(:rids)
                    """
                ),
                {"rids": res_ids},
            ).mappings().all()
            for c in c_rows:
                cap_by_res.setdefault(c["resource_id"], {})[c["capability_code"]] = int(
                    c["capacity_per_unit"] or 1
                )

        resources: list[dict[str, Any]] = []
        for r in res_rows:
            item = dict(r)
            item["capability_capacities"] = cap_by_res.get(item["id"], {})
            committed_qty = int(item.get("committed_qty") or 0)
            is_committed_protected = (
                item["status"] in ("reserved", "deployed") or committed_qty > 0
            )
            item["is_committed_protected"] = is_committed_protected
            if (
                item["status"] != "available"
                or not item["operational_eligible"]
            ):
                eff_qty = 0
            else:
                eff_qty = max(0, int(item["available_quantity"]) - committed_qty)
            item["effective_available_quantity"] = eff_qty
            resources.append(item)

        inc_state_ver = sum(int(i["version"]) for i in incidents) or 1
        res_state_ver = sum(int(r["version"]) for r in resources) or 1
        cfg = self._urgency.load_active_config(conn)

        depts = {
            d["id"]: dict(d)
            for d in conn.execute(
                text("SELECT id, code, name FROM public.departments WHERE is_active = TRUE")
            ).mappings().all()
        }

        return {
            "incidents": incidents,
            "demands": demands,
            "resources": resources,
            "incident_state_version": inc_state_ver,
            "resource_state_version": res_state_ver,
            "urgency_config_version": int(cfg["config_version"]),
            "depts_by_id": depts,
        }

    def _hydrate_plan(self, conn: Connection, plan_id: UUID) -> AllocationPlanDetailResponse:
        plan = conn.execute(
            text(
                """
                SELECT * FROM public.allocation_plans WHERE id = :pid
                """
            ),
            {"pid": plan_id},
        ).mappings().first()
        if plan is None:
            raise NotFoundError("Allocation plan not found.")

        a_rows = conn.execute(
            text(
                """
                SELECT aa.*, i.incident_code, i.title AS incident_title,
                       r.resource_code, r.name AS resource_name,
                       d.code AS assigned_department_code
                FROM public.allocation_assignments aa
                JOIN public.incidents i ON i.id = aa.incident_id
                JOIN public.resources r ON r.id = aa.resource_id
                JOIN public.departments d ON d.id = aa.assigned_department_id
                WHERE aa.allocation_plan_id = :pid
                ORDER BY aa.assignment_score DESC NULLS LAST, i.incident_code ASC, r.resource_code ASC
                """
            ),
            {"pid": plan_id},
        ).mappings().all()

        assignments = [
            AllocationAssignmentDetailResponse(
                id=a["id"],
                allocation_plan_id=a["allocation_plan_id"],
                incident_id=a["incident_id"],
                incident_code=a["incident_code"],
                incident_title=a["incident_title"],
                incident_urgency_score=float(a["assignment_score"]) if a["assignment_score"] is not None else None,
                resource_id=a["resource_id"],
                resource_code=a["resource_code"],
                resource_name=a["resource_name"],
                requirement_id=a["requirement_id"],
                assigned_department_id=a["assigned_department_id"],
                assigned_department_code=a["assigned_department_code"],
                assigned_quantity=int(a["assigned_quantity"]),
                served_capabilities=list(a["served_capabilities"] or []),
                change_type=AssignmentChangeType(a["change_type"]),
                previous_incident_id=a["previous_incident_id"],
                previous_quantity=a["previous_quantity"],
                estimated_travel_seconds=a["estimated_travel_seconds"],
                estimated_travel_minutes=float(a["estimated_travel_minutes"]) if a["estimated_travel_minutes"] is not None else None,
                travel_distance_m=a["travel_distance_m"],
                travel_source=a["travel_source"] or "fallback_haversine_estimate",
                assignment_score=float(a["assignment_score"]) if a["assignment_score"] is not None else None,
                assignment_status=AssignmentStatus(a["assignment_status"]),
                review_status=a["review_status"] or "pending_review",
                explanation=dict(a["explanation"] or a["rationale"] or {}),
            )
            for a in a_rows
        ]

        unmet_parsed = [
            UnmetDemandDetailItem(**u) for u in (plan["unmet_demands"] or [])
        ]

        return AllocationPlanDetailResponse(
            id=plan["id"],
            plan_group_id=plan["plan_group_id"],
            plan_version=int(plan["plan_version"]),
            parent_plan_id=plan["parent_plan_id"],
            scope_type=AllocationScopeType(plan["scope_type"]),
            incident_id=plan["incident_id"],
            department_id=plan["department_id"],
            plan_status=AllocationPlanStatus(plan["plan_status"]),
            review_status=plan["review_status"] or "pending_review",
            review_notes=plan["review_notes"],
            reviewed_by_profile_id=plan["reviewed_by_profile_id"],
            reviewed_at=plan["reviewed_at"],
            trigger_event=plan["trigger_event"],
            incident_state_version=int(plan["incident_state_version"]),
            resource_state_version=int(plan["resource_state_version"]),
            urgency_config_version=plan["urgency_config_version"],
            solver_name=plan["solver_name"],
            solver_status=plan["solver_status"],
            optimality_proven=bool(plan["optimality_proven"]),
            time_limit_seconds=plan["time_limit_seconds"],
            solver_duration_ms=plan["solver_duration_ms"],
            objective_value=plan["objective_value"],
            z1_unmet_demand=plan["z1_unmet_demand"],
            z2_travel_cost_seconds=plan["z2_travel_cost_seconds"],
            z3_churn_count=plan["z3_churn_count"],
            baseline_metrics=dict(plan["baseline_metrics"] or {}),
            projected_metrics=dict(plan["projected_metrics"] or {}),
            comparison_summary=dict(plan["comparison_summary"] or {}),
            explanation_summary=dict(plan["explanation_summary"] or {}),
            assignments=assignments,
            unmet_demands=unmet_parsed,
            is_simulation=bool(plan["is_simulation"]),
            creates_rescue_mission=False,
            created_at=plan["created_at"],
            updated_at=plan["updated_at"],
        )

    def refresh_travel_matrix(
        self,
        *,
        principal: AuthenticatedPrincipal,
        payload: TravelMatrixRefreshRequest,
    ) -> TravelMatrixResponse:
        if principal.scope in (RoleScope.CIVILIAN, RoleScope.RESCUE):
            raise ForbiddenError("Route travel matrices are restricted to departmental and analytical personnel.")

        engine = self._require_engine()
        with engine.begin() as conn:
            snap = self._load_snapshot(conn, include_simulated=True, include_operational=True)
            incs = (
                [i for i in snap["incidents"] if i["id"] in set(payload.incident_ids)]
                if payload.incident_ids
                else snap["incidents"]
            )
            ress = (
                [r for r in snap["resources"] if r["id"] in set(payload.resource_ids)]
                if payload.resource_ids
                else snap["resources"]
            )
            matrix, osrm_reachable, warnings = self._osrm.compute_travel_matrix(
                incidents=incs,
                resources=ress,
                conn=conn,
                force_refresh=payload.force_refresh,
                persist_cache=True,
            )

        estimates = [
            TravelEstimateResponse(
                incident_id=t.incident_id,
                incident_code=t.incident_code,
                resource_id=t.resource_id,
                resource_code=t.resource_code,
                travel_source=t.travel_source,  # type: ignore[arg-type]
                provider_name=t.provider_name,
                osrm_profile=t.osrm_profile,
                travel_distance_m=t.travel_distance_m,
                travel_duration_s=t.travel_duration_s,
                estimated_travel_minutes=(
                    round(t.travel_duration_s / 60.0, 2)
                    if t.travel_duration_s is not None
                    else None
                ),
                is_feasible=t.is_feasible,
                infeasibility_reason=t.infeasibility_reason,
                estimated_at=t.estimated_at,
            )
            for t in matrix.values()
        ]
        return TravelMatrixResponse(
            osrm_configured=self._osrm.is_osrm_configured,
            osrm_reachable=osrm_reachable,
            osrm_base_url=self._settings.osrm_base_url,
            max_travel_seconds=self._settings.osrm_max_travel_seconds,
            estimates=estimates,
            warnings=warnings,
        )

    def generate_allocation_plan(
        self,
        *,
        principal: AuthenticatedPrincipal | None,
        payload: AllocationOptimizeRequest,
    ) -> AllocationPlanDetailResponse:
        if principal is not None:
            if (
                principal.role_code != "system_admin"
                and "allocation:generate" not in principal.permissions
            ):
                raise ForbiddenError("Not authorized to generate operational allocation plans.")

        engine = self._require_engine()
        with engine.begin() as conn:
            snap = self._load_snapshot(
                conn,
                include_simulated=payload.include_simulated,
                include_operational=payload.include_operational,
                scope_incident_id=payload.incident_id,
                scope_department_id=payload.department_id,
            )

            # Determine previous operational plan baseline for lexicographic Z3 & versioning
            prev_plan_row = None
            if payload.parent_plan_id is not None:
                prev_plan_row = conn.execute(
                    text("SELECT * FROM public.allocation_plans WHERE id = :pid"),
                    {"pid": payload.parent_plan_id},
                ).mappings().first()
            else:
                prev_plan_row = conn.execute(
                    text(
                        """
                        SELECT * FROM public.allocation_plans
                        WHERE is_simulation = FALSE
                          AND scope_type = CAST(:st AS public.allocation_scope_type)
                        ORDER BY created_at DESC, plan_version DESC
                        LIMIT 1
                        """
                    ),
                    {"st": payload.scope_type.value},
                ).mappings().first()

            prev_assignments: dict[tuple[UUID, UUID], int] = {}
            if prev_plan_row is not None:
                pa_rows = conn.execute(
                    text(
                        """
                        SELECT incident_id, resource_id, assigned_quantity
                        FROM public.allocation_assignments
                        WHERE allocation_plan_id = :pid
                        """
                    ),
                    {"pid": prev_plan_row["id"]},
                ).mappings().all()
                prev_assignments = {
                    (r["incident_id"], r["resource_id"]): int(r["assigned_quantity"])
                    for r in pa_rows
                }

            plan_group_id = (
                payload.plan_group_id
                or (prev_plan_row["plan_group_id"] if prev_plan_row is not None else None)
                or uuid4()
            )
            max_ver = conn.execute(
                text(
                    """
                    SELECT COALESCE(MAX(plan_version), 0)
                    FROM public.allocation_plans
                    WHERE plan_group_id = :gid
                    """
                ),
                {"gid": plan_group_id},
            ).scalar_one()
            next_version = int(max_ver) + 1

            travel_matrix, osrm_reachable, travel_warnings = self._osrm.compute_travel_matrix(
                incidents=snap["incidents"],
                resources=snap["resources"],
                conn=conn,
                force_refresh=payload.refresh_travel_matrix,
                persist_cache=True,
            )

            solved = _solve_lexicographic_cp_sat(
                incidents=snap["incidents"],
                demands=snap["demands"],
                resources=snap["resources"],
                travel_matrix=travel_matrix,
                previous_assignments=prev_assignments,
                time_limit_seconds=self._settings.allocation_solver_time_limit_seconds,
            )

            unmet_enriched = self._compute_shortage_suggestions(
                unmet_raw=solved["unmet_demands"],
                all_resources=snap["resources"],
                depts_by_id=snap["depts_by_id"],
            )

            # Concurrency / stale-snapshot check before persisting plan
            fresh_inc_ver = (
                conn.execute(
                    text(
                        """
                        SELECT COALESCE(SUM(version), 0)
                        FROM public.incidents
                        WHERE status NOT IN ('resolved', 'closed', 'duplicate_merged')
                          AND (
                            (:inc_sim = TRUE AND is_simulated = TRUE)
                            OR (:inc_op = TRUE AND is_simulated = FALSE)
                          )
                        """
                    ),
                    {"inc_sim": payload.include_simulated, "inc_op": payload.include_operational},
                ).scalar_one()
                or 1
            )
            stale_detected = (
                payload.incident_id is None
                and payload.department_id is None
                and int(fresh_inc_ver) != int(snap["incident_state_version"])
            )

            added = sum(1 for a in solved["assignments"] if a["change_type"] == AssignmentChangeType.ADDED)
            reassigned = sum(1 for a in solved["assignments"] if a["change_type"] == AssignmentChangeType.REASSIGNED)
            modified = sum(1 for a in solved["assignments"] if a["change_type"] == AssignmentChangeType.MODIFIED)
            unchanged = sum(1 for a in solved["assignments"] if a["change_type"] == AssignmentChangeType.UNCHANGED)
            removed = max(
                0,
                len(prev_assignments) - sum(1 for a in solved["assignments"] if (a["incident_id"], a["resource_id"]) in prev_assignments),
            )

            comparison_summary = {
                "baseline_plan_id": str(prev_plan_row["id"]) if prev_plan_row else None,
                "baseline_version": int(prev_plan_row["plan_version"]) if prev_plan_row else None,
                "added_count": added,
                "removed_count": removed,
                "reassigned_count": reassigned,
                "modified_count": modified,
                "unchanged_count": unchanged,
                "stale_state_detected": stale_detected,
            }
            explanation_summary = {
                "diagnostic": solved["diagnostic"],
                "osrm_reachable": osrm_reachable,
                "travel_warnings": travel_warnings,
                "prototype_note": "Recommendations require human authorization; zero rescue teams are automatically dispatched.",
            }

            if prev_plan_row is not None:
                conn.execute(
                    text(
                        """
                        UPDATE public.allocation_plans
                        SET plan_status = 'superseded'
                        WHERE id = :pid AND plan_status IN ('draft', 'proposed')
                        """
                    ),
                    {"pid": prev_plan_row["id"]},
                )

            new_plan_id = conn.execute(
                text(
                    """
                    INSERT INTO public.allocation_plans (
                        plan_group_id, plan_version, parent_plan_id, scope_type,
                        incident_id, department_id, plan_status,
                        solver_name, solver_status, objective_value,
                        baseline_metrics, projected_metrics, comparison_summary, constraints_snapshot,
                        trigger_event, incident_state_version, resource_state_version, urgency_config_version,
                        z1_unmet_demand, z2_travel_cost_seconds, z3_churn_count,
                        solver_duration_ms, optimality_proven, time_limit_seconds,
                        unmet_demands, explanation_summary, review_status, is_simulation,
                        created_by_profile_id
                    )
                    VALUES (
                        :gid, :ver, :parent, CAST(:scope AS public.allocation_scope_type),
                        :inc_id, :dept_id, 'proposed',
                        'ortools_cp_sat_lexicographic', :s_status, :obj_val,
                        CAST(:base_m AS jsonb), CAST(:proj_m AS jsonb), CAST(:comp_m AS jsonb), CAST(:c_snap AS jsonb),
                        :trig, :inc_ver, :res_ver, :urg_ver,
                        :z1, :z2, :z3,
                        :dur_ms, :opt_proven, :tlim,
                        CAST(:unmet_j AS jsonb), CAST(:expl_j AS jsonb), 'pending_review', FALSE,
                        :actor_id
                    )
                    RETURNING id
                    """
                ),
                {
                    "gid": plan_group_id,
                    "ver": next_version,
                    "parent": prev_plan_row["id"] if prev_plan_row else None,
                    "scope": payload.scope_type.value,
                    "inc_id": payload.incident_id,
                    "dept_id": payload.department_id,
                    "s_status": solved["solver_status"],
                    "obj_val": solved["z1_unmet_demand"],
                    "base_m": json.dumps(
                        {
                            "z1_unmet_demand": prev_plan_row["z1_unmet_demand"] if prev_plan_row else None,
                            "z2_travel_cost_seconds": prev_plan_row["z2_travel_cost_seconds"] if prev_plan_row else None,
                        }
                    ),
                    "proj_m": json.dumps(
                        {
                            "z1_unmet_demand": solved["z1_unmet_demand"],
                            "z2_travel_cost_seconds": solved["z2_travel_cost_seconds"],
                            "z3_churn_count": solved["z3_churn_count"],
                            "assignments_count": len(solved["assignments"]),
                            "unmet_demands_count": len(unmet_enriched),
                        }
                    ),
                    "comp_m": json.dumps(comparison_summary),
                    "c_snap": json.dumps(
                        {
                            "incidents_count": len(snap["incidents"]),
                            "demands_count": len(snap["demands"]),
                            "resources_count": len(snap["resources"]),
                            "eligible_available_count": sum(1 for r in snap["resources"] if r["effective_available_quantity"] > 0),
                        }
                    ),
                    "trig": payload.trigger_event,
                    "inc_ver": snap["incident_state_version"],
                    "res_ver": snap["resource_state_version"],
                    "urg_ver": snap["urgency_config_version"],
                    "z1": solved["z1_unmet_demand"],
                    "z2": solved["z2_travel_cost_seconds"],
                    "z3": solved["z3_churn_count"],
                    "dur_ms": solved["solver_duration_ms"],
                    "opt_proven": solved["optimality_proven"],
                    "tlim": self._settings.allocation_solver_time_limit_seconds,
                    "unmet_j": json.dumps([u.model_dump(mode="json") for u in unmet_enriched]),
                    "expl_j": json.dumps(explanation_summary),
                    "actor_id": principal.profile_id if principal else None,
                },
            ).scalar_one()

            for a in solved["assignments"]:
                conn.execute(
                    text(
                        """
                        INSERT INTO public.allocation_assignments (
                            allocation_plan_id, incident_id, resource_id,
                            assigned_department_id, assigned_quantity, change_type,
                            previous_incident_id, previous_quantity,
                            estimated_travel_minutes, estimated_travel_seconds,
                            travel_distance_m, travel_source, assignment_score,
                            assignment_status, review_status, rationale,
                            served_capabilities, explanation
                        )
                        VALUES (
                            :pid, :iid, :rid,
                            :dept_id, :qty, CAST(:ctype AS public.assignment_change_type),
                            :p_inc, :p_qty,
                            :t_min, :t_sec,
                            :dist_m, :tsrc, :score,
                            'planned', 'pending_review', CAST(:expl AS jsonb),
                            CAST(:scaps AS jsonb), CAST(:expl AS jsonb)
                        )
                        """
                    ),
                    {
                        "pid": new_plan_id,
                        "iid": a["incident_id"],
                        "rid": a["resource_id"],
                        "dept_id": a["assigned_department_id"],
                        "qty": a["assigned_quantity"],
                        "ctype": a["change_type"].value,
                        "p_inc": a["previous_incident_id"],
                        "p_qty": a["previous_quantity"],
                        "t_min": a["estimated_travel_minutes"],
                        "t_sec": a["estimated_travel_seconds"],
                        "dist_m": a["travel_distance_m"],
                        "tsrc": a["travel_source"],
                        "score": a["assignment_score"],
                        "scaps": json.dumps(a["served_capabilities"]),
                        "expl": json.dumps(a["explanation"], default=str),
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
                        :actor, :rc, :did, 'allocation_plan_generated', 'allocation_plan', :pid,
                        CAST(:det AS jsonb)
                    )
                    """
                ),
                {
                    "actor": principal.profile_id if principal else None,
                    "rc": principal.role_code if principal else "system_reoptimization",
                    "did": principal.department_id if principal else None,
                    "pid": new_plan_id,
                    "det": json.dumps(
                        {
                            "outcome": "success",
                            "trigger_event": payload.trigger_event,
                            "plan_version": next_version,
                            "solver_status": solved["solver_status"],
                            "assignments_count": len(solved["assignments"]),
                            "unmet_demands_count": len(unmet_enriched),
                            "creates_rescue_mission": False,
                        }
                    ),
                },
            )
            return self._hydrate_plan(conn, new_plan_id)

    def try_coalesced_reoptimization(
        self,
        *,
        trigger_event: str,
        principal: AuthenticatedPrincipal | None = None,
        include_simulated: bool = True,
    ) -> AllocationPlanDetailResponse | None:
        """Event-driven dynamic recalculation (safely caught so reporting/updates never fail)."""
        try:
            return self.generate_allocation_plan(
                principal=principal,
                payload=AllocationOptimizeRequest(
                    trigger_event=trigger_event,
                    include_simulated=include_simulated,
                    include_operational=True,
                    refresh_travel_matrix=False,
                ),
            )
        except Exception as exc:
            logger.warning("Dynamic reoptimization failed for %s: %s", trigger_event, exc)
            return None

    def list_plans(
        self,
        *,
        principal: AuthenticatedPrincipal,
        include_simulations: bool = False,
        limit: int = 20,
    ) -> list[AllocationPlanDetailResponse]:
        if principal.scope in (RoleScope.CIVILIAN, RoleScope.RESCUE):
            raise ForbiddenError("Allocation plans are restricted to departmental and analytical personnel.")

        engine = self._require_engine()
        with engine.connect() as conn:
            sim_filter = "" if include_simulations else "AND is_simulation = FALSE"
            dept_filter = ""
            params: dict[str, Any] = {"lim": limit}
            if principal.scope == RoleScope.DEPARTMENT and principal.department_id is not None:
                dept_filter = "AND (department_id IS NULL OR department_id = :did)"
                params["did"] = principal.department_id

            rows = conn.execute(
                text(
                    f"""
                    SELECT id FROM public.allocation_plans
                    WHERE 1=1 {sim_filter} {dept_filter}
                    ORDER BY created_at DESC, plan_version DESC
                    LIMIT :lim
                    """
                ),
                params,
            ).scalars().all()
            return [self._hydrate_plan(conn, pid) for pid in rows]

    def get_plan(
        self,
        *,
        plan_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> AllocationPlanDetailResponse:
        if principal.scope in (RoleScope.CIVILIAN, RoleScope.RESCUE):
            raise ForbiddenError("Allocation plan details are restricted to departmental and analytical personnel.")
        engine = self._require_engine()
        with engine.connect() as conn:
            plan = self._hydrate_plan(conn, plan_id)
            if (
                principal.scope == RoleScope.DEPARTMENT
                and principal.department_id is not None
                and plan.department_id is not None
                and plan.department_id != principal.department_id
            ):
                raise ForbiddenError("Plan belongs to another department.")
            return plan

    def compare_plans(
        self,
        *,
        candidate_plan_id: UUID,
        baseline_plan_id: UUID | None = None,
        principal: AuthenticatedPrincipal,
    ) -> AllocationPlanComparisonDetailResponse:
        if principal.scope in (RoleScope.CIVILIAN, RoleScope.RESCUE):
            raise ForbiddenError("Plan comparisons are restricted to departmental and analytical personnel.")

        engine = self._require_engine()
        with engine.connect() as conn:
            cand = self._hydrate_plan(conn, candidate_plan_id)
            base_id = baseline_plan_id or cand.parent_plan_id
            base = self._hydrate_plan(conn, base_id) if base_id is not None else None
            return self._build_comparison(base=base, cand=cand)

    def _build_comparison(
        self,
        *,
        base: AllocationPlanDetailResponse | None,
        cand: AllocationPlanDetailResponse,
    ) -> AllocationPlanComparisonDetailResponse:
        base_map: dict[tuple[UUID, UUID], AllocationAssignmentDetailResponse] = {
            (a.incident_id, a.resource_id): a for a in (base.assignments if base else [])
        }
        cand_map: dict[tuple[UUID, UUID], AllocationAssignmentDetailResponse] = {
            (a.incident_id, a.resource_id): a for a in cand.assignments
        }

        diffs: list[AssignmentDiffRow] = []
        added_cnt = removed_cnt = reassigned_cnt = unchanged_cnt = 0

        for key, a in cand_map.items():
            if key in base_map:
                old_qty = base_map[key].assigned_quantity
                ct = (
                    AssignmentChangeType.UNCHANGED
                    if old_qty == a.assigned_quantity
                    else AssignmentChangeType.MODIFIED
                )
                if ct == AssignmentChangeType.UNCHANGED:
                    unchanged_cnt += 1
                diffs.append(
                    AssignmentDiffRow(
                        incident_id=a.incident_id,
                        incident_code=a.incident_code or str(a.incident_id)[:8],
                        resource_id=a.resource_id,
                        resource_code=a.resource_code or str(a.resource_id)[:8],
                        change_type=ct,
                        previous_incident_id=a.incident_id,
                        previous_quantity=old_qty,
                        new_quantity=a.assigned_quantity,
                        reason=a.explanation.get("summary_text", "Assignment preserved across plan versions."),
                    )
                )
            else:
                had_elsewhere = next((b for (bi, br), b in base_map.items() if br == a.resource_id and bi != a.incident_id), None)
                if had_elsewhere is not None:
                    reassigned_cnt += 1
                    diffs.append(
                        AssignmentDiffRow(
                            incident_id=a.incident_id,
                            incident_code=a.incident_code or str(a.incident_id)[:8],
                            resource_id=a.resource_id,
                            resource_code=a.resource_code or str(a.resource_id)[:8],
                            change_type=AssignmentChangeType.REASSIGNED,
                            previous_incident_id=had_elsewhere.incident_id,
                            previous_quantity=had_elsewhere.assigned_quantity,
                            new_quantity=a.assigned_quantity,
                            reason=(
                                f"Reallocated from {had_elsewhere.incident_code} to {a.incident_code} "
                                f"under joint lexicographic reoptimization."
                            ),
                        )
                    )
                else:
                    added_cnt += 1
                    diffs.append(
                        AssignmentDiffRow(
                            incident_id=a.incident_id,
                            incident_code=a.incident_code or str(a.incident_id)[:8],
                            resource_id=a.resource_id,
                            resource_code=a.resource_code or str(a.resource_id)[:8],
                            change_type=AssignmentChangeType.ADDED,
                            previous_incident_id=None,
                            previous_quantity=0,
                            new_quantity=a.assigned_quantity,
                            reason=a.explanation.get("summary_text", "New unit recommended for demand coverage."),
                        )
                    )

        for (bi, br), b in base_map.items():
            if (bi, br) not in cand_map and not any(a.resource_id == br for a in cand_map.values()):
                removed_cnt += 1
                diffs.append(
                    AssignmentDiffRow(
                        incident_id=b.incident_id,
                        incident_code=b.incident_code or str(b.incident_id)[:8],
                        resource_id=b.resource_id,
                        resource_code=b.resource_code or str(b.resource_id)[:8],
                        change_type=AssignmentChangeType.REMOVED,
                        previous_incident_id=b.incident_id,
                        previous_quantity=b.assigned_quantity,
                        new_quantity=0,
                        reason="Resource removed (became unavailable, incident closed, or replaced by faster candidate).",
                    )
                )

        unmet_delta = float((cand.z1_unmet_demand or 0.0) - (base.z1_unmet_demand or 0.0)) if base else float(cand.z1_unmet_demand or 0.0)
        travel_delta = float((cand.z2_travel_cost_seconds or 0.0) - (base.z2_travel_cost_seconds or 0.0)) if base else float(cand.z2_travel_cost_seconds or 0.0)

        notes = [
            f"Candidate Plan v{cand.plan_version} ({cand.solver_status}) triggered by '{cand.trigger_event}'.",
            f"Changes: +{added_cnt} added, -{removed_cnt} removed, {reassigned_cnt} reassigned, {unchanged_cnt} unchanged.",
        ]

        return AllocationPlanComparisonDetailResponse(
            baseline_plan_id=base.id if base else None,
            candidate_plan_id=cand.id,
            baseline_version=base.plan_version if base else None,
            candidate_version=cand.plan_version,
            added_count=added_cnt,
            removed_count=removed_cnt,
            reassigned_count=reassigned_cnt,
            unchanged_count=unchanged_cnt,
            unmet_demand_delta=round(unmet_delta, 4),
            travel_seconds_delta=round(travel_delta, 2),
            ranking_changes=[],
            assignment_diffs=diffs,
            summary_notes=notes,
        )

    def review_allocation_plan(
        self,
        *,
        plan_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: AllocationHumanReviewRequest,
    ) -> AllocationHumanReviewResponse:
        """
        Human review (accept_for_planning / reject / revision_requested) recorded cleanly.
        Explicitly sets creates_rescue_mission=False: NEVER auto-dispatches field rescue teams.
        """
        if principal.role_code != "system_admin":
            if (
                principal.scope != RoleScope.DEPARTMENT
                or "allocation:review" not in principal.permissions
                or principal.department_id is None
            ):
                raise ForbiddenError(
                    "Only authorized departmental commanders/dispatchers may review allocation recommendations."
                )

        engine = self._require_engine()
        with engine.begin() as conn:
            plan = conn.execute(
                text("SELECT id, is_simulation FROM public.allocation_plans WHERE id = :pid"),
                {"pid": plan_id},
            ).mappings().first()
            if plan is None:
                raise NotFoundError("Allocation plan not found.")
            if plan["is_simulation"]:
                raise ValidationFailedError(
                    "Simulation sandbox plans cannot be accepted into operational review."
                )

            plan_status_val = (
                "approved"
                if payload.decision == "accepted_for_planning"
                else ("rejected" if payload.decision == "rejected" else "proposed")
            )
            conn.execute(
                text(
                    """
                    UPDATE public.allocation_plans
                    SET review_status = :rstatus,
                        plan_status = CAST(:pstatus AS public.allocation_plan_status),
                        review_notes = :notes,
                        reviewed_by_profile_id = :actor,
                        reviewed_at = TIMEZONE('UTC', NOW()),
                        approved_by_profile_id = CASE WHEN :rstatus = 'accepted_for_planning' THEN :actor ELSE approved_by_profile_id END,
                        approved_at = CASE WHEN :rstatus = 'accepted_for_planning' THEN TIMEZONE('UTC', NOW()) ELSE approved_at END
                    WHERE id = :pid
                    """
                ),
                {
                    "rstatus": payload.decision,
                    "pstatus": plan_status_val,
                    "notes": payload.reason.strip(),
                    "actor": principal.profile_id,
                    "pid": plan_id,
                },
            )
            if payload.incident_id is not None:
                conn.execute(
                    text(
                        """
                        UPDATE public.allocation_assignments
                        SET review_status = :rstatus
                        WHERE allocation_plan_id = :pid
                          AND incident_id = :iid
                        """
                    ),
                    {"rstatus": payload.decision, "pid": plan_id, "iid": payload.incident_id},
                )
            else:
                conn.execute(
                    text(
                        """
                        UPDATE public.allocation_assignments
                        SET review_status = :rstatus
                        WHERE allocation_plan_id = :pid
                        """
                    ),
                    {"rstatus": payload.decision, "pid": plan_id},
                )

            rev = conn.execute(
                text(
                    """
                    INSERT INTO public.allocation_human_reviews (
                        allocation_plan_id, incident_id, reviewer_profile_id,
                        reviewer_department_id, decision, reason, creates_rescue_mission
                    )
                    VALUES (
                        :pid, :iid, :actor, :dept, :dec, :reason, FALSE
                    )
                    RETURNING id, reviewed_at
                    """
                ),
                {
                    "pid": plan_id,
                    "iid": payload.incident_id,
                    "actor": principal.profile_id,
                    "dept": principal.department_id,
                    "dec": payload.decision,
                    "reason": payload.reason.strip(),
                },
            ).mappings().first()

            conn.execute(
                text(
                    """
                    INSERT INTO public.audit_records (
                        actor_profile_id, actor_role_code, actor_department_id,
                        action, entity_type, entity_id, metadata
                    )
                    VALUES (
                        :actor, :rc, :did, 'allocation_plan_human_reviewed', 'allocation_plan', :pid,
                        CAST(:det AS jsonb)
                    )
                    """
                ),
                {
                    "actor": principal.profile_id,
                    "rc": principal.role_code,
                    "did": principal.department_id,
                    "pid": plan_id,
                    "det": json.dumps(
                        {
                            "outcome": "success",
                            "decision": payload.decision,
                            "reason": payload.reason.strip(),
                            "creates_rescue_mission": False,
                        }
                    ),
                },
            )

        return AllocationHumanReviewResponse(
            id=rev["id"],
            allocation_plan_id=plan_id,
            incident_id=payload.incident_id,
            reviewer_profile_id=principal.profile_id,
            reviewer_department_id=principal.department_id,
            decision=payload.decision,
            reason=payload.reason.strip(),
            creates_rescue_mission=False,
            reviewed_at=rev["reviewed_at"],
        )

    def run_developer_sandbox_simulation(
        self,
        *,
        principal: AuthenticatedPrincipal,
        payload: DeveloperSimulationRequest,
    ) -> DeveloperSimulationResponse:
        """
        Isolated Phase 3 sandbox simulation:
        - Allows custom WSM weights, factor overrides, virtual new incidents (Scenario F),
          and temporary resource unavailability overrides (Scenario G).
        - NEVER alters operational urgency scores, operational resource statuses, or rescue missions.
        """
        if "simulation:run" not in principal.permissions and principal.scope not in (
            RoleScope.DEVELOPER,
            RoleScope.SYSTEM,
        ):
            raise ForbiddenError("Sandbox simulation requires developer or system analyst permissions.")

        norm_weights = (
            normalize_urgency_weights(payload.weights)
            if payload.weights is not None
            else dict(DEFAULT_WEIGHTS)
        )

        engine = self._require_engine()
        with engine.begin() as conn:
            cfg = self._urgency.load_active_config(conn)
            thresholds = dict(cfg["thresholds"] or {})
            wait_ref = float(
                payload.waiting_reference_minutes
                or thresholds.get("waiting_reference_minutes")
                or self._settings.mcda_default_waiting_ref_minutes
            )

            snap = self._load_snapshot(
                conn,
                include_simulated=True,
                include_operational=False,
            )

            # Deep-copy incidents & demands in memory cleanly for isolated simulation
            sim_incidents: list[dict[str, Any]] = []
            sim_demands: list[dict[str, Any]] = []

            if payload.include_existing_simulated_incidents:
                existing_ids = {inc["id"] for inc in snap["incidents"]}
                for inc in snap["incidents"]:
                    sim_incidents.append(dict(inc))
                for dem in snap["demands"]:
                    if dem["incident_id"] in existing_ids:
                        sim_demands.append(dict(dem))

            # Append virtual simulated incidents added inside sandbox (Scenario F)
            now = datetime.now(timezone.utc)
            for v_spec in payload.additional_incidents:
                vid = v_spec.incident_id or uuid4()
                v_wait_start = now
                sim_incidents.append(
                    {
                        "id": vid,
                        "incident_code": v_spec.incident_code,
                        "title": v_spec.title,
                        "hazard_type": v_spec.hazard_type.value,
                        "status": "awaiting_claim",
                        "primary_department_id": None,
                        "first_reported_at": v_wait_start,
                        "is_simulated": True,
                        "is_virtual_sandbox": True,
                        "version": 1,
                        "latitude": v_spec.latitude,
                        "longitude": v_spec.longitude,
                        "urgency_score": 0.0,
                        "ranking_position": len(sim_incidents) + 1,
                        "raw_factors": {
                            "severity": v_spec.severity,
                            "threat_to_life": v_spec.threat_to_life,
                            "affected_population": v_spec.affected_population,
                            "escalation_potential": v_spec.escalation_potential,
                            "waiting_minutes": v_spec.waiting_minutes,
                        },
                        "verification_status": "verified",
                    }
                )
                if v_spec.requirements:
                    for req in v_spec.requirements:
                        sim_demands.append(
                            {
                                "id": uuid4(),
                                "incident_id": vid,
                                "required_capability_code": req.required_capability_code,
                                "preferred_department_id": req.preferred_department_id,
                                "required_quantity": req.required_quantity,
                                "fulfilled_quantity": 0,
                                "priority_rank": req.priority_rank,
                                "source": "sandbox_override",
                                "capability_weight": req.capability_weight,
                            }
                        )
                else:
                    # Load provisional templates read-only for virtual hazard type
                    tpls = conn.execute(
                        text(
                            """
                            SELECT required_capability_code, preferred_department_id,
                                   default_quantity, priority_rank, capability_weight
                            FROM public.hazard_demand_templates
                            WHERE hazard_type = CAST(:ht AS public.hazard_type) AND is_active = TRUE
                            """
                        ),
                        {"ht": v_spec.hazard_type.value},
                    ).mappings().all()
                    for tpl in tpls:
                        sim_demands.append(
                            {
                                "id": uuid4(),
                                "incident_id": vid,
                                "required_capability_code": tpl["required_capability_code"],
                                "preferred_department_id": tpl["preferred_department_id"],
                                "required_quantity": int(tpl["default_quantity"]),
                                "fulfilled_quantity": 0,
                                "priority_rank": int(tpl["priority_rank"]),
                                "source": "template_provisional",
                                "capability_weight": float(tpl["capability_weight"]),
                            }
                        )

            # Recompute sandbox urgency scores & ranks cleanly using custom weights + factor overrides
            ranked_comparisons_tmp: list[dict[str, Any]] = []
            for inc in sim_incidents:
                raw_f = dict(inc.get("raw_factors") or {})
                override_f = payload.factor_overrides.get(str(inc["id"])) or payload.factor_overrides.get(inc["incident_code"])
                s_v = override_f.severity if (override_f and override_f.severity is not None) else raw_f.get("severity")
                l_v = override_f.threat_to_life if (override_f and override_f.threat_to_life is not None) else raw_f.get("threat_to_life")
                p_v = override_f.affected_population if (override_f and override_f.affected_population is not None) else raw_f.get("affected_population")
                e_v = override_f.escalation_potential if (override_f and override_f.escalation_potential is not None) else raw_f.get("escalation_potential")
                wait_ovr = float(raw_f["waiting_minutes"]) if "waiting_minutes" in raw_f and raw_f["waiting_minutes"] is not None else None

                sim_score, sim_tier, sim_bd = compute_wsm_urgency(
                    severity=int(s_v) if s_v is not None else None,
                    threat_to_life=int(l_v) if l_v is not None else None,
                    affected_population=int(p_v) if p_v is not None else None,
                    escalation_potential=int(e_v) if e_v is not None else None,
                    first_reported_at=inc["first_reported_at"],
                    waiting_reference_minutes=wait_ref,
                    waiting_minutes_override=wait_ovr,
                    weights=norm_weights,
                    thresholds=thresholds,
                )
                orig_score = float(inc["urgency_score"] or sim_score)
                orig_tier = SeverityLevel(
                    "critical" if orig_score >= 75 else ("high" if orig_score >= 50 else ("moderate" if orig_score >= 25 else "low"))
                )
                inc["urgency_score"] = sim_score
                ranked_comparisons_tmp.append(
                    {
                        "inc": inc,
                        "orig_score": orig_score,
                        "orig_rank": int(inc.get("ranking_position") or len(ranked_comparisons_tmp) + 1),
                        "orig_tier": orig_tier,
                        "sim_score": sim_score,
                        "sim_tier": sim_tier,
                        "sim_contrib": sim_bd.weighted_contributions,
                    }
                )

            ranked_comparisons_tmp.sort(key=lambda r: (-r["sim_score"], r["inc"]["incident_code"]))
            ranked_rows = [
                UrgencySimulationComparisonRow(
                    incident_id=r["inc"]["id"],
                    incident_code=r["inc"]["incident_code"],
                    title=r["inc"]["title"],
                    is_simulated=True,
                    original_score=round(r["orig_score"], 4),
                    simulated_score=r["sim_score"],
                    score_delta=round(r["sim_score"] - r["orig_score"], 4),
                    original_rank=r["orig_rank"],
                    simulated_rank=idx,
                    rank_delta=r["orig_rank"] - idx,
                    original_tier=r["orig_tier"],
                    simulated_tier=r["sim_tier"],
                    simulated_contributions=r["sim_contrib"],
                )
                for idx, r in enumerate(ranked_comparisons_tmp, start=1)
            ]

            # Apply in-memory resource availability overrides (Scenario G)
            ovr_map = {o.resource_id: o for o in payload.resource_overrides}
            sim_resources: list[dict[str, Any]] = []
            for res in snap["resources"]:
                rcopy = dict(res)
                if rcopy["id"] in ovr_map:
                    ovr = ovr_map[rcopy["id"]]
                    if not ovr.available_override:
                        rcopy["status"] = "offline"
                        rcopy["effective_available_quantity"] = 0
                    elif ovr.available_quantity_override is not None:
                        rcopy["effective_available_quantity"] = int(ovr.available_quantity_override)
                sim_resources.append(rcopy)

            travel_matrix, osrm_reachable, travel_warnings = self._osrm.compute_travel_matrix(
                incidents=sim_incidents,
                resources=sim_resources,
                conn=conn,
                force_refresh=False,
                persist_cache=False,
            )

            base_plan = (
                self._hydrate_plan(conn, payload.baseline_plan_id)
                if payload.baseline_plan_id is not None
                else None
            )
            prev_assignments = (
                {(a.incident_id, a.resource_id): a.assigned_quantity for a in base_plan.assignments}
                if base_plan
                else {}
            )

            solved = _solve_lexicographic_cp_sat(
                incidents=sim_incidents,
                demands=sim_demands,
                resources=sim_resources,
                travel_matrix=travel_matrix,
                previous_assignments=prev_assignments,
                time_limit_seconds=self._settings.allocation_solver_time_limit_seconds,
            )
            unmet_enriched = self._compute_shortage_suggestions(
                unmet_raw=solved["unmet_demands"],
                all_resources=sim_resources,
                depts_by_id=snap["depts_by_id"],
            )

            now_ts = datetime.now(timezone.utc)
            plan_id = uuid4()
            sim_group_id = uuid4()
            max_sim_ver = (
                conn.execute(
                    text("SELECT COALESCE(MAX(plan_version), 0) FROM public.allocation_plans WHERE is_simulation = TRUE")
                ).scalar_one()
                or 0
            )
            sim_ver = int(max_sim_ver) + 1

            # Build virtual/DB incident lookup for detail assignments cleanly (including newly added virtual incidents)
            inc_lookup = {i["id"]: i for i in sim_incidents}
            res_lookup = {r["id"]: r for r in sim_resources}

            detail_assignments = [
                AllocationAssignmentDetailResponse(
                    id=uuid4(),
                    allocation_plan_id=plan_id,
                    incident_id=a["incident_id"],
                    incident_code=inc_lookup[a["incident_id"]]["incident_code"],
                    incident_title=inc_lookup[a["incident_id"]]["title"],
                    incident_urgency_score=a["incident_urgency_score"],
                    resource_id=a["resource_id"],
                    resource_code=res_lookup[a["resource_id"]]["resource_code"],
                    resource_name=res_lookup[a["resource_id"]]["name"],
                    requirement_id=None,
                    assigned_department_id=a["assigned_department_id"],
                    assigned_department_code=a["assigned_department_code"],
                    assigned_quantity=a["assigned_quantity"],
                    served_capabilities=a["served_capabilities"],
                    change_type=a["change_type"],
                    previous_incident_id=a["previous_incident_id"],
                    previous_quantity=a["previous_quantity"],
                    estimated_travel_seconds=a["estimated_travel_seconds"],
                    estimated_travel_minutes=a["estimated_travel_minutes"],
                    travel_distance_m=a["travel_distance_m"],
                    travel_source=a["travel_source"],
                    assignment_score=a["assignment_score"],
                    assignment_status=AssignmentStatus.PLANNED,
                    review_status="pending_review",
                    explanation=a["explanation"],
                )
                for a in solved["assignments"]
            ]

            sim_plan_detail = AllocationPlanDetailResponse(
                id=plan_id,
                plan_group_id=sim_group_id,
                plan_version=sim_ver,
                parent_plan_id=payload.baseline_plan_id,
                scope_type=AllocationScopeType.CITYWIDE,
                incident_id=None,
                department_id=None,
                plan_status=AllocationPlanStatus.DRAFT,
                review_status="pending_review",
                trigger_event=f"developer_sandbox:{payload.scenario_title}",
                incident_state_version=snap["incident_state_version"],
                resource_state_version=snap["resource_state_version"],
                urgency_config_version=snap["urgency_config_version"],
                solver_name="ortools_cp_sat_lexicographic",
                solver_status=solved["solver_status"],
                optimality_proven=solved["optimality_proven"],
                time_limit_seconds=self._settings.allocation_solver_time_limit_seconds,
                solver_duration_ms=solved["solver_duration_ms"],
                objective_value=solved["z1_unmet_demand"],
                z1_unmet_demand=solved["z1_unmet_demand"],
                z2_travel_cost_seconds=solved["z2_travel_cost_seconds"],
                z3_churn_count=solved["z3_churn_count"],
                baseline_metrics={},
                projected_metrics={
                    "assignments_count": len(detail_assignments),
                    "unmet_demands_count": len(unmet_enriched),
                },
                comparison_summary={"isolated_sandbox": True, "operational_state_modified": False},
                explanation_summary={
                    "diagnostic": solved["diagnostic"],
                    "osrm_reachable": osrm_reachable,
                    "travel_warnings": travel_warnings,
                    "isolated_sandbox": True,
                },
                assignments=detail_assignments,
                unmet_demands=unmet_enriched,
                is_simulation=True,
                creates_rescue_mission=False,
                created_at=now_ts,
                updated_at=now_ts,
            )

            # Persist metadata summary in simulation_scenarios & isolated allocation_plans header safely
            if payload.persist_sandbox_plan:
                conn.execute(
                    text(
                        """
                        INSERT INTO public.allocation_plans (
                            id, plan_group_id, plan_version, parent_plan_id, scope_type,
                            plan_status, solver_name, solver_status, objective_value,
                            projected_metrics, comparison_summary, constraints_snapshot,
                            trigger_event, incident_state_version, resource_state_version, urgency_config_version,
                            z1_unmet_demand, z2_travel_cost_seconds, z3_churn_count,
                            solver_duration_ms, optimality_proven, time_limit_seconds,
                            unmet_demands, explanation_summary, review_status, is_simulation,
                            created_by_profile_id
                        )
                        VALUES (
                            :id, :gid, :ver, :parent, 'citywide',
                            'draft', 'ortools_cp_sat_lexicographic', :sstat, :obj,
                            CAST(:proj AS jsonb), CAST(:comp AS jsonb), CAST(:snap AS jsonb),
                            :trig, :iv, :rv, :uv,
                            :z1, :z2, :z3,
                            :dur, :opt, :tlim,
                            CAST(:unmet AS jsonb), CAST(:expl AS jsonb), 'pending_review', TRUE,
                            :actor
                        )
                        """
                    ),
                    {
                        "id": plan_id,
                        "gid": sim_group_id,
                        "ver": sim_ver,
                        "parent": payload.baseline_plan_id,
                        "sstat": solved["solver_status"],
                        "obj": solved["z1_unmet_demand"],
                        "proj": json.dumps(sim_plan_detail.projected_metrics),
                        "comp": json.dumps(sim_plan_detail.comparison_summary),
                        "snap": json.dumps({"sandbox_incidents": len(sim_incidents)}),
                        "trig": sim_plan_detail.trigger_event,
                        "iv": snap["incident_state_version"],
                        "rv": snap["resource_state_version"],
                        "uv": snap["urgency_config_version"],
                        "z1": solved["z1_unmet_demand"],
                        "z2": solved["z2_travel_cost_seconds"],
                        "z3": solved["z3_churn_count"],
                        "dur": solved["solver_duration_ms"],
                        "opt": solved["optimality_proven"],
                        "tlim": self._settings.allocation_solver_time_limit_seconds,
                        "unmet": json.dumps([u.model_dump(mode="json") for u in unmet_enriched]),
                        "expl": json.dumps(sim_plan_detail.explanation_summary),
                        "actor": principal.profile_id,
                    },
                )
                # Persist assignments for persisted non-virtual incidents cleanly
                db_inc_ids = {i["id"] for i in sim_incidents if not i.get("is_virtual_sandbox")}
                for a in detail_assignments:
                    if a.incident_id not in db_inc_ids:
                        continue
                    conn.execute(
                        text(
                            """
                            INSERT INTO public.allocation_assignments (
                                id, allocation_plan_id, incident_id, resource_id,
                                assigned_department_id, assigned_quantity, change_type,
                                previous_incident_id, previous_quantity,
                                estimated_travel_minutes, estimated_travel_seconds,
                                travel_distance_m, travel_source, assignment_score,
                                assignment_status, review_status, rationale,
                                served_capabilities, explanation
                            )
                            VALUES (
                                :id, :pid, :iid, :rid,
                                :dept, :qty, CAST(:ct AS public.assignment_change_type),
                                :pi, :pq, :tmin, :tsec, :dm, :tsrc, :sc,
                                'planned', 'pending_review', CAST(:ex AS jsonb),
                                CAST(:scaps AS jsonb), CAST(:ex AS jsonb)
                            )
                            """
                        ),
                        {
                            "id": a.id,
                            "pid": plan_id,
                            "iid": a.incident_id,
                            "rid": a.resource_id,
                            "dept": a.assigned_department_id,
                            "qty": a.assigned_quantity,
                            "ct": a.change_type.value,
                            "pi": a.previous_incident_id,
                            "pq": a.previous_quantity,
                            "tmin": a.estimated_travel_minutes,
                            "tsec": a.estimated_travel_seconds,
                            "dm": a.travel_distance_m,
                            "tsrc": a.travel_source,
                            "sc": a.assignment_score,
                            "ex": json.dumps(a.explanation, default=str),
                            "scaps": json.dumps(a.served_capabilities),
                        },
                    )

                conn.execute(
                    text(
                        """
                        INSERT INTO public.simulation_scenarios (
                            scenario_code, title, description, created_by_profile_id,
                            scenario_payload, last_run_result, last_run_at
                        )
                        VALUES (
                            :code, :title, :desc, :actor, CAST(:sp AS jsonb), CAST(:lr AS jsonb), TIMEZONE('UTC', NOW())
                        )
                        """
                    ),
                    {
                        "code": f"SIM-RUN-{str(plan_id)[:8].upper()}",
                        "title": payload.scenario_title,
                        "desc": "Developer sandbox Phase 3 simulation run (operational state unaffected).",
                        "actor": principal.profile_id,
                        "sp": json.dumps(payload.model_dump(mode="json")),
                        "lr": json.dumps(
                            {
                                "solver_status": solved["solver_status"],
                                "z1": solved["z1_unmet_demand"],
                                "z2": solved["z2_travel_cost_seconds"],
                                "assignments": len(detail_assignments),
                                "unmet_demands": len(unmet_enriched),
                            }
                        ),
                    },
                )

            comp = (
                self._build_comparison(base=base_plan, cand=sim_plan_detail)
                if base_plan is not None
                else None
            )

        return DeveloperSimulationResponse(
            scenario_title=payload.scenario_title,
            normalized_weights=norm_weights,
            ranked_incidents=ranked_rows,
            simulated_plan=sim_plan_detail,
            comparison_vs_baseline=comp,
            operational_state_modified=False,
            creates_rescue_mission=False,
        )

    def get_phase3_analytics_summary(
        self, *, principal: AuthenticatedPrincipal
    ) -> Phase3AnalyticsSummaryResponse:
        if (
            "allocation:read_analytical" not in principal.permissions
            and principal.scope not in (RoleScope.DEVELOPER, RoleScope.SYSTEM)
        ):
            raise ForbiddenError("Phase 3 system analytics require developer or system authorization.")

        engine = self._require_engine()
        with engine.begin() as conn:
            self._urgency.ensure_provisional_assessments(
                conn, include_simulated=True, include_operational=True
            )
            band_rows = conn.execute(
                text(
                    """
                    SELECT priority_tier::text AS tier, COUNT(*) AS count
                    FROM public.urgency_assessment_records u
                    JOIN public.incidents i ON i.id = u.incident_id
                    WHERE u.is_current = TRUE
                      AND i.status NOT IN ('resolved', 'closed', 'duplicate_merged')
                    GROUP BY priority_tier
                    ORDER BY count DESC
                    """
                )
            ).mappings().all()

            res_util = conn.execute(
                text(
                    """
                    SELECT d.code AS department_code, d.name AS department_name,
                           COUNT(*) AS resource_records,
                           COALESCE(SUM(r.total_quantity), 0) AS total_units,
                           COALESCE(SUM(r.available_quantity), 0) AS available_units,
                           COALESCE(SUM(CASE WHEN r.status != 'available' THEN r.total_quantity ELSE 0 END), 0) AS unavailable_units
                    FROM public.resources r
                    JOIN public.departments d ON d.id = r.owner_department_id
                    WHERE d.is_active = TRUE
                    GROUP BY d.code, d.name
                    ORDER BY d.name ASC
                    """
                )
            ).mappings().all()

            osrm_stats = conn.execute(
                text(
                    """
                    SELECT
                      COUNT(*) AS total_cached_routes,
                      COUNT(*) FILTER (WHERE travel_source = 'osrm_live') AS osrm_live_routes,
                      COUNT(*) FILTER (WHERE travel_source = 'fallback_haversine_estimate') AS fallback_routes,
                      COUNT(*) FILTER (WHERE is_feasible = FALSE) AS infeasible_routes,
                      ROUND(AVG(travel_duration_s) FILTER (WHERE travel_duration_s IS NOT NULL), 1) AS avg_travel_seconds
                    FROM public.route_travel_estimates
                    """
                )
            ).mappings().first()

            op_id = conn.execute(
                text(
                    """
                    SELECT id FROM public.allocation_plans
                    WHERE is_simulation = FALSE
                    ORDER BY created_at DESC, plan_version DESC LIMIT 1
                    """
                )
            ).scalar_one_or_none()
            sim_id = conn.execute(
                text(
                    """
                    SELECT id FROM public.allocation_plans
                    WHERE is_simulation = TRUE
                    ORDER BY created_at DESC, plan_version DESC LIMIT 1
                    """
                )
            ).scalar_one_or_none()

            recent_plans = conn.execute(
                text(
                    """
                    SELECT id, plan_version, trigger_event, solver_status, optimality_proven,
                           solver_duration_ms, z1_unmet_demand, z2_travel_cost_seconds,
                           review_status, is_simulation, created_at
                    FROM public.allocation_plans
                    ORDER BY created_at DESC, plan_version DESC
                    LIMIT 12
                    """
                )
            ).mappings().all()

            rev_rows = conn.execute(
                text(
                    """
                    SELECT id, allocation_plan_id, incident_id, reviewer_profile_id,
                           reviewer_department_id, decision, reason,
                           creates_rescue_mission, reviewed_at
                    FROM public.allocation_human_reviews
                    ORDER BY reviewed_at DESC
                    LIMIT 15
                    """
                )
            ).mappings().all()

            return Phase3AnalyticsSummaryResponse(
                urgency_band_distribution=[
                    {"tier": r["tier"], "count": int(r["count"])} for r in band_rows
                ],
                latest_operational_plan=self._hydrate_plan(conn, op_id) if op_id else None,
                latest_simulation_plan=self._hydrate_plan(conn, sim_id) if sim_id else None,
                resource_utilization_by_department=[
                    {
                        "department_code": r["department_code"],
                        "department_name": r["department_name"],
                        "resource_records": int(r["resource_records"]),
                        "total_units": int(r["total_units"]),
                        "available_units": int(r["available_units"]),
                        "unavailable_units": int(r["unavailable_units"]),
                    }
                    for r in res_util
                ],
                osrm_metrics={
                    "osrm_configured": self._osrm.is_osrm_configured,
                    "osrm_base_url": self._settings.osrm_base_url,
                    "total_cached_routes": int((osrm_stats or {}).get("total_cached_routes") or 0),
                    "osrm_live_routes": int((osrm_stats or {}).get("osrm_live_routes") or 0),
                    "fallback_routes": int((osrm_stats or {}).get("fallback_routes") or 0),
                    "infeasible_routes": int((osrm_stats or {}).get("infeasible_routes") or 0),
                    "avg_travel_seconds": float((osrm_stats or {}).get("avg_travel_seconds") or 0.0),
                },
                recent_plan_versions=[
                    {
                        "id": str(p["id"]),
                        "plan_version": int(p["plan_version"]),
                        "trigger_event": p["trigger_event"],
                        "solver_status": p["solver_status"],
                        "optimality_proven": bool(p["optimality_proven"]),
                        "solver_duration_ms": float(p["solver_duration_ms"] or 0.0),
                        "z1_unmet_demand": float(p["z1_unmet_demand"] or 0.0),
                        "z2_travel_cost_seconds": float(p["z2_travel_cost_seconds"] or 0.0),
                        "review_status": p["review_status"],
                        "is_simulation": bool(p["is_simulation"]),
                        "created_at": p["created_at"].isoformat(),
                    }
                    for p in recent_plans
                ],
                recent_human_reviews=[
                    AllocationHumanReviewResponse(
                        id=r["id"],
                        allocation_plan_id=r["allocation_plan_id"],
                        incident_id=r["incident_id"],
                        reviewer_profile_id=r["reviewer_profile_id"],
                        reviewer_department_id=r["reviewer_department_id"],
                        decision=r["decision"],
                        reason=r["reason"],
                        creates_rescue_mission=bool(r["creates_rescue_mission"]),
                        reviewed_at=r["reviewed_at"],
                    )
                    for r in rev_rows
                ],
                measured_accuracy_disclaimer=(
                    "Displays live OR-Tools CP-SAT solver durations, statuses (OPTIMAL vs FEASIBLE), "
                    "OSRM vs fallback route counts, and WSM bands from PostgreSQL. Precision/Recall/F1 "
                    "are not fabricated without a verified labeled evaluation corpus."
                ),
            )
