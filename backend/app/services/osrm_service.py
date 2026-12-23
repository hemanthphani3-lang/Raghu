"""OSRM route & travel-cost matrix integration with caching and explicit Haversine fallback."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from app.core.config import Settings
from app.services.geospatial_service import haversine_distance_km, validate_coordinates

logger = logging.getLogger("pravah.osrm")

_AVERAGE_URBAN_FALLBACK_KMH = 35.0
_ROAD_TORTUOSITY_FACTOR = 1.35
_MIN_FALLBACK_DURATION_SECONDS = 60
_CACHE_TTL_MINUTES = 30


@dataclass(frozen=True)
class TravelCostResult:
    incident_id: UUID
    incident_code: str | None
    resource_id: UUID
    resource_code: str | None
    origin_lat: float | None
    origin_lon: float | None
    dest_lat: float | None
    dest_lon: float | None
    travel_source: str  # 'osrm_live' | 'fallback_haversine_estimate'
    provider_name: str
    osrm_profile: str
    travel_distance_m: float | None
    travel_duration_s: int | None
    is_feasible: bool
    infeasibility_reason: str | None
    route_geometry: dict[str, Any] | None
    estimated_at: datetime


class OSRMRoutingService:
    """Computes driving travel-time matrices via OSRM with transparent fallback when offline."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @property
    def is_osrm_configured(self) -> bool:
        return bool(self._settings.osrm_base_url)

    def _compute_fallback(
        self,
        *,
        incident_id: UUID,
        incident_code: str | None,
        resource_id: UUID,
        resource_code: str | None,
        origin_lat: float | None,
        origin_lon: float | None,
        dest_lat: float | None,
        dest_lon: float | None,
        max_travel_seconds: int,
        reason: str | None = None,
    ) -> TravelCostResult:
        now = datetime.now(timezone.utc)
        if origin_lat is None or origin_lon is None or dest_lat is None or dest_lon is None:
            return TravelCostResult(
                incident_id=incident_id,
                incident_code=incident_code,
                resource_id=resource_id,
                resource_code=resource_code,
                origin_lat=origin_lat,
                origin_lon=origin_lon,
                dest_lat=dest_lat,
                dest_lon=dest_lon,
                travel_source="fallback_haversine_estimate",
                provider_name="haversine_urban_fallback",
                osrm_profile=self._settings.osrm_profile,
                travel_distance_m=None,
                travel_duration_s=None,
                is_feasible=False,
                infeasibility_reason=reason or "Incident or resource GPS coordinate is missing.",
                route_geometry=None,
                estimated_at=now,
            )

        try:
            validate_coordinates(origin_lat, origin_lon)
            validate_coordinates(dest_lat, dest_lon)
        except ValueError as exc:
            return TravelCostResult(
                incident_id=incident_id,
                incident_code=incident_code,
                resource_id=resource_id,
                resource_code=resource_code,
                origin_lat=origin_lat,
                origin_lon=origin_lon,
                dest_lat=dest_lat,
                dest_lon=dest_lon,
                travel_source="fallback_haversine_estimate",
                provider_name="haversine_urban_fallback",
                osrm_profile=self._settings.osrm_profile,
                travel_distance_m=None,
                travel_duration_s=None,
                is_feasible=False,
                infeasibility_reason=str(exc),
                route_geometry=None,
                estimated_at=now,
            )

        straight_km = haversine_distance_km(origin_lat, origin_lon, dest_lat, dest_lon)
        road_est_km = straight_km * _ROAD_TORTUOSITY_FACTOR
        distance_m = round(road_est_km * 1000.0, 1)
        # Never assign 0s mobilization/travel cost to an operational or unknown route
        duration_s = max(
            _MIN_FALLBACK_DURATION_SECONDS,
            int(round((road_est_km / _AVERAGE_URBAN_FALLBACK_KMH) * 3600.0)),
        )
        feasible = duration_s <= max_travel_seconds
        infeas_reason = (
            None
            if feasible
            else (
                f"Estimated fallback travel duration ({duration_s}s) exceeds configured "
                f"limit ({max_travel_seconds}s)."
            )
        )
        if reason and feasible:
            infeas_reason = None
        return TravelCostResult(
            incident_id=incident_id,
            incident_code=incident_code,
            resource_id=resource_id,
            resource_code=resource_code,
            origin_lat=origin_lat,
            origin_lon=origin_lon,
            dest_lat=dest_lat,
            dest_lon=dest_lon,
            travel_source="fallback_haversine_estimate",
            provider_name="haversine_urban_fallback",
            osrm_profile=self._settings.osrm_profile,
            travel_distance_m=distance_m,
            travel_duration_s=duration_s,
            is_feasible=feasible,
            infeasibility_reason=infeas_reason,
            route_geometry=None,
            estimated_at=now,
        )

    def _query_osrm_table_batch(
        self,
        *,
        origins: list[tuple[float, float]],
        destinations: list[tuple[float, float]],
    ) -> tuple[list[list[float | None]] | None, list[list[float | None]] | None, str | None]:
        """Call real OSRM /table/v1/{profile} API for origins (resources) -> destinations (incidents)."""
        base_url = self._settings.osrm_base_url
        if not base_url:
            return None, None, "OSRM_BASE_URL is disabled or empty."
        if not origins or not destinations:
            return [], [], None

        all_coords = origins + destinations
        coord_str = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in all_coords)
        src_indices = ";".join(str(idx) for idx in range(len(origins)))
        dst_offset = len(origins)
        dst_indices = ";".join(str(dst_offset + idx) for idx in range(len(destinations)))
        url = f"{base_url}/table/v1/{self._settings.osrm_profile}/{coord_str}"
        params = {
            "annotations": "duration,distance",
            "sources": src_indices,
            "destinations": dst_indices,
        }

        try:
            with httpx.Client(timeout=self._settings.osrm_timeout_seconds) as client:
                resp = client.get(url, params=params)
                if resp.status_code == 429:
                    return None, None, "OSRM rate-limited (HTTP 429); using fallback travel matrix."
                resp.raise_for_status()
                body = resp.json()
        except httpx.TimeoutException:
            return None, None, "OSRM request timed out; using labeled Haversine road estimate."
        except Exception as exc:
            logger.warning("OSRM table lookup failed cleanly: %s", exc)
            return None, None, f"OSRM unreachable ({type(exc).__name__}); using labeled fallback."

        if body.get("code") != "Ok":
            return None, None, f"OSRM returned status '{body.get('code', 'unknown')}'."

        return body.get("durations"), body.get("distances"), None

    def compute_travel_matrix(
        self,
        *,
        incidents: list[dict[str, Any]],
        resources: list[dict[str, Any]],
        conn: Connection | None = None,
        force_refresh: bool = False,
        persist_cache: bool = True,
    ) -> tuple[dict[tuple[UUID, UUID], TravelCostResult], bool, list[str]]:
        """
        Compute travel-cost matrix t_ij (seconds) and feasibility F_ij for resource j -> incident i.
        Reuses valid cached DB entries unless force_refresh=True or coordinates changed.
        """
        warnings: list[str] = []
        results: dict[tuple[UUID, UUID], TravelCostResult] = {}
        now = datetime.now(timezone.utc)
        fresh_cutoff = now - timedelta(minutes=_CACHE_TTL_MINUTES)

        cached_lookup: dict[tuple[UUID, UUID], TravelCostResult] = {}
        if conn is not None and not force_refresh and incidents and resources:
            inc_ids = [inc["id"] for inc in incidents]
            res_ids = [res["id"] for res in resources]
            inc_code_map = {inc["id"]: inc.get("incident_code") for inc in incidents}
            res_code_map = {res["id"]: res.get("resource_code") for res in resources}
            rows = conn.execute(
                text(
                    """
                    SELECT incident_id, resource_id, origin_lat, origin_lon,
                           dest_lat, dest_lon, travel_source, provider_name,
                           osrm_profile, travel_distance_m, travel_duration_s,
                           is_feasible, infeasibility_reason, route_geometry,
                           is_stale, estimated_at
                    FROM public.route_travel_estimates
                    WHERE incident_id = ANY(:inc_ids)
                      AND resource_id = ANY(:res_ids)
                      AND is_stale = FALSE
                      AND estimated_at >= :cutoff
                    """
                ),
                {"inc_ids": inc_ids, "res_ids": res_ids, "cutoff": fresh_cutoff},
            ).mappings().all()
            for r in rows:
                cached_lookup[(r["incident_id"], r["resource_id"])] = TravelCostResult(
                    incident_id=r["incident_id"],
                    incident_code=inc_code_map.get(r["incident_id"]),
                    resource_id=r["resource_id"],
                    resource_code=res_code_map.get(r["resource_id"]),
                    origin_lat=r["origin_lat"],
                    origin_lon=r["origin_lon"],
                    dest_lat=r["dest_lat"],
                    dest_lon=r["dest_lon"],
                    travel_source=r["travel_source"],
                    provider_name=r["provider_name"],
                    osrm_profile=r["osrm_profile"],
                    travel_distance_m=r["travel_distance_m"],
                    travel_duration_s=r["travel_duration_s"],
                    is_feasible=bool(r["is_feasible"]),
                    infeasibility_reason=r["infeasibility_reason"],
                    route_geometry=r["route_geometry"],
                    estimated_at=r["estimated_at"],
                )

        # Partition valid coord incidents & resources that still need matrix queries
        valid_incidents: list[dict[str, Any]] = []
        valid_resources: list[dict[str, Any]] = []
        for inc in incidents:
            lat, lon = inc.get("latitude"), inc.get("longitude")
            if lat is not None and lon is not None:
                valid_incidents.append(inc)
        for res in resources:
            lat, lon = res.get("latitude"), res.get("longitude")
            if lat is not None and lon is not None:
                valid_resources.append(res)

        need_query_pairs = False
        for inc in valid_incidents:
            for res in valid_resources:
                c = cached_lookup.get((inc["id"], res["id"]))
                if c is None:
                    need_query_pairs = True
                    break
                # Check coordinate match against cache (~11m tolerance)
                if (
                    abs((c.origin_lat or 0) - float(res["latitude"])) > 1e-4
                    or abs((c.origin_lon or 0) - float(res["longitude"])) > 1e-4
                    or abs((c.dest_lat or 0) - float(inc["latitude"])) > 1e-4
                    or abs((c.dest_lon or 0) - float(inc["longitude"])) > 1e-4
                ):
                    need_query_pairs = True
                    break
                # Prefer upgrading cached fallback when OSRM is configured & force_refresh wasn't passed? Keep cached fallback only if OSRM isn't forced or short TTL
                results[(inc["id"], res["id"])] = c
            if need_query_pairs:
                break

        osrm_reachable = False
        if need_query_pairs and valid_incidents and valid_resources:
            origins = [(float(r["latitude"]), float(r["longitude"])) for r in valid_resources]
            destinations = [(float(i["latitude"]), float(i["longitude"])) for i in valid_incidents]

            # Keep coordinate pair count safe for public OSRM table query (slice <= 40 x 40 per call)
            if len(origins) <= 40 and len(destinations) <= 40:
                durations, distances, err = self._query_osrm_table_batch(
                    origins=origins, destinations=destinations
                )
            else:
                durations, distances, err = None, None, "Coordinate matrix batch exceeded OSRM limit; computing fallback."

            if err:
                warnings.append(err)
            elif durations is not None and distances is not None:
                osrm_reachable = True
                for r_idx, res in enumerate(valid_resources):
                    res_constraints = res.get("travel_constraints") or {}
                    max_sec = int(
                        res_constraints.get("max_travel_seconds")
                        or self._settings.osrm_max_travel_seconds
                    )
                    for i_idx, inc in enumerate(valid_incidents):
                        pair_key = (inc["id"], res["id"])
                        dur_raw = durations[r_idx][i_idx] if r_idx < len(durations) and i_idx < len(durations[r_idx]) else None
                        dist_raw = distances[r_idx][i_idx] if r_idx < len(distances) and i_idx < len(distances[r_idx]) else None

                        if dur_raw is None or dist_raw is None:
                            results[pair_key] = TravelCostResult(
                                incident_id=inc["id"],
                                incident_code=inc.get("incident_code"),
                                resource_id=res["id"],
                                resource_code=res.get("resource_code"),
                                origin_lat=float(res["latitude"]),
                                origin_lon=float(res["longitude"]),
                                dest_lat=float(inc["latitude"]),
                                dest_lon=float(inc["longitude"]),
                                travel_source="osrm_live",
                                provider_name="osrm",
                                osrm_profile=self._settings.osrm_profile,
                                travel_distance_m=None,
                                travel_duration_s=None,
                                is_feasible=False,
                                infeasibility_reason="No drivable road path returned by OSRM.",
                                route_geometry=None,
                                estimated_at=now,
                            )
                        else:
                            # Never assign zero travel seconds even if road points snap identically
                            dur_s = max(60, int(round(float(dur_raw))))
                            dist_m = round(float(dist_raw), 1)
                            feasible = dur_s <= max_sec
                            results[pair_key] = TravelCostResult(
                                incident_id=inc["id"],
                                incident_code=inc.get("incident_code"),
                                resource_id=res["id"],
                                resource_code=res.get("resource_code"),
                                origin_lat=float(res["latitude"]),
                                origin_lon=float(res["longitude"]),
                                dest_lat=float(inc["latitude"]),
                                dest_lon=float(inc["longitude"]),
                                travel_source="osrm_live",
                                provider_name="osrm",
                                osrm_profile=self._settings.osrm_profile,
                                travel_distance_m=dist_m,
                                travel_duration_s=dur_s,
                                is_feasible=feasible,
                                infeasibility_reason=(
                                    None
                                    if feasible
                                    else f"OSRM travel duration ({dur_s}s) exceeds limit ({max_sec}s)."
                                ),
                                route_geometry=None,
                                estimated_at=now,
                            )

        # Fill any missing or coordinate-less pairs explicitly using fallback (never 0 cost, clearly flagged)
        for inc in incidents:
            for res in resources:
                pair_key = (inc["id"], res["id"])
                if pair_key in results:
                    if results[pair_key].travel_source == "osrm_live":
                        osrm_reachable = True
                    continue
                res_constraints = res.get("travel_constraints") or {}
                max_sec = int(
                    res_constraints.get("max_travel_seconds")
                    or self._settings.osrm_max_travel_seconds
                )
                results[pair_key] = self._compute_fallback(
                    incident_id=inc["id"],
                    incident_code=inc.get("incident_code"),
                    resource_id=res["id"],
                    resource_code=res.get("resource_code"),
                    origin_lat=res.get("latitude"),
                    origin_lon=res.get("longitude"),
                    dest_lat=inc.get("latitude"),
                    dest_lon=inc.get("longitude"),
                    max_travel_seconds=max_sec,
                )

        # Persist cache rows where both coordinates exist (skip virtual sandbox incidents not in DB)
        if persist_cache and conn is not None:
            for res_item in results.values():
                if (
                    res_item.origin_lat is None
                    or res_item.origin_lon is None
                    or res_item.dest_lat is None
                    or res_item.dest_lon is None
                ):
                    continue
                exists_inc = any(i["id"] == res_item.incident_id and not i.get("is_virtual_sandbox") for i in incidents)
                if not exists_inc:
                    continue
                conn.execute(
                    text(
                        """
                        INSERT INTO public.route_travel_estimates (
                            incident_id, resource_id, origin_lat, origin_lon,
                            dest_lat, dest_lon, travel_source, provider_name,
                            osrm_profile, travel_distance_m, travel_duration_s,
                            is_feasible, infeasibility_reason, is_stale, estimated_at
                        )
                        VALUES (
                            :incident_id, :resource_id, :olat, :olon,
                            :dlat, :dlon, :src, :prov,
                            :prof, :dist_m, :dur_s,
                            :feas, :reason, FALSE, :est_at
                        )
                        ON CONFLICT (incident_id, resource_id) DO UPDATE
                        SET origin_lat = EXCLUDED.origin_lat,
                            origin_lon = EXCLUDED.origin_lon,
                            dest_lat = EXCLUDED.dest_lat,
                            dest_lon = EXCLUDED.dest_lon,
                            travel_source = EXCLUDED.travel_source,
                            provider_name = EXCLUDED.provider_name,
                            travel_distance_m = EXCLUDED.travel_distance_m,
                            travel_duration_s = EXCLUDED.travel_duration_s,
                            is_feasible = EXCLUDED.is_feasible,
                            infeasibility_reason = EXCLUDED.infeasibility_reason,
                            is_stale = FALSE,
                            estimated_at = EXCLUDED.estimated_at
                        """
                    ),
                    {
                        "incident_id": res_item.incident_id,
                        "resource_id": res_item.resource_id,
                        "olat": res_item.origin_lat,
                        "olon": res_item.origin_lon,
                        "dlat": res_item.dest_lat,
                        "dlon": res_item.dest_lon,
                        "src": res_item.travel_source,
                        "prov": res_item.provider_name,
                        "prof": res_item.osrm_profile,
                        "dist_m": res_item.travel_distance_m,
                        "dur_s": res_item.travel_duration_s,
                        "feas": res_item.is_feasible,
                        "reason": res_item.infeasibility_reason,
                        "est_at": res_item.estimated_at,
                    },
                )

        return results, osrm_reachable, warnings

    def get_route_geometry(
        self,
        *,
        origin_lat: float,
        origin_lon: float,
        dest_lat: float,
        dest_lon: float,
    ) -> dict[str, Any]:
        """Fetch real OSRM road route GeoJSON LineString or return explicitly labeled fallback estimate."""
        try:
            validate_coordinates(origin_lat, origin_lon)
            validate_coordinates(dest_lat, dest_lon)
        except ValueError as exc:
            return {
                "route_source": "fallback_haversine_estimate",
                "travel_distance_m": None,
                "travel_duration_s": None,
                "route_geometry": None,
                "is_feasible": False,
                "infeasibility_reason": str(exc),
            }

        base_url = self._settings.osrm_base_url
        if base_url:
            url = (
                f"{base_url}/route/v1/{self._settings.osrm_profile}/"
                f"{origin_lon:.6f},{origin_lat:.6f};{dest_lon:.6f},{dest_lat:.6f}"
            )
            try:
                with httpx.Client(timeout=self._settings.osrm_timeout_seconds) as client:
                    resp = client.get(
                        url,
                        params={
                            "overview": "full",
                            "geometries": "geojson",
                            "steps": "false",
                        },
                    )
                    if resp.status_code == 200:
                        body = resp.json()
                        routes = body.get("routes") or []
                        if body.get("code") == "Ok" and routes:
                            top = routes[0]
                            geom = top.get("geometry")
                            dist_m = round(float(top.get("distance", 0.0)), 1)
                            dur_s = max(
                                _MIN_FALLBACK_DURATION_SECONDS,
                                int(round(float(top.get("duration", 0.0)))),
                            )
                            return {
                                "route_source": "osrm_live",
                                "travel_distance_m": dist_m,
                                "travel_duration_s": dur_s,
                                "route_geometry": geom,
                                "is_feasible": dur_s <= self._settings.osrm_max_travel_seconds,
                                "infeasibility_reason": None,
                            }
            except Exception as exc:
                logger.warning("OSRM route geometry lookup failed cleanly: %s", exc)

        fb = self._compute_fallback(
            incident_id=UUID(int=0),
            incident_code=None,
            resource_id=UUID(int=0),
            resource_code=None,
            origin_lat=origin_lat,
            origin_lon=origin_lon,
            dest_lat=dest_lat,
            dest_lon=dest_lon,
            max_travel_seconds=self._settings.osrm_max_travel_seconds,
        )
        return {
            "route_source": "fallback_haversine_estimate",
            "travel_distance_m": fb.travel_distance_m,
            "travel_duration_s": fb.travel_duration_s,
            "route_geometry": {
                "type": "LineString",
                "coordinates": [
                    [origin_lon, origin_lat],
                    [dest_lon, dest_lat],
                ],
            },
            "is_feasible": fb.is_feasible,
            "infeasibility_reason": fb.infeasibility_reason,
        }

