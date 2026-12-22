import { useQuery } from "@tanstack/react-query";
import { MapPin } from "lucide-react";
import { hasDepartmentMapAccess } from "@shared/utils/error-parser";
import { PendingModuleNotice } from "@/components/PendingModuleNotice";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/features/auth/AuthContext";

export function GeospatialMonitoringSection() {
  const { api, authContext } = useAuth();
  const canViewMap = hasDepartmentMapAccess(authContext);

  const departmentsQuery = useQuery({
    queryKey: ["active-departments"],
    queryFn: () => api.listActiveDepartments(),
  });

  const mapContextQuery = useQuery({
    queryKey: ["department-map-context", authContext?.department_id],
    queryFn: () => api.getDepartmentMapContext(authContext?.department_id),
    enabled: canViewMap,
  });

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Geospatial Monitoring</h2>
        <p className="text-sm text-slate-600">
          Authorized MapLibre GL JS foundation for Visakhapatnam PostGIS incident locations, clusters, resources, team telemetry, and routes.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <MapPin className="h-4 w-4 text-blue-600" />
            Departmental MapLibre GL JS Foundation (`SRID 4326`)
          </CardTitle>
          <CardDescription>
            Restricted strictly to authorized departmental personnel via backend RBAC (`map:view_departmental`) and PostgreSQL RLS.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="rounded-lg border border-dashed border-slate-300 bg-slate-100/70 p-6 text-center">
            <p className="text-sm font-semibold text-slate-700">
              MapLibre GL JS Viewport Container (
              {mapContextQuery.data?.viewport_center.latitude.toFixed(4) ?? "17.7118"}&deg; N,{" "}
              {mapContextQuery.data?.viewport_center.longitude.toFixed(4) ?? "83.3025"}&deg; E)
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Prepared operational layers: Incident locations, Clustered incidents, Available &amp; deployed resources, Rescue team locations, Route visualization, Travel distance &amp; ETA, and Geographical distribution.
            </p>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {(departmentsQuery.data?.items ?? []).map((dept) => (
              <div key={dept.id} className="rounded-md border border-slate-200 bg-white p-3 text-xs">
                <div className="font-semibold text-slate-900">{dept.short_name}</div>
                <div className="text-slate-500">{dept.headquarters_address}</div>
                {dept.headquarters_location && (
                  <div className="mt-1 font-mono text-slate-700">
                    {dept.headquarters_location.latitude.toFixed(4)}, {dept.headquarters_location.longitude.toFixed(4)}
                  </div>
                )}
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      <PendingModuleNotice
        moduleName="Live MapLibre GIS Layers & OSRM Routing"
        summary="Live incident clusters, unit GPS tracking, route geometry, and travel-time ETA overlays activate in Phase 2."
        preparedCapabilities={[
          "GET /api/v1/map/departmental/context RBAC boundary enforced (cross-department tampering blocked)",
          "PostGIS GEOGRAPHY(Point/Polygon, 4326) & GIST indexes live",
          "Prepared layers: incident_locations, clustered_incidents, available_resources, deployed_resources, rescue_team_locations, route_visualization, travel_eta, incident_distribution",
        ]}
        upcomingLibraries={["MapLibre GL JS", "OSRM Routing"]}
      />
    </div>
  );
}
