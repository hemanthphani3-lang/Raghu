"""Adaptive ST-DBSCAN-inspired incremental incident clustering and merge/split engine."""

from __future__ import annotations

import hashlib
import io
import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID

from PIL import Image, UnidentifiedImageError
from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.exceptions import ConflictError, NotFoundError, ValidationFailedError
from app.schemas.common import ErrorDetail
from app.services.geospatial_service import BoundaryPolicy, GeospatialService, NearbyIncidentCandidate

_COMPATIBILITY_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"fire", "laboratory_industrial_fire", "explosion"}),
    frozenset({"traffic_accident", "transport_emergency"}),
    frozenset({"flood", "cyclone", "landslide", "marine_coastal"}),
    frozenset({"power_outage"}),
    frozenset({"medical_emergency"}),
    frozenset({"structural_collapse"}),
    frozenset({"public_safety"}),
    frozenset({"chemical_hazmat", "laboratory_industrial_fire", "explosion"}),
)

_DEFAULT_TOLERANCES: dict[str, dict[str, float]] = {
    "default": {
        "spatial_threshold_m": 250.0,
        "temporal_window_minutes": 45.0,
        "min_compatibility": 0.45,
        "allow_gps_uncertainty_expansion_m": 150.0,
    },
    "fire": {
        "spatial_threshold_m": 350.0,
        "temporal_window_minutes": 60.0,
        "min_compatibility": 0.40,
        "allow_gps_uncertainty_expansion_m": 200.0,
    },
    "laboratory_industrial_fire": {
        "spatial_threshold_m": 500.0,
        "temporal_window_minutes": 90.0,
        "min_compatibility": 0.40,
        "allow_gps_uncertainty_expansion_m": 250.0,
    },
    "explosion": {
        "spatial_threshold_m": 500.0,
        "temporal_window_minutes": 90.0,
        "min_compatibility": 0.40,
        "allow_gps_uncertainty_expansion_m": 250.0,
    },
    "traffic_accident": {
        "spatial_threshold_m": 150.0,
        "temporal_window_minutes": 30.0,
        "min_compatibility": 0.50,
        "allow_gps_uncertainty_expansion_m": 100.0,
    },
    "medical_emergency": {
        "spatial_threshold_m": 120.0,
        "temporal_window_minutes": 30.0,
        "min_compatibility": 0.55,
        "allow_gps_uncertainty_expansion_m": 100.0,
    },
    "power_outage": {
        "spatial_threshold_m": 300.0,
        "temporal_window_minutes": 60.0,
        "min_compatibility": 0.45,
        "allow_gps_uncertainty_expansion_m": 150.0,
    },
}

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "near",
        "with",
        "that",
        "this",
        "from",
        "there",
        "here",
        "very",
        "some",
        "into",
        "onto",
        "incident",
        "report",
        "emergency",
        "help",
        "please",
        "alert",
    }
)


def compute_image_dhash_hex(image_bytes: bytes | None) -> str | None:
    """Compute lightweight 64-bit difference hash (dHash) via Pillow; returns None cleanly if unavailable."""
    if not image_bytes:
        return None
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            gray = img.convert("L").resize((9, 8), Image.Resampling.BILINEAR)
            loader = getattr(gray, "get_flattened_data", gray.getdata)
            pixels = list(loader())
    except (UnidentifiedImageError, OSError, ValueError):
        return None

    bits = 0
    for row in range(8):
        row_start = row * 9
        for col in range(8):
            left = pixels[row_start + col]
            right = pixels[row_start + col + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    return f"{bits:016x}"


def compare_dhash_similarity(hash_a: str | None, hash_b: str | None) -> float | None:
    """Normalized perceptual similarity in [0.0, 1.0], or None if either image hash is absent."""
    if not hash_a or not hash_b:
        return None
    try:
        xor = int(hash_a, 16) ^ int(hash_b, 16)
    except ValueError:
        return None
    hamming = xor.bit_count()
    return max(0.0, 1.0 - (hamming / 64.0))


def compute_text_similarity(text_a: str | None, text_b: str | None) -> float:
    tokens_a = _tokenize(text_a)
    tokens_b = _tokenize(text_b)
    if not tokens_a or not tokens_b:
        return 0.5  # Neutral similarity when optional text is absent so photo/GPS can still cluster
    intersection = len(tokens_a & tokens_b)
    union = len(tokens_a | tokens_b)
    return (intersection / union) if union > 0 else 0.0


def _tokenize(raw: str | None) -> set[str]:
    if not raw:
        return set()
    words = re.findall(r"[a-z0-9]+", raw.lower())
    return {w for w in words if len(w) > 2 and w not in _STOPWORDS}


def compute_category_compatibility(cat_a: str, cat_b: str) -> float:
    if cat_a == cat_b:
        return 1.0
    if cat_a == "other" or cat_b == "other":
        return 0.35
    for group in _COMPATIBILITY_GROUPS:
        if cat_a in group and cat_b in group:
            return 0.78
    # Unrelated distinct incident categories (e.g. power_outage vs traffic_accident / medical_emergency)
    return 0.0


@dataclass(frozen=True)
class ClusteringDecision:
    matched_incident_id: UUID | None
    matched_incident_code: str | None
    matched_distance_m: float | None
    compatibility_score: float
    cluster_confirmed: bool
    policy_version: str
    spatial_threshold_m: float
    temporal_window_minutes: float
    reason: str


class ClusteringService:
    """Category-adaptive incremental ST-DBSCAN clustering & provenance-preserving operations."""

    def __init__(self, geospatial_service: GeospatialService | None = None) -> None:
        self._geo = geospatial_service or GeospatialService()

    def resolve_category_tolerance(
        self, *, category: str, policy: BoundaryPolicy, accuracy_m: float | None
    ) -> tuple[float, float, float]:
        merged = dict(_DEFAULT_TOLERANCES["default"])
        merged.update(_DEFAULT_TOLERANCES.get(category, {}))
        if policy.category_tolerances:
            merged.update(policy.category_tolerances.get("default", {}))
            merged.update(policy.category_tolerances.get(category, {}))

        base_spatial_m = float(merged["spatial_threshold_m"])
        max_expand_m = float(merged.get("allow_gps_uncertainty_expansion_m", 100.0))
        uncertainty_bonus = min(max_expand_m, max(0.0, (accuracy_m or 0.0) * 0.5))
        return (
            base_spatial_m + uncertainty_bonus,
            float(merged["temporal_window_minutes"]),
            float(merged["min_compatibility"]),
        )

    def acquire_spatial_clustering_lock(
        self, conn: Connection, *, latitude: float | None, longitude: float | None
    ) -> None:
        """Serialize concurrent report ingestion in the same ~500m spatial cell to avoid forks."""
        if latitude is None or longitude is None:
            key = "pravah:cluster:noloc"
        else:
            cell_lat = round(latitude * 200)
            cell_lon = round(longitude * 200)
            key = f"pravah:cluster:{cell_lat}:{cell_lon}"
        lock_id = int.from_bytes(hashlib.blake2b(key.encode("utf-8"), digest_size=8).digest(), "big", signed=True)
        conn.execute(text("SELECT pg_advisory_xact_lock(:lock_id)"), {"lock_id": lock_id})

    def evaluate_incremental_match(
        self,
        conn: Connection,
        *,
        latitude: float | None,
        longitude: float | None,
        accuracy_m: float | None,
        reported_at: datetime,
        primary_category: str,
        report_text: str | None,
        image_dhash: str | None,
        policy: BoundaryPolicy | None = None,
    ) -> ClusteringDecision:
        resolved_policy = policy or self._geo.load_active_policy(conn)
        spatial_thresh_m, temporal_min, min_compat = self.resolve_category_tolerance(
            category=primary_category,
            policy=resolved_policy,
            accuracy_m=accuracy_m,
        )

        # Missing coordinates cannot safely match geographically without manual review
        if latitude is None or longitude is None:
            return ClusteringDecision(
                matched_incident_id=None,
                matched_incident_code=None,
                matched_distance_m=None,
                compatibility_score=0.0,
                cluster_confirmed=False,
                policy_version=resolved_policy.policy_version,
                spatial_threshold_m=spatial_thresh_m,
                temporal_window_minutes=temporal_min,
                reason="Location unavailable; created standalone incident flagged for location assistance.",
            )

        since_utc = reported_at - timedelta(minutes=temporal_min)
        candidates = self._geo.find_nearby_candidate_incidents(
            conn,
            latitude=latitude,
            longitude=longitude,
            radius_m=spatial_thresh_m,
            since_utc=since_utc,
        )
        if not candidates:
            return ClusteringDecision(
                matched_incident_id=None,
                matched_incident_code=None,
                matched_distance_m=None,
                compatibility_score=0.0,
                cluster_confirmed=False,
                policy_version=resolved_policy.policy_version,
                spatial_threshold_m=spatial_thresh_m,
                temporal_window_minutes=temporal_min,
                reason="No active candidate incidents within adaptive spatial/temporal window; created standalone incident.",
            )

        best_candidate: NearbyIncidentCandidate | None = None
        best_score = -1.0

        for cand in candidates:
            dt_seconds = abs((reported_at - cand.last_reported_at).total_seconds())
            if dt_seconds > temporal_min * 60.0:
                continue

            cat_compat = compute_category_compatibility(primary_category, cand.hazard_type)
            if cat_compat <= 0.0:
                # Never merge unrelated distinct emergency categories merely due to physical proximity
                continue

            spatial_score = max(0.0, 1.0 - (cand.haversine_distance_m / max(spatial_thresh_m, 1.0)))
            temporal_score = max(0.0, 1.0 - (dt_seconds / max(temporal_min * 60.0, 1.0)))
            text_sim = compute_text_similarity(
                report_text, f"{cand.title} {cand.summary or ''}"
            )

            cand_hashes = cand.supporting_evidence.get("image_dhashes", []) if isinstance(cand.supporting_evidence, dict) else []
            visual_sims = [
                sim
                for h in (cand_hashes if isinstance(cand_hashes, list) else [])
                if (sim := compare_dhash_similarity(image_dhash, str(h))) is not None
            ]
            if visual_sims:
                best_visual = max(visual_sims)
                combined = (
                    0.35 * cat_compat
                    + 0.25 * spatial_score
                    + 0.15 * temporal_score
                    + 0.15 * text_sim
                    + 0.10 * best_visual
                )
            else:
                combined = (
                    0.40 * cat_compat
                    + 0.25 * spatial_score
                    + 0.15 * temporal_score
                    + 0.20 * text_sim
                )

            # Penalize merges if text signals clearly describe non-overlapping scenes (< 0.15 Jaccard on detailed texts)
            if _tokenize(report_text) and _tokenize(f"{cand.title} {cand.summary or ''}") and text_sim < 0.05 and cat_compat < 1.0:
                continue

            if combined >= min_compat and combined > best_score:
                best_score = combined
                best_candidate = cand

        if best_candidate is None:
            return ClusteringDecision(
                matched_incident_id=None,
                matched_incident_code=None,
                matched_distance_m=None,
                compatibility_score=0.0,
                cluster_confirmed=False,
                policy_version=resolved_policy.policy_version,
                spatial_threshold_m=spatial_thresh_m,
                temporal_window_minutes=temporal_min,
                reason="Nearby incidents failed category/semantic compatibility check; kept separate incident.",
            )

        new_count = best_candidate.report_count + 1
        return ClusteringDecision(
            matched_incident_id=best_candidate.id,
            matched_incident_code=best_candidate.incident_code,
            matched_distance_m=round(best_candidate.haversine_distance_m, 2),
            compatibility_score=round(best_score, 4),
            cluster_confirmed=new_count >= resolved_policy.min_cluster_size,
            policy_version=resolved_policy.policy_version,
            spatial_threshold_m=spatial_thresh_m,
            temporal_window_minutes=temporal_min,
            reason=(
                f"Matched existing incident {best_candidate.incident_code} at {best_candidate.haversine_distance_m:.1f}m "
                f"(compatibility={best_score:.2f}, cluster_size={new_count})."
            ),
        )

    def merge_incidents(
        self,
        conn: Connection,
        *,
        target_incident_id: UUID,
        source_incident_ids: list[UUID],
        actor_profile_id: UUID,
        reason: str,
    ) -> int:
        if target_incident_id in source_incident_ids:
            raise ValidationFailedError(
                "Target incident cannot also appear in source_incident_ids.",
                details=[ErrorDetail(field="source_incident_ids", message="Self-merge is invalid.")],
            )
        target_row = conn.execute(
            text("SELECT id, status::text AS status FROM public.incidents WHERE id = :id FOR UPDATE"),
            {"id": target_incident_id},
        ).mappings().first()
        if target_row is None:
            raise NotFoundError("Target incident not found.")

        moved_count = 0
        now = datetime.now(timezone.utc)
        for src_id in source_incident_ids:
            src_row = conn.execute(
                text("SELECT id, status::text AS status FROM public.incidents WHERE id = :id FOR UPDATE"),
                {"id": src_id},
            ).mappings().first()
            if src_row is None:
                raise NotFoundError(f"Source incident '{src_id}' not found.")
            if src_row["status"] == "duplicate_merged":
                continue

            active_links = conn.execute(
                text(
                    """
                    SELECT id, civilian_report_id, confidence_score, provenance_metadata
                    FROM public.incident_report_associations
                    WHERE incident_id = :src_id AND is_active = TRUE
                    """
                ),
                {"src_id": src_id},
            ).mappings().all()

            for link in active_links:
                conn.execute(
                    text(
                        """
                        UPDATE public.incident_report_associations
                        SET is_active = FALSE, unlinked_at = :now
                        WHERE id = :id
                        """
                    ),
                    {"id": link["id"], "now": now},
                )
                conn.execute(
                    text(
                        """
                        INSERT INTO public.incident_report_associations (
                            incident_id, civilian_report_id, merged_from_incident_id,
                            link_method, is_primary_report, is_active, confidence_score,
                            provenance_metadata, linked_by_profile_id, linked_at
                        )
                        VALUES (
                            :target_id, :report_id, :src_id,
                            'incident_merge', FALSE, TRUE, :conf,
                            CAST(:meta AS jsonb), :actor_id, :now
                        )
                        """
                    ),
                    {
                        "target_id": target_incident_id,
                        "report_id": link["civilian_report_id"],
                        "src_id": src_id,
                        "conf": link["confidence_score"],
                        "meta": '{"merge_reason": "' + reason.replace('"', "'") + '"}',
                        "actor_id": actor_profile_id,
                        "now": now,
                    },
                )
                moved_count += 1

            conn.execute(
                text(
                    """
                    UPDATE public.incidents
                    SET status = 'duplicate_merged', report_count = 0, version = version + 1
                    WHERE id = :src_id
                    """
                ),
                {"src_id": src_id},
            )

        total_reports = int(
            conn.execute(
                text(
                    """
                    SELECT COUNT(*) FROM public.incident_report_associations
                    WHERE incident_id = :id AND is_active = TRUE
                    """
                ),
                {"id": target_incident_id},
            ).scalar_one()
        )
        conn.execute(
            text(
                """
                UPDATE public.incidents
                SET report_count = :cnt, version = version + 1
                WHERE id = :id
                """
            ),
            {"id": target_incident_id, "cnt": total_reports},
        )
        return moved_count

    def split_incident(
        self,
        conn: Connection,
        *,
        source_incident_id: UUID,
        report_ids: list[UUID],
        actor_profile_id: UUID,
        reason: str,
        new_title: str | None = None,
        new_primary_category: str | None = None,
    ) -> UUID:
        src = conn.execute(
            text(
                """
                SELECT id, hazard_type::text AS hazard_type, severity_level::text AS severity_level,
                       primary_department_id, title, report_count,
                       ST_Y(centroid_location::geometry) AS lat,
                       ST_X(centroid_location::geometry) AS lon
                FROM public.incidents
                WHERE id = :id
                FOR UPDATE
                """
            ),
            {"id": source_incident_id},
        ).mappings().first()
        if src is None:
            raise NotFoundError("Source incident not found.")

        active_links = conn.execute(
            text(
                """
                SELECT id, civilian_report_id FROM public.incident_report_associations
                WHERE incident_id = :id AND is_active = TRUE
                """
            ),
            {"id": source_incident_id},
        ).mappings().all()
        active_report_set = {row["civilian_report_id"] for row in active_links}
        requested_set = set(report_ids)
        if not requested_set.issubset(active_report_set):
            raise ValidationFailedError("All split report_ids must be active reports of the source incident.")
        if len(requested_set) >= len(active_report_set):
            raise ConflictError("Cannot split all reports out of the source incident; keep at least one report.")

        first_report = conn.execute(
            text(
                """
                SELECT ST_AsText(location::geometry) AS loc_wkt
                FROM public.civilian_reports
                WHERE id = :id
                """
            ),
            {"id": report_ids[0]},
        ).mappings().first()

        time_bounds = conn.execute(
            text(
                """
                SELECT MIN(reported_at) AS min_at, MAX(reported_at) AS max_at
                FROM public.civilian_reports
                WHERE id = ANY(:ids)
                """
            ),
            {"ids": list(requested_set)},
        ).mappings().first()

        now = datetime.now(timezone.utc)
        first_at = (time_bounds["min_at"] if time_bounds and time_bounds["min_at"] else now)
        last_at = (time_bounds["max_at"] if time_bounds and time_bounds["max_at"] else first_at)
        if last_at < first_at:
            last_at = first_at

        new_code = f"INC-SPL-{now.strftime('%Y%m%d%H%M%S')}-{str(report_ids[0])[:6].upper()}"
        resolved_hazard = new_primary_category or src["hazard_type"]
        resolved_title = new_title or f"Split {resolved_hazard.replace('_', ' ').title()} Incident"

        new_inc_id = conn.execute(
            text(
                """
                INSERT INTO public.incidents (
                    incident_code, primary_department_id, title, summary,
                    hazard_type, severity_level, status,
                    initial_location, centroid_location, report_count,
                    first_reported_at, last_reported_at, requires_verification
                )
                VALUES (
                    :code, :dept_id, :title, :summary,
                    CAST(:hazard AS public.hazard_type),
                    CAST(:severity AS public.severity_level),
                    'reported',
                    CASE WHEN CAST(:loc_wkt AS text) IS NULL THEN NULL ELSE ST_GeogFromText('SRID=4326;' || CAST(:loc_wkt AS text)) END,
                    CASE WHEN CAST(:loc_wkt AS text) IS NULL THEN NULL ELSE ST_GeogFromText('SRID=4326;' || CAST(:loc_wkt AS text)) END,
                    :cnt,
                    :first_at, :last_at, TRUE
                )
                RETURNING id
                """
            ),
            {
                "code": new_code,
                "dept_id": src["primary_department_id"],
                "title": resolved_title,
                "summary": f"Split from incident {source_incident_id}: {reason}",
                "hazard": resolved_hazard,
                "severity": src["severity_level"],
                "loc_wkt": first_report["loc_wkt"] if first_report else None,
                "cnt": len(requested_set),
                "first_at": first_at,
                "last_at": last_at,
            },
        ).scalar_one()

        for idx, rid in enumerate(report_ids):
            conn.execute(
                text(
                    """
                    UPDATE public.incident_report_associations
                    SET is_active = FALSE, unlinked_at = :now
                    WHERE incident_id = :src_id AND civilian_report_id = :rid AND is_active = TRUE
                    """
                ),
                {"src_id": source_incident_id, "rid": rid, "now": now},
            )
            conn.execute(
                text(
                    """
                    INSERT INTO public.incident_report_associations (
                        incident_id, civilian_report_id, merged_from_incident_id,
                        link_method, is_primary_report, is_active, linked_by_profile_id, linked_at
                    )
                    VALUES (
                        :new_inc_id, :rid, :src_id,
                        'manual', :is_primary, TRUE, :actor_id, :now
                    )
                    """
                ),
                {
                    "new_inc_id": new_inc_id,
                    "rid": rid,
                    "src_id": source_incident_id,
                    "is_primary": idx == 0,
                    "actor_id": actor_profile_id,
                    "now": now,
                },
            )

        remaining_count = len(active_report_set) - len(requested_set)
        conn.execute(
            text(
                """
                UPDATE public.incidents
                SET report_count = :cnt, version = version + 1
                WHERE id = :src_id
                """
            ),
            {"cnt": remaining_count, "src_id": source_incident_id},
        )
        return new_inc_id
