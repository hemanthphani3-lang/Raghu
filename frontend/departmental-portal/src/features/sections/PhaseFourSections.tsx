import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Archive,
  Bell,
  Building2,
  CheckCircle2,
  Lock,
  MessageSquare,
  Navigation,
  Paperclip,
  Plus,
  Radio,
  RefreshCw,
  Send,
  ShieldCheck,
} from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { AssignTeamToIncidentCard } from "@/components/AssignTeamToIncidentCard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/features/auth/AuthContext";
import { getSupabaseClient } from "@/services/supabaseClient";
import type {
  ChannelOverviewResponse,
  ChannelType,
  DepartmentRecord,
  MessageType,
  Phase4MissionSummaryResponse,
} from "@shared/contracts/pravah-contracts";
import { formatUtcTimestamp, normalizeApiError } from "@shared/utils/error-parser";

function missionBadgeVariant(
  status: string,
): "critical" | "high" | "moderate" | "operational" | "success" | "neutral" {
  if (status === "completed") return "success";
  if (status === "aborted" || status === "failed") return "critical";
  if (status === "in_progress" || status === "on_scene") return "operational";
  if (status === "en_route" || status === "acknowledged") return "moderate";
  return "neutral";
}

export function RescueTeamTrackingSection() {
  const { authContext, api } = useAuth();
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [selectedMissionId, setSelectedMissionId] = useState<string | null>(null);
  const [verifyNotes, setVerifyNotes] = useState(
    "Verified field completion report and authorized resource release back to pool.",
  );
  const [closureNotes, setClosureNotes] = useState(
    "All departmental missions verified complete; incident safely resolved and closed.",
  );
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const missionsQuery = useQuery({
    queryKey: ["dept-missions-list", authContext?.department_id, statusFilter],
    queryFn: () =>
      api.listMissions({
        status_filter: statusFilter || undefined,
        limit: 50,
      }),
    refetchInterval: 8000,
  });

  const missions = missionsQuery.data ?? [];
  const activeMissionId = selectedMissionId ?? missions[0]?.id ?? null;

  const detailQuery = useQuery({
    queryKey: ["dept-mission-detail", activeMissionId],
    queryFn: () => api.getMissionDetail(activeMissionId!),
    enabled: Boolean(activeMissionId),
    refetchInterval: 8000,
  });

  // Supabase Realtime updates for live rescue mission transitions and GPS telemetry
  useEffect(() => {
    const sb = getSupabaseClient();
    if (!sb) return;
    const ch = sb
      .channel(`dept-tracking-${authContext?.department_id ?? "all"}`)
      .on("postgres_changes", { event: "*", schema: "public", table: "rescue_missions" }, () => {
        void queryClient.invalidateQueries({ queryKey: ["dept-missions-list"] });
        void queryClient.invalidateQueries({ queryKey: ["dept-mission-detail"] });
      })
      .on("postgres_changes", { event: "INSERT", schema: "public", table: "location_updates" }, () => {
        void queryClient.invalidateQueries({ queryKey: ["dept-missions-list"] });
        void queryClient.invalidateQueries({ queryKey: ["dept-mission-detail"] });
        void queryClient.invalidateQueries({ queryKey: ["dept-map-layers"] });
      })
      .subscribe();

    return () => {
      void sb.removeChannel(ch);
    };
  }, [authContext?.department_id, queryClient]);

  const refreshAll = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["dept-missions-list"] }),
      queryClient.invalidateQueries({ queryKey: ["dept-mission-detail"] }),
      queryClient.invalidateQueries({ queryKey: ["dept-resources-list"] }),
      queryClient.invalidateQueries({ queryKey: ["dept-map-layers"] }),
      queryClient.invalidateQueries({ queryKey: ["dept-incident-inbox"] }),
      queryClient.invalidateQueries({ queryKey: ["dept-allocation-plans"] }),
    ]);
  };

  const verifyMut = useMutation({
    mutationFn: (missionId: string) =>
      api.verifyCompleteMission(missionId, {
        verification_notes: verifyNotes.trim() || "Verified completion by duty officer",
        release_resources: true,
        trigger_reoptimization: true,
      }),
    onSuccess: async (m) => {
      setActionError(null);
      setActionMsg(
        `Mission ${m.mission_code} verified complete. Assigned resources released and CP-SAT reoptimization evaluated.`,
      );
      await refreshAll();
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const closeIncidentMut = useMutation({
    mutationFn: (incidentId: string) =>
      api.closeIncident(incidentId, {
        closure_notes: closureNotes.trim() || "Verified operational closure",
        trigger_reoptimization: true,
      }),
    onSuccess: async (res) => {
      setActionError(null);
      setActionMsg(
        `Incident ${res.incident_code} closed cleanly (${res.released_resources_count} resources released).`,
      );
      await refreshAll();
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const detail = detailQuery.data;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900">
            Active Rescue Missions & Live Team Telemetry
          </h2>
          <p className="text-sm text-slate-600">
            Monitor dispatched rescue teams via Realtime GPS, inspect field progress logs, verify mission completion, and close resolved incidents.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="">All Missions</option>
            <option value="assigned">Assigned</option>
            <option value="acknowledged">Acknowledged</option>
            <option value="en_route">En Route</option>
            <option value="on_scene">On Scene</option>
            <option value="in_progress">In Progress</option>
            <option value="completed">Completed</option>
            <option value="aborted">Unable to Respond / Aborted</option>
          </select>
          <Button variant="outline" size="sm" onClick={refreshAll}>
            <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
            Refresh Missions
          </Button>
        </div>
      </div>

      {actionError && <Alert variant="destructive">{actionError}</Alert>}
      {actionMsg && <Alert variant="success">{actionMsg}</Alert>}

      <AssignTeamToIncidentCard onAssigned={() => void refreshAll()} />

      <div className="grid gap-4 lg:grid-cols-12">
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Radio className="h-4 w-4 text-emerald-600" />
              Missions ({missions.length})
            </CardTitle>
            <CardDescription>Select a mission for live GPS status, updates, and verification.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {missions.length === 0 ? (
              <div className="rounded border border-slate-200 bg-slate-50 p-4 text-xs text-slate-500">
                No rescue missions dispatched yet. Use the direct team assignment panel above or authorize a CP-SAT plan in the Allocation Centre.
              </div>
            ) : (
              missions.map((m: Phase4MissionSummaryResponse) => {
                const gps = m.latest_team_location;
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setSelectedMissionId(m.id)}
                    className={`w-full rounded-md border p-3 text-left text-xs transition ${
                      activeMissionId === m.id
                        ? "border-blue-600 bg-blue-50/50"
                        : "border-slate-200 bg-white hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-bold text-slate-900">
                        {m.mission_code} → {m.incident_code ?? "Incident"}
                      </span>
                      <Badge variant={missionBadgeVariant(m.mission_status)}>
                        {m.mission_status}
                      </Badge>
                    </div>
                    <div className="mt-1 font-medium text-slate-700">{m.incident_title ?? m.hazard_type}</div>
                    <div className="mt-1 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                      <span>Team: {m.rescue_team_code ?? m.resource_code ?? "Unassigned"}</span>
                      {m.completion_verified_at && (
                        <Badge variant="success">Verified Complete</Badge>
                      )}
                      {gps ? (
                        <Badge variant={gps.is_stale ? "moderate" : "success"}>
                          GPS {gps.is_stale ? "STALE" : "LIVE"} ({gps.age_seconds}s)
                        </Badge>
                      ) : (
                        <Badge variant="neutral">GPS Pending</Badge>
                      )}
                    </div>
                  </button>
                );
              })
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Navigation className="h-4 w-4 text-blue-600" />
              {detail ? `${detail.mission_code} Operational Command View` : "Mission Inspector"}
            </CardTitle>
            <CardDescription>
              Verification releases resources; incident closure stays blocked until all missions finish and are verified.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            {detail ? (
              <>
                <div className="grid gap-3 rounded-md border border-slate-200 bg-slate-50 p-3 sm:grid-cols-2">
                  <div>
                    <div className="text-slate-500">Incident & Department</div>
                    <div className="font-semibold text-slate-900">
                      {detail.incident_code} ({detail.hazard_type})
                    </div>
                    <div>Lead: {detail.department_name}</div>
                    <div>Urgency: {detail.urgency_score?.toFixed(1) ?? "Pending"}</div>
                  </div>
                  <div>
                    <div className="text-slate-500">Assigned Unit & OSRM Estimate</div>
                    <div className="font-semibold text-slate-900">
                      {detail.resource_code ?? "Unit"} / {detail.rescue_team_name ?? detail.rescue_team_code ?? "Rescue Team"}
                    </div>
                    <div>
                      Distance:{" "}
                      {detail.estimated_distance_m ? `${(detail.estimated_distance_m / 1000).toFixed(2)} km` : "—"} ·
                      ETA: {detail.estimated_duration_s ? `${Math.ceil(detail.estimated_duration_s / 60)} min` : "—"} (
                      {detail.route_source ?? "n/a"})
                    </div>
                  </div>
                </div>

                {/* Live Telemetry Banner */}
                <div className="rounded-md border border-slate-200 p-3">
                  <div className="font-semibold text-slate-900 mb-1">Latest Rescue GPS Telemetry</div>
                  {detail.latest_team_location ? (
                    <div className="flex flex-wrap items-center gap-2 text-slate-700">
                      <Badge variant={detail.latest_team_location.is_stale ? "moderate" : "success"}>
                        {detail.latest_team_location.is_stale ? "STALE POSITION (>5m)" : "LIVE GPS FIX"}
                      </Badge>
                      <span className="font-mono">
                        {detail.latest_team_location.location.latitude.toFixed(5)},{" "}
                        {detail.latest_team_location.location.longitude.toFixed(5)}
                      </span>
                      <span>
                        Accuracy:{" "}
                        {detail.latest_team_location.accuracy_m
                          ? `±${Math.round(detail.latest_team_location.accuracy_m)}m`
                          : "—"}
                      </span>
                      <span className="text-slate-500">
                        at {formatUtcTimestamp(detail.latest_team_location.recorded_at)}
                      </span>
                    </div>
                  ) : (
                    <div className="text-slate-500">
                      Waiting for foreground GPS heartbeat from assigned rescue mobile unit.
                    </div>
                  )}
                </div>

                {/* Mission Verification & Incident Closure Controls */}
                <div className="grid gap-3 md:grid-cols-2">
                  <div className="rounded-md border border-emerald-200 bg-emerald-50/40 p-3 space-y-2">
                    <div className="font-bold text-slate-900 flex items-center gap-1.5">
                      <ShieldCheck className="h-4 w-4 text-emerald-700" />
                      Verify Mission Completion & Release Unit
                    </div>
                    <Input
                      value={verifyNotes}
                      onChange={(e) => setVerifyNotes(e.target.value)}
                      placeholder="Supervisor verification notes..."
                    />
                    <Button
                      size="sm"
                      disabled={
                        verifyMut.isPending ||
                        Boolean(detail.completion_verified_at) ||
                        (detail.mission_status !== "completed" && detail.mission_status !== "aborted")
                      }
                      onClick={() => verifyMut.mutate(detail.id)}
                    >
                      <CheckCircle2 className="mr-1.5 h-3.5 w-3.5" />
                      {detail.completion_verified_at
                        ? "Already Verified"
                        : "Verify Complete & Release Resource"}
                    </Button>
                  </div>

                  <div className="rounded-md border border-slate-200 p-3 space-y-2">
                    <div className="font-bold text-slate-900 flex items-center gap-1.5">
                      <Lock className="h-4 w-4 text-slate-700" />
                      Close Resolved Incident
                    </div>
                    <Input
                      value={closureNotes}
                      onChange={(e) => setClosureNotes(e.target.value)}
                      placeholder="Incident closure audit summary..."
                    />
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={closeIncidentMut.isPending}
                      onClick={() => closeIncidentMut.mutate(detail.incident_id)}
                    >
                      Close Incident (Checks All Missions Verified)
                    </Button>
                  </div>
                </div>

                {/* Field Progress Log */}
                <div className="space-y-1.5">
                  <div className="font-bold text-slate-900">Mission Progress & Operational Notes ({detail.updates.length})</div>
                  {detail.updates.map((upd) => (
                    <div key={upd.id} className="rounded border border-slate-200 px-3 py-2">
                      <div className="flex items-center justify-between">
                        <Badge variant={missionBadgeVariant(upd.status_to)}>
                          {upd.status_from ? `${upd.status_from} → ` : ""}
                          {upd.status_to}
                        </Badge>
                        <span className="text-[11px] text-slate-500">
                          {formatUtcTimestamp(upd.recorded_at)}
                        </span>
                      </div>
                      <div className="mt-1 text-slate-800">{upd.summary}</div>
                      {upd.casualties_assisted != null && (
                        <div className="text-[11px] text-slate-500">
                          Casualties assisted: {upd.casualties_assisted}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <div className="text-slate-500">Select a mission from the left list to view details.</div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export function CommunicationSection() {
  const { authContext, accessToken, api } = useAuth();
  const queryClient = useQueryClient();

  const [selectedChannelId, setSelectedChannelId] = useState<string | null>(null);
  const [messageBody, setMessageBody] = useState("");
  const [messageType, setMessageType] = useState<MessageType>("text");
  const [newIncidentId, setNewIncidentId] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);
  const [realtimeConnState, setRealtimeConnState] = useState<"connecting" | "subscribed" | "fallback">(
    "connecting",
  );
  const [incomingAlert, setIncomingAlert] = useState<{
    channelId: string;
    label: string;
    preview: string;
  } | null>(null);
  const feedEndRef = useRef<HTMLDivElement | null>(null);

  const channelsQuery = useQuery({
    queryKey: ["dept-comm-channels", authContext?.department_id],
    queryFn: () => api.listChannels(),
    refetchInterval: 8000,
  });

  const deptsQuery = useQuery({
    queryKey: ["dept-active-list"],
    queryFn: () => api.listActiveDepartments(),
    refetchInterval: 30000,
  });

  const inboxQuery = useQuery({
    queryKey: ["dept-incident-inbox", authContext?.department_id, false],
    queryFn: () => api.getIncidentInbox(),
  });

  const channels = channelsQuery.data ?? [];
  const otherDepartments = useMemo(
    () =>
      (deptsQuery.data?.items ?? [])
        .filter((d) => d.is_active && d.id !== authContext?.department_id)
        .sort((a, b) => a.name.localeCompare(b.name)),
    [deptsQuery.data?.items, authContext?.department_id],
  );

  const findDirectChannelForDepartment = (dept: DepartmentRecord): ChannelOverviewResponse | undefined => {
    const myDeptId = authContext?.department_id;
    if (!myDeptId) return undefined;
    const pair = [myDeptId.toLowerCase(), dept.id.toLowerCase()].sort();
    const expectedCode = `DEPT-DM-${pair[0].slice(0, 8)}-${pair[1].slice(0, 8)}`;
    return channels.find(
      (c) =>
        c.peer_department_id === dept.id ||
        c.channel_code.toLowerCase() === expectedCode.toLowerCase() ||
        ((c.participant_department_ids ?? []).includes(dept.id) &&
          c.channel_code.startsWith("DEPT-DM-")),
    );
  };

  const activeChannel = useMemo(
    () =>
      channels.find((c) => c.id === selectedChannelId) ??
      channels.find((c) => c.channel_code === "PRAVAH-INTERDEPT-OPS") ??
      channels[0] ??
      null,
    [channels, selectedChannelId],
  );

  const groupChannels = useMemo(
    () => channels.filter((c) => !c.channel_code.startsWith("DEPT-DM-")),
    [channels],
  );

  const messagesQuery = useQuery({
    queryKey: ["dept-channel-messages", activeChannel?.id],
    queryFn: () => api.listChannelMessages(activeChannel!.id, { limit: 200 }),
    enabled: Boolean(activeChannel?.id),
    refetchInterval: 6000,
  });

  // Mark open channel read on selection or incoming messages
  useEffect(() => {
    if (activeChannel?.id && activeChannel.unread_count > 0) {
      void api.markChannelRead(activeChannel.id).then(() => {
        void queryClient.invalidateQueries({ queryKey: ["dept-comm-channels"] });
      });
    }
  }, [activeChannel?.id, activeChannel?.unread_count, api, queryClient]);

  // Auto-scroll chat window to newest message
  useEffect(() => {
    feedEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messagesQuery.data?.length, activeChannel?.id]);

  // Supabase Realtime subscription on public.messages + communication_channels
  useEffect(() => {
    const sb = getSupabaseClient();
    if (!sb || !accessToken) {
      setRealtimeConnState("fallback");
      return;
    }
    setRealtimeConnState("connecting");
    void sb.realtime.setAuth(accessToken);

    const ch = sb
      .channel(`dept-chat-live-${authContext?.department_id ?? "dept"}`)
      .on(
        "postgres_changes",
        { event: "INSERT", schema: "public", table: "messages" },
        (payload) => {
          const rec = (payload.new || {}) as Record<string, unknown>;
          const msgChannelId = String(rec.channel_id || "");
          const senderProfileId = String(rec.sender_profile_id || "");
          const bodyPreview = String(rec.body || "").slice(0, 120);

          void queryClient.invalidateQueries({ queryKey: ["dept-comm-channels"] });
          void queryClient.invalidateQueries({ queryKey: ["dept-notifications-feed"] });

          if (activeChannel?.id && msgChannelId === activeChannel.id) {
            void queryClient.invalidateQueries({
              queryKey: ["dept-channel-messages", activeChannel.id],
            });
            if (senderProfileId && senderProfileId !== authContext?.profile?.id) {
              void api.markChannelRead(activeChannel.id);
            }
          } else if (senderProfileId && senderProfileId !== authContext?.profile?.id) {
            const matchedRoom = channels.find((room) => room.id === msgChannelId);
            setIncomingAlert({
              channelId: msgChannelId,
              label: matchedRoom?.name ?? "Incoming Interdepartmental Message",
              preview: bodyPreview,
            });
          }
        },
      )
      .on(
        "postgres_changes",
        { event: "*", schema: "public", table: "communication_channels" },
        () => {
          void queryClient.invalidateQueries({ queryKey: ["dept-comm-channels"] });
        },
      )
      .subscribe((status) => {
        if (status === "SUBSCRIBED") {
          setRealtimeConnState("subscribed");
          if (activeChannel?.id) {
            void queryClient.invalidateQueries({
              queryKey: ["dept-channel-messages", activeChannel.id],
            });
          }
        } else if (status === "CHANNEL_ERROR" || status === "TIMED_OUT") {
          setRealtimeConnState("fallback");
        }
      });

    return () => {
      void sb.removeChannel(ch);
    };
  }, [accessToken, activeChannel?.id, api, authContext?.department_id, authContext?.profile?.id, channels, queryClient]);

  const openDirectDeptMut = useMutation({
    mutationFn: (dept: DepartmentRecord) =>
      api.ensureChannel({
        channel_type: "interdepartmental",
        target_department_id: dept.id,
        name: `${authContext?.profile.department?.short_name ?? "DEPT"} <-> ${dept.short_name}`,
      }),
    onSuccess: async (ch) => {
      setActionError(null);
      setIncomingAlert((prev) => (prev?.channelId === ch.id ? null : prev));
      setSelectedChannelId(ch.id);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["dept-comm-channels"] }),
        queryClient.invalidateQueries({ queryKey: ["dept-channel-messages", ch.id] }),
      ]);
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const openWarRoomMut = useMutation({
    mutationFn: (payload: {
      channel_type: ChannelType;
      incident_id?: string | null;
      name?: string | null;
    }) => api.ensureChannel(payload),
    onSuccess: async (ch) => {
      setActionError(null);
      setSelectedChannelId(ch.id);
      await queryClient.invalidateQueries({ queryKey: ["dept-comm-channels"] });
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const sendMut = useMutation({
    mutationFn: (override?: { type: MessageType; body: string; meta?: Record<string, unknown> }) =>
      api.sendChannelMessage(activeChannel!.id, {
        channel_id: activeChannel!.id,
        message_type: override?.type ?? messageType,
        body: override?.body ?? messageBody.trim(),
        metadata: override?.meta ?? {},
      }),
    onSuccess: async () => {
      setActionError(null);
      setMessageBody("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["dept-channel-messages", activeChannel?.id] }),
        queryClient.invalidateQueries({ queryKey: ["dept-comm-channels"] }),
      ]);
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const shareIncidentEvidence = () => {
    if (!activeChannel) return;
    const linked =
      (inboxQuery.data?.items ?? []).find((x) => x.incident.id === activeChannel.incident_id) ??
      inboxQuery.data?.items[0];
    if (!linked) {
      setActionError("No active incident evidence available to attach.");
      return;
    }
    const inc = linked.incident;
    sendMut.mutate({
      type: "attachment",
      body: `Evidence Ref [${inc.incident_code}] ${inc.title} · Hazard: ${inc.hazard_type} (${inc.severity_level}) · GPS ${inc.centroid_location?.latitude.toFixed(5)}, ${inc.centroid_location?.longitude.toFixed(5)}`,
      meta: {
        incident_id: inc.id,
        incident_code: inc.incident_code,
        hazard_type: inc.hazard_type,
      },
    });
  };

  const totalUnread = channels.reduce((sum, ch) => sum + (ch.unread_count ?? 0), 0);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900">
            Interdepartmental Communication &amp; Tactical Comms
          </h2>
          <p className="text-sm text-slate-600">
            Direct peer messaging across all {otherDepartments.length + 1} active departments, incident war rooms,
            and persistent Realtime alerts for <strong>{authContext?.department_name}</strong>.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={realtimeConnState === "subscribed" ? "success" : "moderate"} className="gap-1.5">
            <Radio className="h-3.5 w-3.5" />
            {realtimeConnState === "subscribed" ? "Supabase Realtime Live" : "Realtime Polling Sync"}
          </Badge>
          {totalUnread > 0 && <Badge variant="critical">{totalUnread} unread</Badge>}
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              void queryClient.invalidateQueries({ queryKey: ["dept-comm-channels"] });
              void queryClient.invalidateQueries({ queryKey: ["dept-channel-messages"] });
              void deptsQuery.refetch();
            }}
          >
            <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
            Sync Messages
          </Button>
        </div>
      </div>

      {actionError && <Alert variant="destructive">{actionError}</Alert>}

      {incomingAlert && (
        <Alert variant="info" className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs">
            <Bell className="h-4 w-4 text-blue-600 shrink-0" />
            <span>
              <strong>{incomingAlert.label}:</strong> {incomingAlert.preview}
            </span>
          </div>
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              setSelectedChannelId(incomingAlert.channelId);
              setIncomingAlert(null);
            }}
          >
            Open Conversation
          </Button>
        </Alert>
      )}

      <div className="grid gap-4 lg:grid-cols-12">
        {/* Left Sidebar: Dynamic Active Departments + Shared & Incident Channels */}
        <div className="space-y-4 lg:col-span-4">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-1.5 text-sm">
                <Building2 className="h-4 w-4 text-blue-600" />
                Direct Department Channels ({otherDepartments.length})
              </CardTitle>
              <CardDescription className="text-[11px]">
                Select any active department (including dynamically added departments) to open direct messaging without
                an active incident.
              </CardDescription>
            </CardHeader>
            <CardContent className="max-h-72 space-y-1.5 overflow-y-auto text-xs">
              {deptsQuery.isLoading ? (
                <div className="py-3 text-slate-500">Loading active departments...</div>
              ) : otherDepartments.length === 0 ? (
                <div className="py-3 text-slate-500">No other active departments configured.</div>
              ) : (
                otherDepartments.map((dept) => {
                  const dm = findDirectChannelForDepartment(dept);
                  const isActiveDm = Boolean(dm && activeChannel?.id === dm.id);
                  return (
                    <button
                      key={dept.id}
                      type="button"
                      disabled={openDirectDeptMut.isPending}
                      onClick={() => {
                        if (dm) {
                          setSelectedChannelId(dm.id);
                          setIncomingAlert((prev) => (prev?.channelId === dm.id ? null : prev));
                        } else {
                          openDirectDeptMut.mutate(dept);
                        }
                      }}
                      className={`w-full rounded-md border p-2.5 text-left transition ${
                        isActiveDm
                          ? "border-blue-600 bg-blue-50/70 shadow-sm"
                          : "border-slate-200 bg-white hover:border-blue-300 hover:bg-slate-50"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-semibold text-slate-900">{dept.name}</span>
                        <div className="flex items-center gap-1">
                          <Badge variant="neutral" className="text-[10px]">
                            {dept.short_name}
                          </Badge>
                          {(dm?.unread_count ?? 0) > 0 && (
                            <Badge variant="critical" className="text-[10px]">
                              {dm!.unread_count} new
                            </Badge>
                          )}
                        </div>
                      </div>
                      <div className="mt-1 truncate text-[11px] text-slate-500">
                        {dm?.last_message_preview
                          ? `${dm.last_message_preview}`
                          : "Click to start direct conversation"}
                      </div>
                    </button>
                  );
                })
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="flex items-center gap-1.5 text-sm">
                <MessageSquare className="h-4 w-4 text-indigo-600" />
                Incident War Rooms &amp; Multi-Dept Rooms ({groupChannels.length})
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              <div className="max-h-52 space-y-1.5 overflow-y-auto">
                {groupChannels.map((c) => (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => {
                      setSelectedChannelId(c.id);
                      setIncomingAlert((prev) => (prev?.channelId === c.id ? null : prev));
                    }}
                    className={`w-full rounded border p-2 text-left transition ${
                      activeChannel?.id === c.id
                        ? "border-blue-600 bg-blue-50/60"
                        : "border-slate-200 bg-white hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-semibold text-slate-900">{c.name}</span>
                      {c.unread_count > 0 && <Badge variant="critical">{c.unread_count} new</Badge>}
                    </div>
                    <div className="mt-0.5 flex items-center justify-between text-[11px] text-slate-500">
                      <span>{c.channel_type.replace(/_/g, " ")}</span>
                      {c.last_message_at && <span>{formatUtcTimestamp(c.last_message_at)}</span>}
                    </div>
                  </button>
                ))}
              </div>

              <div className="border-t border-slate-100 pt-2 space-y-2">
                <Label>Open Incident Group War Room</Label>
                <div className="flex gap-1.5">
                  <select
                    aria-label="Select incident for group war room"
                    className="flex-1 rounded border border-slate-300 bg-white px-2 py-1.5 text-xs"
                    value={newIncidentId}
                    onChange={(e) => setNewIncidentId(e.target.value)}
                  >
                    <option value="">Choose active incident...</option>
                    {(inboxQuery.data?.items ?? []).map((item) => (
                      <option key={item.incident.id} value={item.incident.id}>
                        {item.incident.incident_code} — {item.incident.title}
                      </option>
                    ))}
                  </select>
                  <Button
                    size="sm"
                    disabled={!newIncidentId || openWarRoomMut.isPending}
                    onClick={() =>
                      openWarRoomMut.mutate({
                        channel_type: "incident_war_room",
                        incident_id: newIncidentId,
                      })
                    }
                  >
                    <Plus className="h-3.5 w-3.5" />
                  </Button>
                </div>
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Right Chat Window */}
        <Card className="lg:col-span-8 flex flex-col">
          <CardHeader className="border-b border-slate-100 pb-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle className="text-base">
                  {activeChannel?.name ?? "Select a Department or Room"}
                </CardTitle>
                <CardDescription className="text-xs">
                  {activeChannel
                    ? `${activeChannel.channel_code} · ${activeChannel.channel_type.replace(/_/g, " ")}`
                    : "Choose any active department on the left sidebar to begin."}
                </CardDescription>
              </div>
              {activeChannel && (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={sendMut.isPending}
                  onClick={shareIncidentEvidence}
                >
                  <Paperclip className="mr-1.5 h-3.5 w-3.5" />
                  Share Incident Evidence
                </Button>
              )}
            </div>
          </CardHeader>
          <CardContent className="flex-1 space-y-3 pt-4 text-xs">
            <div className="h-[440px] space-y-2.5 overflow-y-auto rounded-md border border-slate-200 bg-slate-50 p-3">
              {messagesQuery.isLoading ? (
                <div className="py-12 text-center text-slate-500">Loading conversation history...</div>
              ) : (messagesQuery.data ?? []).length === 0 ? (
                <div className="py-12 text-center text-slate-500">
                  No messages yet in this room. Send a message below to notify participants in real time.
                </div>
              ) : (
                (messagesQuery.data ?? []).map((m) => {
                  const isOwnDept =
                    m.sender_department_id === authContext?.department_id ||
                    m.sender_profile_id === authContext?.profile?.id;
                  return (
                    <div
                      key={m.id}
                      className={`rounded-md border p-2.5 shadow-sm ${
                        isOwnDept
                          ? "ml-8 border-blue-200 bg-blue-50"
                          : "mr-8 border-slate-200 bg-white"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-1 text-[11px]">
                        <span className="flex items-center gap-1.5 font-semibold text-slate-900">
                          <span>{m.sender_name ?? "Department Dispatcher"}</span>
                          {m.sender_department_code && (
                            <Badge variant={isOwnDept ? "operational" : "neutral"} className="text-[10px]">
                              {m.sender_department_code.toUpperCase()}
                            </Badge>
                          )}
                        </span>
                        <span className="text-slate-500">
                          {m.message_type !== "text" && (
                            <Badge variant="moderate" className="mr-1 text-[10px]">
                              {m.message_type}
                            </Badge>
                          )}
                          {formatUtcTimestamp(m.sent_at)}
                        </span>
                      </div>
                      <div className="mt-1 whitespace-pre-wrap text-slate-800">{m.body}</div>
                    </div>
                  );
                })
              )}
              <div ref={feedEndRef} />
            </div>

            {activeChannel && (
              <div className="flex flex-wrap gap-2">
                <select
                  aria-label="Message type"
                  className="rounded-md border border-slate-300 bg-white px-2.5 py-1.5"
                  value={messageType}
                  onChange={(e) => setMessageType(e.target.value as MessageType)}
                >
                  <option value="text">Operational Note</option>
                  <option value="resource_alert">Resource Alert</option>
                  <option value="location_pin">Location Pin</option>
                </select>
                <Input
                  aria-label="Message input"
                  className="flex-1"
                  value={messageBody}
                  onChange={(e) => setMessageBody(e.target.value)}
                  placeholder="Write an interdepartmental message..."
                  onKeyDown={(e) => {
                    if (e.key === "Enter" && messageBody.trim() && !sendMut.isPending) {
                      sendMut.mutate(undefined);
                    }
                  }}
                />
                <Button
                  size="sm"
                  disabled={!messageBody.trim() || sendMut.isPending}
                  onClick={() => sendMut.mutate(undefined)}
                >
                  <Send className="mr-1.5 h-3.5 w-3.5" />
                  {sendMut.isPending ? "Sending..." : "Send"}
                </Button>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

export function IncidentHistorySection() {
  const { authContext, api } = useAuth();
  const queryClient = useQueryClient();
  const [statusView, setStatusView] = useState<"closed" | "resolved">("closed");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [closeErr, setCloseErr] = useState<string | null>(null);
  const [closeOk, setCloseOk] = useState<string | null>(null);

  const archiveQuery = useQuery({
    queryKey: ["dept-incident-archive", authContext?.department_id, statusView],
    queryFn: () => api.getIncidentInbox({ status_filter: statusView }),
    refetchInterval: 20000,
  });

  const items = archiveQuery.data?.items ?? [];
  const activeId = selectedId ?? items[0]?.incident.id ?? null;

  const detailQuery = useQuery({
    queryKey: ["dept-archive-detail", activeId],
    queryFn: () => api.getIncidentDetail(activeId!),
    enabled: Boolean(activeId),
  });

  const missionsQuery = useQuery({
    queryKey: ["dept-archive-missions", activeId],
    queryFn: () => api.listMissions({ incident_id: activeId!, limit: 20 }),
    enabled: Boolean(activeId),
  });

  const closeMut = useMutation({
    mutationFn: (incidentId: string) =>
      api.closeIncident(incidentId, {
        closure_notes: "Closed via Departmental Operational History Archive",
        trigger_reoptimization: true,
      }),
    onSuccess: async (res) => {
      setCloseErr(null);
      setCloseOk(`Incident ${res.incident_code} finalized and closed cleanly.`);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["dept-incident-archive"] }),
        queryClient.invalidateQueries({ queryKey: ["dept-incident-inbox"] }),
      ]);
    },
    onError: (err) => setCloseErr(normalizeApiError(err).message),
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900">
            Operational History & Closed Incident Archive
          </h2>
          <p className="text-sm text-slate-600">
            Complete audit lineage across resolved/closed incidents, consolidated citizen reports, and dispatched missions.
          </p>
        </div>
        <div className="flex gap-2">
          <Button
            size="sm"
            variant={statusView === "closed" ? "default" : "outline"}
            onClick={() => setStatusView("closed")}
          >
            Closed Archive
          </Button>
          <Button
            size="sm"
            variant={statusView === "resolved" ? "default" : "outline"}
            onClick={() => setStatusView("resolved")}
          >
            Resolved (Pending Closure)
          </Button>
        </div>
      </div>

      {closeErr && <Alert variant="destructive">{closeErr}</Alert>}
      {closeOk && <Alert variant="success">{closeOk}</Alert>}

      <div className="grid gap-4 lg:grid-cols-12">
        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Archive className="h-4 w-4 text-slate-600" />
              {statusView === "closed" ? "Closed" : "Resolved"} Incidents ({items.length})
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2 text-xs">
            {items.map((item) => (
              <button
                key={item.incident.id}
                type="button"
                onClick={() => setSelectedId(item.incident.id)}
                className={`w-full rounded border p-3 text-left ${
                  activeId === item.incident.id
                    ? "border-blue-600 bg-blue-50/50"
                    : "border-slate-200 bg-white hover:bg-slate-50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono font-bold text-slate-900">
                    {item.incident.incident_code}
                  </span>
                  <Badge variant="success">{item.incident.status}</Badge>
                </div>
                <div className="mt-1 font-medium text-slate-700">{item.incident.title}</div>
                <div className="mt-1 text-[11px] text-slate-500">
                  Reports: {item.incident.report_count} · Last reported{" "}
                  {formatUtcTimestamp(item.incident.last_reported_at)}
                </div>
              </button>
            ))}
            {items.length === 0 && (
              <div className="text-slate-500">No {statusView} incidents recorded yet.</div>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-7">
          <CardHeader>
            <CardTitle className="text-base">
              {detailQuery.data?.incident.incident_code ?? "Audit Record Detail"}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            {detailQuery.data ? (
              <>
                <div className="rounded border border-slate-200 bg-slate-50 p-3 space-y-1">
                  <div className="font-semibold text-slate-900">{detailQuery.data.incident.title}</div>
                  <div>Summary: {detailQuery.data.incident.summary || "—"}</div>
                  <div>
                    Reports consolidated: <strong>{detailQuery.data.associated_reports.length}</strong> · Severity:{" "}
                    {detailQuery.data.incident.severity_level}
                  </div>
                </div>
                {detailQuery.data.incident.status === "resolved" && (
                  <Button
                    size="sm"
                    disabled={closeMut.isPending}
                    onClick={() => closeMut.mutate(detailQuery.data!.incident.id)}
                  >
                    <Lock className="mr-1.5 h-3.5 w-3.5" />
                    Finalize Closure & Archive Incident
                  </Button>
                )}
                <div className="space-y-1.5">
                  <div className="font-semibold text-slate-900">
                    Associated Rescue Missions ({missionsQuery.data?.length ?? 0})
                  </div>
                  {(missionsQuery.data ?? []).map((m) => (
                    <div key={m.id} className="flex items-center justify-between rounded border border-slate-200 p-2">
                      <div>
                        <span className="font-mono font-semibold">{m.mission_code}</span> ·{" "}
                        {m.rescue_team_code ?? m.resource_code ?? "Unit"}
                      </div>
                      <Badge variant={missionBadgeVariant(m.mission_status)}>{m.mission_status}</Badge>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <div className="text-slate-500">Select an archived incident to review full lineage.</div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
