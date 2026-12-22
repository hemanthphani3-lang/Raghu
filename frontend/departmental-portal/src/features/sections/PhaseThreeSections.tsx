import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Boxes,
  CheckCircle2,
  Cpu,
  Gauge,
  GitCompareArrows,
  Plus,
  RefreshCw,
  ShieldAlert,
  Truck,
} from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/features/auth/AuthContext";
import type { ResourceStatus } from "@shared/contracts/pravah-contracts";
import { formatUtcTimestamp, normalizeApiError } from "@shared/utils/error-parser";

export function ResourceManagementSection() {
  const { authContext, api } = useAuth();
  const queryClient = useQueryClient();
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [selectedIncidentId, setSelectedIncidentId] = useState<string>("");

  // Add resource state (always owned by caller's department)
  const [newCode, setNewCode] = useState("");
  const [newName, setNewName] = useState("");
  const [newType, setNewType] = useState("fire_engine");
  const [newCapCode, setNewCapCode] = useState("fire_suppression");
  const [newQty, setNewQty] = useState("1");

  // Add/update requirement state for selected incident
  const [reqCap, setReqCap] = useState("fire_suppression");
  const [reqQty, setReqQty] = useState("1");

  const resourcesQuery = useQuery({
    queryKey: ["dept-resources-list", authContext?.department_id],
    queryFn: () => api.listResources(true),
  });

  const rankingsQuery = useQuery({
    queryKey: ["dept-urgency-rankings", authContext?.department_id],
    queryFn: () => api.getUrgencyRankings(true),
  });

  const activeIncidentId =
    selectedIncidentId || rankingsQuery.data?.items[0]?.incident_id || "";

  const reqQuery = useQuery({
    queryKey: ["dept-incident-requirements", activeIncidentId],
    queryFn: () => api.getIncidentRequirements(activeIncidentId),
    enabled: Boolean(activeIncidentId),
  });

  const refreshAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["dept-resources-list"] }),
      queryClient.invalidateQueries({ queryKey: ["dept-incident-requirements"] }),
      queryClient.invalidateQueries({ queryKey: ["dept-allocation-plans"] }),
    ]);
  };

  const toggleStatusMut = useMutation({
    mutationFn: ({ id, nextStatus }: { id: string; nextStatus: ResourceStatus }) =>
      api.updateResource(id, {
        status: nextStatus,
        trigger_reoptimization: true,
        notes: `Status toggled to ${nextStatus} via Departmental Resource Console`,
      }),
    onSuccess: async (updated) => {
      setActionError(null);
      setActionMsg(
        `Resource ${updated.resource_code} updated to ${updated.status} and allocation reoptimized.`,
      );
      await refreshAll();
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const createResMut = useMutation({
    mutationFn: () =>
      api.createResource({
        owner_department_id: authContext!.department_id!,
        resource_code: newCode.trim().toUpperCase(),
        name: newName.trim(),
        resource_type: newType,
        total_quantity: Math.max(1, Number.parseInt(newQty, 10) || 1),
        available_quantity: Math.max(1, Number.parseInt(newQty, 10) || 1),
        unit_label: "unit",
        home_station_name: `${authContext?.department_name} Staging`,
        home_location: { latitude: 17.7215, longitude: 83.285 },
        is_simulated: true,
        capabilities: [
          {
            capability_code: newCapCode,
            capability_name: newCapCode.replace(/_/g, " "),
            proficiency_level: 5,
            capacity_per_unit: 1,
            capacity_unit: "unit",
          },
        ],
      }),
    onSuccess: async (created) => {
      setActionError(null);
      setActionMsg(`Added prototype resource ${created.resource_code} for ${authContext?.department_name}.`);
      setNewCode("");
      setNewName("");
      await refreshAll();
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const updateReqMut = useMutation({
    mutationFn: () => {
      const existing = reqQuery.data ?? [];
      const qty = Math.max(1, Number.parseInt(reqQty, 10) || 1);
      const next = [
        ...existing
          .filter((r) => r.required_capability_code !== reqCap)
          .map((r) => ({
            required_capability_code: r.required_capability_code,
            required_quantity: r.required_quantity,
            priority_rank: r.priority_rank,
            capability_weight: r.capability_weight,
            notes: r.notes ?? undefined,
          })),
        {
          required_capability_code: reqCap,
          required_quantity: qty,
          priority_rank: 1,
          capability_weight: 1.5,
          notes: "Confirmed via Departmental Demand Console",
        },
      ];
      return api.updateIncidentRequirements(activeIncidentId, {
        requirements: next,
        trigger_reoptimization: true,
      });
    },
    onSuccess: async () => {
      setActionError(null);
      setActionMsg("Incident resource demand confirmed and CP-SAT reallocation triggered.");
      await refreshAll();
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const resources = resourcesQuery.data ?? [];
  const ownDeptId = authContext?.department_id;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900">
            Resource Inventory & Demand Management
          </h2>
          <p className="text-sm text-slate-600">
            Manage <strong>{authContext?.department_name}</strong> capabilities and confirm incident
            demands (cross-department assets visible read-only when available).
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={refreshAll}>
          <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
          Refresh Inventory
        </Button>
      </div>

      {actionError && (
        <Alert variant="destructive">
          <div className="font-semibold">Resource Operation Error</div>
          <div>{actionError}</div>
        </Alert>
      )}
      {actionMsg && <Alert variant="success">{actionMsg}</Alert>}

      {/* Resource Inventory Table */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Boxes className="h-4 w-4 text-blue-600" />
            Authorized Fleet & Team Inventory ({resources.length})
          </CardTitle>
          <CardDescription>
            Records labeled <Badge variant="moderate">SIMULATED</Badge> represent demonstration units in
            Visakhapatnam; mutations immediately recalculate allocations without launching missions.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-500">
                <tr>
                  <th className="py-2 pr-3">Resource</th>
                  <th className="py-2 pr-3">Department</th>
                  <th className="py-2 pr-3">Capabilities (c_jk)</th>
                  <th className="py-2 pr-3">Qty (Avail/Total)</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {resources.map((res) => {
                  const isOwn = res.owner_department_id === ownDeptId;
                  return (
                    <tr key={res.id} className="align-top">
                      <td className="py-2.5 pr-3">
                        <div className="font-semibold text-slate-900">
                          {res.resource_code}{" "}
                          {res.is_simulated && <Badge variant="moderate">SIMULATED</Badge>}
                        </div>
                        <div className="text-slate-600">{res.name}</div>
                        <div className="text-[11px] text-slate-400">
                          {res.home_station_name || "Station GPS Set"}
                        </div>
                      </td>
                      <td className="py-2.5 pr-3 font-medium text-slate-700">
                        {res.owner_department_name || res.owner_department_code}
                      </td>
                      <td className="py-2.5 pr-3">
                        <div className="flex flex-wrap gap-1">
                          {res.capabilities.map((cap) => (
                            <Badge key={cap.id} variant="neutral">
                              {cap.capability_code} ({cap.capacity_per_unit}/{cap.capacity_unit})
                            </Badge>
                          ))}
                        </div>
                      </td>
                      <td className="py-2.5 pr-3 font-mono">
                        {res.available_quantity}/{res.total_quantity} {res.unit_label}
                        {res.active_commitments_count > 0 && (
                          <div className="text-[10px] text-amber-700">
                            {res.active_commitments_count} committed
                          </div>
                        )}
                      </td>
                      <td className="py-2.5 pr-3">
                        <Badge
                          variant={
                            res.status === "available"
                              ? "success"
                              : res.status === "offline" || res.status === "maintenance"
                                ? "critical"
                                : "moderate"
                          }
                        >
                          {res.status}
                        </Badge>
                      </td>
                      <td className="py-2.5">
                        {isOwn ? (
                          <div className="flex flex-wrap gap-1.5">
                            {res.status === "available" ? (
                              <Button
                                size="sm"
                                variant="outline"
                                disabled={toggleStatusMut.isPending}
                                onClick={() =>
                                  toggleStatusMut.mutate({ id: res.id, nextStatus: "offline" })
                                }
                              >
                                Mark Unavailable
                              </Button>
                            ) : (
                              <Button
                                size="sm"
                                variant="outline"
                                disabled={toggleStatusMut.isPending}
                                onClick={() =>
                                  toggleStatusMut.mutate({ id: res.id, nextStatus: "available" })
                                }
                              >
                                Restore Available
                              </Button>
                            )}
                          </div>
                        ) : (
                          <span className="text-[11px] text-slate-400">Read-only (other dept)</span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        {/* Incident Demand Editor */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Confirm / Edit Incident Resource Demand (d_ik)</CardTitle>
            <CardDescription>
              Provisional template demands may be adjusted here per authorized incident.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div>
              <Label>Target Incident</Label>
              <select
                className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2.5 py-2 text-xs"
                value={activeIncidentId}
                onChange={(e) => setSelectedIncidentId(e.target.value)}
              >
                {(rankingsQuery.data?.items ?? []).map((item) => (
                  <option key={item.incident_id} value={item.incident_id}>
                    #{item.ranking_position} {item.incident_code} — {item.title}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-1.5">
              {(reqQuery.data ?? []).map((req) => (
                <div
                  key={req.id}
                  className="flex items-center justify-between rounded border border-slate-200 bg-slate-50 px-3 py-2"
                >
                  <div>
                    <span className="font-mono font-semibold">{req.required_capability_code}</span>
                    <span className="ml-2 text-slate-500">({req.source})</span>
                  </div>
                  <Badge variant="operational">Qty {req.required_quantity}</Badge>
                </div>
              ))}
            </div>

            <div className="grid grid-cols-3 gap-2 pt-2">
              <select
                className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs"
                value={reqCap}
                onChange={(e) => setReqCap(e.target.value)}
              >
                <option value="fire_suppression">fire_suppression</option>
                <option value="structural_extrication">structural_extrication</option>
                <option value="ambulance_als">ambulance_als</option>
                <option value="field_trauma_triage">field_trauma_triage</option>
                <option value="traffic_perimeter">traffic_perimeter</option>
                <option value="heavy_road_recovery">heavy_road_recovery</option>
                <option value="mass_evacuation_bus">mass_evacuation_bus</option>
                <option value="feeder_isolation_crew">feeder_isolation_crew</option>
              </select>
              <Input
                type="number"
                min={1}
                max={20}
                value={reqQty}
                onChange={(e) => setReqQty(e.target.value)}
              />
              <Button
                size="sm"
                disabled={!activeIncidentId || updateReqMut.isPending}
                onClick={() => updateReqMut.mutate()}
              >
                Confirm Demand
              </Button>
            </div>
          </CardContent>
        </Card>

        {/* Add Resource Card */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-1.5 text-base">
              <Plus className="h-4 w-4 text-blue-600" /> Register Prototype Departmental Resource
            </CardTitle>
            <CardDescription>
              Creates a simulated planning asset scoped strictly to {authContext?.department_name}.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-2">
              <div>
                <Label>Resource Code</Label>
                <Input
                  placeholder="SIM-DEPT-UNIT-99"
                  value={newCode}
                  onChange={(e) => setNewCode(e.target.value)}
                />
              </div>
              <div>
                <Label>Unit Name</Label>
                <Input
                  placeholder="Rapid Response Vehicle"
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                />
              </div>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <div>
                <Label>Capability</Label>
                <select
                  className="mt-1 w-full rounded-md border border-slate-300 bg-white px-2 py-2 text-xs"
                  value={newCapCode}
                  onChange={(e) => setNewCapCode(e.target.value)}
                >
                  <option value="traffic_perimeter">traffic_perimeter</option>
                  <option value="fire_suppression">fire_suppression</option>
                  <option value="ambulance_als">ambulance_als</option>
                  <option value="heavy_road_recovery">heavy_road_recovery</option>
                  <option value="feeder_isolation_crew">feeder_isolation_crew</option>
                </select>
              </div>
              <div>
                <Label>Type</Label>
                <Input value={newType} onChange={(e) => setNewType(e.target.value)} />
              </div>
              <div>
                <Label>Quantity</Label>
                <Input type="number" min={1} value={newQty} onChange={(e) => setNewQty(e.target.value)} />
              </div>
            </div>
            <Button
              size="sm"
              disabled={!newCode.trim() || !newName.trim() || createResMut.isPending}
              onClick={() => createResMut.mutate()}
            >
              Add Resource Record
            </Button>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export function AllocationCentreSection() {
  const { authContext, api } = useAuth();
  const queryClient = useQueryClient();
  const [selectedIncidentId, setSelectedIncidentId] = useState<string>("");
  const [severity, setSeverity] = useState<number>(4);
  const [threatToLife, setThreatToLife] = useState<number>(4);
  const [affectedPop, setAffectedPop] = useState<number>(3);
  const [escalation, setEscalation] = useState<number>(3);
  const [verifyChecked, setVerifyChecked] = useState<boolean>(true);
  const [reviewReason, setReviewReason] = useState<string>(
    "Verified urgency factors, constraints, and road travel feasibility for planning.",
  );
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [selectedPlanId, setSelectedPlanId] = useState<string | null>(null);

  const rankingsQuery = useQuery({
    queryKey: ["dept-urgency-rankings", authContext?.department_id],
    queryFn: () => api.getUrgencyRankings(true),
    refetchInterval: 20000,
  });

  const plansQuery = useQuery({
    queryKey: ["dept-allocation-plans", authContext?.department_id],
    queryFn: () => api.listAllocationPlans(10),
    refetchInterval: 20000,
  });

  const rankedItems = rankingsQuery.data?.items ?? [];
  const activeIncident =
    rankedItems.find((i) => i.incident_id === selectedIncidentId) ?? rankedItems[0] ?? null;

  useEffect(() => {
    if (activeIncident) {
      const rf = activeIncident.breakdown.raw_factors;
      setSeverity(typeof rf.severity === "number" ? rf.severity : 3);
      setThreatToLife(typeof rf.threat_to_life === "number" ? rf.threat_to_life : 3);
      setAffectedPop(typeof rf.affected_population === "number" ? rf.affected_population : 2);
      setEscalation(typeof rf.escalation_potential === "number" ? rf.escalation_potential : 2);
    }
  }, [activeIncident?.incident_id]);

  const plans = plansQuery.data ?? [];
  const activePlan = plans.find((p) => p.id === selectedPlanId) ?? plans[0] ?? null;

  const compareQuery = useQuery({
    queryKey: ["dept-plan-compare", activePlan?.id, activePlan?.parent_plan_id],
    queryFn: () => api.compareAllocationPlans(activePlan!.id, activePlan?.parent_plan_id ?? undefined),
    enabled: Boolean(activePlan?.id),
  });

  const refreshAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["dept-urgency-rankings"] }),
      queryClient.invalidateQueries({ queryKey: ["dept-allocation-plans"] }),
      queryClient.invalidateQueries({ queryKey: ["dept-plan-compare"] }),
    ]);
  };

  const assessMut = useMutation({
    mutationFn: () =>
      api.assessIncidentUrgency({
        incident_id: activeIncident!.incident_id,
        factors: {
          severity,
          threat_to_life: threatToLife,
          affected_population: affectedPop,
          escalation_potential: escalation,
          notes: `MCDA review by ${authContext?.full_name}`,
        },
        is_verified: verifyChecked,
        trigger_reoptimization: true,
      }),
    onSuccess: async (res) => {
      setActionError(null);
      setActionMsg(
        `Updated WSM Urgency for ${res.incident_code}: ${res.urgency_score.toFixed(1)} (${res.priority_tier}, rank #${res.ranking_position}) and reoptimized allocations.`,
      );
      await refreshAll();
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const optimizeMut = useMutation({
    mutationFn: () =>
      api.optimizeAllocationPlan({
        trigger_event: `manual_optimize_by_${authContext?.profile?.department?.code ?? "dept"}`,
        include_simulated: true,
        refresh_travel_matrix: true,
      }),
    onSuccess: async (plan) => {
      setActionError(null);
      setSelectedPlanId(plan.id);
      setActionMsg(
        `Generated CP-SAT Plan v${plan.plan_version} (${plan.solver_status}, ${plan.assignments.length} assignments, ${plan.unmet_demands.length} unmet).`,
      );
      await refreshAll();
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const reviewMut = useMutation({
    mutationFn: (decision: "accepted_for_planning" | "rejected" | "revision_requested") =>
      api.reviewAllocationPlan(activePlan!.id, {
        decision,
        reason: reviewReason.trim() || "Reviewed via Departmental Allocation Centre",
      }),
    onSuccess: async (rev) => {
      setActionError(null);
      setActionMsg(
        `Plan review saved (${rev.decision}). Note: creates_rescue_mission=${String(rev.creates_rescue_mission)} — field deployment awaits Phase 4 authorization.`,
      );
      await refreshAll();
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900">
            MCDA Urgency & CP-SAT Allocation Centre
          </h2>
          <p className="text-sm text-slate-600">
            Score incidents via Weighted Sum Model ($U = 100(0.35S + 0.30L + 0.15P + 0.10E + 0.10W)$),
            run Google OR-Tools CP-SAT over OSRM road travel times, and record human planning review.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button
            size="sm"
            disabled={optimizeMut.isPending}
            onClick={() => optimizeMut.mutate()}
          >
            <Cpu className="mr-1.5 h-3.5 w-3.5" />
            {optimizeMut.isPending ? "Running CP-SAT..." : "Run Joint CP-SAT Optimization"}
          </Button>
          <Button variant="outline" size="sm" onClick={refreshAll}>
            <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
            Refresh
          </Button>
        </div>
      </div>

      {actionError && (
        <Alert variant="destructive">
          <div className="font-semibold">Decision Engine Notice</div>
          <div>{actionError}</div>
        </Alert>
      )}
      {actionMsg && <Alert variant="success">{actionMsg}</Alert>}

      {/* Prototype Governance Banner */}
      <Alert variant="warning">
        <strong>Human-In-The-Loop Boundary:</strong> Urgency bands and weights are prototype calibration
        parameters. Accepting an allocation plan here confirms planning recommendations only and{" "}
        <strong>never</strong> automatically launches rescue missions (Phase 4).
      </Alert>

      {/* Panel 1: MCDA Ranked Incidents & 0-5 Factor Assessment */}
      <div className="grid gap-4 lg:grid-cols-12">
        <Card className="lg:col-span-6">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Gauge className="h-4 w-4 text-blue-600" />
              MCDA Priority Ranking ({rankedItems.length})
            </CardTitle>
            <CardDescription>
              Select an incident to inspect factor contributions and adjust 0–5 verified parameters.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {rankedItems.map((item) => {
              const isSelected = activeIncident?.incident_id === item.incident_id;
              return (
                <button
                  key={item.incident_id}
                  type="button"
                  onClick={() => setSelectedIncidentId(item.incident_id)}
                  className={`w-full rounded-md border p-3 text-left transition ${
                    isSelected
                      ? "border-blue-600 bg-blue-50/60"
                      : "border-slate-200 bg-white hover:bg-slate-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-slate-900">
                      #{item.ranking_position} {item.incident_code}{" "}
                      {item.is_simulated && <Badge variant="moderate">SIM</Badge>}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <Badge
                        variant={
                          item.priority_tier === "critical" || item.priority_tier === "high"
                            ? "critical"
                            : "moderate"
                        }
                      >
                        {item.urgency_score.toFixed(1)} · {item.priority_tier.toUpperCase()}
                      </Badge>
                      <Badge variant={item.is_verified ? "success" : "neutral"}>
                        {item.breakdown.verification_status}
                      </Badge>
                    </div>
                  </div>
                  <div className="mt-1 text-xs font-medium text-slate-700">{item.title}</div>
                  <div className="mt-1 text-[11px] text-slate-500">
                    S={item.breakdown.raw_factors.severity ?? "?"} · L=
                    {item.breakdown.raw_factors.threat_to_life ?? "?"} · P=
                    {item.breakdown.raw_factors.affected_population ?? "?"} · E=
                    {item.breakdown.raw_factors.escalation_potential ?? "?"} · Wait=
                    {item.breakdown.waiting_minutes_elapsed.toFixed(0)}m
                    {item.breakdown.unknown_factors.length > 0 && (
                      <span className="ml-1 text-amber-700">
                        (Unknown: {item.breakdown.unknown_factors.join(", ")})
                      </span>
                    )}
                  </div>
                </button>
              );
            })}
          </CardContent>
        </Card>

        <Card className="lg:col-span-6">
          <CardHeader>
            <CardTitle className="text-base">
              Urgency Factor Editor {activeIncident ? `(${activeIncident.incident_code})` : ""}
            </CardTitle>
            <CardDescription>
              Waiting time factor (W) updates automatically from first valid citizen report timestamp.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            {activeIncident ? (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <Label>Severity (0–5) [35%]</Label>
                    <Input
                      type="number"
                      min={0}
                      max={5}
                      value={severity}
                      onChange={(e) => setSeverity(Math.min(5, Math.max(0, Number(e.target.value))))}
                    />
                  </div>
                  <div>
                    <Label>Threat to Life (0–5) [30%]</Label>
                    <Input
                      type="number"
                      min={0}
                      max={5}
                      value={threatToLife}
                      onChange={(e) =>
                        setThreatToLife(Math.min(5, Math.max(0, Number(e.target.value))))
                      }
                    />
                  </div>
                  <div>
                    <Label>Affected Population (0–5) [15%]</Label>
                    <Input
                      type="number"
                      min={0}
                      max={5}
                      value={affectedPop}
                      onChange={(e) =>
                        setAffectedPop(Math.min(5, Math.max(0, Number(e.target.value))))
                      }
                    />
                  </div>
                  <div>
                    <Label>Escalation Potential (0–5) [10%]</Label>
                    <Input
                      type="number"
                      min={0}
                      max={5}
                      value={escalation}
                      onChange={(e) =>
                        setEscalation(Math.min(5, Math.max(0, Number(e.target.value))))
                      }
                    />
                  </div>
                </div>
                <label className="flex items-center gap-2 text-xs text-slate-700">
                  <input
                    type="checkbox"
                    checked={verifyChecked}
                    onChange={(e) => setVerifyChecked(e.target.checked)}
                  />
                  Mark urgency factors as human-verified operational inputs
                </label>
                <div className="rounded bg-slate-50 p-2.5 text-[11px] text-slate-600">
                  <strong>Latest Contributions:</strong>{" "}
                  {Object.entries(activeIncident.breakdown.weighted_contributions)
                    .map(([k, v]) => `${k}: ${Number(v).toFixed(2)}`)
                    .join(" · ")}
                </div>
                <Button
                  size="sm"
                  disabled={assessMut.isPending}
                  onClick={() => assessMut.mutate()}
                >
                  Save Assessment & Reoptimize Allocations
                </Button>
              </>
            ) : (
              <div className="text-slate-500">Select an incident to score.</div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* Panel 2: Allocation Plan Results, Explanations, Unmet Demand & Human Review */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2 text-base">
                <GitCompareArrows className="h-4 w-4 text-blue-600" />
                {activePlan
                  ? `CP-SAT Plan v${activePlan.plan_version} — ${activePlan.solver_status}`
                  : "No Allocation Plan Generated Yet"}
              </CardTitle>
              <CardDescription>
                {activePlan
                  ? `Triggered by '${activePlan.trigger_event}' · Z1 Unmet=${activePlan.z1_unmet_demand} · Z2 Travel=${activePlan.z2_travel_cost_seconds}s · Z3 Churn=${activePlan.z3_churn_count} · Review=${activePlan.review_status}`
                  : "Click 'Run Joint CP-SAT Optimization' above to generate recommendations."}
              </CardDescription>
            </div>
            {plans.length > 0 && (
              <select
                className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                value={activePlan?.id ?? ""}
                onChange={(e) => setSelectedPlanId(e.target.value)}
              >
                {plans.map((p) => (
                  <option key={p.id} value={p.id}>
                    Plan v{p.plan_version} ({p.solver_status} · {formatUtcTimestamp(p.created_at)})
                  </option>
                ))}
              </select>
            )}
          </div>
        </CardHeader>
        {activePlan && (
          <CardContent className="space-y-5 text-xs">
            {/* Recommended Assignments */}
            <div className="overflow-x-auto">
              <table className="w-full text-left">
                <thead className="border-b border-slate-200 text-slate-500">
                  <tr>
                    <th className="py-2 pr-3">Incident</th>
                    <th className="py-2 pr-3">Resource Recommended</th>
                    <th className="py-2 pr-3">Capabilities Served</th>
                    <th className="py-2 pr-3">Travel Time & Source</th>
                    <th className="py-2 pr-3">Change</th>
                    <th className="py-2">Model Explanation</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {activePlan.assignments.map((a) => (
                    <tr key={a.id} className="align-top">
                      <td className="py-2.5 pr-3 font-medium">
                        <div className="font-mono text-slate-900">{a.incident_code}</div>
                        <div className="text-[11px] text-slate-500">
                          Urgency {a.incident_urgency_score?.toFixed(1) ?? "—"}
                        </div>
                      </td>
                      <td className="py-2.5 pr-3">
                        <div className="flex items-center gap-1 font-semibold text-slate-900">
                          <Truck className="h-3.5 w-3.5 text-blue-600" />
                          {a.resource_code}
                        </div>
                        <div className="text-[11px] text-slate-500">
                          Qty {a.assigned_quantity} · {a.assigned_department_code}
                        </div>
                      </td>
                      <td className="py-2.5 pr-3">
                        {a.served_capabilities.map((sc) => (
                          <Badge key={sc.capability_code} variant="operational" className="mr-1 mb-1">
                            {sc.capability_code} (+{sc.capacity_contributed})
                          </Badge>
                        ))}
                      </td>
                      <td className="py-2.5 pr-3 font-mono">
                        <div>
                          {a.estimated_travel_minutes ?? "—"} min (
                          {a.travel_distance_m ? `${(a.travel_distance_m / 1000).toFixed(1)} km` : "—"})
                        </div>
                        <Badge
                          variant={a.travel_source === "osrm_live" ? "success" : "moderate"}
                          className="mt-0.5"
                        >
                          {a.travel_source}
                        </Badge>
                      </td>
                      <td className="py-2.5 pr-3">
                        <Badge variant={a.change_type === "added" || a.change_type === "reassigned" ? "moderate" : "neutral"}>
                          {a.change_type}
                        </Badge>
                      </td>
                      <td className="py-2.5 max-w-md text-[11px] text-slate-700">
                        {String(a.explanation?.summary_text ?? "")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Unmet Demand & Cross-Dept / External Suggestions */}
            {activePlan.unmet_demands.length > 0 && (
              <div className="rounded-md border border-amber-300 bg-amber-50 p-3 space-y-2">
                <div className="flex items-center gap-1.5 font-bold text-amber-900">
                  <AlertTriangle className="h-4 w-4" />
                  Unmet Resource Demand & Escalation Recommendations ({activePlan.unmet_demands.length})
                </div>
                {activePlan.unmet_demands.map((u, idx) => (
                  <div key={`${u.incident_id}-${u.required_capability_code}-${idx}`} className="rounded bg-white p-2.5 border border-amber-200">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-900">
                        {u.incident_code}: Shortfall of {u.unmet_quantity} x{" "}
                        <code>{u.required_capability_code}</code> ({u.served_quantity}/{u.required_quantity} covered)
                      </span>
                      <Badge variant="critical">{u.shortage_severity} shortage</Badge>
                    </div>
                    <p className="mt-1 text-slate-700">{u.explanation}</p>
                    {u.cross_department_suggestions.length > 0 && (
                      <div className="mt-1 text-[11px] text-blue-800">
                        Cross-department options:{" "}
                        {u.cross_department_suggestions
                          .map((s) => `${s.department_name} (${s.available_capacity} avail)`)
                          .join("; ")}
                      </div>
                    )}
                    {u.external_escalation_recommended && (
                      <div className="mt-1 flex items-center gap-1 text-[11px] font-semibold text-red-700">
                        <ShieldAlert className="h-3.5 w-3.5" /> External Agency Assistance Recommended
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}

            {/* Plan Comparison Summary */}
            {compareQuery.data && compareQuery.data.assignment_diffs.length > 0 && (
              <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                <div className="font-bold text-slate-800 mb-1">
                  Comparison vs Baseline Plan v{compareQuery.data.baseline_version ?? "0"}
                </div>
                <div className="text-[11px] text-slate-600 mb-2">
                  {compareQuery.data.summary_notes.join(" ")}
                </div>
                <div className="flex flex-wrap gap-2">
                  {compareQuery.data.assignment_diffs.map((d, i) => (
                    <Badge key={i} variant="neutral">
                      {d.change_type}: {d.resource_code} → {d.incident_code}
                    </Badge>
                  ))}
                </div>
              </div>
            )}

            {/* Human Review Approval Gate (Zero Auto-Dispatch) */}
            <div className="rounded-md border border-slate-200 p-3 space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-bold text-slate-900">
                  Authorized Human Planning Review (Status: {activePlan.review_status})
                </span>
                <Badge variant={activePlan.review_status === "accepted_for_planning" ? "success" : "moderate"}>
                  creates_rescue_mission = false
                </Badge>
              </div>
              <Input
                value={reviewReason}
                onChange={(e) => setReviewReason(e.target.value)}
                placeholder="Authorized review rationale..."
              />
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  disabled={reviewMut.isPending}
                  onClick={() => reviewMut.mutate("accepted_for_planning")}
                >
                  <CheckCircle2 className="mr-1.5 h-3.5 w-3.5" />
                  Accept Plan for Planning
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={reviewMut.isPending}
                  onClick={() => reviewMut.mutate("revision_requested")}
                >
                  Request Revision
                </Button>
                <Button
                  size="sm"
                  variant="destructive"
                  disabled={reviewMut.isPending}
                  onClick={() => reviewMut.mutate("rejected")}
                >
                  Reject Plan
                </Button>
              </div>
            </div>
          </CardContent>
        )}
      </Card>
    </div>
  );
}
