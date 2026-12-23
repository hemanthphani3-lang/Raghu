import { useQuery } from "@tanstack/react-query";
import { BrainCircuit, GitMerge, MapPin, ScrollText } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { PendingAnalyticalNotice } from "@/components/PendingAnalyticalNotice";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useDevAuth } from "@/features/auth/AuthContext";
import { DeveloperMapSection } from "./DeveloperMapSection";
import { formatUtcTimestamp } from "@shared/utils/error-parser";

export function IncidentIntelligenceSection() {
  const { api } = useDevAuth();
  const phase2 = useQuery({
    queryKey: ["dev-phase2-summary"],
    queryFn: () => api.getPhase2AnalyticsSummary(),
  });
  const stats = phase2.data;

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Incident Intelligence</h2>
        <p className="text-sm text-slate-600">
          Multimodal hazard classification distribution, uncertainty buckets, AI provider latency, and processing failures (no citizen PII or photographs exposed).
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-4">
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="text-xs font-semibold uppercase">Avg AI Latency</CardDescription>
            <CardTitle className="font-mono text-xl">
              {stats?.avg_ai_latency_ms != null ? `${stats.avg_ai_latency_ms} ms` : "0 ms"}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="text-xs font-semibold uppercase">Manual Review Queue</CardDescription>
            <CardTitle className="font-mono text-xl text-amber-700">
              {stats?.manual_review_required_count ?? 0}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="text-xs font-semibold uppercase">Processing Failures</CardDescription>
            <CardTitle className="font-mono text-xl text-red-700">
              {stats?.processing_failures_count ?? 0}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="text-xs font-semibold uppercase">Real vs Mock LLM</CardDescription>
            <CardTitle className="font-mono text-lg">
              {stats?.real_llm_classifications_count ?? 0} / {stats?.mock_classifications_count ?? 0}
            </CardTitle>
          </CardHeader>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <BrainCircuit className="h-4 w-4 text-blue-600" />
              Incident Category Distribution
            </CardTitle>
            <CardDescription>{stats?.evaluation_metrics_notice}</CardDescription>
          </CardHeader>
          <CardContent>
            {(stats?.classification_distribution ?? []).length === 0 ? (
              <div className="py-10 text-center text-xs text-slate-500">
                No incident classification records aggregated yet.
              </div>
            ) : (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={stats?.classification_distribution ?? []}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="category" tick={{ fontSize: 10 }} />
                    <YAxis allowDecimals={false} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#2563eb" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="text-base">Department Notification & Auto-Alert Distribution</CardTitle>
            <CardDescription>
              Includes A01/A02 Police automatic supporting alerts and claim acknowledgement totals.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 text-slate-500">
                  <tr>
                    <th className="py-2">Department</th>
                    <th className="py-2">Alerts</th>
                    <th className="py-2">Auto (A01/A02)</th>
                    <th className="py-2">Acked</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(stats?.department_notifications ?? []).map((row) => (
                    <tr key={row.department_code}>
                      <td className="py-2 font-medium text-slate-900">{row.department_name}</td>
                      <td className="py-2 font-mono">{row.notifications_count}</td>
                      <td className="py-2 font-mono">{row.auto_notified_count}</td>
                      <td className="py-2 font-mono">{row.acknowledged_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export function GeospatialAnalyticsSection() {
  const { api } = useDevAuth();
  const summaryQuery = useQuery({
    queryKey: ["dev-geospatial-summary"],
    queryFn: () => api.getGeospatialAnalyticsSummary(),
  });
  const phase2 = useQuery({
    queryKey: ["dev-phase2-summary"],
    queryFn: () => api.getPhase2AnalyticsSummary(),
  });

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Geospatial Analytics &amp; Cross-Department GIS</h2>
        <p className="text-sm text-slate-600">
          Citywide MapLibre GIS monitoring across all active departments for operational incidents, resources, and rescue team snapshots without exposing citizen PII or private media.
        </p>
      </div>

      <DeveloperMapSection />

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <MapPin className="h-4 w-4 text-blue-600" />
            Geospatial Aggregate Summary
          </CardTitle>
          <CardDescription>
            Spatial telemetry summary and RBAC boundary posture across all active departments. Citizen private identifiers and civilian photos remain blocked.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3 text-xs">
          <div className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
              <div className="font-semibold text-slate-900">Spatial Engine</div>
              <div className="font-mono text-slate-600">
                {summaryQuery.data?.spatial_index_engine ?? "PostgreSQL + PostGIS (SRID 4326 GIST)"}
              </div>
            </div>
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
              <div className="font-semibold text-slate-900">Cross-Dept GIS Scope</div>
              <div className="font-mono text-slate-600">
                Cross-Department Monitoring (MapLibre GL)
              </div>
            </div>
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
              <div className="font-semibold text-slate-900">Citizen PII &amp; Media</div>
              <div className="font-mono text-slate-600">
                {summaryQuery.data?.live_location_records_exposed === false ? "0 Exposed (RLS Enforced)" : "Restricted"}
              </div>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div className="rounded-md border border-slate-200 bg-white p-3">
              <div className="text-slate-500">Outside Approximate Prototype Boundary</div>
              <div className="mt-1 font-mono text-xl font-bold text-slate-900">
                {phase2.data?.outside_boundary_incidents_count ?? 0}
              </div>
            </div>
            <div className="rounded-md border border-slate-200 bg-white p-3">
              <div className="text-slate-500">Uncertain / Missing GPS Incidents</div>
              <div className="mt-1 font-mono text-xl font-bold text-amber-700">
                {phase2.data?.location_uncertain_incidents_count ?? 0}
              </div>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

export function ClusteringAnalysisSection() {
  const { api } = useDevAuth();
  const phase2 = useQuery({
    queryKey: ["dev-phase2-summary"],
    queryFn: () => api.getPhase2AnalyticsSummary(),
  });
  const stats = phase2.data;

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Clustering Analysis</h2>
        <p className="text-sm text-slate-600">
          Adaptive ST-DBSCAN spatio-temporal deduplication metrics, consolidated report counts, and processing latency events.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-4">
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="text-xs font-semibold uppercase">Total Reports</CardDescription>
            <CardTitle className="font-mono text-xl">{stats?.total_reports_received ?? 0}</CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="text-xs font-semibold uppercase">Consolidated Duplicates</CardDescription>
            <CardTitle className="font-mono text-xl text-blue-700">
              {stats?.reports_consolidated_into_existing ?? 0}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="text-xs font-semibold uppercase">Duplicate Reduction Rate</CardDescription>
            <CardTitle className="font-mono text-xl text-emerald-700">
              {stats?.duplicate_report_reduction_pct ?? 0}%
            </CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="text-xs font-semibold uppercase">Claimed vs Unclaimed</CardDescription>
            <CardTitle className="font-mono text-lg">
              {stats?.claimed_incidents_count ?? 0} / {stats?.unclaimed_incidents_count ?? 0}
            </CardTitle>
          </CardHeader>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <GitMerge className="h-4 w-4 text-blue-600" />
            Recent Clustering & Intelligence Processing Events
          </CardTitle>
        </CardHeader>
        <CardContent>
          {(stats?.recent_clustering_events ?? []).length === 0 ? (
            <div className="py-6 text-center text-xs text-slate-500">
              No processing events logged yet.
            </div>
          ) : (
            <ul className="space-y-2 text-xs">
              {(stats?.recent_clustering_events ?? []).slice(0, 12).map((ev) => (
                <li
                  key={ev.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-200 bg-white px-3 py-2"
                >
                  <div>
                    <span className="font-mono font-semibold text-slate-900">{ev.event_type}</span>
                    {ev.provider_name && (
                      <span className="ml-2 text-slate-600">
                        ({ev.provider_name}
                        {ev.is_mock_provider ? " · mock" : ""})
                      </span>
                    )}
                    {ev.latency_ms != null && (
                      <span className="ml-2 font-mono text-slate-500">{ev.latency_ms}ms</span>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge variant={ev.processing_status === "completed" ? "success" : "moderate"}>
                      {ev.processing_status}
                    </Badge>
                    <span className="text-slate-500">{formatUtcTimestamp(ev.created_at)}</span>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export function UrgencyAnalysisSection() {
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Urgency Analysis</h2>
        <p className="text-sm text-slate-600">
          MCDA scoring criterion weights, time-decay curves, and priority tier distribution.
        </p>
      </div>
      <PendingAnalyticalNotice
        title="MCDA Weight Calibration & Factor Breakdowns (Phase 3)"
        description="Real-time urgency score estimation and MCDA configuration calibration begin in Phase 3 via the Phase 2 contract."
        schemaReadiness={[
          "Phase 3 incident contracts live at /api/v1/incidents/{id}/phase3-contract",
          "urgency_configurations single-active versioning constraint ready",
        ]}
        plannedStack={["Recharts", "Zustand", "Zod"]}
      />
    </div>
  );
}

export function ResourceAnalyticsSection() {
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Resource Analytics</h2>
        <p className="text-sm text-slate-600">
          Citywide fleet utilization curves, capability bottlenecks, and interdepartmental sharing latency.
        </p>
      </div>
      <PendingAnalyticalNotice
        title="Fleet Utilization & Capability Supply-Demand (Phase 3/4)"
        description="Utilization telemetry unlocks once CP-SAT operational allocation starts in Phase 3."
        schemaReadiness={[
          "resources & resource_capabilities normalized schema deployed",
          "Simulated is_simulated = TRUE fleet seeded cleanly for PS-5 tests",
        ]}
        plannedStack={["Recharts", "TanStack Table"]}
      />
    </div>
  );
}

export function AllocationAnalysisSection() {
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Allocation Analysis</h2>
        <p className="text-sm text-slate-600">
          OR-Tools CP-SAT solver runtimes, optimality gaps, objective scores, and coverage gains.
        </p>
      </div>
      <PendingAnalyticalNotice
        title="CP-SAT Constraint Solver Telemetry (Phase 3)"
        description="Solver wall-clock traces and baseline-versus-projected coverage metrics are pending Phase 3 integration."
        schemaReadiness={[
          "allocation_plans baseline_metrics, projected_metrics & comparison_summary ready",
          "Phase 3 lifecycle change events recorded cleanly by Phase 2",
        ]}
        plannedStack={["Recharts", "TanStack Table"]}
      />
    </div>
  );
}

export function DynamicReallocationSection() {
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Dynamic Reallocation</h2>
        <p className="text-sm text-slate-600">
          Plan-version parent/child diffs tracking mid-operation reassignments across surges.
        </p>
      </div>
      <PendingAnalyticalNotice
        title="Before-vs-After Reallocation Diff Telemetry (Phase 3/4)"
        description="Plan lineage tracking (unchanged/added/modified/reassigned/removed) activates in Phase 3."
        schemaReadiness={[
          "allocation_plans (plan_group_id, plan_version, parent_plan_id) unique indexing active",
          "allocation_assignments change_type tracking deployed",
        ]}
        plannedStack={["TanStack Table", "Zustand"]}
      />
    </div>
  );
}

export function ScenarioSimulationSection() {
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Scenario Simulation</h2>
        <p className="text-sm text-slate-600">
          Isolated Visakhapatnam stress-test scenarios tagged with `is_simulated = TRUE` for PS-5 verification.
        </p>
      </div>
      <PendingAnalyticalNotice
        title="Synthetic Cyclone & Multi-Hazard Simulation Harness (Phase 3+)"
        description="Interactive scenario execution against OR-Tools CP-SAT is pending Phase 3 solver implementation."
        schemaReadiness={[
          "is_simulated flag enforces strict isolation across teams, resources & incidents",
          "Phase 2 Scenarios A-H reproducible via automated integration harness",
        ]}
        plannedStack={["Zustand", "Recharts", "Zod"]}
      />
    </div>
  );
}

export function AuditLogsSection() {
  const { api } = useDevAuth();
  const auditsQuery = useQuery({
    queryKey: ["dev-audit-records"],
    queryFn: () => api.listAuditRecords(50),
  });

  const rows = auditsQuery.data ?? [];

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Audit Logs</h2>
        <p className="text-sm text-slate-600">
          Scrubbed operational governance events (<code>audit_records</code>) permitted for analytical oversight (PII stripped).
        </p>
      </div>
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <ScrollText className="h-4 w-4 text-blue-600" />
            Authorized Audit Stream ({rows.length})
          </CardTitle>
        </CardHeader>
        <CardContent>
          {auditsQuery.isLoading ? (
            <div className="py-6 text-center text-xs text-slate-500">Loading audit stream...</div>
          ) : rows.length === 0 ? (
            <div className="py-6 text-center text-xs text-slate-500">No audit records returned yet.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 text-slate-500">
                  <tr>
                    <th className="py-2">Action</th>
                    <th className="py-2">Entity</th>
                    <th className="py-2">Role</th>
                    <th className="py-2">Timestamp</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {rows.map((row) => (
                    <tr key={row.id}>
                      <td className="py-2 font-mono font-semibold text-slate-900">{row.action}</td>
                      <td className="py-2 font-mono text-slate-600">
                        {row.entity_type}:{row.entity_id?.slice(0, 8) ?? "—"}
                      </td>
                      <td className="py-2 text-slate-700">{row.actor_role_code ?? "system_policy"}</td>
                      <td className="py-2 text-slate-500">{formatUtcTimestamp(row.occurred_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
