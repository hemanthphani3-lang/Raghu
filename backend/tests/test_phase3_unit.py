"""Unit tests for PRAVAH Phase 3: MCDA Urgency WSM, OSRM routing matrix, and OR-Tools CP-SAT lexicographic optimizer."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.exceptions import ValidationFailedError
from app.schemas.common import AssignmentChangeType, SeverityLevel
from app.schemas.phase3 import UrgencyWeightsInput
from app.services.allocation_service import _solve_lexicographic_cp_sat
from app.services.osrm_service import OSRMRoutingService, TravelCostResult
from app.services.urgency_service import (
    DEFAULT_WEIGHTS,
    classify_urgency_tier,
    compute_wsm_urgency,
    normalize_urgency_weights,
)


def _travel(
    incident_id: UUID,
    resource_id: UUID,
    *,
    duration_s: int | None,
    distance_m: float | None = 2500.0,
    is_feasible: bool = True,
    source: str = "osrm_live",
) -> TravelCostResult:
    return TravelCostResult(
        incident_id=incident_id,
        incident_code="INC-TEST",
        resource_id=resource_id,
        resource_code="RES-TEST",
        origin_lat=17.71,
        origin_lon=83.30,
        dest_lat=17.73,
        dest_lon=83.26,
        travel_source=source,
        provider_name="osrm" if source == "osrm_live" else "haversine_urban_fallback",
        osrm_profile="driving",
        travel_distance_m=distance_m,
        travel_duration_s=duration_s,
        is_feasible=is_feasible,
        infeasibility_reason=None if is_feasible else "Exceeds travel threshold",
        route_geometry=None,
        estimated_at=datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# 1. MCDA Weighted Sum Model & Weight Simulator Normalization
# ---------------------------------------------------------------------------


def test_wsm_urgency_exact_formula_and_waiting_cap() -> None:
    first_report = datetime(2026, 12, 23, 0, 0, tzinfo=timezone.utc)
    now = first_report + timedelta(minutes=15)

    score, tier, breakdown = compute_wsm_urgency(
        severity=4,  # 0.8 * 35 = 28.0
        threat_to_life=4,  # 0.8 * 30 = 24.0
        affected_population=3,  # 0.6 * 15 = 9.0
        escalation_potential=4,  # 0.8 * 10 = 8.0
        first_reported_at=first_report,
        waiting_reference_minutes=60.0,  # 15 / 60 = 0.25 * 10 = 2.5
        weights=DEFAULT_WEIGHTS,
        requested_verified=True,
        now=now,
    )

    assert score == pytest.approx(71.5, abs=1e-4)
    assert tier == SeverityLevel.HIGH
    assert breakdown.is_complete is True
    assert breakdown.verification_status == "verified"
    assert breakdown.unknown_factors == []
    assert breakdown.weighted_contributions["severity"] == pytest.approx(28.0, abs=1e-3)
    assert breakdown.weighted_contributions["waiting_time"] == pytest.approx(2.5, abs=1e-3)

    # Waiting factor W = min(elapsed / ref, 1) never exceeds 1.0 even after 5 hours
    score_capped, tier_capped, bd_capped = compute_wsm_urgency(
        severity=5,
        threat_to_life=5,
        affected_population=5,
        escalation_potential=5,
        first_reported_at=first_report,
        waiting_reference_minutes=60.0,
        weights=DEFAULT_WEIGHTS,
        requested_verified=True,
        now=first_report + timedelta(minutes=300),
    )
    assert bd_capped.normalized_factors["waiting_time"] == 1.0
    assert score_capped == pytest.approx(100.0, abs=1e-4)
    assert tier_capped == SeverityLevel.CRITICAL


def test_wsm_unknown_factors_never_silently_become_zero_or_verified() -> None:
    first_report = datetime(2026, 12, 23, 0, 0, tzinfo=timezone.utc)
    now = first_report + timedelta(minutes=30)

    # Severity=5 and ThreatToLife=5, while AffectedPopulation and EscalationPotential are unknown (None)
    score, _tier, breakdown = compute_wsm_urgency(
        severity=5,
        threat_to_life=5,
        affected_population=None,
        escalation_potential=None,
        first_reported_at=first_report,
        waiting_reference_minutes=60.0,
        weights=DEFAULT_WEIGHTS,
        requested_verified=True,  # Must stay incomplete because two factors are unknown
        now=now,
    )

    assert breakdown.raw_factors["affected_population"] is None
    assert breakdown.normalized_factors["affected_population"] is None
    assert set(breakdown.unknown_factors) == {"affected_population", "escalation_potential"}
    assert breakdown.is_complete is False
    assert breakdown.verification_status == "incomplete"
    assert breakdown.assessment_source == "mixed_with_unknowns"
    # Known factors = (S: 1.0*0.35 + L: 1.0*0.30 + W: 0.5*0.10) / 0.75 * 100 = 93.3333
    assert score == pytest.approx(93.3333, abs=1e-2)


def test_urgency_tier_bands_and_weight_normalization_guards() -> None:
    assert classify_urgency_tier(0.0) == SeverityLevel.LOW
    assert classify_urgency_tier(24.99) == SeverityLevel.LOW
    assert classify_urgency_tier(25.0) == SeverityLevel.MODERATE
    assert classify_urgency_tier(49.99) == SeverityLevel.MODERATE
    assert classify_urgency_tier(50.0) == SeverityLevel.HIGH
    assert classify_urgency_tier(74.99) == SeverityLevel.HIGH
    assert classify_urgency_tier(75.0) == SeverityLevel.CRITICAL
    assert classify_urgency_tier(100.0) == SeverityLevel.CRITICAL

    norm = normalize_urgency_weights(
        UrgencyWeightsInput(
            severity=70,
            threat_to_life=60,
            affected_population=30,
            escalation_potential=20,
            waiting_time=20,
        )
    )
    assert sum(norm.values()) == pytest.approx(1.0, abs=1e-6)
    assert norm["severity"] == pytest.approx(0.35, abs=1e-5)

    with pytest.raises(ValidationError):
        UrgencyWeightsInput(
            severity=0,
            threat_to_life=0,
            affected_population=0,
            escalation_potential=0,
            waiting_time=0,
        )

    with pytest.raises(ValidationFailedError):
        normalize_urgency_weights({"severity": 0.0, "threat_to_life": 0.0})

    with pytest.raises(ValidationFailedError):
        compute_wsm_urgency(
            severity=3,
            threat_to_life=3,
            affected_population=3,
            escalation_potential=3,
            first_reported_at=datetime.now(timezone.utc),
            waiting_reference_minutes=0.0,
            weights=DEFAULT_WEIGHTS,
        )


# ---------------------------------------------------------------------------
# 2. OSRM Travel Matrix Integration & Labeled Fallback Guarantees
# ---------------------------------------------------------------------------


def test_osrm_fallback_never_assigns_zero_and_validates_coords() -> None:
    settings = Settings(osrm_base_url=None)
    osrm = OSRMRoutingService(settings)
    inc_id, res_id = uuid4(), uuid4()

    # Identical coordinates still enforce >= 60s mobilization cost and explicit fallback tag
    identical = osrm._compute_fallback(
        incident_id=inc_id,
        incident_code="INC-1",
        resource_id=res_id,
        resource_code="RES-1",
        origin_lat=17.7118,
        origin_lon=83.3025,
        dest_lat=17.7118,
        dest_lon=83.3025,
        max_travel_seconds=3600,
    )
    assert identical.travel_source == "fallback_haversine_estimate"
    assert identical.travel_duration_s >= 60
    assert identical.is_feasible is True

    # Missing coordinates mark route infeasible
    missing = osrm._compute_fallback(
        incident_id=inc_id,
        incident_code="INC-1",
        resource_id=res_id,
        resource_code="RES-1",
        origin_lat=None,
        origin_lon=83.3025,
        dest_lat=17.7118,
        dest_lon=83.3025,
        max_travel_seconds=3600,
    )
    assert missing.is_feasible is False
    assert missing.travel_duration_s is None

    # Exceeding configured travel time threshold marks route infeasible
    far = osrm._compute_fallback(
        incident_id=inc_id,
        incident_code="INC-1",
        resource_id=res_id,
        resource_code="RES-1",
        origin_lat=17.6000,
        origin_lon=83.1000,
        dest_lat=17.8500,
        dest_lon=83.5000,
        max_travel_seconds=120,
    )
    assert far.is_feasible is False
    assert far.infeasibility_reason is not None


def test_osrm_table_parsing_and_rate_limit_or_unreachable_handling(monkeypatch: pytest.MonkeyPatch) -> None:
    inc_id, res_id = uuid4(), uuid4()
    inc = {"id": inc_id, "incident_code": "INC-VSP-1", "latitude": 17.7385, "longitude": 83.2584}
    res = {"id": res_id, "resource_code": "FIRE-01", "latitude": 17.7118, "longitude": 83.3025, "travel_constraints": {}}
    settings = Settings(osrm_base_url="https://osrm.mock.local", osrm_max_travel_seconds=1800)
    osrm = OSRMRoutingService(settings)

    # Case 1: Live OSRM returns valid duration & distance
    class _OkClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url, params=None):
            return httpx.Response(
                200,
                json={"code": "Ok", "durations": [[485.6]], "distances": [[6120.4]]},
                request=httpx.Request("GET", url),
            )

    monkeypatch.setattr(httpx, "Client", _OkClient)
    matrix, reachable, warnings = osrm.compute_travel_matrix(
        incidents=[inc], resources=[res], force_refresh=True, persist_cache=False
    )
    assert reachable is True
    assert warnings == []
    est = matrix[(inc_id, res_id)]
    assert est.travel_source == "osrm_live"
    assert est.travel_duration_s == 486
    assert est.travel_distance_m == 6120.4
    assert est.is_feasible is True

    # Case 2: OSRM rate-limit (429) degrades cleanly to labeled Haversine estimate
    class _RateLimitedClient(_OkClient):
        def get(self, url, params=None):
            return httpx.Response(429, text="Too Many Requests", request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx, "Client", _RateLimitedClient)
    matrix_fb, reachable_fb, warnings_fb = osrm.compute_travel_matrix(
        incidents=[inc], resources=[res], force_refresh=True, persist_cache=False
    )
    assert reachable_fb is False
    assert any("429" in w for w in warnings_fb)
    est_fb = matrix_fb[(inc_id, res_id)]
    assert est_fb.travel_source == "fallback_haversine_estimate"
    assert est_fb.travel_duration_s >= 60

    # Case 3: OSRM returns null cell for disconnected road destination -> infeasible
    class _NullRouteClient(_OkClient):
        def get(self, url, params=None):
            return httpx.Response(
                200,
                json={"code": "Ok", "durations": [[None]], "distances": [[None]]},
                request=httpx.Request("GET", url),
            )

    monkeypatch.setattr(httpx, "Client", _NullRouteClient)
    matrix_null, reachable_null, _ = osrm.compute_travel_matrix(
        incidents=[inc], resources=[res], force_refresh=True, persist_cache=False
    )
    assert reachable_null is True
    assert matrix_null[(inc_id, res_id)].is_feasible is False


# ---------------------------------------------------------------------------
# 3. Google OR-Tools CP-SAT Strict Lexicographic Solver Tests
# ---------------------------------------------------------------------------


def test_cpsat_strict_lexicographic_z1_beats_travel_cost_z2() -> None:
    """
    Incident A (Urgency 92.0, far = 900s) vs Incident B (Urgency 35.0, very close = 120s).
    Only 1 fire truck is available. Nearest-resource greedy would wrongly pick B (120s);
    CP-SAT minimizing Z1 first MUST assign to higher-urgency Incident A and leave B unmet.
    """
    dept_fire = uuid4()
    inc_a, inc_b, res_1 = uuid4(), uuid4(), uuid4()

    incidents = [
        {"id": inc_a, "incident_code": "INC-CRITICAL", "title": "Critical Chemical Fire", "urgency_score": 92.0},
        {"id": inc_b, "incident_code": "INC-MODERATE", "title": "Minor Brush Smoke", "urgency_score": 35.0},
    ]
    demands = [
        {"incident_id": inc_a, "required_capability_code": "fire_suppression", "required_quantity": 1, "capability_weight": 1.0},
        {"incident_id": inc_b, "required_capability_code": "fire_suppression", "required_quantity": 1, "capability_weight": 1.0},
    ]
    resources = [
        {
            "id": res_1,
            "resource_code": "FIRE-TRUCK-01",
            "name": "Fire Tender 01",
            "owner_department_id": dept_fire,
            "owner_department_code": "fire_rescue",
            "effective_available_quantity": 1,
            "operational_eligible": True,
            "is_committed_protected": False,
            "capability_capacities": {"fire_suppression": 1},
        }
    ]
    matrix = {
        (inc_a, res_1): _travel(inc_a, res_1, duration_s=900),
        (inc_b, res_1): _travel(inc_b, res_1, duration_s=120),
    }

    sol = _solve_lexicographic_cp_sat(
        incidents=incidents,
        demands=demands,
        resources=resources,
        travel_matrix=matrix,
        previous_assignments={},
        time_limit_seconds=5.0,
    )

    assert sol["solver_status"] == "OPTIMAL"
    assert sol["optimality_proven"] is True
    assert len(sol["assignments"]) == 1
    assert sol["assignments"][0]["incident_id"] == inc_a
    assert len(sol["unmet_demands"]) == 1
    assert sol["unmet_demands"][0]["incident_id"] == inc_b
    assert sol["unmet_demands"][0]["unmet_quantity"] == 1


def test_cpsat_secondary_z2_picks_fastest_when_z1_tied() -> None:
    dept_med = uuid4()
    inc_1, res_fast, res_slow = uuid4(), uuid4(), uuid4()

    incidents = [{"id": inc_1, "incident_code": "INC-MED", "title": "Road Crash", "urgency_score": 68.0}]
    demands = [{"incident_id": inc_1, "required_capability_code": "ambulance_als", "required_quantity": 1, "capability_weight": 1.0}]
    resources = [
        {
            "id": res_slow,
            "resource_code": "AMB-SLOW",
            "name": "Ambulance Slow",
            "owner_department_id": dept_med,
            "owner_department_code": "medical_health",
            "effective_available_quantity": 1,
            "operational_eligible": True,
            "is_committed_protected": False,
            "capability_capacities": {"ambulance_als": 1},
        },
        {
            "id": res_fast,
            "resource_code": "AMB-FAST",
            "name": "Ambulance Fast",
            "owner_department_id": dept_med,
            "owner_department_code": "medical_health",
            "effective_available_quantity": 1,
            "operational_eligible": True,
            "is_committed_protected": False,
            "capability_capacities": {"ambulance_als": 1},
        },
    ]
    matrix = {
        (inc_1, res_slow): _travel(inc_1, res_slow, duration_s=840),
        (inc_1, res_fast): _travel(inc_1, res_fast, duration_s=240),
    }

    sol = _solve_lexicographic_cp_sat(
        incidents=incidents,
        demands=demands,
        resources=resources,
        travel_matrix=matrix,
        previous_assignments={},
        time_limit_seconds=5.0,
    )
    assert sol["z1_unmet_demand"] == 0.0
    assert sol["z2_travel_cost_seconds"] == 240.0
    assert sol["assignments"][0]["resource_id"] == res_fast
    assert sol["assignments"][0]["explanation"]["is_fastest_among_feasible_candidates"] is True


def test_cpsat_tertiary_z3_minimizes_churn_on_tied_z1_and_z2() -> None:
    """Two identical ambulances have exact same Z1=0 and Z2=300s; Z3 MUST retain previously assigned AMB-2."""
    dept_med = uuid4()
    inc_1, res_1, res_2 = uuid4(), uuid4(), uuid4()

    incidents = [{"id": inc_1, "incident_code": "INC-TIE", "title": "Tie Test", "urgency_score": 55.0}]
    demands = [{"incident_id": inc_1, "required_capability_code": "ambulance_als", "required_quantity": 1, "capability_weight": 1.0}]
    resources = [
        {
            "id": res_1,
            "resource_code": "AMB-1",
            "name": "Amb 1",
            "owner_department_id": dept_med,
            "owner_department_code": "medical_health",
            "effective_available_quantity": 1,
            "operational_eligible": True,
            "is_committed_protected": False,
            "capability_capacities": {"ambulance_als": 1},
        },
        {
            "id": res_2,
            "resource_code": "AMB-2",
            "name": "Amb 2",
            "owner_department_id": dept_med,
            "owner_department_code": "medical_health",
            "effective_available_quantity": 1,
            "operational_eligible": True,
            "is_committed_protected": False,
            "capability_capacities": {"ambulance_als": 1},
        },
    ]
    matrix = {
        (inc_1, res_1): _travel(inc_1, res_1, duration_s=300),
        (inc_1, res_2): _travel(inc_1, res_2, duration_s=300),
    }

    sol = _solve_lexicographic_cp_sat(
        incidents=incidents,
        demands=demands,
        resources=resources,
        travel_matrix=matrix,
        previous_assignments={(inc_1, res_2): 1},
        time_limit_seconds=5.0,
    )
    assert sol["z3_churn_count"] == 0
    assert sol["assignments"][0]["resource_id"] == res_2
    assert sol["assignments"][0]["change_type"] == AssignmentChangeType.UNCHANGED


def test_cpsat_no_double_counting_shared_multi_capability_or_infeasible_routes() -> None:
    """
    A dual-capability team (available=1) possesses BOTH rescue_ops and hazmat_response.
    Incident demands BOTH rescue_ops (qty 1) and hazmat_response (qty 1).
    Because sum(u_ijk) <= 1, it can cover AT MOST ONE capability, leaving the second honestly unmet.
    Also verifies route_infeasible, reserved_committed, and unavailable_status alternatives.
    """
    dept_fire = uuid4()
    inc_1 = uuid4()
    res_dual, res_infeas, res_reserved, res_down = uuid4(), uuid4(), uuid4(), uuid4()

    incidents = [{"id": inc_1, "incident_code": "INC-DUAL", "title": "Hazmat + Rescue", "urgency_score": 80.0}]
    demands = [
        {"incident_id": inc_1, "required_capability_code": "hazmat_response", "required_quantity": 1, "capability_weight": 1.0},
        {"incident_id": inc_1, "required_capability_code": "rescue_ops", "required_quantity": 1, "capability_weight": 1.0},
    ]
    resources = [
        {
            "id": res_dual,
            "resource_code": "DUAL-TEAM",
            "name": "Dual Team",
            "owner_department_id": dept_fire,
            "owner_department_code": "fire_rescue",
            "effective_available_quantity": 1,
            "operational_eligible": True,
            "is_committed_protected": False,
            "capability_capacities": {"hazmat_response": 1, "rescue_ops": 1},
        },
        {
            "id": res_infeas,
            "resource_code": "FAR-TEAM",
            "name": "Far Team",
            "owner_department_id": dept_fire,
            "owner_department_code": "fire_rescue",
            "effective_available_quantity": 1,
            "operational_eligible": True,
            "is_committed_protected": False,
            "capability_capacities": {"hazmat_response": 1, "rescue_ops": 1},
        },
        {
            "id": res_reserved,
            "resource_code": "LOCKED-TEAM",
            "name": "Committed Team",
            "owner_department_id": dept_fire,
            "owner_department_code": "fire_rescue",
            "effective_available_quantity": 0,
            "operational_eligible": True,
            "is_committed_protected": True,
            "capability_capacities": {"hazmat_response": 1, "rescue_ops": 1},
        },
        {
            "id": res_down,
            "resource_code": "MAINT-TEAM",
            "name": "Maintenance Team",
            "owner_department_id": dept_fire,
            "owner_department_code": "fire_rescue",
            "effective_available_quantity": 1,
            "operational_eligible": False,
            "is_committed_protected": False,
            "capability_capacities": {"hazmat_response": 1, "rescue_ops": 1},
        },
        {
            "id": uuid4(),
            "resource_code": "AMB-OTHER",
            "name": "Medical Unit",
            "owner_department_id": uuid4(),
            "owner_department_code": "medical_health",
            "effective_available_quantity": 1,
            "operational_eligible": True,
            "is_committed_protected": False,
            "capability_capacities": {"ambulance_als": 1},
        },
    ]
    matrix = {
        (inc_1, res_dual): _travel(inc_1, res_dual, duration_s=360, is_feasible=True),
        (inc_1, res_infeas): _travel(inc_1, res_infeas, duration_s=9999, is_feasible=False),
    }

    sol = _solve_lexicographic_cp_sat(
        incidents=incidents,
        demands=demands,
        resources=resources,
        travel_matrix=matrix,
        previous_assignments={},
        time_limit_seconds=5.0,
    )

    assert len(sol["assignments"]) == 1
    assert sol["assignments"][0]["resource_id"] == res_dual
    assert sol["assignments"][0]["assigned_quantity"] == 1
    assert len(sol["unmet_demands"]) == 1
    assert sol["unmet_demands"][0]["unmet_quantity"] == 1

    alt_cats = {a["resource_code"]: a["category"] for a in sol["assignments"][0]["explanation"]["alternatives_evaluated"]}
    assert alt_cats["FAR-TEAM"] == "route_infeasible"
    assert alt_cats["LOCKED-TEAM"] == "reserved_committed"
    assert alt_cats["MAINT-TEAM"] == "unavailable_status"
    assert alt_cats["AMB-OTHER"] == "ineligible_capability"


def test_cpsat_empty_demands_returns_clean_optimal() -> None:
    sol = _solve_lexicographic_cp_sat(
        incidents=[],
        demands=[],
        resources=[],
        travel_matrix={},
        previous_assignments={},
        time_limit_seconds=5.0,
    )
    assert sol["solver_status"] == "OPTIMAL"
    assert sol["z1_unmet_demand"] == 0.0
    assert sol["assignments"] == []
