import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Edit3, KeyRound, Plus, ShieldCheck, UserPlus, Users, UsersRound } from "lucide-react";
import type {
  DutyStatus,
  EmployeeCreateRequest,
  EmployeeRecordResponse,
  EmployeeRoleCode,
  EmployeeUpdateRequest,
  RescueTeamCreateRequest,
  RescueTeamManagementResponse,
  RescueTeamUpdateRequest,
  TeamStatus,
} from "@shared/contracts/pravah-contracts";
import { normalizeApiError } from "@shared/utils/error-parser";
import { Alert } from "@/components/ui/alert";
import { AssignTeamToIncidentCard } from "@/components/AssignTeamToIncidentCard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/features/auth/AuthContext";

const COMMON_CAPABILITIES = [
  "crowd_control",
  "traffic_perimeter",
  "fire_suppression",
  "hazmat_response",
  "structural_rescue",
  "search_and_rescue",
  "medical_triage",
  "ambulance_transport",
  "trauma_care",
  "power_grid_isolation",
  "transformer_repair",
  "line_restoration",
  "heavy_recovery_crane",
  "coastal_marine_rescue",
];

const DUTY_STATUS_OPTIONS: Array<{ value: DutyStatus; label: string }> = [
  { value: "standby", label: "Standby (Available)" },
  { value: "available", label: "Available" },
  { value: "on_mission", label: "On Mission" },
  { value: "off_duty", label: "Off Duty" },
  { value: "unavailable", label: "Unavailable" },
];

const TEAM_STATUS_OPTIONS: Array<{ value: TeamStatus; label: string }> = [
  { value: "standby", label: "Standby (CP-SAT Eligible)" },
  { value: "mobilizing", label: "Mobilizing" },
  { value: "deployed", label: "Deployed" },
  { value: "returning", label: "Returning" },
  { value: "off_duty", label: "Off Duty (Excluded)" },
  { value: "unavailable", label: "Unavailable (Excluded)" },
];

const EMPLOYEE_ROLES: Array<{ value: EmployeeRoleCode; label: string }> = [
  { value: "rescue_personnel", label: "Rescue Personnel (Field / Universal Rescue App)" },
  { value: "department_officer", label: "Department Officer" },
  { value: "department_dispatcher", label: "Department Dispatcher" },
  { value: "department_admin", label: "Department Administrator" },
];

function formatCapLabel(code: string): string {
  return code.replace(/_/g, " ").replace(/\b\w/g, (ch) => ch.toUpperCase());
}

function parseCustomCaps(raw: string): string[] {
  return raw
    .split(",")
    .map((s) => s.trim().toLowerCase().replace(/\s+/g, "_"))
    .filter(Boolean);
}

export function EmployeeManagementSection() {
  const { api, authContext } = useAuth();
  const qc = useQueryClient();
  const canManageEmployees = authContext?.permissions.includes("department:manage_employees") ?? false;

  const employeesQuery = useQuery({
    queryKey: ["dept-employees"],
    queryFn: () => api.listEmployees(),
  });

  const [showRegister, setShowRegister] = useState(false);
  const [editingEmp, setEditingEmp] = useState<EmployeeRecordResponse | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [okMsg, setOkMsg] = useState<string | null>(null);

  // Register state
  const [fullName, setFullName] = useState("");
  const [employeeCode, setEmployeeCode] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [phone, setPhone] = useState("");
  const [designation, setDesignation] = useState("");
  const [roleCode, setRoleCode] = useState<EmployeeRoleCode>("rescue_personnel");
  const [availabilityStatus, setAvailabilityStatus] = useState<DutyStatus>("standby");
  const [selectedCaps, setSelectedCaps] = useState<string[]>([]);
  const [customCapsText, setCustomCapsText] = useState("");

  // Edit state
  const [editName, setEditName] = useState("");
  const [editEmpCode, setEditEmpCode] = useState("");
  const [editPhone, setEditPhone] = useState("");
  const [editDesignation, setEditDesignation] = useState("");
  const [editRoleCode, setEditRoleCode] = useState<EmployeeRoleCode>("rescue_personnel");
  const [editCaps, setEditCaps] = useState<string[]>([]);
  const [editCustomCaps, setEditCustomCaps] = useState("");
  const [editResetPassword, setEditResetPassword] = useState("");

  const createMutation = useMutation({
    mutationFn: (payload: EmployeeCreateRequest) => api.createEmployee(payload),
    onSuccess: (created) => {
      setErrMsg(null);
      setOkMsg(
        `Registered ${created.full_name} (${created.employee_code}) with Supabase login in ${created.department_name}.`,
      );
      setShowRegister(false);
      setFullName("");
      setEmployeeCode("");
      setEmail("");
      setPassword("");
      setPhone("");
      setDesignation("");
      setSelectedCaps([]);
      setCustomCapsText("");
      void qc.invalidateQueries({ queryKey: ["dept-employees"] });
      void qc.invalidateQueries({ queryKey: ["dept-rescue-teams"] });
    },
    onError: (err) => setErrMsg(normalizeApiError(err).message),
  });

  const updateMutation = useMutation({
    mutationFn: (vars: { profileId: string; payload: EmployeeUpdateRequest }) =>
      api.updateEmployee(vars.profileId, vars.payload),
    onSuccess: (updated) => {
      setErrMsg(null);
      setOkMsg(
        `Updated employee ${updated.full_name} (${updated.is_active ? updated.availability_status : "Deactivated"}).`,
      );
      setEditingEmp(null);
      setEditResetPassword("");
      void qc.invalidateQueries({ queryKey: ["dept-employees"] });
      void qc.invalidateQueries({ queryKey: ["dept-rescue-teams"] });
      void qc.invalidateQueries({ queryKey: ["dept-resources-list"] });
      void qc.invalidateQueries({ queryKey: ["dept-allocation-plans"] });
    },
    onError: (err) => setErrMsg(normalizeApiError(err).message),
  });

  const toggleCap = (list: string[], setList: (next: string[]) => void, cap: string) => {
    setList(list.includes(cap) ? list.filter((c) => c !== cap) : [...list, cap]);
  };

  const handleRegister = (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    setOkMsg(null);
    const mergedCaps = Array.from(new Set([...selectedCaps, ...parseCustomCaps(customCapsText)]));
    createMutation.mutate({
      full_name: fullName.trim(),
      employee_code: employeeCode.trim().toUpperCase(),
      email: email.trim().toLowerCase(),
      password,
      phone: phone.trim() || null,
      designation: designation.trim() || null,
      role_code: roleCode,
      availability_status: availabilityStatus,
      capabilities: mergedCaps,
    });
  };

  const startEditing = (emp: EmployeeRecordResponse) => {
    setEditingEmp(emp);
    setEditName(emp.full_name);
    setEditEmpCode(emp.employee_code);
    setEditPhone(emp.phone || "");
    setEditDesignation(emp.designation || "");
    setEditRoleCode((emp.role_code as EmployeeRoleCode) || "rescue_personnel");
    const known = emp.capabilities.filter((c) => COMMON_CAPABILITIES.includes(c));
    const extras = emp.capabilities.filter((c) => !COMMON_CAPABILITIES.includes(c));
    setEditCaps(known);
    setEditCustomCaps(extras.join(", "));
    setEditResetPassword("");
    setErrMsg(null);
  };

  const handleSaveEdit = (e: FormEvent) => {
    e.preventDefault();
    if (!editingEmp) return;
    setErrMsg(null);
    setOkMsg(null);
    const mergedCaps = Array.from(new Set([...editCaps, ...parseCustomCaps(editCustomCaps)]));
    updateMutation.mutate({
      profileId: editingEmp.profile_id,
      payload: {
        full_name: editName.trim(),
        employee_code: editEmpCode.trim().toUpperCase(),
        phone: editPhone.trim() || null,
        designation: editDesignation.trim() || null,
        role_code: editRoleCode,
        capabilities: mergedCaps,
        reset_password: editResetPassword.trim() || null,
      },
    });
  };

  const employees = employeesQuery.data ?? [];
  const activeCount = employees.filter((e) => e.is_active).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900">
            Department Employee Roster &amp; Account Provisioning
          </h1>
          <p className="text-sm text-slate-500">
            Scoped strictly to <strong>{authContext?.profile.department?.name || "your department"}</strong> (
            {activeCount} active / {employees.length} total records). Provision login accounts via server-side Supabase
            Auth and manage responder availability.
          </p>
        </div>
        {canManageEmployees && (
          <Button
            type="button"
            onClick={() => {
              setShowRegister((v) => !v);
              setEditingEmp(null);
            }}
            className="gap-1.5"
          >
            <UserPlus className="h-4 w-4" />
            {showRegister ? "Close Form" : "Register Employee"}
          </Button>
        )}
      </div>

      {!canManageEmployees && (
        <Alert variant="info">
          View-only mode: registering, editing, or deactivating personnel requires a{" "}
          <code>department_admin</code> account for this department.
        </Alert>
      )}

      {errMsg && <Alert variant="destructive">{errMsg}</Alert>}
      {okMsg && <Alert variant="success">{okMsg}</Alert>}

      {canManageEmployees && showRegister && (
        <Card className="border-blue-200 bg-blue-50/30">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <UserPlus className="h-4 w-4 text-blue-600" />
              Register Department Employee
            </CardTitle>
            <CardDescription>
              Automatically binds the employee to your department and provisions verified Supabase Auth credentials for
              portal / Universal Rescue App access.
            </CardDescription>
            <div className="pt-1">
              <Badge variant="operational">
                Assigned Department (Locked to Your Dept): {authContext?.profile?.department?.name || authContext?.department_name || "Own Department"}
              </Badge>
            </div>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleRegister} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                <div className="space-y-1.5">
                  <Label htmlFor="emp-name">Full Name</Label>
                  <Input
                    id="emp-name"
                    placeholder="Insp. K. Venkat"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="emp-code">Employee / Badge ID</Label>
                  <Input
                    id="emp-code"
                    placeholder="VSP-POL-104"
                    value={employeeCode}
                    onChange={(e) => setEmployeeCode(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="emp-desig">Designation / Rank</Label>
                  <Input
                    id="emp-desig"
                    placeholder="Sub-Inspector / Rescue Lead"
                    value={designation}
                    onChange={(e) => setDesignation(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="emp-email">Login Email</Label>
                  <Input
                    id="emp-email"
                    type="email"
                    placeholder="venkat.pol@pravah.local"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="emp-pass">Initial Password (min 8 chars)</Label>
                  <Input
                    id="emp-pass"
                    type="password"
                    minLength={8}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="emp-phone">Phone (Optional)</Label>
                  <Input
                    id="emp-phone"
                    placeholder="+91-98480-00001"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="emp-role">Operational Role</Label>
                  <select
                    id="emp-role"
                    value={roleCode}
                    onChange={(e) => setRoleCode(e.target.value as EmployeeRoleCode)}
                    className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900"
                  >
                    {EMPLOYEE_ROLES.map((r) => (
                      <option key={r.value} value={r.value}>
                        {r.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="emp-status">Initial Duty Availability</Label>
                  <select
                    id="emp-status"
                    value={availabilityStatus}
                    onChange={(e) => setAvailabilityStatus(e.target.value as DutyStatus)}
                    className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900"
                  >
                    {DUTY_STATUS_OPTIONS.map((s) => (
                      <option key={s.value} value={s.value}>
                        {s.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="space-y-2">
                <Label>Personnel Capabilities</Label>
                <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-5">
                  {COMMON_CAPABILITIES.map((cap) => (
                    <label
                      key={cap}
                      className="flex cursor-pointer items-center gap-2 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
                    >
                      <input
                        type="checkbox"
                        checked={selectedCaps.includes(cap)}
                        onChange={() => toggleCap(selectedCaps, setSelectedCaps, cap)}
                      />
                      <span>{formatCapLabel(cap)}</span>
                    </label>
                  ))}
                </div>
                <Input
                  placeholder="Additional comma-separated capabilities (e.g. drone_recon, swiftwater_rescue)"
                  value={customCapsText}
                  onChange={(e) => setCustomCapsText(e.target.value)}
                />
              </div>

              <div className="flex justify-end gap-2">
                <Button type="button" variant="outline" onClick={() => setShowRegister(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={createMutation.isPending}>
                  {createMutation.isPending ? "Provisioning Account..." : "Register Employee"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {canManageEmployees && editingEmp && (
        <Card className="border-amber-300 bg-amber-50/30">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Edit3 className="h-4 w-4 text-amber-700" />
              Edit Employee: {editingEmp.full_name} (<code>{editingEmp.employee_code}</code>)
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSaveEdit} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <Label htmlFor="ed-name">Full Name</Label>
                  <Input
                    id="ed-name"
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="ed-code">Employee ID</Label>
                  <Input
                    id="ed-code"
                    value={editEmpCode}
                    onChange={(e) => setEditEmpCode(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="ed-desig">Designation</Label>
                  <Input
                    id="ed-desig"
                    value={editDesignation}
                    onChange={(e) => setEditDesignation(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="ed-phone">Phone</Label>
                  <Input
                    id="ed-phone"
                    value={editPhone}
                    onChange={(e) => setEditPhone(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="ed-role">Role</Label>
                  <select
                    id="ed-role"
                    value={editRoleCode}
                    onChange={(e) => setEditRoleCode(e.target.value as EmployeeRoleCode)}
                    className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900"
                  >
                    {EMPLOYEE_ROLES.map((r) => (
                      <option key={r.value} value={r.value}>
                        {r.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="ed-pass" className="flex items-center gap-1">
                    <KeyRound className="h-3.5 w-3.5" />
                    Reset Password (Optional)
                  </Label>
                  <Input
                    id="ed-pass"
                    type="password"
                    minLength={8}
                    placeholder="Leave blank to keep existing"
                    value={editResetPassword}
                    onChange={(e) => setEditResetPassword(e.target.value)}
                  />
                </div>
              </div>

              <div className="space-y-2">
                <Label>Capabilities</Label>
                <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-5">
                  {COMMON_CAPABILITIES.map((cap) => (
                    <label
                      key={cap}
                      className="flex cursor-pointer items-center gap-2 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
                    >
                      <input
                        type="checkbox"
                        checked={editCaps.includes(cap)}
                        onChange={() => toggleCap(editCaps, setEditCaps, cap)}
                      />
                      <span>{formatCapLabel(cap)}</span>
                    </label>
                  ))}
                </div>
                <Input
                  placeholder="Custom capabilities (comma separated)"
                  value={editCustomCaps}
                  onChange={(e) => setEditCustomCaps(e.target.value)}
                />
              </div>

              <div className="flex justify-end gap-2">
                <Button type="button" variant="outline" onClick={() => setEditingEmp(null)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={updateMutation.isPending}>
                  {updateMutation.isPending ? "Saving..." : "Save Employee Changes"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2 text-base">
            <Users className="h-4 w-4 text-slate-700" />
            Department Employees ({employees.length})
          </CardTitle>
        </CardHeader>
        <CardContent>
          {employeesQuery.isLoading ? (
            <p className="text-sm text-slate-500">Loading department staff...</p>
          ) : employees.length === 0 ? (
            <p className="text-sm text-slate-500">
              No employees found for this department. Click Register Employee to provision personnel.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2 pr-3 font-semibold">Employee</th>
                    <th className="py-2 pr-3 font-semibold">Role / Designation</th>
                    <th className="py-2 pr-3 font-semibold">Team Assignment</th>
                    <th className="py-2 pr-3 font-semibold">Capabilities</th>
                    <th className="py-2 pr-3 font-semibold">Availability</th>
                    {canManageEmployees && <th className="py-2 text-right font-semibold">Actions</th>}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {employees.map((emp) => (
                    <tr key={emp.profile_id} className={!emp.is_active ? "bg-slate-50 opacity-65" : ""}>
                      <td className="py-2.5 pr-3">
                        <div className="font-semibold text-slate-900">{emp.full_name}</div>
                        <div className="text-[11px] text-slate-500">
                          <code>{emp.employee_code}</code> &middot; {emp.email || "no-email"}
                        </div>
                      </td>
                      <td className="py-2.5 pr-3">
                        <div className="text-slate-800">{emp.designation || "Responder"}</div>
                        <Badge variant="neutral" className="mt-0.5 text-[10px]">
                          {emp.role_code}
                        </Badge>
                      </td>
                      <td className="py-2.5 pr-3">
                        {emp.team_code ? (
                          <div>
                            <Badge variant="operational" className="text-[10px]">
                              {emp.team_code}
                            </Badge>
                            {emp.is_team_lead && (
                              <Badge variant="success" className="ml-1 text-[10px]">
                                Lead
                              </Badge>
                            )}
                          </div>
                        ) : (
                          <span className="text-slate-400">Unassigned</span>
                        )}
                      </td>
                      <td className="py-2.5 pr-3">
                        <div className="flex max-w-[220px] flex-wrap gap-1">
                          {emp.capabilities.length > 0 ? (
                            emp.capabilities.map((c) => (
                              <Badge key={c} variant="neutral" className="text-[10px]">
                                {c}
                              </Badge>
                            ))
                          ) : (
                            <span className="text-slate-400">&mdash;</span>
                          )}
                        </div>
                      </td>
                      <td className="py-2.5 pr-3">
                        {canManageEmployees ? (
                          <select
                            aria-label={`Availability for ${emp.full_name}`}
                            value={emp.availability_status}
                            disabled={!emp.is_active || updateMutation.isPending}
                            onChange={(e) => {
                              setErrMsg(null);
                              setOkMsg(null);
                              updateMutation.mutate({
                                profileId: emp.profile_id,
                                payload: { availability_status: e.target.value as DutyStatus },
                              });
                            }}
                            className="h-8 rounded border border-slate-200 bg-white px-2 text-xs text-slate-800"
                          >
                            {DUTY_STATUS_OPTIONS.map((opt) => (
                              <option key={opt.value} value={opt.value}>
                                {opt.label}
                              </option>
                            ))}
                          </select>
                        ) : (
                          <Badge variant={emp.availability_status === "standby" ? "success" : "neutral"}>
                            {emp.availability_status}
                          </Badge>
                        )}
                      </td>
                      {canManageEmployees && (
                        <td className="py-2.5 text-right">
                          <div className="inline-flex gap-1.5">
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              onClick={() => startEditing(emp)}
                            >
                              Edit
                            </Button>
                            <Button
                              type="button"
                              size="sm"
                              variant={emp.is_active ? "destructive" : "default"}
                              disabled={updateMutation.isPending}
                              onClick={() => {
                                setErrMsg(null);
                                setOkMsg(null);
                                updateMutation.mutate({
                                  profileId: emp.profile_id,
                                  payload: { is_active: !emp.is_active },
                                });
                              }}
                            >
                              {emp.is_active ? "Deactivate" : "Reactivate"}
                            </Button>
                          </div>
                        </td>
                      )}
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

export function RescueTeamManagementSection() {
  const { api, authContext } = useAuth();
  const qc = useQueryClient();
  const canManageTeams = authContext?.permissions.includes("department:manage_teams") ?? false;

  const teamsQuery = useQuery({
    queryKey: ["dept-rescue-teams"],
    queryFn: () => api.listRescueTeams(),
  });
  const employeesQuery = useQuery({
    queryKey: ["dept-employees"],
    queryFn: () => api.listEmployees(),
  });

  const [showCreate, setShowCreate] = useState(false);
  const [editingTeam, setEditingTeam] = useState<RescueTeamManagementResponse | null>(null);
  const [assigningTeamId, setAssigningTeamId] = useState<string | undefined>(undefined);
  const [errMsg, setErrMsg] = useState<string | null>(null);
  const [okMsg, setOkMsg] = useState<string | null>(null);

  // Create team state
  const [teamCode, setTeamCode] = useState("");
  const [teamName, setTeamName] = useState("");
  const [capacity, setCapacity] = useState(4);
  const [teamStatus, setTeamStatus] = useState<TeamStatus>("standby");
  const [teamCaps, setTeamCaps] = useState<string[]>([]);
  const [teamCustomCaps, setTeamCustomCaps] = useState("");
  const [memberIds, setMemberIds] = useState<string[]>([]);
  const [leaderId, setLeaderId] = useState<string>("");

  // Edit team state
  const [editName, setEditName] = useState("");
  const [editCap, setEditCap] = useState(4);
  const [editStatus, setEditStatus] = useState<TeamStatus>("standby");
  const [editCaps, setEditCaps] = useState<string[]>([]);
  const [editCustomCaps, setEditCustomCaps] = useState("");
  const [editMembers, setEditMembers] = useState<string[]>([]);
  const [editLeader, setEditLeader] = useState<string>("");

  const invalidateOptimizerQueries = () => {
    void qc.invalidateQueries({ queryKey: ["dept-rescue-teams"] });
    void qc.invalidateQueries({ queryKey: ["dept-employees"] });
    void qc.invalidateQueries({ queryKey: ["dept-resources-list"] });
    void qc.invalidateQueries({ queryKey: ["dept-allocation-plans"] });
    void qc.invalidateQueries({ queryKey: ["dept-missions-list"] });
    void qc.invalidateQueries({ queryKey: ["dept-map-layers"] });
  };

  const createMutation = useMutation({
    mutationFn: (payload: RescueTeamCreateRequest) => api.createRescueTeam(payload),
    onSuccess: (created) => {
      setErrMsg(null);
      setOkMsg(
        `Rescue Team "${created.name}" (${created.team_code}) created and linked to CP-SAT resource ${created.linked_resource_code || "SYNCED"} (${created.active_available_members_count} available personnel).`,
      );
      setShowCreate(false);
      setTeamCode("");
      setTeamName("");
      setCapacity(4);
      setTeamCaps([]);
      setTeamCustomCaps("");
      setMemberIds([]);
      setLeaderId("");
      invalidateOptimizerQueries();
    },
    onError: (err) => setErrMsg(normalizeApiError(err).message),
  });

  const updateMutation = useMutation({
    mutationFn: (vars: { teamId: string; payload: RescueTeamUpdateRequest }) =>
      api.updateRescueTeam(vars.teamId, vars.payload),
    onSuccess: (updated) => {
      setErrMsg(null);
      setOkMsg(
        `Updated Rescue Team "${updated.name}" (${updated.is_active ? updated.status : "Deactivated"}) and refreshed CP-SAT optimization state.`,
      );
      setEditingTeam(null);
      invalidateOptimizerQueries();
    },
    onError: (err) => setErrMsg(normalizeApiError(err).message),
  });

  const employees = employeesQuery.data ?? [];
  const teams = teamsQuery.data ?? [];

  const toggleMember = (
    current: string[],
    setCurrent: (next: string[]) => void,
    currentLeader: string,
    setCurrentLeader: (next: string) => void,
    profileId: string,
  ) => {
    if (current.includes(profileId)) {
      const next = current.filter((id) => id !== profileId);
      setCurrent(next);
      if (currentLeader === profileId) {
        setCurrentLeader(next[0] ?? "");
      }
    } else {
      const next = [...current, profileId];
      setCurrent(next);
      if (!currentLeader) {
        setCurrentLeader(profileId);
      }
    }
  };

  const toggleCap = (list: string[], setList: (next: string[]) => void, cap: string) => {
    setList(list.includes(cap) ? list.filter((c) => c !== cap) : [...list, cap]);
  };

  const handleCreateSubmit = (e: FormEvent) => {
    e.preventDefault();
    setErrMsg(null);
    setOkMsg(null);
    const mergedCaps = Array.from(new Set([...teamCaps, ...parseCustomCaps(teamCustomCaps)]));
    createMutation.mutate({
      team_code: teamCode.trim().toUpperCase(),
      name: teamName.trim(),
      capacity: Number(capacity),
      status: teamStatus,
      capabilities: mergedCaps,
      member_profile_ids: memberIds,
      leader_profile_id: leaderId || (memberIds[0] ?? null),
    });
  };

  const startEditTeam = (team: RescueTeamManagementResponse) => {
    setEditingTeam(team);
    setShowCreate(false);
    setEditName(team.name);
    setEditCap(team.capacity);
    setEditStatus(team.status);
    const known = team.capabilities.filter((c) => COMMON_CAPABILITIES.includes(c));
    const extra = team.capabilities.filter((c) => !COMMON_CAPABILITIES.includes(c));
    setEditCaps(known);
    setEditCustomCaps(extra.join(", "));
    const currentMemberIds = team.members.map((m) => m.profile_id);
    setEditMembers(currentMemberIds);
    setEditLeader(team.leader_profile_id || (currentMemberIds[0] ?? ""));
    setErrMsg(null);
  };

  const handleEditSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!editingTeam) return;
    setErrMsg(null);
    setOkMsg(null);
    const mergedCaps = Array.from(new Set([...editCaps, ...parseCustomCaps(editCustomCaps)]));
    updateMutation.mutate({
      teamId: editingTeam.id,
      payload: {
        name: editName.trim(),
        capacity: Number(editCap),
        status: editStatus,
        capabilities: mergedCaps,
        member_profile_ids: editMembers,
        leader_profile_id: editLeader || null,
        trigger_reoptimization: true,
      },
    });
  };

  const isEmployeeSelectableForTeam = (emp: EmployeeRecordResponse, targetTeamId?: string): {
    selectable: boolean;
    reason: string | null;
  } => {
    if (!emp.is_active) {
      return { selectable: false, reason: "Inactive employee" };
    }
    if (emp.team_id && emp.team_id !== targetTeamId) {
      return { selectable: false, reason: `Committed to ${emp.team_code}` };
    }
    if (!["standby", "available"].includes(emp.availability_status) && emp.team_id !== targetTeamId) {
      return { selectable: false, reason: `Status: ${emp.availability_status}` };
    }
    return { selectable: true, reason: null };
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900">
            Rescue Team Builder &amp; CP-SAT Capacity Sync
          </h1>
          <p className="text-sm text-slate-500">
            Configure rescue teams, assign eligible department personnel and leaders without duplicate commitments, and
            synchronize real personnel capacity into CP-SAT optimization and Universal Rescue App mission dispatch.
          </p>
        </div>
        {canManageTeams && (
          <Button
            type="button"
            onClick={() => {
              setShowCreate((v) => !v);
              setEditingTeam(null);
            }}
            className="gap-1.5"
          >
            <Plus className="h-4 w-4" />
            {showCreate ? "Close Form" : "Create Rescue Team"}
          </Button>
        )}
      </div>

      {!canManageTeams && (
        <Alert variant="info">
          Read-only view: creating or modifying rescue teams requires departmental command authorization.
        </Alert>
      )}

      {errMsg && <Alert variant="destructive">{errMsg}</Alert>}
      {okMsg && <Alert variant="success">{okMsg}</Alert>}

      {canManageTeams && showCreate && (
        <Card className="border-indigo-200 bg-indigo-50/30">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <UsersRound className="h-4 w-4 text-indigo-600" />
              Create New Rescue Team
            </CardTitle>
            <CardDescription>
              Assigned members receive this team&apos;s missions automatically in the Universal Rescue Mobile App via{" "}
              <code>/api/v1/auth/me</code>.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateSubmit} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div className="space-y-1.5">
                  <Label htmlFor="tm-code">Team Code</Label>
                  <Input
                    id="tm-code"
                    placeholder="POL-QRT-02"
                    value={teamCode}
                    onChange={(e) => setTeamCode(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="tm-name">Team Name</Label>
                  <Input
                    id="tm-name"
                    placeholder="Harbour Quick Response Squad"
                    value={teamName}
                    onChange={(e) => setTeamName(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="tm-cap">Configured Team Size (Max Members)</Label>
                  <Input
                    id="tm-cap"
                    type="number"
                    min={1}
                    max={50}
                    value={capacity}
                    onChange={(e) => setCapacity(Number(e.target.value))}
                    required
                  />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="tm-status">Initial Operational Status</Label>
                  <select
                    id="tm-status"
                    value={teamStatus}
                    onChange={(e) => setTeamStatus(e.target.value as TeamStatus)}
                    className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900"
                  >
                    {TEAM_STATUS_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="tm-leader">Team Leader</Label>
                  <select
                    id="tm-leader"
                    value={leaderId}
                    onChange={(e) => setLeaderId(e.target.value)}
                    className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900"
                  >
                    <option value="">-- Select from chosen members --</option>
                    {memberIds.map((mid) => {
                      const emp = employees.find((e) => e.profile_id === mid);
                      return (
                        <option key={mid} value={mid}>
                          {emp ? `${emp.full_name} (${emp.employee_code})` : mid}
                        </option>
                      );
                    })}
                  </select>
                </div>
              </div>

              <div className="space-y-2">
                <Label>Select Available Department Personnel ({memberIds.length} / {capacity} selected)</Label>
                {employees.length === 0 ? (
                  <p className="rounded-md border border-dashed border-slate-300 bg-white p-3 text-xs text-slate-600">
                    No employees found for this department yet. Register employees in{" "}
                    <strong>Employee Management</strong> first, then select them here to form your rescue team.
                  </p>
                ) : (
                  <div className="grid max-h-56 gap-2 overflow-y-auto rounded-md border border-slate-200 bg-white p-2.5 sm:grid-cols-2">
                    {employees.map((emp) => {
                      const { selectable, reason } = isEmployeeSelectableForTeam(emp);
                      const checked = memberIds.includes(emp.profile_id);
                      const overCap = !checked && memberIds.length >= capacity;
                      return (
                        <label
                          key={emp.profile_id}
                          className={`flex items-center justify-between rounded border px-2.5 py-2 text-xs ${
                            selectable && !overCap
                              ? "cursor-pointer border-slate-200 hover:bg-slate-50"
                              : "cursor-not-allowed border-slate-100 bg-slate-50 opacity-60"
                          }`}
                        >
                          <span className="flex items-center gap-2">
                            <input
                              type="checkbox"
                              disabled={!selectable || overCap}
                              checked={checked}
                              onChange={() =>
                                toggleMember(memberIds, setMemberIds, leaderId, setLeaderId, emp.profile_id)
                              }
                            />
                            <span>
                              <strong className="text-slate-900">{emp.full_name}</strong>{" "}
                              <span className="text-slate-500">({emp.employee_code})</span>
                            </span>
                          </span>
                          <Badge variant={selectable ? "success" : "neutral"} className="text-[10px]">
                            {reason ?? emp.availability_status}
                          </Badge>
                        </label>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="space-y-2">
                <Label>Assigned Team Capabilities (Synced to CP-SAT Optimizer)</Label>
                <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-5">
                  {COMMON_CAPABILITIES.map((cap) => (
                    <label
                      key={cap}
                      className="flex cursor-pointer items-center gap-2 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
                    >
                      <input
                        type="checkbox"
                        checked={teamCaps.includes(cap)}
                        onChange={() => toggleCap(teamCaps, setTeamCaps, cap)}
                      />
                      <span>{formatCapLabel(cap)}</span>
                    </label>
                  ))}
                </div>
                <Input
                  placeholder="Additional capability codes (comma separated)"
                  value={teamCustomCaps}
                  onChange={(e) => setTeamCustomCaps(e.target.value)}
                />
              </div>

              <div className="flex justify-end gap-2">
                <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={createMutation.isPending}>
                  {createMutation.isPending ? "Creating & Syncing CP-SAT..." : "Create Rescue Team"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {canManageTeams && editingTeam && (
        <Card className="border-amber-300 bg-amber-50/30">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Edit3 className="h-4 w-4 text-amber-700" />
              Edit Team: {editingTeam.name} (<code>{editingTeam.team_code}</code>)
            </CardTitle>
            <CardDescription>
              Updates member roster, leader, team size, capabilities, and automatically triggers CP-SAT resource
              reoptimization.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleEditSubmit} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <Label htmlFor="etm-name">Team Name</Label>
                  <Input
                    id="etm-name"
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="etm-cap">Team Size (Max Capacity)</Label>
                  <Input
                    id="etm-cap"
                    type="number"
                    min={1}
                    max={50}
                    value={editCap}
                    onChange={(e) => setEditCap(Number(e.target.value))}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="etm-status">Team Operational Status</Label>
                  <select
                    id="etm-status"
                    value={editStatus}
                    onChange={(e) => setEditStatus(e.target.value as TeamStatus)}
                    className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900"
                  >
                    {TEAM_STATUS_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="etm-leader">Team Leader</Label>
                <select
                  id="etm-leader"
                  value={editLeader}
                  onChange={(e) => setEditLeader(e.target.value)}
                  className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900"
                >
                  <option value="">-- No designated leader --</option>
                  {editMembers.map((mid) => {
                    const emp = employees.find((e) => e.profile_id === mid);
                    return (
                      <option key={mid} value={mid}>
                        {emp ? `${emp.full_name} (${emp.employee_code})` : mid}
                      </option>
                    );
                  })}
                </select>
              </div>

              <div className="space-y-2">
                <Label>Team Members ({editMembers.length} / {editCap})</Label>
                <div className="grid max-h-56 gap-2 overflow-y-auto rounded-md border border-slate-200 bg-white p-2.5 sm:grid-cols-2">
                  {employees.map((emp) => {
                    const { selectable, reason } = isEmployeeSelectableForTeam(emp, editingTeam.id);
                    const checked = editMembers.includes(emp.profile_id);
                    const overCap = !checked && editMembers.length >= editCap;
                    return (
                      <label
                        key={emp.profile_id}
                        className={`flex items-center justify-between rounded border px-2.5 py-2 text-xs ${
                          selectable && !overCap
                            ? "cursor-pointer border-slate-200 hover:bg-slate-50"
                            : "cursor-not-allowed border-slate-100 bg-slate-50 opacity-60"
                        }`}
                      >
                        <span className="flex items-center gap-2">
                          <input
                            type="checkbox"
                            disabled={(!selectable && !checked) || overCap}
                            checked={checked}
                            onChange={() =>
                              toggleMember(editMembers, setEditMembers, editLeader, setEditLeader, emp.profile_id)
                            }
                          />
                          <span>
                            <strong className="text-slate-900">{emp.full_name}</strong>{" "}
                            <span className="text-slate-500">({emp.employee_code})</span>
                          </span>
                        </span>
                        <Badge variant={selectable ? "success" : "neutral"} className="text-[10px]">
                          {reason ?? emp.availability_status}
                        </Badge>
                      </label>
                    );
                  })}
                </div>
              </div>

              <div className="space-y-2">
                <Label>Team Capabilities</Label>
                <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-5">
                  {COMMON_CAPABILITIES.map((cap) => (
                    <label
                      key={cap}
                      className="flex cursor-pointer items-center gap-2 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
                    >
                      <input
                        type="checkbox"
                        checked={editCaps.includes(cap)}
                        onChange={() => toggleCap(editCaps, setEditCaps, cap)}
                      />
                      <span>{formatCapLabel(cap)}</span>
                    </label>
                  ))}
                </div>
                <Input
                  placeholder="Custom capabilities"
                  value={editCustomCaps}
                  onChange={(e) => setEditCustomCaps(e.target.value)}
                />
              </div>

              <div className="flex justify-end gap-2">
                <Button type="button" variant="outline" onClick={() => setEditingTeam(null)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={updateMutation.isPending}>
                  {updateMutation.isPending ? "Saving & Reoptimizing..." : "Save Team & Sync CP-SAT"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      <AssignTeamToIncidentCard
        preselectedTeamId={assigningTeamId}
        onAssigned={() => invalidateOptimizerQueries()}
      />

      <div className="grid gap-4 md:grid-cols-2">
        {teamsQuery.isLoading ? (
          <Card>
            <CardContent className="p-6 text-sm text-slate-500">Loading rescue teams...</CardContent>
          </Card>
        ) : teams.length === 0 ? (
          <Card className="md:col-span-2">
            <CardContent className="p-6 text-sm text-slate-500">
              No rescue teams configured for this department yet.
            </CardContent>
          </Card>
        ) : (
          teams.map((tm) => (
            <Card
              key={tm.id}
              className={tm.is_active ? "border-slate-200" : "border-slate-200 bg-slate-50 opacity-75"}
            >
              <CardHeader className="pb-2">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <CardTitle className="flex items-center gap-2 text-base">
                      <UsersRound className="h-4 w-4 text-indigo-600" />
                      <span>{tm.name}</span>
                    </CardTitle>
                    <CardDescription>
                      <code>{tm.team_code}</code> &middot; Leader: <strong>{tm.leader_name || "Unassigned"}</strong>
                    </CardDescription>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge variant={tm.is_active ? "success" : "neutral"}>
                      {tm.is_active ? "Active" : "Deactivated"}
                    </Badge>
                    <Badge
                      variant={
                        tm.status === "standby"
                          ? "success"
                          : tm.status === "deployed"
                            ? "moderate"
                            : "neutral"
                      }
                    >
                      {tm.status}
                    </Badge>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-3 text-xs text-slate-600">
                <div className="flex flex-wrap gap-4 text-slate-700">
                  <span>
                    Available / Capacity:{" "}
                    <strong>
                      {tm.active_available_members_count} / {tm.capacity}
                    </strong>
                  </span>
                  <span>
                    Assigned Roster: <strong>{tm.members.length}</strong>
                  </span>
                  <span>
                    CP-SAT Resource: <code>{tm.linked_resource_code || "Pending sync"}</code>
                  </span>
                </div>

                <div>
                  <div className="mb-1 font-semibold text-slate-700">Capabilities:</div>
                  <div className="flex flex-wrap gap-1">
                    {tm.capabilities.length > 0 ? (
                      tm.capabilities.map((cap) => (
                        <Badge key={cap} variant="operational" className="text-[10px]">
                          {cap}
                        </Badge>
                      ))
                    ) : (
                      <span className="text-slate-400">None assigned</span>
                    )}
                  </div>
                </div>

                <div>
                  <div className="mb-1 flex items-center gap-1 font-semibold text-slate-700">
                    <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                    <span>Assigned Personnel:</span>
                  </div>
                  {tm.members.length > 0 ? (
                    <div className="flex flex-wrap gap-1.5">
                      {tm.members.map((m) => (
                        <Badge key={m.profile_id} variant={m.is_team_lead ? "success" : "neutral"}>
                          {m.full_name} ({m.availability_status}
                          {m.is_team_lead ? ", Lead" : ""})
                        </Badge>
                      ))}
                    </div>
                  ) : (
                    <span className="text-slate-400">No members assigned</span>
                  )}
                </div>

                {canManageTeams && (
                  <div className="flex flex-wrap justify-end gap-2 border-t border-slate-100 pt-2.5">
                    {tm.is_active && !["deployed", "off_duty", "unavailable"].includes(tm.status) && (
                      <Button
                        type="button"
                        size="sm"
                        onClick={() => setAssigningTeamId(tm.id)}
                      >
                        Assign Incident
                      </Button>
                    )}
                    <Button type="button" size="sm" variant="outline" onClick={() => startEditTeam(tm)}>
                      Edit Roster &amp; Size
                    </Button>
                    {tm.is_active && tm.status !== "deployed" && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={updateMutation.isPending}
                        onClick={() =>
                          updateMutation.mutate({
                            teamId: tm.id,
                            payload: {
                              status: tm.status === "standby" ? "unavailable" : "standby",
                              trigger_reoptimization: true,
                            },
                          })
                        }
                      >
                        {tm.status === "standby" ? "Mark Unavailable" : "Mark Standby"}
                      </Button>
                    )}
                    <Button
                      type="button"
                      size="sm"
                      variant={tm.is_active ? "destructive" : "default"}
                      disabled={updateMutation.isPending || (tm.is_active && tm.status === "deployed")}
                      onClick={() =>
                        updateMutation.mutate({
                          teamId: tm.id,
                          payload: { is_active: !tm.is_active, trigger_reoptimization: true },
                        })
                      }
                    >
                      {tm.is_active ? "Deactivate Team" : "Reactivate Team"}
                    </Button>
                  </div>
                )}
              </CardContent>
            </Card>
          ))
        )}
      </div>
    </div>
  );
}
