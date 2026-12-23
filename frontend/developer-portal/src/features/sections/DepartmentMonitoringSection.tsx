import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Building2, Edit3, Plus, ShieldCheck, UserPlus } from "lucide-react";
import type {
  DepartmentAdminDetailResponse,
  DepartmentCategory,
  DepartmentCreateRequest,
  DepartmentUpdateRequest,
  HazardType,
} from "@shared/contracts/pravah-contracts";
import { normalizeApiError } from "@shared/utils/error-parser";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useDevAuth } from "@/features/auth/AuthContext";

const DEPARTMENT_CATEGORIES: Array<{ value: DepartmentCategory; label: string }> = [
  { value: "law_enforcement", label: "Law Enforcement" },
  { value: "fire_rescue", label: "Fire & Emergency Services" },
  { value: "medical_health", label: "Medical & Health Services" },
  { value: "transport", label: "Transport & Traffic" },
  { value: "power_utility", label: "Electrical & Power Utility" },
  { value: "municipal", label: "Municipal Services" },
  { value: "disaster_force", label: "Disaster Response Force" },
  { value: "civil_administration", label: "Civil Administration" },
  { value: "coastal_industrial", label: "Coastal & Industrial Response" },
];

const HAZARD_TYPES: HazardType[] = [
  "fire",
  "laboratory_industrial_fire",
  "explosion",
  "chemical_hazmat",
  "structural_collapse",
  "flood",
  "cyclone",
  "landslide",
  "marine_coastal",
  "traffic_accident",
  "transport_emergency",
  "medical_emergency",
  "power_outage",
  "public_safety",
  "other",
];

function formatHazardLabel(code: string): string {
  return code.replace(/_/g, " ").replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function DepartmentMonitoringSection() {
  const { api, authContext } = useDevAuth();
  const qc = useQueryClient();
  const canManage = authContext?.permissions.includes("admin:manage_departments") ?? false;

  const deptsQuery = useQuery({
    queryKey: ["dev-departments-admin-all"],
    queryFn: () => api.listDepartmentsAdmin(),
  });

  const [showCreateForm, setShowCreateForm] = useState(false);
  const [editingDept, setEditingDept] = useState<DepartmentAdminDetailResponse | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);

  // Create form state
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [shortName, setShortName] = useState("");
  const [category, setCategory] = useState<DepartmentCategory>("disaster_force");
  const [contactPhone, setContactPhone] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [hqAddress, setHqAddress] = useState("");
  const [eligibleSos, setEligibleSos] = useState(true);
  const [createCategories, setCreateCategories] = useState<HazardType[]>([]);
  const [provisionAdmin, setProvisionAdmin] = useState(false);
  const [adminEmail, setAdminEmail] = useState("");
  const [adminName, setAdminName] = useState("");
  const [adminPassword, setAdminPassword] = useState("");

  // Edit form state
  const [editName, setEditName] = useState("");
  const [editShortName, setEditShortName] = useState("");
  const [editCategory, setEditCategory] = useState<DepartmentCategory>("disaster_force");
  const [editEligibleSos, setEditEligibleSos] = useState(true);
  const [editHazardCats, setEditHazardCats] = useState<HazardType[]>([]);
  const [editAdminEmail, setEditAdminEmail] = useState("");
  const [editAdminName, setEditAdminName] = useState("");
  const [editAdminPassword, setEditAdminPassword] = useState("");

  const createMutation = useMutation({
    mutationFn: (payload: DepartmentCreateRequest) => api.createDepartment(payload),
    onSuccess: (created) => {
      setActionError(null);
      setActionMessage(
        `Department "${created.name}" (${created.code}) created and enabled for shared portal routing.`,
      );
      setShowCreateForm(false);
      setCode("");
      setName("");
      setShortName("");
      setContactPhone("");
      setContactEmail("");
      setHqAddress("");
      setCreateCategories([]);
      setProvisionAdmin(false);
      setAdminEmail("");
      setAdminName("");
      setAdminPassword("");
      void qc.invalidateQueries({ queryKey: ["dev-departments-admin-all"] });
      void qc.invalidateQueries({ queryKey: ["dev-active-departments-filter"] });
      void qc.invalidateQueries({ queryKey: ["dev-geospatial-summary"] });
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const updateMutation = useMutation({
    mutationFn: (vars: { id: string; payload: DepartmentUpdateRequest }) =>
      api.updateDepartment(vars.id, vars.payload),
    onSuccess: (updated) => {
      setActionError(null);
      setActionMessage(
        `Updated department "${updated.name}" (${updated.is_active ? "Active" : "Inactive"}).`,
      );
      setEditingDept(null);
      setEditAdminEmail("");
      setEditAdminName("");
      setEditAdminPassword("");
      void qc.invalidateQueries({ queryKey: ["dev-departments-admin-all"] });
      void qc.invalidateQueries({ queryKey: ["dev-active-departments-filter"] });
      void qc.invalidateQueries({ queryKey: ["dev-geospatial-summary"] });
    },
    onError: (err) => setActionError(normalizeApiError(err).message),
  });

  const toggleHazardSelection = (
    list: HazardType[],
    setList: (next: HazardType[]) => void,
    hazard: HazardType,
  ) => {
    setList(list.includes(hazard) ? list.filter((h) => h !== hazard) : [...list, hazard]);
  };

  const handleCreateSubmit = (e: FormEvent) => {
    e.preventDefault();
    setActionError(null);
    setActionMessage(null);
    const normalizedCode = code
      .trim()
      .toLowerCase()
      .replace(/[^a-z0-9_]+/g, "_")
      .replace(/^_+|_+$/g, "");
    if (!/^[a-z][a-z0-9_]{1,63}$/.test(normalizedCode)) {
      setActionError(
        "Department code must start with a lowercase letter and contain 2-64 lowercase letters, digits, or underscores (e.g. coastal_security).",
      );
      return;
    }
    if (provisionAdmin && adminPassword.trim().length > 0 && adminPassword.trim().length < 8) {
      setActionError("Initial department administrator password must be at least 8 characters.");
      return;
    }
    createMutation.mutate({
      code: normalizedCode,
      name: name.trim(),
      short_name: shortName.trim().toUpperCase(),
      category,
      contact_phone: contactPhone.trim() || null,
      contact_email: contactEmail.trim() || null,
      headquarters_address: hqAddress.trim() || null,
      assigned_hazard_categories: createCategories,
      is_emergency_response_eligible: eligibleSos,
      is_active: true,
      admin_user:
        provisionAdmin && adminEmail.trim() && adminName.trim()
          ? {
              email: adminEmail.trim().toLowerCase(),
              full_name: adminName.trim(),
              password: adminPassword.trim() || null,
            }
          : null,
    });
  };

  const openEditor = (dept: DepartmentAdminDetailResponse) => {
    setEditingDept(dept);
    setEditName(dept.name);
    setEditShortName(dept.short_name);
    setEditCategory(dept.category);
    setEditEligibleSos(dept.is_emergency_response_eligible ?? true);
    setEditHazardCats([...(dept.assigned_hazard_categories ?? [])]);
    setEditAdminEmail("");
    setEditAdminName("");
    setEditAdminPassword("");
    setActionError(null);
  };

  const handleEditSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!editingDept) return;
    setActionError(null);
    setActionMessage(null);
    updateMutation.mutate({
      id: editingDept.id,
      payload: {
        name: editName.trim(),
        short_name: editShortName.trim().toUpperCase(),
        category: editCategory,
        is_emergency_response_eligible: editEligibleSos,
        assigned_hazard_categories: editHazardCats,
        admin_user:
          editAdminEmail.trim() && editAdminName.trim()
            ? {
                email: editAdminEmail.trim().toLowerCase(),
                full_name: editAdminName.trim(),
                password: editAdminPassword.trim() || null,
              }
            : null,
      },
    });
  };

  const departments = deptsQuery.data ?? [];
  const activeCount = departments.filter((d) => d.is_active).length;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold text-slate-900">
            Dynamic Department Management &amp; Routing Registry
          </h1>
          <p className="text-sm text-slate-500">
            Manage Visakhapatnam active departments, hazard category routing responsibilities, SOS broadcast
            eligibility, and departmental administrator assignments ({activeCount} active / {departments.length}{" "}
            configured).
          </p>
        </div>
        {canManage && (
          <Button
            type="button"
            onClick={() => {
              setShowCreateForm((v) => !v);
              setEditingDept(null);
            }}
            className="gap-1.5"
          >
            <Plus className="h-4 w-4" />
            {showCreateForm ? "Close Creation Form" : "Create Department"}
          </Button>
        )}
      </div>

      {!canManage && (
        <Alert variant="info">
          Read-only view: signed in as <code>{authContext?.role.code}</code>. Requires Developer or System
          Administrator authorization to create, edit, assign admins, or activate/deactivate departments.
        </Alert>
      )}

      {actionError && <Alert variant="destructive">{actionError}</Alert>}
      {actionMessage && <Alert variant="success">{actionMessage}</Alert>}

      {canManage && showCreateForm && (
        <Card className="border-indigo-200 bg-indigo-50/30">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Building2 className="h-4 w-4 text-indigo-600" />
              Create Dynamic Department
            </CardTitle>
            <CardDescription>
              Active departments become immediately usable through the shared Departmental Portal and dynamic incident
              routing engine.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateSubmit} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div className="space-y-1.5">
                  <Label htmlFor="dept-code">Department Code (slug)</Label>
                  <Input
                    id="dept-code"
                    placeholder="coastal_security"
                    value={code}
                    onChange={(e) => setCode(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="dept-name">Department Name</Label>
                  <Input
                    id="dept-name"
                    placeholder="Coastal Security & Harbour Patrol"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="dept-short">Short Name</Label>
                  <Input
                    id="dept-short"
                    placeholder="CSHP"
                    value={shortName}
                    onChange={(e) => setShortName(e.target.value)}
                    required
                  />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <div className="space-y-1.5">
                  <Label htmlFor="dept-cat">Functional Category</Label>
                  <select
                    id="dept-cat"
                    value={category}
                    onChange={(e) => setCategory(e.target.value as DepartmentCategory)}
                    className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900"
                  >
                    {DEPARTMENT_CATEGORIES.map((c) => (
                      <option key={c.value} value={c.value}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="dept-phone">Control Room Phone</Label>
                  <Input
                    id="dept-phone"
                    placeholder="+91-891-2550100"
                    value={contactPhone}
                    onChange={(e) => setContactPhone(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="dept-email">Control Room Email</Label>
                  <Input
                    id="dept-email"
                    type="email"
                    placeholder="coastal.control@pravah.local"
                    value={contactEmail}
                    onChange={(e) => setContactEmail(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="dept-hq">HQ Address</Label>
                  <Input
                    id="dept-hq"
                    placeholder="Beach Road, Visakhapatnam"
                    value={hqAddress}
                    onChange={(e) => setHqAddress(e.target.value)}
                  />
                </div>
              </div>

              <div className="space-y-2">
                <Label>Assigned Incident Hazard Categories (Dynamic Routing)</Label>
                <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-5">
                  {HAZARD_TYPES.map((hz) => (
                    <label
                      key={hz}
                      className="flex cursor-pointer items-center gap-2 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
                    >
                      <input
                        type="checkbox"
                        checked={createCategories.includes(hz)}
                        onChange={() =>
                          toggleHazardSelection(createCategories, setCreateCategories, hz)
                        }
                      />
                      <span>{formatHazardLabel(hz)}</span>
                    </label>
                  ))}
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-6 rounded-md border border-slate-200 bg-white p-3">
                <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-800">
                  <input
                    type="checkbox"
                    checked={eligibleSos}
                    onChange={(e) => setEligibleSos(e.target.checked)}
                  />
                  <span>Eligible for One-Tap SOS &amp; Unidentified Broadcasts</span>
                </label>

                <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-indigo-800">
                  <input
                    type="checkbox"
                    checked={provisionAdmin}
                    onChange={(e) => setProvisionAdmin(e.target.checked)}
                  />
                  <span>Provision Initial Department Admin Login</span>
                </label>
              </div>

              {provisionAdmin && (
                <div className="grid gap-4 rounded-md border border-indigo-200 bg-white p-3 sm:grid-cols-3">
                  <div className="space-y-1.5">
                    <Label htmlFor="new-adm-email">Admin Email</Label>
                    <Input
                      id="new-adm-email"
                      type="email"
                      placeholder="coastal.admin@pravah.local"
                      value={adminEmail}
                      onChange={(e) => setAdminEmail(e.target.value)}
                      required={provisionAdmin}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="new-adm-name">Admin Full Name</Label>
                    <Input
                      id="new-adm-name"
                      placeholder="Cmdr. Rao"
                      value={adminName}
                      onChange={(e) => setAdminName(e.target.value)}
                      required={provisionAdmin}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="new-adm-pass">Initial Password (min 8 chars)</Label>
                    <Input
                      id="new-adm-pass"
                      type="password"
                      minLength={8}
                      placeholder="Required for new Supabase account"
                      value={adminPassword}
                      onChange={(e) => setAdminPassword(e.target.value)}
                    />
                  </div>
                </div>
              )}

              <div className="flex justify-end gap-2">
                <Button type="button" variant="outline" onClick={() => setShowCreateForm(false)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={createMutation.isPending}>
                  {createMutation.isPending ? "Creating Department..." : "Create Department"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      {canManage && editingDept && (
        <Card className="border-amber-300 bg-amber-50/30">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Edit3 className="h-4 w-4 text-amber-700" />
              Edit Department: {editingDept.name} (<code>{editingDept.code}</code>)
            </CardTitle>
            <CardDescription>
              Reassign hazard routing categories, update SOS broadcast eligibility, or provision/assign an
              administrator.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleEditSubmit} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-3">
                <div className="space-y-1.5 sm:col-span-2">
                  <Label htmlFor="edit-dept-name">Department Name</Label>
                  <Input
                    id="edit-dept-name"
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="edit-dept-short">Short Name</Label>
                  <Input
                    id="edit-dept-short"
                    value={editShortName}
                    onChange={(e) => setEditShortName(e.target.value)}
                    required
                  />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="edit-dept-cat">Category</Label>
                  <select
                    id="edit-dept-cat"
                    value={editCategory}
                    onChange={(e) => setEditCategory(e.target.value as DepartmentCategory)}
                    className="h-9 w-full rounded-md border border-slate-200 bg-white px-3 text-sm text-slate-900"
                  >
                    {DEPARTMENT_CATEGORIES.map((c) => (
                      <option key={c.value} value={c.value}>
                        {c.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="flex items-end pb-1">
                  <label className="flex cursor-pointer items-center gap-2 text-xs font-medium text-slate-800">
                    <input
                      type="checkbox"
                      checked={editEligibleSos}
                      onChange={(e) => setEditEligibleSos(e.target.checked)}
                    />
                    <span>Eligible for SOS &amp; Unidentified All-Dept Broadcast</span>
                  </label>
                </div>
              </div>

              <div className="space-y-2">
                <Label>Assigned Incident Hazard Categories</Label>
                <div className="grid gap-2 sm:grid-cols-3 lg:grid-cols-5">
                  {HAZARD_TYPES.map((hz) => (
                    <label
                      key={hz}
                      className="flex cursor-pointer items-center gap-2 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-700"
                    >
                      <input
                        type="checkbox"
                        checked={editHazardCats.includes(hz)}
                        onChange={() => toggleHazardSelection(editHazardCats, setEditHazardCats, hz)}
                      />
                      <span>{formatHazardLabel(hz)}</span>
                    </label>
                  ))}
                </div>
              </div>

              <div className="space-y-2 rounded-md border border-slate-200 bg-white p-3">
                <div className="flex items-center gap-2 text-xs font-semibold text-slate-800">
                  <UserPlus className="h-3.5 w-3.5 text-indigo-600" />
                  <span>Assign or Provision Department Admin (Optional)</span>
                </div>
                <div className="grid gap-3 sm:grid-cols-3">
                  <Input
                    type="email"
                    placeholder="Admin email"
                    value={editAdminEmail}
                    onChange={(e) => setEditAdminEmail(e.target.value)}
                  />
                  <Input
                    placeholder="Admin full name"
                    value={editAdminName}
                    onChange={(e) => setEditAdminName(e.target.value)}
                  />
                  <Input
                    type="password"
                    placeholder="Password (if new user)"
                    value={editAdminPassword}
                    onChange={(e) => setEditAdminPassword(e.target.value)}
                  />
                </div>
              </div>

              <div className="flex justify-end gap-2">
                <Button type="button" variant="outline" onClick={() => setEditingDept(null)}>
                  Cancel
                </Button>
                <Button type="submit" disabled={updateMutation.isPending}>
                  {updateMutation.isPending ? "Saving Changes..." : "Save Department Settings"}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        {deptsQuery.isLoading ? (
          <Card>
            <CardContent className="p-6 text-sm text-slate-500">Loading departments...</CardContent>
          </Card>
        ) : (
          departments.map((dept) => {
            const isBroadcastEligible = dept.is_emergency_response_eligible ?? true;
            const hazardList = dept.assigned_hazard_categories ?? [];
            return (
              <Card
                key={dept.id}
                className={dept.is_active ? "border-slate-200" : "border-slate-200 bg-slate-50/70 opacity-80"}
              >
                <CardHeader className="pb-2">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <CardTitle className="flex items-center gap-2 text-base">
                        <Building2 className="h-4 w-4 text-blue-600" />
                        <span>{dept.name}</span>
                      </CardTitle>
                      <CardDescription className="mt-0.5">
                        <code>{dept.code}</code> &middot; {dept.short_name} &middot; {dept.category}
                      </CardDescription>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      <Badge variant={dept.is_active ? "success" : "neutral"}>
                        {dept.is_active ? "Active" : "Inactive"}
                      </Badge>
                      <Badge variant={isBroadcastEligible ? "operational" : "neutral"}>
                        {isBroadcastEligible ? "SOS Broadcast Eligible" : "Specialized Only"}
                      </Badge>
                    </div>
                  </div>
                </CardHeader>
                <CardContent className="space-y-3 text-xs text-slate-600">
                  <div className="flex flex-wrap gap-4 text-slate-700">
                    <span>
                      Staff: <strong>{dept.employee_count}</strong>
                    </span>
                    <span>
                      Active Rescue Teams: <strong>{dept.active_team_count}</strong>
                    </span>
                    <span>
                      Control Desk: <strong>{dept.contact_phone || "Configured"}</strong>
                    </span>
                  </div>

                  <div>
                    <div className="mb-1 font-semibold text-slate-700">Assigned Incident Categories:</div>
                    {hazardList.length > 0 ? (
                      <div className="flex flex-wrap gap-1">
                        {hazardList.map((hz) => (
                          <Badge key={hz} variant="neutral" className="text-[10px]">
                            {formatHazardLabel(hz)}
                          </Badge>
                        ))}
                      </div>
                    ) : (
                      <span className="text-slate-400">No explicit categories assigned</span>
                    )}
                  </div>

                  <div>
                    <div className="mb-1 flex items-center gap-1 font-semibold text-slate-700">
                      <ShieldCheck className="h-3.5 w-3.5 text-indigo-600" />
                      <span>Assigned Department Admins:</span>
                    </div>
                    {dept.admins.length > 0 ? (
                      <div className="flex flex-wrap gap-1.5">
                        {dept.admins.map((adm) => (
                          <Badge key={adm.profile_id} variant={adm.is_active ? "success" : "neutral"}>
                            {adm.full_name} ({adm.email || "no-email"})
                          </Badge>
                        ))}
                      </div>
                    ) : (
                      <span className="text-slate-400">None assigned</span>
                    )}
                  </div>

                  {canManage && (
                    <div className="flex flex-wrap items-center justify-end gap-2 border-t border-slate-100 pt-2.5">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => openEditor(dept)}
                      >
                        Edit Categories &amp; Admin
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant={dept.is_active ? "destructive" : "default"}
                        disabled={updateMutation.isPending}
                        onClick={() => {
                          setActionError(null);
                          setActionMessage(null);
                          updateMutation.mutate({
                            id: dept.id,
                            payload: { is_active: !dept.is_active },
                          });
                        }}
                      >
                        {dept.is_active ? "Deactivate" : "Activate"}
                      </Button>
                    </div>
                  )}
                </CardContent>
              </Card>
            );
          })
        )}
      </div>
    </div>
  );
}
