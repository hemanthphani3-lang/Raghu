import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Send } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/features/auth/AuthContext";
import { normalizeApiError } from "@shared/utils/error-parser";

interface AssignTeamToIncidentCardProps {
  fixedIncidentId?: string;
  fixedIncidentLabel?: string;
  preselectedTeamId?: string;
  title?: string;
  description?: string;
  onAssigned?: (missionCode: string) => void;
}

export function AssignTeamToIncidentCard({
  fixedIncidentId,
  fixedIncidentLabel,
  preselectedTeamId,
  title = "Assign Incident / Work to Rescue Team",
  description = "Dispatch an active rescue team from your own department directly to an incident (updates team status, computes OSRM route, notifies assigned personnel, and syncs CP-SAT).",
  onAssigned,
}: AssignTeamToIncidentCardProps) {
  const { authContext, api } = useAuth();
  const qc = useQueryClient();
  const canDispatch =
    authContext?.permissions.some((p) =>
      ["mission:dispatch_department", "department:manage_teams", "allocation:approve_department"].includes(p),
    ) ?? false;

  const [teamId, setTeamId] = useState(preselectedTeamId ?? "");
  const [incidentId, setIncidentId] = useState(fixedIncidentId ?? "");
  const [instructions, setInstructions] = useState(
    "Proceed immediately to incident coordinates, establish perimeter, and report arrival.",
  );
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [okMsg, setOkMsg] = useState<string | null>(null);

  useEffect(() => {
    if (preselectedTeamId) {
      setTeamId(preselectedTeamId);
    }
  }, [preselectedTeamId]);

  useEffect(() => {
    if (fixedIncidentId) {
      setIncidentId(fixedIncidentId);
    }
  }, [fixedIncidentId]);

  const teamsQuery = useQuery({
    queryKey: ["dept-rescue-teams"],
    queryFn: () => api.listRescueTeams(),
    enabled: canDispatch,
  });

  const inboxQuery = useQuery({
    queryKey: ["dept-incident-inbox", authContext?.department_id, false],
    queryFn: () => api.getIncidentInbox(),
    enabled: canDispatch && !fixedIncidentId,
  });

  const eligibleTeams = (teamsQuery.data ?? []).filter(
    (t) => t.is_active && !["deployed", "off_duty", "unavailable"].includes(t.status),
  );
  const openIncidents = (inboxQuery.data?.items ?? []).filter(
    (item) => !["closed", "duplicate_merged"].includes(item.incident.status),
  );

  const assignMut = useMutation({
    mutationFn: () =>
      api.assignRescueTeamMission({
        incident_id: fixedIncidentId || incidentId,
        rescue_team_id: teamId,
        instructions: instructions.trim(),
        trigger_reoptimization: true,
      }),
    onSuccess: async (mission) => {
      setErrMsg(null);
      setOkMsg(
        `Assigned ${mission.rescue_team_code || "rescue team"} to ${mission.incident_code || "incident"} (${mission.mission_code}).`,
      );
      if (!preselectedTeamId) setTeamId("");
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["dept-rescue-teams"] }),
        qc.invalidateQueries({ queryKey: ["dept-missions-list"] }),
        qc.invalidateQueries({ queryKey: ["dept-mission-detail"] }),
        qc.invalidateQueries({ queryKey: ["dept-incident-inbox"] }),
        qc.invalidateQueries({ queryKey: ["dept-incident-detail"] }),
        qc.invalidateQueries({ queryKey: ["dept-resources-list"] }),
        qc.invalidateQueries({ queryKey: ["dept-allocation-plans"] }),
        qc.invalidateQueries({ queryKey: ["dept-map-layers"] }),
      ]);
      onAssigned?.(mission.mission_code);
    },
    onError: (err) => setErrMsg(normalizeApiError(err).message),
  });

  if (!canDispatch) return null;

  const targetIncId = fixedIncidentId || incidentId;
  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    setOkMsg(null);
    if (!teamId || !targetIncId) {
      setErrMsg("Select both a rescue team from your department and an incident.");
      return;
    }
    assignMut.mutate();
  };

  return (
    <Card className="border-emerald-200 bg-emerald-50/30">
      <CardHeader className="pb-2">
        <CardTitle className="flex items-center gap-2 text-sm">
          <Send className="h-4 w-4 text-emerald-700" />
          <span>{title}</span>
        </CardTitle>
        <CardDescription className="text-xs">{description}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3 text-xs">
        {errMsg && <Alert variant="destructive">{errMsg}</Alert>}
        {okMsg && <Alert variant="success">{okMsg}</Alert>}

        <form onSubmit={handleSubmit} className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            {!fixedIncidentId ? (
              <div className="space-y-1">
                <Label htmlFor="assign-incident-select">Department Incident</Label>
                <select
                  id="assign-incident-select"
                  value={incidentId}
                  onChange={(e) => setIncidentId(e.target.value)}
                  className="h-9 w-full rounded-md border border-slate-300 bg-white px-2.5 text-xs text-slate-900"
                  required
                >
                  <option value="">-- Select incident for your department --</option>
                  {openIncidents.map((item) => (
                    <option key={item.incident.id} value={item.incident.id}>
                      {item.incident.incident_code} — {item.incident.title} ({item.incident.severity_level})
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              <div className="space-y-1">
                <Label>Target Incident</Label>
                <div className="flex h-9 items-center rounded-md border border-slate-200 bg-white px-2.5 font-mono text-xs text-slate-800">
                  {fixedIncidentLabel || fixedIncidentId}
                </div>
              </div>
            )}

            <div className="space-y-1">
              <Label htmlFor="assign-team-select">
                Rescue Team ({authContext?.profile?.department?.short_name || "Own Dept"} Only)
              </Label>
              <select
                id="assign-team-select"
                value={teamId}
                onChange={(e) => setTeamId(e.target.value)}
                className="h-9 w-full rounded-md border border-slate-300 bg-white px-2.5 text-xs text-slate-900"
                required
              >
                <option value="">-- Select available rescue team --</option>
                {eligibleTeams.map((tm) => (
                  <option key={tm.id} value={tm.id}>
                    {tm.team_code} — {tm.name} ({tm.active_available_members_count}/{tm.capacity} ready · {tm.status})
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
            <div className="flex-1 space-y-1">
              <Label htmlFor="assign-instructions">Work / Dispatch Instructions</Label>
              <Input
                id="assign-instructions"
                value={instructions}
                onChange={(e) => setInstructions(e.target.value)}
                minLength={3}
                required
              />
            </div>
            <Button
              type="submit"
              disabled={assignMut.isPending || !teamId || !targetIncId || eligibleTeams.length === 0}
              className="shrink-0"
            >
              {assignMut.isPending ? "Assigning Team..." : "Assign Incident to Team"}
            </Button>
          </div>
          {eligibleTeams.length === 0 && (
            <p className="text-[11px] text-amber-700">
              No active standby teams available in this department right now (create a team in Rescue Team Management or mark an off-duty team Standby).
            </p>
          )}
        </form>
      </CardContent>
    </Card>
  );
}
