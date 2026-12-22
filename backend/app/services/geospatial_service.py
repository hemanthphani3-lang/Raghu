"""Geospatial intelligence engine using Haversine, Shapely, GeoPandas, and PostGIS."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

import geopandas as gpd
from shapely.geometry import Point, shape
from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.exceptions import ValidationFailedError
from app.schemas.common import ErrorDetail, GeoPoint
from app.schemas.phase2 import GeospatialValidationResult

EARTH_RADIUS_KM = 6371.0

DEFAULT_VIZAG_BOUNDARY_NAME = "Visakhapatnam Greater Metropolitan Approximate Prototype Boundary"
DEFAULT_VIZAG_BOUNDARY_GEOJSON: dict[str, Any] = {
    "type": "Polygon",
    "coordinates": [
        [
            [83.1100, 17.5900],
            [83.2400, 17.5850],
            [83.3550, 17.6450],
            [83.4150, 17.7550],
            [83.4700, 17.8950],
            [83.4400, 17.9350],
            [83.2600, 17.9100],
            [83.1500, 17.8550],
            [83.1050, 17.7450],
            [83.1100, 17.5900],
        ]
    ],
}


def validate_coordinates(latitude: float, longitude: float) -> None:
    """Validate finite WGS84 latitude/longitude bounds."""
    if not (math.isfinite(latitude) and -90.0 <= latitude <= 90.0):
        raise ValidationFailedError(
            "Invalid latitude coordinate.",
            details=[ErrorDetail(field="latitude", message="Latitude must be within [-90, 90].")],
        )
    if not (math.isfinite(longitude) and -180.0 <= longitude <= 180.0):
        raise ValidationFailedError(
            "Invalid longitude coordinate.",
            details=[ErrorDetail(field="longitude", message="Longitude must be within [-180, 180].")],
        )


def haversine_distance_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """Compute great-circle distance in kilometers using Earth radius R = 6371.0 km.

    Used strictly for geographical proximity screening (not road travel distance).
    """
    validate_coordinates(lat1, lon1)
    validate_coordinates(lat2, lon2)
    if lat1 == lat2 and lon1 == lon2:
        return 0.0

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    sin_half_phi = math.sin(d_phi / 2.0)
    sin_half_lambda = math.sin(d_lambda / 2.0)
    a = (sin_half_phi * sin_half_phi) + (
        math.cos(phi1) * math.cos(phi2) * sin_half_lambda * sin_half_lambda
    )
    clamped_a = min(1.0, max(0.0, a))
    c = 2.0 * math.asin(math.sqrt(clamped_a))
    return EARTH_RADIUS_KM * c


def haversine_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    return haversine_distance_km(lat1, lon1, lat2, lon2) * 1000.0


@dataclass(frozen=True)
class BoundaryPolicy:
    policy_version: str
    min_cluster_size: int
    boundary_name: str
    is_approximate_boundary: bool
    boundary_geojson: dict[str, Any]
    category_tolerances: dict[str, Any]


@dataclass(frozen=True)
class NearbyIncidentCandidate:
    id: UUID
    incident_code: str
    title: str
    summary: str | None
    hazard_type: str
    secondary_categories: list[str]
    status: str
    primary_department_id: UUID | None
    latitude: float
    longitude: float
    postgis_distance_m: float
    haversine_distance_m: float
    first_reported_at: datetime
    last_reported_at: datetime
    report_count: int
    location_uncertain: bool
    location_uncertainty_m: float | None
    supporting_evidence: dict[str, Any]


class GeospatialService:
    """Geospatial coordinate validation, boundary checking, and PostGIS proximity search."""

    def load_active_policy(self, conn: Connection | None) -> BoundaryPolicy:
        if conn is not None:
            row = conn.execute(
                text(
                    """
                    SELECT policy_version, min_cluster_size, boundary_name,
                           is_approximate_boundary, boundary_geojson, category_tolerances
                    FROM public.intelligence_policies
                    WHERE is_active = TRUE
                    LIMIT 1
                    """
                )
            ).mappings().first()
            if row is not None:
                geojson = row["boundary_geojson"]
                if isinstance(geojson, str):
                    geojson = json.loads(geojson)
                tolerances = row["category_tolerances"] or {}
                if isinstance(tolerances, str):
                    tolerances = json.loads(tolerances)
                return BoundaryPolicy(
                    policy_version=str(row["policy_version"]),
                    min_cluster_size=int(row["min_cluster_size"]),
                    boundary_name=str(row["boundary_name"]),
                    is_approximate_boundary=bool(row["is_approximate_boundary"]),
                    boundary_geojson=geojson,
                    category_tolerances=tolerances,
                )

        return BoundaryPolicy(
            policy_version="phase2-visakhapatnam-v1",
            min_cluster_size=2,
            boundary_name=DEFAULT_VIZAG_BOUNDARY_NAME,
            is_approximate_boundary=True,
            boundary_geojson=DEFAULT_VIZAG_BOUNDARY_GEOJSON,
            category_tolerances={},
        )

    def assess_point_against_boundary(
        self,
        *,
        location: GeoPoint | None,
        location_accuracy_m: float | None,
        location_source: str | None,
        is_last_known_location: bool,
        location_unavailable: bool,
        requires_location_assistance: bool,
        policy: BoundaryPolicy | None = None,
    ) -> GeospatialValidationResult:
        resolved_policy = policy or self.load_active_policy(None)

        if location is None or location_unavailable:
            return GeospatialValidationResult(
                has_coordinates=False,
                location=None,
                location_accuracy_m=location_accuracy_m,
                location_source=location_source or "unavailable",
                is_last_known_location=is_last_known_location,
                location_unavailable=True,
                requires_location_assistance=True,
                location_uncertain=True,
                location_uncertainty_m=location_accuracy_m,
                outside_city_boundary=False,
                city_boundary_status="location_unavailable",
                boundary_name=resolved_policy.boundary_name,
                is_approximate_boundary=resolved_policy.is_approximate_boundary,
            )

        validate_coordinates(location.latitude, location.longitude)
        polygon = shape(resolved_policy.boundary_geojson)
        point = Point(location.longitude, location.latitude)
        # Validate via GeoPandas GeoSeries in EPSG:4326 so geometry ops remain consistent
        point_series = gpd.GeoSeries([point], crs="EPSG:4326")
        poly_series = gpd.GeoSeries([polygon], crs="EPSG:4326")
        inside = bool(point_series.iloc[0].within(poly_series.iloc[0]) or point_series.iloc[0].touches(poly_series.iloc[0]))

        high_accuracy_uncertainty = location_accuracy_m is not None and location_accuracy_m > 250.0
        location_uncertain = bool(is_last_known_location or high_accuracy_uncertainty or requires_location_assistance)

        return GeospatialValidationResult(
            has_coordinates=True,
            location=location,
            location_accuracy_m=location_accuracy_m,
            location_source=location_source or "gps",
            is_last_known_location=is_last_known_location,
            location_unavailable=False,
            requires_location_assistance=requires_location_assistance,
            location_uncertain=location_uncertain,
            location_uncertainty_m=location_accuracy_m,
            outside_city_boundary=not inside,
            city_boundary_status=(
                "inside_approximate_boundary" if inside else "outside_approximate_boundary"
            ),
            boundary_name=resolved_policy.boundary_name,
            is_approximate_boundary=resolved_policy.is_approximate_boundary,
        )

    def find_nearby_candidate_incidents(
        self,
        conn: Connection,
        *,
        latitude: float,
        longitude: float,
        radius_m: float,
        since_utc: datetime,
    ) -> list[NearbyIncidentCandidate]:
        validate_coordinates(latitude, longitude)
        rows = conn.execute(
            text(
                """
                SELECT
                    i.id,
                    i.incident_code,
                    i.title,
                    i.summary,
                    i.hazard_type::text AS hazard_type,
                    i.secondary_categories,
                    i.status::text AS status,
                    i.primary_department_id,
                    ST_Y(i.centroid_location::geometry) AS lat,
                    ST_X(i.centroid_location::geometry) AS lon,
                    ST_Distance(
                        i.centroid_location,
                        ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
                    ) AS postgis_distance_m,
                    i.first_reported_at,
                    i.last_reported_at,
                    i.report_count,
                    i.location_uncertain,
                    i.location_uncertainty_m,
                    i.supporting_evidence
                FROM public.incidents i
                WHERE i.centroid_location IS NOT NULL
                  AND i.status NOT IN ('resolved', 'closed', 'duplicate_merged')
                  AND i.last_reported_at >= :since_utc
                  AND ST_DWithin(
                        i.centroid_location,
                        ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                        :radius_m
                  )
                ORDER BY postgis_distance_m ASC, i.last_reported_at DESC
                LIMIT 25
                """
            ),
            {
                "lat": latitude,
                "lon": longitude,
                "radius_m": float(radius_m),
                "since_utc": since_utc,
            },
        ).mappings().all()

        candidates: list[NearbyIncidentCandidate] = []
        for row in rows:
            cand_lat = float(row["lat"])
            cand_lon = float(row["lon"])
            secondary = row["secondary_categories"] or []
            if isinstance(secondary, str):
                secondary = json.loads(secondary)
            evidence = row["supporting_evidence"] or {}
            if isinstance(evidence, str):
                evidence = json.loads(evidence)
            candidates.append(
                NearbyIncidentCandidate(
                    id=row["id"],
                    incident_code=str(row["incident_code"]),
                    title=str(row["title"]),
                    summary=row["summary"],
                    hazard_type=str(row["hazard_type"]),
                    secondary_categories=[str(c) for c in secondary],
                    status=str(row["status"]),
                    primary_department_id=row["primary_department_id"],
                    latitude=cand_lat,
                    longitude=cand_lon,
                    postgis_distance_m=float(row["postgis_distance_m"]),
                    haversine_distance_m=haversine_distance_m(latitude, longitude, cand_lat, lon2=cand_lon),
                    first_reported_at=row["first_reported_at"],
                    last_reported_at=row["last_reported_at"],
                    report_count=int(row["report_count"]),
                    location_uncertain=bool(row["location_uncertain"]),
                    location_uncertainty_m=(
                        float(row["location_uncertainty_m"])
                        if row["location_uncertainty_m"] is not None
                        else None
                    ),
                    supporting_evidence=evidence if isinstance(evidence, dict) else {},
                )
            )
        return candidates
