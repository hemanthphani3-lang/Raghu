import { useQuery } from "@tanstack/react-query";
import { Activity, Building2, Database, Layers, Shield } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useDevAuth } from "@/features/auth/AuthContext";
import { canReadDatabaseHealth, formatUtcTimestamp } from "@shared/utils/error-parser";

export function GlobalOverviewSection() {
  const { authContext, api } = useDevAuth();
  const canInspectDb = canReadDatabaseHealth(authContext);

  const rootHealth = useQuery({
    queryKey: ["dev-root-health"],
    queryFn: () => api.getRootHealth(),
  });
  const dbHealth = useQuery({
    queryKey: ["dev-db-health", canInspectDb],
    queryFn: () => api.getDatabaseHealth(canInspectDb),
    enabled: canInspectDb,
  });
  const depts = useQuery({
    queryKey: ["dev-departments", true],
    queryFn: () => api.listDepartments(true),
  });
  const phase2 = useQuery({
    queryKey: ["dev-phase2-summary"],
    queryFn: () => api.getPhase2AnalyticsSummary(),
  });
  const phase4 = useQuery({
    queryKey: ["dev-phase4-summary"],
    queryFn: () => api.getPhase4AnalyticsSummary(),
    refetchInterval: 20000,
  });

  const stats = phase2.data;
  const ops = phase4.data;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Global System Overview</h2>
        <p className="text-sm text-slate-600">
          Live infrastructure health and Phase 2 aggregate incident intelligence metrics (non-PII, no interactive GIS map).
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center gap-1.5 text-xs font-semibold uppercase">
              <Activity className="h-3.5 w-3.5 text-blue-600" />
              FastAPI Liveness
            </CardDescription>
            <CardTitle className="font-mono text-lg">
              {rootHealth.data?.status ?? (rootHealth.isLoading ? "..." : "offline")}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-slate-600">
            Env: <code>{rootHealth.data?.environment ?? "—"}</code> &middot; v{rootHealth.data?.version ?? "—"}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center gap-1.5 text-xs font-semibold uppercase">
              <Database className="h-3.5 w-3.5 text-emerald-600" />
              PostgreSQL / PostGIS
            </CardDescription>
            <CardTitle className="font-mono text-lg">
              {dbHealth.data?.status ?? (canInspectDb ? "probing" : "restricted")}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-slate-600">
            Backend: <code>{dbHealth.data?.backend ?? "postgresql+psycopg"}</code>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center gap-1.5 text-xs font-semibold uppercase">
              <Building2 className="h-3.5 w-3.5 text-blue-600" />
              Active Departments
            </CardDescription>
            <CardTitle className="font-mono text-lg">{depts.data?.pagination.total ?? "—"}</CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-slate-600">
            Source: <code>{depts.data?.source ?? "—"}</code>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center gap-1.5 text-xs font-semibold uppercase">
              <Shield className="h-3.5 w-3.5 text-slate-600" />
              Analyst Session
            </CardDescription>
            <CardTitle className="text-base">{authContext?.role.name}</CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-slate-600">
            <Badge variant="operational">{authContext?.workspace_scope}</Badge> &middot;{" "}
            {formatUtcTimestamp(authContext?.issued_at)}
          </CardContent>
        </Card>
      </div>

      {/* Live Phase 2 Telemetry Cards */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Layers className="h-4 w-4 text-blue-600" />
            Phase 2 Ingestion & Consolidation Telemetry
          </CardTitle>
          <CardDescription>
            {stats?.privacy_notice ?? "Aggregate operational telemetry only; PII and private photos excluded."}
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5 text-xs">
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Total Reports</div>
            <div className="mt-1 font-mono text-xl font-bold text-slate-900">
              {stats?.total_reports_received ?? "—"}
            </div>
          </div>
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Unique Incidents</div>
            <div className="mt-1 font-mono text-xl font-bold text-blue-700">
              {stats?.unique_incidents_created ?? "—"}
            </div>
          </div>
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Duplicate Reduction</div>
            <div className="mt-1 font-mono text-xl font-bold text-emerald-700">
              {stats ? `${stats.duplicate_report_reduction_pct}%` : "—"}
            </div>
          </div>
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Unclaimed Broadcasts</div>
            <div className="mt-1 font-mono text-xl font-bold text-amber-700">
              {stats?.unclaimed_incidents_count ?? "—"}
            </div>
          </div>
          <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
            <div className="text-slate-500">Avg AI Latency</div>
            <div className="mt-1 font-mono text-xl font-bold text-slate-900">
              {stats?.avg_ai_latency_ms != null ? `${stats.avg_ai_latency_ms} ms` : "—"}
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Live Phase 4 Operational Telemetry Card (No PII, No Interactive Maps, No Live GPS Tracks) */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Activity className="h-4 w-4 text-emerald-600" />
            Phase 4 Operational Execution, Transfers & Closure Telemetry
          </CardTitle>
          <CardDescription>
            {ops?.privacy_notice ??
              "Aggregate operational telemetry only; live rescue GPS tracks, citizen PII, and private media remain restricted."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 text-xs">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
              <div className="text-slate-500">Active / Verified / Aborted Missions</div>
              <div className="mt-1 font-mono text-lg font-bold text-slate-900">
                {ops?.active_missions_count ?? 0} active · {ops?.verified_missions_count ?? 0} verified ·{" "}
                {ops?.aborted_unable_missions_count ?? 0} aborted
              </div>
            </div>
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
              <div className="text-slate-500">Recorded Response Durations</div>
              <div className="mt-1 font-mono text-sm font-bold text-blue-700">
                Arrival:{" "}
                {ops?.avg_dispatch_to_arrival_minutes != null
                  ? `${ops.avg_dispatch_to_arrival_minutes} min`
                  : "N/A"}{" "}
                · Complete:{" "}
                {ops?.avg_dispatch_to_completion_minutes != null
                  ? `${ops.avg_dispatch_to_completion_minutes} min`
                  : "N/A"}
              </div>
            </div>
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
              <div className="text-slate-500">Assistance & External Aid</div>
              <div className="mt-1 font-mono text-sm font-bold text-slate-900">
                Peer Reqs: {ops?.assistance_requests_total ?? 0} (Transfers:{" "}
                {ops?.approved_transfers_total ?? 0}, Released: {ops?.released_transfers_total ?? 0})
              </div>
              <div className="text-[11px] text-slate-600">
                External: {ops?.confirmed_external_requests_total ?? 0}/
                {ops?.external_requests_total ?? 0} confirmed
              </div>
            </div>
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
              <div className="text-slate-500">Plan Governance & Closure</div>
              <div className="mt-1 font-mono text-sm font-bold text-emerald-700">
                Approved: {ops?.plan_reviews_approved_total ?? 0} · Rejected:{" "}
                {ops?.plan_reviews_rejected_total ?? 0}
              </div>
              <div className="text-[11px] text-slate-600">
                Resolved / Closed Incidents: {ops?.incidents_resolved_or_closed_total ?? 0}
              </div>
            </div>
          </div>

          {ops && ops.mission_status_distribution.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 rounded border border-slate-200 bg-white px-3 py-2">
              <span className="font-semibold text-slate-700">Mission Progress Breakdown:</span>
              {ops.mission_status_distribution.map((item) => (
                <Badge key={item.status} variant="operational">
                  {item.status}: {item.count}
                </Badge>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
