import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Compass,
  MapPin,
  RefreshCw,
  ShieldAlert,
  UserCheck,
  Users,
} from "lucide-react";
import { PendingModuleNotice } from "@/components/PendingModuleNotice";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/features/auth/AuthContext";
import type {
  HazardType,
  IncidentInboxItem,
  SeverityLevel,
} from "@shared/contracts/pravah-contracts";
import { formatUtcTimestamp, normalizeApiError } from "@shared/utils/error-parser";

const HAZARD_OPTIONS: Array<{ value: HazardType; label: string }> = [
  { value: "fire", label: "Fire / Smoke" },
  { value: "laboratory_industrial_fire", label: "Laboratory / Industrial Fire" },
  { value: "explosion", label: "Explosion Hazard" },
  { value: "traffic_accident", label: "Road Accident" },
  { value: "transport_emergency", label: "Transport Emergency" },
  { value: "medical_emergency", label: "Medical Emergency" },
  { value: "power_outage", label: "Electrical Hazard" },
  { value: "structural_collapse", label: "Structural Hazard" },
  { value: "public_safety", label: "Public Safety Emergency" },
  { value: "chemical_hazmat", label: "Chemical / Hazmat" },
  { value: "flood", label: "Flood / Waterlogging" },
  { value: "cyclone", label: "Cyclone / Storm Surge" },
  { value: "other", label: "Other / Unidentified" },
];

export function IncidentManagementSection() {
  const { authContext, api } = useAuth();
  const queryClient = useQueryClient();
  const [unclaimedOnly, setUnclaimedOnly] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  // Location / Classification override / Supporting form states
  const [corrLat, setCorrLat] = useState("");
  const [corrLon, setCorrLon] = useState("");
  const [corrReason, setCorrReason] = useState("");
  const [overrideCat, setOverrideCat] = useState<HazardType>("fire");
  const [overrideSev, setOverrideSev] = useState<SeverityLevel>("high");
  const [overrideReason, setOverrideReason] = useState("");
  const [supportDeptId, setSupportDeptId] = useState("");
  const [supportRole, setSupportRole] = useState("Traffic corridor & perimeter assistance");
  const [verifyNotes, setVerifyNotes] = useState("Verified against citizen evidence and GPS context.");

  const inboxQuery = useQuery({
    queryKey: ["dept-incident-inbox", authContext?.department_id, unclaimedOnly],
    queryFn: () => api.getIncidentInbox(unclaimedOnly ? { unclaimed_only: true } : undefined),
    refetchInterval: 15000,
  });

  const deptsQuery = useQuery({
    queryKey: ["dept-active-list"],
    queryFn: () => api.listActiveDepartments(),
  });

  const items = inboxQuery.data?.items ?? [];
  const activeSelectedId = selectedId ?? items[0]?.incident.id ?? null;

  const detailQuery = useQuery({
    queryKey: ["dept-incident-detail", activeSelectedId],
    queryFn: () => api.getIncidentDetail(activeSelectedId!),
    enabled: Boolean(activeSelectedId),
  });

  useEffect(() => {
    const det = detailQuery.data?.incident;
    if (det) {
      setOverrideCat(det.hazard_type);
      setOverrideSev(det.severity_level);
      if (det.centroid_location) {
        setCorrLat(String(det.centroid_location.latitude));
        setCorrLon(String(det.centroid_location.longitude));
      }
    }
  }, [detailQuery.data?.incident]);

  const refreshAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["dept-incident-inbox"] }),
      queryClient.invalidateQueries({ queryKey: ["dept-incident-detail"] }),
      queryClient.invalidateQueries({ queryKey: ["dept-notifications-feed"] }),
    ]);
  };

  const claimMut = useMutation({
    mutationFn: (incId: string) => api.claimIncident(incId, "Claimed via departmental command inbox"),
    onSuccess: async () => {
      setActionError(null);
      setActionMessage("Incident claimed atomically. Other participating departments have been notified.");
      await refreshAll();
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const ackMut = useMutation({
    mutationFn: (incId: string) => api.acknowledgeIncident(incId),
    onSuccess: async () => {
      setActionError(null);
      setActionMessage("Alert acknowledged for your department.");
      await refreshAll();
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const verifyMut = useMutation({
    mutationFn: (incId: string) =>
      api.verifyIncident(incId, {
        verification_notes: verifyNotes.trim() || "Verified by duty dispatcher.",
        severity_level: overrideSev,
      }),
    onSuccess: async () => {
      setActionError(null);
      setActionMessage("Incident marked human-verified for Phase 3 operational readiness.");
      await refreshAll();
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const locMut = useMutation({
    mutationFn: (incId: string) =>
      api.correctIncidentLocation(incId, {
        corrected_location: {
          latitude: Number.parseFloat(corrLat),
          longitude: Number.parseFloat(corrLon),
        },
        correction_reason: corrReason.trim() || "Verified dispatcher GPS correction",
      }),
    onSuccess: async () => {
      setActionError(null);
      setActionMessage("Incident coordinates corrected and audit-logged.");
      setCorrReason("");
      await refreshAll();
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const classMut = useMutation({
    mutationFn: (incId: string) =>
      api.overrideIncidentClassification(incId, {
        primary_category: overrideCat,
        severity_level: overrideSev,
        reason: overrideReason.trim() || "Corrected classification by duty officer",
        re_evaluate_routing: true,
      }),
    onSuccess: async () => {
      setActionError(null);
      setActionMessage("Classification updated and deterministic routing re-evaluated.");
      setOverrideReason("");
      await refreshAll();
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const supportMut = useMutation({
    mutationFn: (incId: string) =>
      api.requestSupportingDepartment(incId, {
        department_id: supportDeptId,
        support_role: supportRole.trim() || "Supporting emergency unit",
        notes: "Requested from departmental incident workspace",
      }),
    onSuccess: async () => {
      setActionError(null);
      setActionMessage(
        "Supporting department alerted via centralized policy (Police auto-notified if Fire or Transport added).",
      );
      await refreshAll();
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const detail = detailQuery.data;
  const inc = detail?.incident;
  const otherDepartments = (deptsQuery.data?.items ?? []).filter(
    (d) => d.id !== authContext?.department_id,
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900">
            Active Incident Inbox & Triage
          </h2>
          <p className="text-sm text-slate-600">
            Departmental queue scoped strictly to <strong>{authContext?.department_name}</strong>{" "}
            and authorized broadcast alerts.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant={unclaimedOnly ? "default" : "outline"}
            size="sm"
            onClick={() => setUnclaimedOnly((v) => !v)}
          >
            {unclaimedOnly ? "Showing Unclaimed Only" : "Filter: Unclaimed Broadcasts"}
          </Button>
          <Button variant="outline" size="sm" onClick={refreshAll}>
            <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
            Refresh
          </Button>
        </div>
      </div>

      {/* Summary Badges */}
      <div className="grid gap-3 sm:grid-cols-3">
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="text-xs font-semibold uppercase">
              Visible Incidents
            </CardDescription>
            <CardTitle className="font-mono text-2xl">{inboxQuery.data?.total_count ?? 0}</CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="text-xs font-semibold uppercase">
              Unclaimed Broadcasts
            </CardDescription>
            <CardTitle className="font-mono text-2xl text-amber-600">
              {inboxQuery.data?.unclaimed_broadcast_count ?? 0}
            </CardTitle>
          </CardHeader>
        </Card>
        <Card>
          <CardHeader className="pb-1">
            <CardDescription className="text-xs font-semibold uppercase">
              Unacknowledged Alerts
            </CardDescription>
            <CardTitle className="font-mono text-2xl text-red-600">
              {inboxQuery.data?.unacknowledged_count ?? 0}
            </CardTitle>
          </CardHeader>
        </Card>
      </div>

      {actionError && (
        <Alert variant="destructive">
          <div className="font-semibold">Operation Failed</div>
          <div>{actionError}</div>
        </Alert>
      )}
      {actionMessage && (
        <Alert variant="success">
          <div className="font-semibold">Command Updated</div>
          <div>{actionMessage}</div>
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left column: Inbox list */}
        <div className="space-y-3 lg:col-span-5">
          {inboxQuery.isLoading ? (
            <Card>
              <CardContent className="py-8 text-center text-sm text-slate-500">
                Loading departmental incident inbox...
              </CardContent>
            </Card>
          ) : items.length === 0 ? (
            <Card>
              <CardContent className="py-8 text-center text-sm text-slate-500">
                No incidents matched your current filter for {authContext?.department_name}.
              </CardContent>
            </Card>
          ) : (
            items.map((item: IncidentInboxItem) => {
              const selected = item.incident.id === activeSelectedId;
              return (
                <button
                  key={item.incident.id}
                  type="button"
                  onClick={() => setSelectedId(item.incident.id)}
                  className={`w-full rounded-lg border p-3.5 text-left transition ${
                    selected
                      ? "border-blue-600 bg-blue-50/50 ring-1 ring-blue-600"
                      : "border-slate-200 bg-white hover:border-slate-300"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-slate-700">
                      {item.incident.incident_code}
                    </span>
                    <div className="flex flex-wrap gap-1">
                      <Badge
                        variant={
                          item.incident.severity_level === "critical" ||
                          item.incident.severity_level === "extreme"
                            ? "critical"
                            : "moderate"
                        }
                      >
                        {item.incident.severity_level}
                      </Badge>
                      {item.is_auto_notified_to_viewer && (
                        <Badge variant="operational">Auto-Notified Police Rule</Badge>
                      )}
                      {item.requires_claim_action && <Badge variant="critical">Needs Claim</Badge>}
                    </div>
                  </div>
                  <div className="mt-1.5 text-sm font-semibold text-slate-900">
                    {item.incident.title}
                  </div>
                  <div className="mt-1 text-xs text-slate-600">
                    Category: <code>{item.incident.hazard_type}</code> &middot; Reports:{" "}
                    <strong>{item.report_count}</strong> &middot;{" "}
                    {item.lead_department_name
                      ? `Lead: ${item.lead_department_name}`
                      : "Unclaimed broadcast"}
                  </div>
                  {item.notification_reason && (
                    <div className="mt-1.5 rounded bg-slate-100 px-2 py-1 text-[11px] text-slate-700">
                      {item.notification_reason}
                    </div>
                  )}
                </button>
              );
            })
          )}
        </div>

        {/* Right column: Selected incident detail & controls */}
        <div className="space-y-4 lg:col-span-7">
          {!inc ? (
            <Card>
              <CardContent className="py-12 text-center text-sm text-slate-500">
                Select an incident from the inbox to inspect consolidated evidence, AI triage analysis, location accuracy, and claiming controls.
              </CardContent>
            </Card>
          ) : (
            <>
              <Card>
                <CardHeader>
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="font-mono text-xs text-slate-500">
                        {inc.incident_code} &middot; {formatUtcTimestamp(inc.last_reported_at)}
                      </div>
                      <CardTitle className="mt-1 text-lg">{inc.title}</CardTitle>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      <Badge variant="operational">{inc.status}</Badge>
                      {inc.requires_verification && (
                        <Badge variant="moderate">Needs Human Verification</Badge>
                      )}
                      {inc.outside_city_boundary && (
                        <Badge variant="critical">Outside Approx. City Boundary</Badge>
                      )}
                      {inc.location_uncertain && (
                        <Badge variant="moderate">Location Uncertain</Badge>
                      )}
                    </div>
                  </div>
                  {inc.summary && <CardDescription className="pt-1">{inc.summary}</CardDescription>}
                </CardHeader>
                <CardContent className="space-y-4 text-xs">
                  {/* Department lead & supporting badges */}
                  <div>
                    <div className="mb-1.5 font-semibold text-slate-800">
                      Participating Departments ({detail.department_states.length})
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {detail.department_states.map((ds) => (
                        <Badge key={ds.id} variant={ds.is_lead ? "success" : "neutral"}>
                          {ds.department_name} ({ds.is_lead ? "Lead" : ds.responsibility_role})
                          {ds.is_auto_notified ? " · Auto" : ""}
                          {ds.acknowledged_at ? " · Ack" : ""}
                        </Badge>
                      ))}
                    </div>
                  </div>

                  {/* Quick Claim / Acknowledge / Verify actions */}
                  <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-3">
                    {!detail.active_claim && (
                      <Button
                        size="sm"
                        disabled={claimMut.isPending}
                        onClick={() => claimMut.mutate(inc.id)}
                      >
                        <UserCheck className="mr-1.5 h-3.5 w-3.5" />
                        {claimMut.isPending ? "Claiming..." : "Claim Lead Ownership"}
                      </Button>
                    )}
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={ackMut.isPending}
                      onClick={() => ackMut.mutate(inc.id)}
                    >
                      <CheckCircle2 className="mr-1.5 h-3.5 w-3.5" />
                      Acknowledge Alert
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={verifyMut.isPending}
                      onClick={() => verifyMut.mutate(inc.id)}
                    >
                      <ShieldAlert className="mr-1.5 h-3.5 w-3.5" />
                      Mark Human-Verified
                    </Button>
                  </div>

                  {/* Location details */}
                  <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                    <div className="flex items-center gap-1.5 font-semibold text-slate-900">
                      <MapPin className="h-3.5 w-3.5 text-blue-600" />
                      Location & GPS Uncertainty
                    </div>
                    <div className="mt-1 font-mono text-slate-700">
                      {inc.centroid_location
                        ? `${inc.centroid_location.latitude.toFixed(5)}, ${inc.centroid_location.longitude.toFixed(5)}`
                        : "Coordinates unavailable — assistance required"}
                      {inc.location_uncertainty_m != null
                        ? ` (±${Math.round(inc.location_uncertainty_m)}m)`
                        : ""}
                    </div>
                    <div className="mt-1 text-slate-600">
                      Boundary check: <code>{inc.city_boundary_status}</code>
                    </div>
                  </div>

                  {/* AI Classification Summary & Conflicts */}
                  {detail.current_classification && (
                    <div className="rounded-md border border-slate-200 bg-slate-50 p-3">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-slate-900">
                          AI Classification Triage ({detail.current_classification.provider_name ?? detail.current_classification.model_name})
                        </span>
                        <Badge
                          variant={
                            detail.current_classification.requires_human_review
                              ? "moderate"
                              : "success"
                          }
                        >
                          {detail.current_classification.review_status}
                        </Badge>
                      </div>
                      <div className="mt-1 text-slate-700">
                        Primary: <code>{detail.current_classification.primary_category}</code> &middot;{" "}
                        Source: <code>{detail.current_classification.classification_source ?? "multimodal_llm"}</code>
                        {detail.current_classification.is_mock_provider ? " · [Mock Provider]" : ""}
                      </div>
                      {detail.current_classification.uncertainty_reason && (
                        <div className="mt-1 text-amber-800">
                          <AlertTriangle className="mr-1 inline h-3.5 w-3.5" />
                          {detail.current_classification.uncertainty_reason}
                        </div>
                      )}
                      {(detail.current_classification.evidence_conflicts ?? []).map((c, idx) => (
                        <div key={idx} className="mt-1 text-red-700">
                          Conflict: {c}
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Consolidated Report Provenance & Signed Photos */}
                  <div>
                    <div className="mb-2 font-semibold text-slate-800">
                      Consolidated Citizen Reports ({detail.associated_reports.length})
                    </div>
                    <div className="space-y-2">
                      {detail.associated_reports.map((assoc) => (
                        <div
                          key={assoc.report.id}
                          className="rounded-md border border-slate-200 bg-white p-2.5"
                        >
                          <div className="flex items-center justify-between text-[11px] text-slate-500">
                            <span>
                              Report {assoc.report.id.slice(0, 8)} ({assoc.link_method}
                              {assoc.is_primary_report ? " · primary" : ""})
                              {assoc.report.is_sos ? " · ONE-TAP SOS" : ""}
                            </span>
                            <span>{formatUtcTimestamp(assoc.report.reported_at)}</span>
                          </div>
                          <div className="mt-1 text-slate-800">
                            {assoc.report.raw_description || "No text narrative provided."}
                          </div>
                          {assoc.signed_photo_url && (
                            <div className="mt-2">
                              <div className="mb-1 flex items-center gap-1 text-[11px] font-medium text-blue-700">
                                <Camera className="h-3 w-3" /> Authorized Private Evidence Photo
                              </div>
                              <img
                                src={assoc.signed_photo_url}
                                alt="Civilian hazard evidence"
                                className="max-h-48 rounded border border-slate-200 object-contain"
                              />
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                </CardContent>
              </Card>

              {/* Correction & Supporting Request Controls */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-base">
                    Operator Verification, Corrections & Supporting Alerts
                  </CardTitle>
                </CardHeader>
                <CardContent className="grid gap-4 md:grid-cols-2">
                  {/* Location Correction */}
                  <div className="space-y-2 rounded-md border border-slate-200 p-3">
                    <div className="flex items-center gap-1.5 text-xs font-bold text-slate-800">
                      <Compass className="h-3.5 w-3.5 text-blue-600" /> Correct Location
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <div>
                        <Label htmlFor="corr-lat" className="text-[11px]">
                          Latitude
                        </Label>
                        <Input
                          id="corr-lat"
                          value={corrLat}
                          onChange={(e) => setCorrLat(e.target.value)}
                        />
                      </div>
                      <div>
                        <Label htmlFor="corr-lon" className="text-[11px]">
                          Longitude
                        </Label>
                        <Input
                          id="corr-lon"
                          value={corrLon}
                          onChange={(e) => setCorrLon(e.target.value)}
                        />
                      </div>
                    </div>
                    <Input
                      placeholder="Correction reason (min 3 chars)"
                      value={corrReason}
                      onChange={(e) => setCorrReason(e.target.value)}
                    />
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={locMut.isPending || !corrLat || !corrLon || corrReason.trim().length < 3}
                      onClick={() => locMut.mutate(inc.id)}
                    >
                      Save Location Correction
                    </Button>
                  </div>

                  {/* Classification Override */}
                  <div className="space-y-2 rounded-md border border-slate-200 p-3">
                    <div className="text-xs font-bold text-slate-800">Override Category & Verify</div>
                    <div className="grid grid-cols-2 gap-2">
                      <select
                        className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs"
                        value={overrideCat}
                        onChange={(e) => setOverrideCat(e.target.value as HazardType)}
                      >
                        {HAZARD_OPTIONS.map((o) => (
                          <option key={o.value} value={o.value}>
                            {o.label}
                          </option>
                        ))}
                      </select>
                      <select
                        className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs"
                        value={overrideSev}
                        onChange={(e) => setOverrideSev(e.target.value as SeverityLevel)}
                      >
                        <option value="low">low</option>
                        <option value="moderate">moderate</option>
                        <option value="high">high</option>
                        <option value="critical">critical</option>
                        <option value="extreme">extreme</option>
                      </select>
                    </div>
                    <Input
                      placeholder="Override justification..."
                      value={overrideReason}
                      onChange={(e) => setOverrideReason(e.target.value)}
                    />
                    <div className="flex flex-wrap gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={classMut.isPending || overrideReason.trim().length < 3}
                        onClick={() => classMut.mutate(inc.id)}
                      >
                        Apply Override & Route
                      </Button>
                      <Input
                        placeholder="Verification note"
                        value={verifyNotes}
                        onChange={(e) => setVerifyNotes(e.target.value)}
                      />
                    </div>
                  </div>

                  {/* Request Supporting Department */}
                  <div className="space-y-2 rounded-md border border-slate-200 p-3 md:col-span-2">
                    <div className="flex items-center gap-1.5 text-xs font-bold text-slate-800">
                      <Users className="h-3.5 w-3.5 text-blue-600" /> Request Supporting Department
                      (A01/A02 Auto-Police Policy Active)
                    </div>
                    <div className="grid gap-2 sm:grid-cols-3">
                      <select
                        className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-xs"
                        value={supportDeptId}
                        onChange={(e) => setSupportDeptId(e.target.value)}
                      >
                        <option value="">Select department...</option>
                        {otherDepartments.map((d) => (
                          <option key={d.id} value={d.id}>
                            {d.name}
                          </option>
                        ))}
                      </select>
                      <Input
                        value={supportRole}
                        onChange={(e) => setSupportRole(e.target.value)}
                        placeholder="Support role"
                      />
                      <Button
                        size="sm"
                        disabled={!supportDeptId || supportMut.isPending}
                        onClick={() => supportMut.mutate(inc.id)}
                      >
                        Send Support Alert
                      </Button>
                    </div>
                  </div>
                </CardContent>
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

export function ResourceManagementSection() {
  const { authContext } = useAuth();
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Resource Management</h2>
        <p className="text-sm text-slate-600">
          Fleet, capability tags, and availability ledger scoped strictly to{" "}
          <strong>{authContext?.department_name}</strong>.
        </p>
      </div>
      <PendingModuleNotice
        moduleName="Departmental Inventory & Transactional Availability Ledger"
        summary="Live resource reservations, status updates, and cross-department transfer approvals belong to Phase 3 & Phase 4."
        preparedCapabilities={[
          "RLS enforces own-department write isolation on public.resources",
          "Capability tagging and soft/committed reservation tokens modeled in DB",
          "Interdepartmental & external resource request schemas ready",
        ]}
        upcomingLibraries={["TanStack Table", "Zustand", "Zod"]}
      />
    </div>
  );
}

export function AllocationCentreSection() {
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Allocation Centre</h2>
        <p className="text-sm text-slate-600">
          Constraint-based CP-SAT dispatch plans and before-versus-after impact review.
        </p>
      </div>
      <PendingModuleNotice
        moduleName="MCDA Urgency & OR-Tools CP-SAT Allocation Plans"
        summary="Optimization solver runs, versioned plan diffs, and deployment authorization belong to Phase 3."
        preparedCapabilities={[
          "Phase 3 incident contracts exposed cleanly via GET /api/v1/incidents/{id}/phase3-contract",
          "Urgency configurations and MCDA factor breakdown schemas aligned",
          "Realtime publication registered for allocation_plans",
        ]}
        upcomingLibraries={["Recharts", "TanStack Table"]}
      />
    </div>
  );
}

export function RescueTeamTrackingSection() {
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Rescue Team Tracking</h2>
        <p className="text-sm text-slate-600">
          Field team assignments synced with the universal rescue team mobile app.
        </p>
      </div>
      <PendingModuleNotice
        moduleName="Universal Rescue Unit Telemetry & Mission Progress"
        summary="Live team dispatch, GPS telemetry streaming, and field mission updates belong to Phase 4."
        preparedCapabilities={[
          "Single universal rescue app architecture bound to rescue_personnel",
          "Realtime enabled on rescue_missions, mission_updates, location_updates",
          "PostGIS GIST spatial indexing ready for nearest-unit queries",
        ]}
        upcomingLibraries={["MapLibre GL JS", "Supabase Realtime"]}
      />
    </div>
  );
}

export function CommunicationSection() {
  const { authContext } = useAuth();
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">
          Interdepartmental Communication
        </h2>
        <p className="text-sm text-slate-600">
          Incident-scoped multi-agency coordination rooms and escalation logs for{" "}
          <strong>{authContext?.department_name}</strong>.
        </p>
      </div>
      <PendingModuleNotice
        moduleName="Real-Time Multi-Department Incident Chat & Transfer Approvals"
        summary="Full threaded interdepartmental messaging, assistance acceptance workflows, and resource-request approvals are scheduled for Phase 4."
        preparedCapabilities={[
          "communication_channels & messages PostgreSQL + Realtime RLS ready",
          "Supporting department notifications already dispatched via Incident Management",
        ]}
        upcomingLibraries={["Supabase Realtime", "React Hook Form"]}
      />
    </div>
  );
}

export function IncidentHistorySection() {
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Incident History</h2>
        <p className="text-sm text-slate-600">
          Closed incidents, report consolidation lineage, and after-action audit trail.
        </p>
      </div>
      <PendingModuleNotice
        moduleName="Resolved Incident Archive & Post-Incident Analytics"
        summary="Historical resolved incident browsing and after-action reporting unlock alongside full deployment lifecycle completion."
        preparedCapabilities={[
          "Full provenance retained in incident_report_associations & incident_processing_events",
          "Active Phase 2 inbox remains accessible under Incident Management",
        ]}
        upcomingLibraries={["TanStack Table", "Recharts"]}
      />
    </div>
  );
}

