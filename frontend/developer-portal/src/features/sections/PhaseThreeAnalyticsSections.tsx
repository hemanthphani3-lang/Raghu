import { useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  BarChart3,
  Cpu,
  FlaskConical,
  Gauge,
  RefreshCw,
  RotateCcw,
  SlidersHorizontal,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useDevAuth } from "@/features/auth/AuthContext";
import type { UrgencyWeightsInput } from "@shared/contracts/pravah-contracts";
import { formatUtcTimestamp, normalizeApiError } from "@shared/utils/error-parser";

const DEFAULT_WSM_WEIGHTS: UrgencyWeightsInput = {
  severity: 35,
  threat_to_life: 30,
  affected_population: 15,
  escalation_potential: 10,
  waiting_time: 10,
};

export function UrgencyAnalysisSection() {
  const { api } = useDevAuth();
  const [weights, setWeights] = useState<UrgencyWeightsInput>({ ...DEFAULT_WSM_WEIGHTS });
  const [runAllocSim, setRunAllocSim] = useState(true);
  const [simError, setSimError] = useState<string | null>(null);

  const rankingsQuery = useQuery({
    queryKey: ["dev-urgency-rankings"],
    queryFn: () => api.getUrgencyRankings(true),
  });

  const weightSum = useMemo(
    () =>
      weights.severity +
      weights.threat_to_life +
      weights.affected_population +
      weights.escalation_potential +
      weights.waiting_time,
    [weights],
  );

  const normalizedPreview = useMemo(() => {
    if (weightSum <= 0) return null;
    return {
      severity: weights.severity / weightSum,
      threat_to_life: weights.threat_to_life / weightSum,
      affected_population: weights.affected_population / weightSum,
      escalation_potential: weights.escalation_potential / weightSum,
      waiting_time: weights.waiting_time / weightSum,
    };
  }, [weights, weightSum]);

  const simMut = useMutation({
    mutationFn: () =>
      api.simulateUrgencyWeights({
        weights,
        include_simulated: true,
        include_operational: true,
        run_simulated_allocation: runAllocSim,
      }),
    onSuccess: () => setSimError(null),
    onError: (err) => setSimError(normalizeApiError(err).message),
  });

  const simData = simMut.data;
  const chartData = (simData?.comparisons ?? []).map((c) => ({
    code: c.incident_code,
    Original: Number(c.original_score.toFixed(1)),
    Simulated: Number(c.simulated_score.toFixed(1)),
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900">
            Urgency Analysis & Weight Simulator Sandbox
          </h2>
          <p className="text-sm text-slate-600">
            Adjustable MCDA Weighted Sum sensitivity sandbox ($w_k = q_k / \sum q_j$). Operational
            rankings, reservations, and rescue teams remain completely isolated.
          </p>
        </div>
        <Badge variant="operational">operational_state_modified = false</Badge>
      </div>

      {simError && (
        <Alert variant="destructive">
          <div className="font-semibold">Weight Simulation Error</div>
          <div>{simError}</div>
        </Alert>
      )}

      <div className="grid gap-4 lg:grid-cols-12">
        {/* Adjustable Weight Sliders */}
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Gauge className="h-4 w-4 text-blue-600" />
              MCDA Criterion Weights
            </CardTitle>
            <CardDescription>
              {normalizedPreview
                ? `Auto-normalized sum = 1.000 (Raw total: ${weightSum.toFixed(0)})`
                : "Reject all-zero weights: enter at least one positive weight."}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            {(
              [
                ["severity", "Severity (S)"],
                ["threat_to_life", "Threat to Life (L)"],
                ["affected_population", "Affected Population (P)"],
                ["escalation_potential", "Escalation Potential (E)"],
                ["waiting_time", "Waiting Time (W)"],
              ] as Array<[keyof UrgencyWeightsInput, string]>
            ).map(([key, label]) => (
              <div key={key} className="space-y-1">
                <div className="flex justify-between font-medium">
                  <span>{label}</span>
                  <span className="font-mono">
                    Raw {weights[key]} →{" "}
                    {normalizedPreview
                      ? `${(normalizedPreview[key] * 100).toFixed(1)}%`
                      : "Invalid (0%)"}
                  </span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={100}
                  value={weights[key]}
                  onChange={(e) =>
                    setWeights((prev) => ({ ...prev, [key]: Number(e.target.value) }))
                  }
                  className="w-full"
                />
              </div>
            ))}

            <label className="flex items-center gap-2 pt-1 text-slate-700">
              <input
                type="checkbox"
                checked={runAllocSim}
                onChange={(e) => setRunAllocSim(e.target.checked)}
              />
              Generate revised simulated CP-SAT allocation alongside score updates
            </label>

            <div className="flex flex-wrap gap-2 pt-2">
              <Button
                size="sm"
                disabled={weightSum <= 0 || simMut.isPending}
                onClick={() => simMut.mutate()}
              >
                {simMut.isPending ? "Simulating..." : "Simulate Weight Sensitivity"}
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={() => setWeights({ ...DEFAULT_WSM_WEIGHTS })}
              >
                <RotateCcw className="mr-1.5 h-3.5 w-3.5" />
                Restore Defaults
              </Button>
            </div>
          </CardContent>
        </Card>

        {/* Score & Ranking Visual Comparison */}
        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle className="text-base">Original vs Simulated Score & Priority Comparison</CardTitle>
            <CardDescription>
              {(rankingsQuery.data?.items ?? []).length} scorable incidents in repository. Run
              simulation to inspect priority shifts and factor contributions.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {chartData.length > 0 ? (
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="code" tick={{ fontSize: 10 }} />
                    <YAxis domain={[0, 100]} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="Original" fill="#64748b" radius={[3, 3, 0, 0]} />
                    <Bar dataKey="Simulated" fill="#2563eb" radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="py-10 text-center text-xs text-slate-500">
                Adjust sliders and click "Simulate Weight Sensitivity" to compare scores and ranks.
              </div>
            )}

            {simData && (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 text-slate-500">
                    <tr>
                      <th className="py-1.5">Incident</th>
                      <th className="py-1.5">Orig → Sim Score</th>
                      <th className="py-1.5">Rank Delta</th>
                      <th className="py-1.5">Tier Shift</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {simData.comparisons.map((row) => (
                      <tr key={row.incident_id}>
                        <td className="py-1.5 font-mono font-semibold">{row.incident_code}</td>
                        <td className="py-1.5 font-mono">
                          {row.original_score.toFixed(1)} →{" "}
                          <strong className="text-blue-700">{row.simulated_score.toFixed(1)}</strong> (
                          {row.score_delta >= 0 ? "+" : ""}
                          {row.score_delta.toFixed(1)})
                        </td>
                        <td className="py-1.5">
                          <Badge
                            variant={
                              row.rank_delta > 0
                                ? "success"
                                : row.rank_delta < 0
                                  ? "critical"
                                  : "neutral"
                            }
                          >
                            #{row.original_rank} → #{row.simulated_rank} (
                            {row.rank_delta > 0 ? `+${row.rank_delta}` : row.rank_delta})
                          </Badge>
                        </td>
                        <td className="py-1.5 text-[11px]">
                          {row.original_tier} → {row.simulated_tier}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export function ResourceAnalyticsSection() {
  const { api } = useDevAuth();
  const phase3Query = useQuery({
    queryKey: ["dev-phase3-analytics"],
    queryFn: () => api.getPhase3AnalyticsSummary(),
  });
  const resourcesQuery = useQuery({
    queryKey: ["dev-resources-summary"],
    queryFn: () => api.listResources(),
  });

  const util = phase3Query.data?.resource_utilization_by_department ?? [];
  const resList = resourcesQuery.data ?? [];

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Resource Analytics</h2>
        <p className="text-sm text-slate-600">
          Cross-department availability counts, unit readiness, and capability coverage across Visakhapatnam.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <BarChart3 className="h-4 w-4 text-blue-600" />
            Available vs Unavailable Units by Department
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={util}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis dataKey="department_code" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} />
                <Tooltip />
                <Legend />
                <Bar dataKey="available_units" name="Available" fill="#16a34a" />
                <Bar dataKey="unavailable_units" name="Unavailable/Other" fill="#dc2626" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Configured Fleet Records ({resList.length})</CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto text-xs">
          <table className="w-full text-left">
            <thead className="border-b border-slate-200 text-slate-500">
              <tr>
                <th className="py-2">Code</th>
                <th className="py-2">Department</th>
                <th className="py-2">Status</th>
                <th className="py-2">Avail/Total</th>
                <th className="py-2">Capabilities</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {resList.map((r) => (
                <tr key={r.id}>
                  <td className="py-2 font-mono font-semibold">
                    {r.resource_code} {r.is_simulated && <Badge variant="moderate">SIM</Badge>}
                  </td>
                  <td className="py-2">{r.owner_department_code}</td>
                  <td className="py-2">
                    <Badge variant={r.status === "available" ? "success" : "critical"}>{r.status}</Badge>
                  </td>
                  <td className="py-2 font-mono">
                    {r.available_quantity}/{r.total_quantity}
                  </td>
                  <td className="py-2">
                    {r.capabilities.map((c) => c.capability_code).join(", ")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}

export function AllocationAnalysisSection() {
  const { api } = useDevAuth();
  const phase3Query = useQuery({
    queryKey: ["dev-phase3-analytics"],
    queryFn: () => api.getPhase3AnalyticsSummary(),
  });
  const stats = phase3Query.data;
  const opPlan = stats?.latest_operational_plan;

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Allocation Analysis</h2>
        <p className="text-sm text-slate-600">
          Google OR-Tools CP-SAT execution status, wall-clock duration, lexicographic Z1/Z2/Z3 values,
          and OSRM travel cache metrics.
        </p>
      </div>

      <Alert variant="info">{stats?.measured_accuracy_disclaimer ?? "Live solver metrics only."}</Alert>

      <div className="grid gap-4 md:grid-cols-4">
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="text-xs font-semibold uppercase">Latest Solver Status</CardDescription>
            <CardTitle className="font-mono text-lg">
              {opPlan ? `${opPlan.solver_status} (v${opPlan.plan_version})` : "No Run Yet"}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="text-xs font-semibold uppercase">Solver Runtime</CardDescription>
            <CardTitle className="font-mono text-lg">
              {opPlan?.solver_duration_ms != null ? `${opPlan.solver_duration_ms} ms` : "—"}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="text-xs font-semibold uppercase">OSRM Live vs Fallback Routes</CardDescription>
            <CardTitle className="font-mono text-lg">
              {stats?.osrm_metrics.osrm_live_routes ?? 0} / {stats?.osrm_metrics.fallback_routes ?? 0}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="text-xs font-semibold uppercase">Unmet Demand Count</CardDescription>
            <CardTitle className="font-mono text-lg text-amber-700">
              {opPlan?.unmet_demands.length ?? 0}
            </CardTitle>
          </CardHeader>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <SlidersHorizontal className="h-4 w-4 text-blue-600" />
            Recent Solver Execution History
          </CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto text-xs">
          <table className="w-full text-left">
            <thead className="border-b border-slate-200 text-slate-500">
              <tr>
                <th className="py-2">Plan</th>
                <th className="py-2">Trigger</th>
                <th className="py-2">Status</th>
                <th className="py-2">Z1 Unmet</th>
                <th className="py-2">Z2 Travel (s)</th>
                <th className="py-2">Duration</th>
                <th className="py-2">Mode</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(stats?.recent_plan_versions ?? []).map((p) => (
                <tr key={p.id}>
                  <td className="py-2 font-mono font-semibold">v{p.plan_version}</td>
                  <td className="py-2">{p.trigger_event ?? "—"}</td>
                  <td className="py-2">
                    <Badge variant={p.solver_status === "OPTIMAL" ? "success" : "moderate"}>
                      {p.solver_status}
                    </Badge>
                  </td>
                  <td className="py-2 font-mono">{p.z1_unmet_demand.toFixed(1)}</td>
                  <td className="py-2 font-mono">{p.z2_travel_cost_seconds.toFixed(0)}</td>
                  <td className="py-2 font-mono">{p.solver_duration_ms.toFixed(1)} ms</td>
                  <td className="py-2">
                    <Badge variant={p.is_simulation ? "moderate" : "operational"}>
                      {p.is_simulation ? "Sandbox" : "Operational"}
                    </Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}

export function DynamicReallocationSection() {
  const { api } = useDevAuth();
  const plansQuery = useQuery({
    queryKey: ["dev-plans-list"],
    queryFn: () => api.listAllocationPlans(true, 15),
  });
  const plans = plansQuery.data ?? [];
  const [candId, setCandId] = useState<string>("");
  const activeCand = candId || plans[0]?.id || "";

  const compareQuery = useQuery({
    queryKey: ["dev-plan-compare", activeCand],
    queryFn: () => api.comparePlans(activeCand),
    enabled: Boolean(activeCand),
  });

  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Dynamic Reallocation Diffs</h2>
        <p className="text-sm text-slate-600">
          Inspect version-to-version assignment changes (added, removed, reassigned, unchanged) and why.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <RefreshCw className="h-4 w-4 text-blue-600" />
            Plan Version Diff Viewer
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 text-xs">
          {plans.length === 0 ? (
            <div className="text-slate-500">No allocation plans persisted yet.</div>
          ) : (
            <>
              <select
                className="w-full max-w-md rounded-md border border-slate-300 bg-white px-2.5 py-2 text-xs"
                value={activeCand}
                onChange={(e) => setCandId(e.target.value)}
              >
                {plans.map((p) => (
                  <option key={p.id} value={p.id}>
                    Plan v{p.plan_version} · {p.solver_status} · {p.trigger_event} (
                    {formatUtcTimestamp(p.created_at)})
                  </option>
                ))}
              </select>

              {compareQuery.data && (
                <div className="space-y-2">
                  <div className="font-semibold text-slate-800">
                    {compareQuery.data.summary_notes.join(" ")}
                  </div>
                  <div className="grid gap-2">
                    {compareQuery.data.assignment_diffs.map((d, idx) => (
                      <div
                        key={idx}
                        className="flex flex-wrap items-center justify-between gap-2 rounded border border-slate-200 bg-slate-50 px-3 py-2"
                      >
                        <div>
                          <Badge variant={d.change_type === "unchanged" ? "neutral" : "moderate"}>
                            {d.change_type}
                          </Badge>{" "}
                          <span className="font-mono font-semibold">{d.resource_code}</span> →{" "}
                          <span className="font-mono">{d.incident_code}</span>
                        </div>
                        <span className="text-[11px] text-slate-600">{d.reason}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export function ScenarioSimulationSection() {
  const { api } = useDevAuth();
  const [scenarioTitle, setScenarioTitle] = useState("Vizag Surge Stress Test");
  const [injectNewIncident, setInjectNewIncident] = useState(true);
  const [newIncCode, setNewIncCode] = useState("SIM-SANDBOX-FIRE-99");
  const [newIncTitle, setNewIncTitle] = useState("Simulated Port Refinery Thermal Flash");
  const [newIncSev, setNewIncSev] = useState(5);
  const [newIncLife, setNewIncLife] = useState(5);
  const [disableResId, setDisableResId] = useState("");
  const [simError, setSimError] = useState<string | null>(null);

  const resourcesQuery = useQuery({
    queryKey: ["dev-resources-summary"],
    queryFn: () => api.listResources(),
  });

  const sandboxMut = useMutation({
    mutationFn: () =>
      api.runDeveloperSandbox({
        scenario_title: scenarioTitle.trim() || "Developer Sandbox Scenario",
        include_existing_simulated_incidents: true,
        additional_incidents: injectNewIncident
          ? [
              {
                incident_code: newIncCode.trim(),
                title: newIncTitle.trim(),
                hazard_type: "fire",
                latitude: 17.692,
                longitude: 83.228,
                severity: newIncSev,
                threat_to_life: newIncLife,
                affected_population: 4,
                escalation_potential: 5,
                waiting_minutes: 30,
              },
            ]
          : [],
        resource_overrides: disableResId
          ? [{ resource_id: disableResId, available_override: false }]
          : [],
        persist_sandbox_plan: true,
      }),
    onSuccess: () => setSimError(null),
    onError: (err) => setSimError(normalizeApiError(err).message),
  });

  const simResources = (resourcesQuery.data ?? []).filter((r) => r.is_simulated);
  const result = sandboxMut.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900">
            Interactive Problem-Statement Simulation Sandbox
          </h2>
          <p className="text-sm text-slate-600">
            Inject synthetic high-urgency incidents (Scenario F) or simulate unit unavailability (Scenario G)
            and execute isolated OR-Tools CP-SAT optimization without affecting live operations.
          </p>
        </div>
        <Badge variant="moderate">ISOLATED SANDBOX · NO AUTO-DISPATCH</Badge>
      </div>

      {simError && <Alert variant="destructive">{simError}</Alert>}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <FlaskConical className="h-4 w-4 text-blue-600" />
            Configure Sandbox Scenario Parameters
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4 text-xs">
          <div className="grid gap-3 md:grid-cols-2">
            <div>
              <Label>Scenario Title</Label>
              <Input value={scenarioTitle} onChange={(e) => setScenarioTitle(e.target.value)} />
            </div>
            <div>
              <Label>Simulate Resource Unavailable (Scenario G)</Label>
              <select
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-2 text-xs"
                value={disableResId}
                onChange={(e) => setDisableResId(e.target.value)}
              >
                <option value="">None (all seeded simulated resources available)</option>
                {simResources.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.resource_code} — {r.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <label className="flex items-center gap-2 text-slate-700 font-medium">
            <input
              type="checkbox"
              checked={injectNewIncident}
              onChange={(e) => setInjectNewIncident(e.target.checked)}
            />
            Inject New Urgent Simulated Incident (Scenario F)
          </label>

          {injectNewIncident && (
            <div className="grid gap-2 sm:grid-cols-4 rounded border border-slate-200 bg-slate-50 p-3">
              <div>
                <Label>Incident Code</Label>
                <Input value={newIncCode} onChange={(e) => setNewIncCode(e.target.value)} />
              </div>
              <div className="sm:col-span-2">
                <Label>Title</Label>
                <Input value={newIncTitle} onChange={(e) => setNewIncTitle(e.target.value)} />
              </div>
              <div className="grid grid-cols-2 gap-1">
                <div>
                  <Label>Sev</Label>
                  <Input
                    type="number"
                    min={0}
                    max={5}
                    value={newIncSev}
                    onChange={(e) => setNewIncSev(Number(e.target.value))}
                  />
                </div>
                <div>
                  <Label>Life</Label>
                  <Input
                    type="number"
                    min={0}
                    max={5}
                    value={newIncLife}
                    onChange={(e) => setNewIncLife(Number(e.target.value))}
                  />
                </div>
              </div>
            </div>
          )}

          <Button size="sm" disabled={sandboxMut.isPending} onClick={() => sandboxMut.mutate()}>
            <Cpu className="mr-1.5 h-3.5 w-3.5" />
            {sandboxMut.isPending ? "Running Isolated Sandbox CP-SAT..." : "Execute Sandbox Optimization"}
          </Button>
        </CardContent>
      </Card>

      {result && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">
              Sandbox Result: {result.scenario_title} ({result.simulated_plan.solver_status} ·{" "}
              {result.simulated_plan.solver_duration_ms} ms)
            </CardTitle>
            <CardDescription>
              Operational State Modified: {String(result.operational_state_modified)} · Rescue
              Missions Created: {String(result.creates_rescue_mission)} · Z1 Unmet=
              {result.simulated_plan.z1_unmet_demand}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <div>
              <div className="font-bold text-slate-900 mb-1.5">Simulated Priority Rankings</div>
              <div className="grid gap-1.5">
                {result.ranked_incidents.map((r) => (
                  <div
                    key={r.incident_id}
                    className="flex items-center justify-between rounded border border-slate-200 px-3 py-1.5"
                  >
                    <span className="font-mono font-semibold">
                      #{r.simulated_rank} {r.incident_code} — {r.title}
                    </span>
                    <Badge variant={r.simulated_tier === "critical" ? "critical" : "moderate"}>
                      {r.simulated_score.toFixed(1)} ({r.simulated_tier})
                    </Badge>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <div className="font-bold text-slate-900 mb-1.5">
                Simulated CP-SAT Assignments ({result.simulated_plan.assignments.length})
              </div>
              <div className="space-y-1.5">
                {result.simulated_plan.assignments.map((a) => (
                  <div key={a.id} className="rounded border border-slate-200 bg-slate-50 p-2">
                    <span className="font-mono font-semibold">{a.resource_code}</span> →{" "}
                    <span className="font-mono font-semibold">{a.incident_code}</span> ·{" "}
                    {a.estimated_travel_minutes} min ({a.travel_source}) ·{" "}
                    <span className="text-slate-600">{String(a.explanation?.summary_text ?? "")}</span>
                  </div>
                ))}
              </div>
            </div>

            {result.simulated_plan.unmet_demands.length > 0 && (
              <div className="rounded border border-amber-300 bg-amber-50 p-3">
                <div className="font-bold text-amber-900 mb-1">
                  Simulated Unmet Shortages ({result.simulated_plan.unmet_demands.length})
                </div>
                {result.simulated_plan.unmet_demands.map((u, idx) => (
                  <div key={idx} className="text-amber-900">
                    {u.incident_code}: Shortfall {u.unmet_quantity} x {u.required_capability_code} —{" "}
                    {u.explanation}
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
