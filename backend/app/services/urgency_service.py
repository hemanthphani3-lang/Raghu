"""MCDA Weighted Sum Model Urgency Assessment Engine and Weight Simulator."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from app.auth.types import AuthenticatedPrincipal
from app.core.config import Settings
from app.core.exceptions import (
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    ValidationFailedError,
)
from app.db.session import get_engine
from app.schemas.common import RoleScope, SeverityLevel
from app.schemas.phase3 import (
    UrgencyAssessmentComputeRequest,
    UrgencyFactorBreakdownDetail,
    UrgencyFactorInputs,
    UrgencyRankedIncidentItem,
    UrgencyRankingListResponse,
    UrgencySimulationComparisonRow,
    UrgencyWeightSimulateRequest,
    UrgencyWeightSimulateResponse,
    UrgencyWeightsInput,
)

PROTOTYPE_URGENCY_DISCLAIMER = (
    "Project-specific prototype MCDA Weighted Sum bands (Low <25, Moderate 25-49.9, High 50-74.9, "
    "Critical >=75) and configurable waiting-time reference window; NOT validated clinical or "
    "official emergency-service triage standards."
)

DEFAULT_WEIGHTS: dict[str, float] = {
    "severity": 0.35,
    "threat_to_life": 0.30,
    "affected_population": 0.15,
    "escalation_potential": 0.10,
    "waiting_time": 0.10,
}

_SEVERITY_TO_PROVISIONAL_SCALE: dict[str, int] = {
    "low": 1,
    "moderate": 2,
    "high": 4,
    "critical": 5,
    "extreme": 5,
}


def classify_urgency_tier(score: float, thresholds: dict[str, Any] | None = None) -> SeverityLevel:
    """Prototype bands: <25 low, <50 moderate, <75 high, >=75 critical."""
    th = thresholds or {}
    low_max = float(th.get("low_max", 25.0))
    mod_max = float(th.get("moderate_max", 50.0))
    high_max = float(th.get("high_max", 75.0))
    if score < low_max:
        return SeverityLevel.LOW
    if score < mod_max:
        return SeverityLevel.MODERATE
    if score < high_max:
        return SeverityLevel.HIGH
    return SeverityLevel.CRITICAL


def normalize_urgency_weights(weights: UrgencyWeightsInput | dict[str, float]) -> dict[str, float]:
    """Normalize weights cleanly via w_k = q_k / sum(q_j); rejects all-zero."""
    raw = (
        weights
        if isinstance(weights, dict)
        else {
            "severity": weights.severity,
            "threat_to_life": weights.threat_to_life,
            "affected_population": weights.affected_population,
            "escalation_potential": weights.escalation_potential,
            "waiting_time": weights.waiting_time,
        }
    )
    total = sum(max(0.0, float(v)) for v in raw.values())
    if total <= 0.0:
        raise ValidationFailedError("All-zero weight configuration is invalid; total weight must exceed zero.")
    normed = {k: round(max(0.0, float(v)) / total, 6) for k, v in raw.items()}
    # Exact floating-point residual adjustment on dominant key so sum == 1.0
    max_key = max(normed, key=lambda k: normed[k])
    other_sum = sum(v for k, v in normed.items() if k != max_key)
    normed[max_key] = round(1.0 - other_sum, 6)
    return normed


def compute_wsm_urgency(
    *,
    severity: int | None,
    threat_to_life: int | None,
    affected_population: int | None,
    escalation_potential: int | None,
    first_reported_at: datetime,
    waiting_reference_minutes: float,
    weights: dict[str, float],
    thresholds: dict[str, Any] | None = None,
    requested_verified: bool = False,
    now: datetime | None = None,
    waiting_minutes_override: float | None = None,
) -> tuple[float, SeverityLevel, UrgencyFactorBreakdownDetail]:
    """
    Evaluate U = 100 * (w_S S + w_L L + w_P P + w_E E + w_W W).

    Unknown (None) factors are NEVER silently treated as zero; they are explicitly
    recorded in unknown_factors and handled proportionally across known factors
    while enforcing is_complete=False and verification_status='incomplete'.
    """
    if waiting_reference_minutes <= 0.0:
        raise ValidationFailedError("waiting_reference_minutes must be strictly positive.")

    ref_now = now or datetime.now(timezone.utc)
    if waiting_minutes_override is not None:
        elapsed_min = max(0.0, float(waiting_minutes_override))
    else:
        elapsed_min = max(0.0, (ref_now - first_reported_at).total_seconds() / 60.0)
    w_norm = min(elapsed_min / waiting_reference_minutes, 1.0)

    raw_map: dict[str, float | int | None] = {
        "severity": severity,
        "threat_to_life": threat_to_life,
        "affected_population": affected_population,
        "escalation_potential": escalation_potential,
        "waiting_minutes": round(elapsed_min, 2),
    }

    scale_inputs: dict[str, int | None] = {
        "severity": severity,
        "threat_to_life": threat_to_life,
        "affected_population": affected_population,
        "escalation_potential": escalation_potential,
    }

    unknown_factors = [k for k, v in scale_inputs.items() if v is None]
    is_complete = len(unknown_factors) == 0

    normalized: dict[str, float | None] = {
        k: (round(float(v) / 5.0, 4) if v is not None else None)
        for k, v in scale_inputs.items()
    }
    normalized["waiting_time"] = round(w_norm, 4)

    # Known weights sum for safe handling when any optional assessment factor is unknown
    known_keys = [k for k, val in normalized.items() if val is not None]
    known_weight_sum = sum(float(weights.get(k, 0.0)) for k in known_keys)

    contributions: dict[str, float] = {}
    if is_complete:
        for k, norm_val in normalized.items():
            assert norm_val is not None
            contrib = 100.0 * float(weights.get(k, 0.0)) * norm_val
            contributions[k] = round(contrib, 4)
        score = round(sum(contributions.values()), 4)
    elif known_weight_sum > 0.0:
        # Proportional renormalization over known factors so unknown inputs never become 0
        for k in normalized:
            norm_val = normalized[k]
            if norm_val is None:
                contributions[k] = 0.0
            else:
                effective_w = float(weights.get(k, 0.0)) / known_weight_sum
                contributions[k] = round(100.0 * effective_w * norm_val, 4)
        score = round(sum(contributions.values()), 4)
    else:
        for k in normalized:
            contributions[k] = 0.0
        score = 0.0

    score = max(0.0, min(100.0, score))
    tier = classify_urgency_tier(score, thresholds)

    if requested_verified and is_complete:
        verification_status = "verified"
        assessment_source = "department_verified"
    elif is_complete:
        verification_status = "provisional"
        assessment_source = "provisional"
    else:
        verification_status = "incomplete"
        assessment_source = "mixed_with_unknowns"

    breakdown = UrgencyFactorBreakdownDetail(
        raw_factors=raw_map,
        normalized_factors=normalized,
        factor_weights={k: round(float(weights.get(k, 0.0)), 6) for k in DEFAULT_WEIGHTS},
        weighted_contributions=contributions,
        waiting_minutes_elapsed=round(elapsed_min, 2),
        waiting_reference_minutes=waiting_reference_minutes,
        unknown_factors=unknown_factors,
        is_complete=is_complete,
        verification_status=verification_status,  # type: ignore[arg-type]
        assessment_source=assessment_source,  # type: ignore[arg-type]
        prototype_disclaimer=PROTOTYPE_URGENCY_DISCLAIMER,
    )
    return score, tier, breakdown


class UrgencyAssessmentService:
    """Computes, persists, ranks, and safely simulates MCDA WSM incident urgency scores."""

    def __init__(self, settings: Settings, *, engine: Engine | None = None) -> None:
        self._settings = settings
        self._engine = engine

    def _require_engine(self) -> Engine:
        eng = self._engine or get_engine(self._settings)
        if eng is None:
            raise ServiceUnavailableError("Database connectivity is not configured.")
        return eng

    def load_active_config(self, conn: Connection) -> dict[str, Any]:
        row = conn.execute(
            text(
                """
                SELECT id, config_version, name, description, weights, thresholds
                FROM public.urgency_configurations
                WHERE is_active = TRUE
                ORDER BY config_version DESC
                LIMIT 1
                """
            )
        ).mappings().first()
        if row is not None:
            return dict(row)
        return {
            "id": UUID("33333333-3333-4333-8333-000000000002"),
            "config_version": 2,
            "name": "Default Phase 3 WSM Fallback Configuration",
            "weights": dict(DEFAULT_WEIGHTS),
            "thresholds": {
                "low_max": 25,
                "moderate_max": 50,
                "high_max": 75,
                "critical_max": 100,
                "waiting_reference_minutes": self._settings.mcda_default_waiting_ref_minutes,
            },
        }

    def _assert_department_can_assess(
        self, conn: Connection, principal: AuthenticatedPrincipal, incident_id: UUID
    ) -> None:
        if principal.role_code == "system_admin":
            return
        if principal.scope != RoleScope.DEPARTMENT or principal.department_id is None:
            raise ForbiddenError("Only authorized departmental personnel may assess incident urgency.")
        ok = conn.execute(
            text("SELECT public.department_can_access_incident(:iid, :did)"),
            {"iid": incident_id, "did": principal.department_id},
        ).scalar_one()
        if not ok:
            raise ForbiddenError("Department does not have authorization for this incident.")

    def ensure_provisional_assessments(
        self,
        conn: Connection,
        *,
        include_simulated: bool = True,
        include_operational: bool = True,
    ) -> None:
        """Ensure active scorable incidents have an initial provisional urgency record without inventing casualties."""
        cfg = self.load_active_config(conn)
        weights = {k: float(v) for k, v in (cfg["weights"] or DEFAULT_WEIGHTS).items()}
        thresholds = dict(cfg["thresholds"] or {})
        wait_ref = float(
            thresholds.get("waiting_reference_minutes")
            or self._settings.mcda_default_waiting_ref_minutes
        )

        rows = conn.execute(
            text(
                """
                SELECT i.id, i.severity_level::text AS severity_level, i.estimated_affected_people,
                       i.first_reported_at, i.is_simulated
                FROM public.incidents i
                WHERE i.status NOT IN ('resolved', 'closed', 'duplicate_merged')
                  AND (
                    (:inc_sim = TRUE AND i.is_simulated = TRUE)
                    OR (:inc_op = TRUE AND i.is_simulated = FALSE)
                  )
                  AND NOT EXISTS (
                    SELECT 1 FROM public.urgency_assessment_records u
                    WHERE u.incident_id = i.id AND u.is_current = TRUE
                  )
                """
            ),
            {"inc_sim": include_simulated, "inc_op": include_operational},
        ).mappings().all()

        for row in rows:
            sev_guess = _SEVERITY_TO_PROVISIONAL_SCALE.get(row["severity_level"], 2)
            # Affected population only mapped if explicitly present on incident; never fabricate!
            pop_scale: int | None = None
            if row["estimated_affected_people"] is not None:
                ppl = int(row["estimated_affected_people"])
                pop_scale = 0 if ppl == 0 else (1 if ppl <= 3 else (2 if ppl <= 10 else (3 if ppl <= 25 else (4 if ppl <= 60 else 5))))

            score, tier, breakdown = compute_wsm_urgency(
                severity=sev_guess,
                threat_to_life=None,
                affected_population=pop_scale,
                escalation_potential=None,
                first_reported_at=row["first_reported_at"],
                waiting_reference_minutes=wait_ref,
                weights=weights,
                thresholds=thresholds,
                requested_verified=False,
            )
            conn.execute(
                text(
                    """
                    INSERT INTO public.urgency_assessment_records (
                        incident_id, urgency_configuration_id, urgency_score, priority_tier,
                        factor_breakdown, raw_factors, normalized_factors, factor_weights,
                        weighted_contributions, assessment_source, is_complete,
                        unknown_factors, verification_status, notes, is_simulated, is_current
                    )
                    VALUES (
                        :iid, :cfg_id, :score, CAST(:tier AS public.severity_level),
                        CAST(:wb AS jsonb), CAST(:raw AS jsonb), CAST(:norm AS jsonb), CAST(:fw AS jsonb),
                        CAST(:wb AS jsonb), :src, :complete,
                        CAST(:unk AS jsonb), :vstat, :notes, :sim, TRUE
                    )
                    ON CONFLICT (incident_id) WHERE is_current = TRUE DO NOTHING
                    """
                ),
                {
                    "iid": row["id"],
                    "cfg_id": cfg["id"],
                    "score": score,
                    "tier": tier.value,
                    "wb": json.dumps(breakdown.weighted_contributions),
                    "raw": json.dumps(breakdown.raw_factors),
                    "norm": json.dumps(breakdown.normalized_factors),
                    "fw": json.dumps(breakdown.factor_weights),
                    "src": breakdown.assessment_source,
                    "complete": breakdown.is_complete,
                    "unk": json.dumps(breakdown.unknown_factors),
                    "vstat": breakdown.verification_status,
                    "notes": "Auto-initialized provisional WSM urgency assessment awaiting departmental factor review.",
                    "sim": bool(row["is_simulated"]),
                },
            )
        self._refresh_ranking_positions(conn)

    def _refresh_ranking_positions(self, conn: Connection) -> None:
        conn.execute(
            text(
                """
                WITH ranked AS (
                    SELECT u.id,
                           ROW_NUMBER() OVER (
                               ORDER BY u.urgency_score DESC, i.first_reported_at ASC, i.incident_code ASC
                           ) AS rnk
                    FROM public.urgency_assessment_records u
                    JOIN public.incidents i ON i.id = u.incident_id
                    WHERE u.is_current = TRUE
                      AND i.status NOT IN ('resolved', 'closed', 'duplicate_merged')
                )
                UPDATE public.urgency_assessment_records u
                SET ranking_position = ranked.rnk
                FROM ranked
                WHERE u.id = ranked.id
                """
            )
        )

    def upsert_assessment(
        self,
        *,
        principal: AuthenticatedPrincipal,
        payload: UrgencyAssessmentComputeRequest,
    ) -> UrgencyRankedIncidentItem:
        engine = self._require_engine()
        with engine.begin() as conn:
            self._assert_department_can_assess(conn, principal, payload.incident_id)
            inc = conn.execute(
                text(
                    """
                    SELECT i.id, i.incident_code, i.title, i.hazard_type::text AS hazard_type,
                           i.status::text AS status, i.primary_department_id,
                           d.code AS primary_department_code,
                           i.first_reported_at, i.is_simulated
                    FROM public.incidents i
                    LEFT JOIN public.departments d ON d.id = i.primary_department_id
                    WHERE i.id = :iid
                    """
                ),
                {"iid": payload.incident_id},
            ).mappings().first()
            if inc is None:
                raise NotFoundError("Incident not found.")

            cfg = self.load_active_config(conn)
            weights = {k: float(v) for k, v in (cfg["weights"] or DEFAULT_WEIGHTS).items()}
            thresholds = dict(cfg["thresholds"] or {})
            wait_ref = float(
                payload.waiting_reference_minutes
                or thresholds.get("waiting_reference_minutes")
                or self._settings.mcda_default_waiting_ref_minutes
            )

            f = payload.factors
            if payload.is_verified and any(
                val is None
                for val in (
                    f.severity,
                    f.threat_to_life,
                    f.affected_population,
                    f.escalation_potential,
                )
            ):
                raise ValidationFailedError(
                    "Verified urgency assessment requires explicit 0-5 inputs for severity, "
                    "threat_to_life, affected_population, and escalation_potential."
                )

            score, tier, breakdown = compute_wsm_urgency(
                severity=f.severity,
                threat_to_life=f.threat_to_life,
                affected_population=f.affected_population,
                escalation_potential=f.escalation_potential,
                first_reported_at=inc["first_reported_at"],
                waiting_reference_minutes=wait_ref,
                weights=weights,
                thresholds=thresholds,
                requested_verified=payload.is_verified,
            )

            # Archive previous current record immutably
            conn.execute(
                text(
                    """
                    UPDATE public.urgency_assessment_records
                    SET is_current = FALSE
                    WHERE incident_id = :iid AND is_current = TRUE
                    """
                ),
                {"iid": payload.incident_id},
            )

            new_row = conn.execute(
                text(
                    """
                    INSERT INTO public.urgency_assessment_records (
                        incident_id, urgency_configuration_id, urgency_score, priority_tier,
                        factor_breakdown, raw_factors, normalized_factors, factor_weights,
                        weighted_contributions, assessment_source, is_complete,
                        unknown_factors, verification_status, assessed_by_profile_id,
                        notes, is_simulated, is_current
                    )
                    VALUES (
                        :iid, :cfg_id, :score, CAST(:tier AS public.severity_level),
                        CAST(:wb AS jsonb), CAST(:raw AS jsonb), CAST(:norm AS jsonb), CAST(:fw AS jsonb),
                        CAST(:wb AS jsonb), :src, :complete,
                        CAST(:unk AS jsonb), :vstat, :actor_id,
                        :notes, :sim, TRUE
                    )
                    RETURNING id, assessed_at
                    """
                ),
                {
                    "iid": payload.incident_id,
                    "cfg_id": cfg["id"],
                    "score": score,
                    "tier": tier.value,
                    "wb": json.dumps(breakdown.weighted_contributions),
                    "raw": json.dumps(breakdown.raw_factors),
                    "norm": json.dumps(breakdown.normalized_factors),
                    "fw": json.dumps(breakdown.factor_weights),
                    "src": breakdown.assessment_source,
                    "complete": breakdown.is_complete,
                    "unk": json.dumps(breakdown.unknown_factors),
                    "vstat": breakdown.verification_status,
                    "actor_id": principal.profile_id,
                    "notes": f.notes,
                    "sim": bool(inc["is_simulated"]),
                },
            ).mappings().first()

            if payload.is_verified:
                conn.execute(
                    text(
                        """
                        UPDATE public.incidents
                        SET severity_level = CAST(:tier AS public.severity_level),
                            requires_verification = FALSE,
                            verified_at = COALESCE(verified_at, TIMEZONE('UTC', NOW())),
                            verified_by_profile_id = COALESCE(verified_by_profile_id, :actor),
                            version = version + 1
                        WHERE id = :iid
                        """
                    ),
                    {"tier": tier.value, "actor": principal.profile_id, "iid": payload.incident_id},
                )

            conn.execute(
                text(
                    """
                    INSERT INTO public.incident_processing_events (
                        incident_id, event_type, actor_profile_id, processing_status, payload
                    )
                    VALUES (
                        :iid, 'urgency_recalculated', :actor, 'completed', CAST(:payload AS jsonb)
                    )
                    """
                ),
                {
                    "iid": payload.incident_id,
                    "actor": principal.profile_id,
                    "payload": json.dumps(
                        {
                            "urgency_score": score,
                            "priority_tier": tier.value,
                            "verification_status": breakdown.verification_status,
                        }
                    ),
                },
            )
            self._refresh_ranking_positions(conn)
            rank_pos = conn.execute(
                text("SELECT ranking_position FROM public.urgency_assessment_records WHERE id = :id"),
                {"id": new_row["id"]},
            ).scalar_one()

            return UrgencyRankedIncidentItem(
                incident_id=inc["id"],
                incident_code=inc["incident_code"],
                title=inc["title"],
                hazard_type=inc["hazard_type"],
                status=inc["status"],
                primary_department_id=inc["primary_department_id"],
                primary_department_code=inc["primary_department_code"],
                urgency_score=score,
                priority_tier=tier,
                ranking_position=int(rank_pos or 1),
                config_version=int(cfg["config_version"]),
                is_verified=(breakdown.verification_status == "verified"),
                is_simulated=bool(inc["is_simulated"]),
                first_reported_at=inc["first_reported_at"],
                assessed_at=new_row["assessed_at"],
                breakdown=breakdown,
            )

    def list_ranked_incidents(
        self,
        *,
        principal: AuthenticatedPrincipal,
        include_simulated: bool = True,
        include_operational: bool = True,
    ) -> UrgencyRankingListResponse:
        if principal.scope in (RoleScope.CIVILIAN, RoleScope.RESCUE):
            raise ForbiddenError("Urgency rankings are restricted to departmental and analytical portals.")

        engine = self._require_engine()
        with engine.begin() as conn:
            self.ensure_provisional_assessments(
                conn,
                include_simulated=include_simulated,
                include_operational=include_operational,
            )
            cfg = self.load_active_config(conn)
            dept_filter_sql = ""
            params: dict[str, Any] = {
                "inc_sim": include_simulated,
                "inc_op": include_operational,
            }
            if principal.scope == RoleScope.DEPARTMENT and principal.department_id is not None:
                dept_filter_sql = "AND public.department_can_access_incident(i.id, :dept_id)"
                params["dept_id"] = principal.department_id

            rows = conn.execute(
                text(
                    f"""
                    SELECT i.id AS incident_id, i.incident_code, i.title,
                           i.hazard_type::text AS hazard_type, i.status::text AS status,
                           i.primary_department_id, d.code AS primary_department_code,
                           i.first_reported_at, i.is_simulated,
                           u.urgency_score, u.priority_tier::text AS priority_tier,
                           u.raw_factors, u.normalized_factors, u.factor_weights,
                           u.weighted_contributions, u.assessment_source, u.is_complete,
                           u.unknown_factors, u.verification_status, u.ranking_position,
                           u.assessed_at, uc.config_version, uc.thresholds
                    FROM public.urgency_assessment_records u
                    JOIN public.incidents i ON i.id = u.incident_id
                    JOIN public.urgency_configurations uc ON uc.id = u.urgency_configuration_id
                    LEFT JOIN public.departments d ON d.id = i.primary_department_id
                    WHERE u.is_current = TRUE
                      AND i.status NOT IN ('resolved', 'closed', 'duplicate_merged')
                      AND (
                        (:inc_sim = TRUE AND i.is_simulated = TRUE)
                        OR (:inc_op = TRUE AND i.is_simulated = FALSE)
                      )
                      {dept_filter_sql}
                    ORDER BY u.urgency_score DESC, i.first_reported_at ASC, i.incident_code ASC
                    """
                ),
                params,
            ).mappings().all()

        items: list[UrgencyRankedIncidentItem] = []
        now = datetime.now(timezone.utc)
        wait_ref_default = float(
            (cfg.get("thresholds") or {}).get("waiting_reference_minutes")
            or self._settings.mcda_default_waiting_ref_minutes
        )

        for idx, r in enumerate(rows, start=1):
            raw_f = dict(r["raw_factors"] or {})
            elapsed_min = max(0.0, (now - r["first_reported_at"]).total_seconds() / 60.0)
            wait_ref = float((r["thresholds"] or {}).get("waiting_reference_minutes") or wait_ref_default)
            breakdown = UrgencyFactorBreakdownDetail(
                raw_factors=raw_f,
                normalized_factors=dict(r["normalized_factors"] or {}),
                factor_weights=dict(r["factor_weights"] or cfg["weights"]),
                weighted_contributions=dict(r["weighted_contributions"] or {}),
                waiting_minutes_elapsed=round(
                    float(raw_f.get("waiting_minutes", elapsed_min)), 2
                ),
                waiting_reference_minutes=wait_ref,
                unknown_factors=list(r["unknown_factors"] or []),
                is_complete=bool(r["is_complete"]),
                verification_status=r["verification_status"],
                assessment_source=r["assessment_source"],
                prototype_disclaimer=PROTOTYPE_URGENCY_DISCLAIMER,
            )
            items.append(
                UrgencyRankedIncidentItem(
                    incident_id=r["incident_id"],
                    incident_code=r["incident_code"],
                    title=r["title"],
                    hazard_type=r["hazard_type"],
                    status=r["status"],
                    primary_department_id=r["primary_department_id"],
                    primary_department_code=r["primary_department_code"],
                    urgency_score=round(float(r["urgency_score"]), 4),
                    priority_tier=SeverityLevel(r["priority_tier"]),
                    ranking_position=idx,
                    config_version=int(r["config_version"]),
                    is_verified=(r["verification_status"] == "verified"),
                    is_simulated=bool(r["is_simulated"]),
                    first_reported_at=r["first_reported_at"],
                    assessed_at=r["assessed_at"],
                    breakdown=breakdown,
                )
            )

        return UrgencyRankingListResponse(
            config_version=int(cfg["config_version"]),
            config_name=str(cfg["name"]),
            weights={k: float(v) for k, v in (cfg["weights"] or DEFAULT_WEIGHTS).items()},
            thresholds=dict(cfg["thresholds"] or {}),
            items=items,
        )

    def simulate_weights(
        self,
        *,
        principal: AuthenticatedPrincipal,
        payload: UrgencyWeightSimulateRequest,
    ) -> UrgencyWeightSimulateResponse:
        """Normalize custom weights in sandbox and compare scores/ranks without touching operational state."""
        if "simulation:run" not in principal.permissions and principal.scope not in (
            RoleScope.DEVELOPER,
            RoleScope.SYSTEM,
            RoleScope.DEPARTMENT,
        ):
            raise ForbiddenError("Not authorized to run urgency weight simulations.")

        norm_weights = normalize_urgency_weights(payload.weights)
        ranked = self.list_ranked_incidents(
            principal=principal,
            include_simulated=payload.include_simulated,
            include_operational=payload.include_operational,
        )
        wait_ref = float(
            payload.waiting_reference_minutes
            or ranked.thresholds.get("waiting_reference_minutes")
            or self._settings.mcda_default_waiting_ref_minutes
        )

        sim_rows_tmp: list[dict[str, Any]] = []
        for item in ranked.items:
            raw = item.breakdown.raw_factors
            s_val = int(raw["severity"]) if raw.get("severity") is not None else None
            l_val = int(raw["threat_to_life"]) if raw.get("threat_to_life") is not None else None
            p_val = int(raw["affected_population"]) if raw.get("affected_population") is not None else None
            e_val = int(raw["escalation_potential"]) if raw.get("escalation_potential") is not None else None

            sim_score, sim_tier, sim_bd = compute_wsm_urgency(
                severity=s_val,
                threat_to_life=l_val,
                affected_population=p_val,
                escalation_potential=e_val,
                first_reported_at=item.first_reported_at,
                waiting_reference_minutes=wait_ref,
                waiting_minutes_override=item.breakdown.waiting_minutes_elapsed,
                weights=norm_weights,
                thresholds=ranked.thresholds,
                requested_verified=item.is_verified,
            )
            sim_rows_tmp.append(
                {
                    "item": item,
                    "sim_score": sim_score,
                    "sim_tier": sim_tier,
                    "sim_contrib": sim_bd.weighted_contributions,
                }
            )

        # Rank simulated order cleanly
        sorted_sim = sorted(
            sim_rows_tmp,
            key=lambda row: (-row["sim_score"], row["item"].first_reported_at, row["item"].incident_code),
        )
        sim_rank_map = {
            row["item"].incident_id: idx for idx, row in enumerate(sorted_sim, start=1)
        }

        comparisons: list[UrgencySimulationComparisonRow] = []
        for row in sorted_sim:
            orig: UrgencyRankedIncidentItem = row["item"]
            sim_rank = sim_rank_map[orig.incident_id]
            comparisons.append(
                UrgencySimulationComparisonRow(
                    incident_id=orig.incident_id,
                    incident_code=orig.incident_code,
                    title=orig.title,
                    is_simulated=orig.is_simulated,
                    original_score=orig.urgency_score,
                    simulated_score=row["sim_score"],
                    score_delta=round(row["sim_score"] - orig.urgency_score, 4),
                    original_rank=orig.ranking_position,
                    simulated_rank=sim_rank,
                    rank_delta=orig.ranking_position - sim_rank,
                    original_tier=orig.priority_tier,
                    simulated_tier=row["sim_tier"],
                    simulated_contributions=row["sim_contrib"],
                )
            )

        return UrgencyWeightSimulateResponse(
            normalized_weights=norm_weights,
            waiting_reference_minutes=wait_ref,
            comparisons=comparisons,
            simulated_allocation_plan=None,
            operational_state_modified=False,
            prototype_disclaimer=PROTOTYPE_URGENCY_DISCLAIMER,
        )
