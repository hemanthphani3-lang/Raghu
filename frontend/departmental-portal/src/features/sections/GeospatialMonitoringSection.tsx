import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { Compass, Filter, Layers, Maximize2, MapPin, Navigation, RefreshCw, Truck } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/features/auth/AuthContext";
import type {
  HazardType,
  MapIncidentMarker,
  MapResourceMarker,
  TeamLocationSnapshotResponse,
} from "@shared/contracts/pravah-contracts";
import { formatUtcTimestamp, normalizeApiError } from "@shared/utils/error-parser";

const HAZARD_FILTERS: Array<{ value: "" | HazardType; label: string }> = [
  { value: "", label: "All Hazards" },
  { value: "fire", label: "Fire" },
  { value: "laboratory_industrial_fire", label: "Industrial Fire" },
  { value: "traffic_accident", label: "Road Accident" },
  { value: "transport_emergency", label: "Transport Emergency" },
  { value: "medical_emergency", label: "Medical" },
  { value: "power_outage", label: "APEPDCL / Power" },
  { value: "flood", label: "Flood" },
  { value: "marine_coastal", label: "Coastal / Marine" },
  { value: "other", label: "Unidentified / Other" },
];

type SelectedFeature =
  | { kind: "incident"; data: MapIncidentMarker }
  | { kind: "resource"; data: MapResourceMarker }
  | { kind: "team"; data: TeamLocationSnapshotResponse };

function markerColorForSeverity(severity: string, urgency?: number | null): string {
  if ((urgency ?? 0) >= 75 || severity === "critical" || severity === "extreme") {
    return "#dc2626";
  }
  if ((urgency ?? 0) >= 50 || severity === "high") {
    return "#ea580c";
  }
  if ((urgency ?? 0) >= 25 || severity === "moderate") {
    return "#d97706";
  }
  return "#2563eb";
}

function markerColorForResourceStatus(status: string): string {
  if (status === "deployed") return "#7c3aed";
  if (status === "reserved") return "#f59e0b";
  if (status === "available") return "#059669";
  return "#64748b";
}

function escapeHtml(raw: string): string {
  return raw
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

export function GeospatialMonitoringSection() {
  const { authContext, api } = useAuth();
  const queryClient = useQueryClient();

  const [hazardFilter, setHazardFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [showRoutes, setShowRoutes] = useState(true);
  const [selected, setSelected] = useState<SelectedFeature | null>(null);
  const [corrLat, setCorrLat] = useState("");
  const [corrLon, setCorrLon] = useState("");
  const [corrReason, setCorrReason] = useState("Departmental GIS map pin adjustment");
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [fallbackMode, setFallbackMode] = useState<string | null>(null);
  const [fallbackZoom, setFallbackZoom] = useState(1);

  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const styleReadyRef = useRef(false);
  const markersRef = useRef<maplibregl.Marker[]>([]);
  const didInitialFitRef = useRef(false);

  const layersQuery = useQuery({
    queryKey: [
      "dept-map-layers",
      authContext?.department_id,
      hazardFilter,
      severityFilter,
      statusFilter,
    ],
    queryFn: () =>
      api.getDepartmentalMapLayers({
        hazard_type: hazardFilter || undefined,
        severity: severityFilter || undefined,
        status_filter: statusFilter || undefined,
      }),
    refetchInterval: 10000,
  });

  const layers = layersQuery.data;

  const selectedIncident = useMemo(
    () => (selected?.kind === "incident" ? selected.data : layers?.incidents[0] ?? null),
    [selected, layers?.incidents],
  );

  useEffect(() => {
    if (selectedIncident) {
      setCorrLat(String(selectedIncident.location.latitude.toFixed(6)));
      setCorrLon(String(selectedIncident.location.longitude.toFixed(6)));
    }
  }, [selectedIncident?.incident_id]);

  const fitMapToAllFeatures = useCallback(() => {
    const map = mapRef.current;
    if (!map || !layers) return;
    const coords: Array<[number, number]> = [
      ...layers.incidents.map((i) => [i.location.longitude, i.location.latitude] as [number, number]),
      ...layers.resources.map((r) => [r.location.longitude, r.location.latitude] as [number, number]),
      ...layers.rescue_teams.map((t) => [t.location.longitude, t.location.latitude] as [number, number]),
    ];
    if (coords.length === 0) {
      map.flyTo({
        center: [layers.viewport_center.longitude, layers.viewport_center.latitude],
        zoom: 12,
      });
      return;
    }
    if (coords.length === 1) {
      map.flyTo({ center: coords[0], zoom: 13.5 });
      return;
    }
    const bounds = new maplibregl.LngLatBounds(coords[0], coords[0]);
    for (const c of coords.slice(1)) bounds.extend(c);
    map.fitBounds(bounds, { padding: 55, maxZoom: 14, duration: 500 });
  }, [layers]);

  // Initialize MapLibre GL map once using OpenStreetMap raster tiles + ResizeObserver + WebGL fallback
  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) {
      return;
    }
    let map: maplibregl.Map;
    styleReadyRef.current = false;
    try {
      map = new maplibregl.Map({
        container: mapContainerRef.current,
        style: {
          version: 8,
          sources: {
            "osm-tiles": {
              type: "raster",
              tiles: [
                "https://a.tile.openstreetmap.org/{z}/{x}/{y}.png",
                "https://b.tile.openstreetmap.org/{z}/{x}/{y}.png",
                "https://c.tile.openstreetmap.org/{z}/{x}/{y}.png",
              ],
              tileSize: 256,
              attribution: "© OpenStreetMap contributors",
            },
          },
          layers: [
            {
              id: "osm-base",
              type: "raster",
              source: "osm-tiles",
              minzoom: 0,
              maxzoom: 19,
            },
          ],
        },
        center: [83.301284, 17.721512],
        zoom: 11.5,
        attributionControl: false,
      });
      map.addControl(new maplibregl.NavigationControl({ showCompass: true }), "top-right");
      map.addControl(
        new maplibregl.AttributionControl({
          compact: false,
          customAttribution: "© OpenStreetMap contributors",
        }),
        "bottom-right",
      );

      map.on("load", () => {
        styleReadyRef.current = true;
        if (!map.getSource("pravah-routes")) {
          map.addSource("pravah-routes", {
            type: "geojson",
            data: { type: "FeatureCollection", features: [] },
          });
          map.addLayer({
            id: "pravah-routes-line",
            type: "line",
            source: "pravah-routes",
            layout: { "line-join": "round", "line-cap": "round" },
            paint: {
              "line-color": [
                "match",
                ["get", "route_source"],
                "osrm_live",
                "#2563eb",
                "#d97706",
              ],
              "line-width": 4,
              "line-opacity": 0.85,
            },
          });
        }
        map.resize();
      });

      map.on("error", (ev) => {
        const msg = ev?.error?.message || "";
        if (/webgl|gpu|context/i.test(msg)) {
          setFallbackMode(`Interactive Geo-Canvas Fallback (${msg})`);
        }
      });
    } catch (err) {
      setFallbackMode(
        err instanceof Error
          ? `Interactive Geo-Canvas Fallback (${err.message})`
          : "Interactive Geo-Canvas Fallback (WebGL2 unavailable)",
      );
      return;
    }

    mapRef.current = map;
    const ro =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(() => map.resize())
        : null;
    if (ro && mapContainerRef.current) ro.observe(mapContainerRef.current);

    return () => {
      ro?.disconnect();
      markersRef.current.forEach((m) => m.remove());
      markersRef.current = [];
      styleReadyRef.current = false;
      didInitialFitRef.current = false;
      map.remove();
      mapRef.current = null;
    };
  }, []);

  // Sync OSRM GeoJSON route lines and interactive MapLibre markers whenever layers update
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !layers) {
      return;
    }

    const syncRouteSource = () => {
      const src = map.getSource("pravah-routes") as maplibregl.GeoJSONSource | undefined;
      if (!src) return;
      const features = showRoutes
        ? layers.routes
            .filter(
              (r) =>
                r.route_geometry &&
                Array.isArray((r.route_geometry as { coordinates?: unknown }).coordinates),
            )
            .map((r) => ({
              type: "Feature" as const,
              properties: {
                mission_id: r.mission_id,
                mission_code: r.mission_code,
                route_source: r.route_source ?? "fallback_haversine_estimate",
              },
              geometry: r.route_geometry as { type: "LineString"; coordinates: number[][] },
            }))
        : [];
      src.setData({ type: "FeatureCollection", features });
    };

    if (styleReadyRef.current && map.getSource("pravah-routes")) {
      syncRouteSource();
    } else {
      map.once("load", syncRouteSource);
    }

    if (!didInitialFitRef.current) {
      didInitialFitRef.current = true;
      fitMapToAllFeatures();
    }

    markersRef.current.forEach((m) => m.remove());
    markersRef.current = [];

    for (const inc of layers.incidents) {
      const el = document.createElement("button");
      el.type = "button";
      el.title = `${inc.incident_code} (${inc.severity_level})`;
      el.style.width = "20px";
      el.style.height = "20px";
      el.style.borderRadius = "9999px";
      el.style.border = "2px solid #ffffff";
      el.style.boxShadow = "0 2px 6px rgba(0,0,0,0.45)";
      el.style.cursor = "pointer";
      el.style.padding = "0";
      el.style.backgroundColor = markerColorForSeverity(inc.severity_level, inc.urgency_score);
      el.addEventListener("click", () => {
        setSelected({ kind: "incident", data: inc });
        setCorrLat(inc.location.latitude.toFixed(6));
        setCorrLon(inc.location.longitude.toFixed(6));
      });
      const marker = new maplibregl.Marker({ element: el })
        .setLngLat([inc.location.longitude, inc.location.latitude])
        .setPopup(
          new maplibregl.Popup({ offset: 14 }).setHTML(
            `<div style="font-size:12px;"><strong>${escapeHtml(inc.incident_code)}</strong><br/>${escapeHtml(inc.title)}<br/>Urgency: ${inc.urgency_score?.toFixed(1) ?? "Pending"} | Reports: ${inc.report_count}</div>`,
          ),
        )
        .addTo(map);
      markersRef.current.push(marker);
    }

    for (const res of layers.resources) {
      const el = document.createElement("button");
      el.type = "button";
      el.title = `${res.resource_code} (${res.status})`;
      el.style.width = "14px";
      el.style.height = "14px";
      el.style.borderRadius = "3px";
      el.style.border = "2px solid #ffffff";
      el.style.boxShadow = "0 1px 3px rgba(0,0,0,0.4)";
      el.style.cursor = "pointer";
      el.style.padding = "0";
      el.style.backgroundColor = markerColorForResourceStatus(res.status);
      el.addEventListener("click", () => setSelected({ kind: "resource", data: res }));
      const marker = new maplibregl.Marker({ element: el })
        .setLngLat([res.location.longitude, res.location.latitude])
        .setPopup(
          new maplibregl.Popup({ offset: 12 }).setHTML(
            `<div style="font-size:12px;"><strong>${escapeHtml(res.resource_code)}</strong> (${escapeHtml(res.owner_department_code)})<br/>${escapeHtml(res.name)}<br/>Status: ${escapeHtml(res.status)} (${res.available_quantity}/${res.total_quantity})</div>`,
          ),
        )
        .addTo(map);
      markersRef.current.push(marker);
    }

    for (const team of layers.rescue_teams) {
      const el = document.createElement("button");
      el.type = "button";
      el.title = `${team.team_code ?? "Team"} (${team.is_stale ? "STALE GPS" : "LIVE GPS"})`;
      el.style.width = "16px";
      el.style.height = "16px";
      el.style.borderRadius = "9999px";
      el.style.border = `3px solid ${team.is_stale ? "#f59e0b" : "#10b981"}`;
      el.style.backgroundColor = "#0f172a";
      el.style.cursor = "pointer";
      el.style.padding = "0";
      el.addEventListener("click", () => setSelected({ kind: "team", data: team }));
      const marker = new maplibregl.Marker({ element: el })
        .setLngLat([team.location.longitude, team.location.latitude])
        .setPopup(
          new maplibregl.Popup({ offset: 14 }).setHTML(
            `<div style="font-size:12px;"><strong>${escapeHtml(team.team_code ?? "Rescue Unit")}</strong><br/>${escapeHtml(team.team_name ?? "")}<br/>Age: ${team.age_seconds}s (${team.is_stale ? "STALE" : "LIVE"})</div>`,
          ),
        )
        .addTo(map);
      markersRef.current.push(marker);
    }
  }, [layers, showRoutes, fitMapToAllFeatures]);

  const correctCoordMut = useMutation({
    mutationFn: () => {
      if (!selectedIncident) throw new Error("Select an incident first.");
      const latitude = Number(corrLat);
      const longitude = Number(corrLon);
      if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) {
        throw new Error("Enter valid numeric latitude and longitude.");
      }
      return api.correctIncidentLocation(selectedIncident.incident_id, {
        corrected_location: { latitude, longitude },
        correction_reason: corrReason.trim() || "Departmental GIS coordinate correction",
      });
    },
    onSuccess: async (updated) => {
      setActionError(null);
      setActionMsg(
        `Updated coordinates for ${updated.incident_code}. Dynamic reoptimization evaluated.`,
      );
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["dept-map-layers"] }),
        queryClient.invalidateQueries({ queryKey: ["dept-allocation-plans"] }),
        queryClient.invalidateQueries({ queryKey: ["dept-incident-inbox"] }),
      ]);
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const focusVisakhapatnam = () => {
    mapRef.current?.flyTo({
      center: [
        layers?.viewport_center.longitude ?? 83.301284,
        layers?.viewport_center.latitude ?? 17.721512,
      ],
      zoom: 12,
    });
  };

  // Interactive Geo-Canvas bounds helper (used if WebGL2 fails)
  const fallbackProjection = useMemo(() => {
    if (!layers) return null;
    const allPts = [
      layers.viewport_center,
      ...layers.incidents.map((i) => i.location),
      ...layers.resources.map((r) => r.location),
      ...layers.rescue_teams.map((t) => t.location),
    ];
    const lats = allPts.map((p) => p.latitude);
    const lons = allPts.map((p) => p.longitude);
    const minLat = Math.min(...lats) - 0.015;
    const maxLat = Math.max(...lats) + 0.015;
    const minLon = Math.min(...lons) - 0.015;
    const maxLon = Math.max(...lons) + 0.015;
    const spanLat = Math.max(0.02, maxLat - minLat);
    const spanLon = Math.max(0.02, maxLon - minLon);
    return {
      toXY: (lat: number, lon: number) => ({
        x: ((lon - minLon) / spanLon) * 800,
        y: (1 - (lat - minLat) / spanLat) * 480,
      }),
    };
  }, [layers]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900">
            Geospatial GIS Operations Map (MapLibre GL)
          </h2>
          <p className="text-sm text-slate-600">
            Departmental operational map for <strong>{authContext?.department_name}</strong> — incidents,
            resources, live rescue telemetry, and OSRM routes.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={fitMapToAllFeatures}>
            <Maximize2 className="mr-1.5 h-3.5 w-3.5" />
            Fit Markers
          </Button>
          <Button variant="outline" size="sm" onClick={focusVisakhapatnam}>
            <Compass className="mr-1.5 h-3.5 w-3.5" />
            Center HQ
          </Button>
          <Button variant="outline" size="sm" onClick={() => layersQuery.refetch()}>
            <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
            Refresh GIS Layers
          </Button>
        </div>
      </div>

      {actionError && <Alert variant="destructive">{actionError}</Alert>}
      {actionMsg && <Alert variant="success">{actionMsg}</Alert>}
      {layersQuery.isError && (
        <Alert variant="destructive">
          Failed to load GIS layers: {normalizeApiError(layersQuery.error).message}
        </Alert>
      )}

      {/* Filter Bar & Urgency Legend */}
      <Card>
        <CardContent className="space-y-3 pt-4 text-xs">
          <div className="flex flex-wrap items-end gap-3">
            <div className="min-w-[160px]">
              <Label>Hazard Filter</Label>
              <select
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5"
                value={hazardFilter}
                onChange={(e) => setHazardFilter(e.target.value)}
              >
                {HAZARD_FILTERS.map((h) => (
                  <option key={h.value} value={h.value}>
                    {h.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="min-w-[140px]">
              <Label>Severity</Label>
              <select
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5"
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value)}
              >
                <option value="">All Severities</option>
                <option value="critical">Critical / Extreme</option>
                <option value="high">High</option>
                <option value="moderate">Moderate</option>
                <option value="low">Low</option>
              </select>
            </div>
            <div className="min-w-[140px]">
              <Label>Incident Status</Label>
              <select
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                <option value="">All Active</option>
                <option value="awaiting_claim">Awaiting Claim</option>
                <option value="claimed">Claimed</option>
                <option value="dispatching">Dispatching</option>
                <option value="active">Active</option>
                <option value="resolved">Resolved</option>
              </select>
            </div>
            <label className="flex items-center gap-1.5 pb-1.5 font-medium text-slate-700">
              <input
                type="checkbox"
                checked={showRoutes}
                onChange={(e) => setShowRoutes(e.target.checked)}
              />
              Show OSRM Routes ({layers?.routes.length ?? 0})
            </label>
            <div className="ml-auto flex flex-wrap gap-2 pb-1 text-[11px]">
              <Badge variant="critical">Incidents: {layers?.incidents.length ?? 0}</Badge>
              <Badge variant="success">Resources: {layers?.resources.length ?? 0}</Badge>
              <Badge variant="operational">Rescue Units: {layers?.rescue_teams.length ?? 0}</Badge>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 border-t border-slate-100 pt-2 text-[11px] text-slate-600">
            <span className="font-semibold text-slate-700">Urgency Legend:</span>
            <span className="flex items-center gap-1"><span className="inline-block h-2.5 w-2.5 rounded-full bg-red-600" /> Critical (&ge;75)</span>
            <span className="flex items-center gap-1"><span className="inline-block h-2.5 w-2.5 rounded-full bg-orange-600" /> High (50-74)</span>
            <span className="flex items-center gap-1"><span className="inline-block h-2.5 w-2.5 rounded-full bg-amber-600" /> Moderate (25-49)</span>
            <span className="flex items-center gap-1"><span className="inline-block h-2.5 w-2.5 rounded-full bg-blue-600" /> Low (&lt;25)</span>
            <span className="mx-1 text-slate-300">|</span>
            <span className="flex items-center gap-1"><span className="inline-block h-2.5 w-2.5 rounded-sm bg-emerald-600" /> Available Resource</span>
            <span className="flex items-center gap-1"><span className="inline-block h-2.5 w-2.5 rounded-sm bg-violet-600" /> Deployed Resource</span>
            <span className="flex items-center gap-1"><span className="inline-block h-2.5 w-2.5 rounded-full border-2 border-emerald-500 bg-slate-900" /> Live Team GPS</span>
          </div>
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-12">
        {/* Interactive Map Canvas */}
        <Card className="lg:col-span-8">
          <CardHeader className="pb-2">
            <CardTitle className="flex items-center justify-between gap-2 text-base">
              <span className="flex items-center gap-2">
                <Layers className="h-4 w-4 text-blue-600" />
                Operational Map ({layers?.tile_attribution ?? "© OpenStreetMap contributors"})
              </span>
              {fallbackMode && (
                <div className="flex items-center gap-1 text-xs">
                  <Button size="sm" variant="outline" onClick={() => setFallbackZoom((z) => Math.min(3, z + 0.25))}>+</Button>
                  <Button size="sm" variant="outline" onClick={() => setFallbackZoom((z) => Math.max(0.75, z - 0.25))}>-</Button>
                </div>
              )}
            </CardTitle>
            {fallbackMode && (
              <CardDescription className="text-xs text-amber-700">{fallbackMode}</CardDescription>
            )}
          </CardHeader>
          <CardContent>
            {!fallbackMode ? (
              <div
                ref={mapContainerRef}
                className="h-[520px] w-full rounded-md border border-slate-200 bg-slate-100"
              />
            ) : (
              <div className="h-[520px] w-full overflow-hidden rounded-md border border-slate-200 bg-slate-900">
                {fallbackProjection && layers && (
                  <svg
                    viewBox={`0 0 800 480`}
                    className="h-full w-full"
                    style={{ transform: `scale(${fallbackZoom})`, transformOrigin: "center" }}
                  >
                    <rect width="800" height="480" fill="#0f172a" />
                    {layers.resources.map((r) => {
                      const { x, y } = fallbackProjection.toXY(r.location.latitude, r.location.longitude);
                      return (
                        <rect
                          key={r.resource_id}
                          x={x - 5}
                          y={y - 5}
                          width="10"
                          height="10"
                          fill={markerColorForResourceStatus(r.status)}
                          stroke="#fff"
                          strokeWidth="1.5"
                          className="cursor-pointer"
                          onClick={() => setSelected({ kind: "resource", data: r })}
                        />
                      );
                    })}
                    {layers.incidents.map((inc) => {
                      const { x, y } = fallbackProjection.toXY(inc.location.latitude, inc.location.longitude);
                      return (
                        <g
                          key={inc.incident_id}
                          className="cursor-pointer"
                          onClick={() => {
                            setSelected({ kind: "incident", data: inc });
                            setCorrLat(inc.location.latitude.toFixed(6));
                            setCorrLon(inc.location.longitude.toFixed(6));
                          }}
                        >
                          <circle
                            cx={x}
                            cy={y}
                            r="8"
                            fill={markerColorForSeverity(inc.severity_level, inc.urgency_score)}
                            stroke="#fff"
                            strokeWidth="2"
                          />
                          <text x={x + 10} y={y + 4} fill="#e2e8f0" fontSize="10">
                            {inc.incident_code}
                          </text>
                        </g>
                      );
                    })}
                    {layers.rescue_teams.map((tm) => {
                      const { x, y } = fallbackProjection.toXY(tm.location.latitude, tm.location.longitude);
                      return (
                        <circle
                          key={tm.rescue_team_id}
                          cx={x}
                          cy={y}
                          r="7"
                          fill="#0f172a"
                          stroke={tm.is_stale ? "#f59e0b" : "#10b981"}
                          strokeWidth="3"
                          className="cursor-pointer"
                          onClick={() => setSelected({ kind: "team", data: tm })}
                        />
                      );
                    })}
                  </svg>
                )}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Inspector & Coordinate Correction Panel */}
        <div className="space-y-4 lg:col-span-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-1.5 text-sm">
                <Filter className="h-4 w-4 text-blue-600" />
                Feature Inspector
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              {selected?.kind === "incident" && (
                <div className="space-y-1">
                  <div className="font-mono font-bold text-slate-900">
                    {selected.data.incident_code} · {selected.data.status}
                  </div>
                  <div className="font-medium">{selected.data.title}</div>
                  <div>
                    Hazard: <code>{selected.data.hazard_type}</code> · Urgency:{" "}
                    <strong>{selected.data.urgency_score?.toFixed(1) ?? "Pending"}</strong>
                  </div>
                  <div className="text-slate-500">
                    GPS: {selected.data.location.latitude.toFixed(5)},{" "}
                    {selected.data.location.longitude.toFixed(5)}
                  </div>
                </div>
              )}
              {selected?.kind === "resource" && (
                <div className="space-y-1">
                  <div className="font-mono font-bold text-slate-900">
                    <Truck className="mr-1 inline h-3.5 w-3.5 text-emerald-600" />
                    {selected.data.resource_code}
                  </div>
                  <div className="font-medium">{selected.data.name}</div>
                  <div>
                    Owner: {selected.data.owner_department_code} · Status:{" "}
                    <Badge variant="operational">{selected.data.status}</Badge>
                  </div>
                  <div>
                    Capacity: {selected.data.available_quantity}/{selected.data.total_quantity}{" "}
                    {selected.data.is_simulated ? "(Simulated)" : ""}
                  </div>
                </div>
              )}
              {selected?.kind === "team" && (
                <div className="space-y-1">
                  <div className="font-mono font-bold text-slate-900">
                    <Navigation className="mr-1 inline h-3.5 w-3.5 text-blue-600" />
                    {selected.data.team_code}
                  </div>
                  <div className="font-medium">{selected.data.team_name}</div>
                  <div>
                    <Badge variant={selected.data.is_stale ? "moderate" : "success"}>
                      {selected.data.is_stale ? "STALE GPS" : "LIVE TELEMETRY"}
                    </Badge>{" "}
                    ({selected.data.age_seconds}s ago)
                  </div>
                  <div className="text-slate-500">
                    Last fix: {formatUtcTimestamp(selected.data.recorded_at)}
                  </div>
                </div>
              )}
              {!selected && (
                <div className="text-slate-500">
                  Click any marker on the map to inspect incident, resource, or live unit telemetry.
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-1.5 text-sm">
                <MapPin className="h-4 w-4 text-red-600" />
                Correct Incident Coordinates
              </CardTitle>
              <CardDescription className="text-xs">
                Departmental coordinate corrections persist to PostGIS and trigger CP-SAT reoptimization.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {selectedIncident ? (
                <>
                  <div className="rounded bg-slate-50 p-2 font-mono text-[11px]">
                    Target: {selectedIncident.incident_code} — {selectedIncident.title}
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <Label>Latitude</Label>
                      <Input value={corrLat} onChange={(e) => setCorrLat(e.target.value)} />
                    </div>
                    <div>
                      <Label>Longitude</Label>
                      <Input value={corrLon} onChange={(e) => setCorrLon(e.target.value)} />
                    </div>
                  </div>
                  <div>
                    <Label>Reason</Label>
                    <Input value={corrReason} onChange={(e) => setCorrReason(e.target.value)} />
                  </div>
                  <Button
                    size="sm"
                    disabled={correctCoordMut.isPending}
                    onClick={() => correctCoordMut.mutate()}
                  >
                    {correctCoordMut.isPending
                      ? "Saving & Reoptimizing..."
                      : "Save Coordinates & Reoptimize"}
                  </Button>
                </>
              ) : (
                <div className="text-slate-500">No active incidents available on map.</div>
              )}
            </CardContent>
          </Card>

          {layers && layers.routes.length > 0 && (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">Assigned Mission Routes ({layers.routes.length})</CardTitle>
              </CardHeader>
              <CardContent className="space-y-1.5 text-xs">
                {layers.routes.map((rt) => (
                  <div key={rt.mission_id} className="rounded border border-slate-200 p-2">
                    <div className="flex items-center justify-between font-mono font-semibold">
                      <span>{rt.mission_code}</span>
                      <Badge variant={rt.route_source === "osrm_live" ? "success" : "moderate"}>
                        {rt.route_source ?? "fallback"}
                      </Badge>
                    </div>
                    <div className="text-slate-600">
                      Team {rt.rescue_team_code ?? "Unassigned"} ·{" "}
                      {rt.estimated_distance_m ? `${(rt.estimated_distance_m / 1000).toFixed(2)} km` : "—"} ·{" "}
                      {rt.estimated_duration_s ? `${Math.ceil(rt.estimated_duration_s / 60)} min` : "—"}
                    </div>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
