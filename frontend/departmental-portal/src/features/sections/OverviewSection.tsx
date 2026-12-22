import { useQuery } from "@tanstack/react-query";
import { Building2, CheckCircle2, KeyRound, ShieldCheck } from "lucide-react";
import { PendingModuleNotice } from "@/components/PendingModuleNotice";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getDepartmentVisualProfile } from "@/config/departments";
import { useAuth } from "@/features/auth/AuthContext";
import { formatUtcTimestamp } from "@shared/utils/error-parser";

export function OverviewSection() {
  const { authContext, api } = useAuth();
  const departmentsQuery = useQuery({
    queryKey: ["active-departments"],
    queryFn: () => api.listActiveDepartments(),
  });
  const healthQuery = useQuery({
    queryKey: ["root-health"],
    queryFn: () => api.getRootHealth(),
  });

  const dept = authContext?.profile.department;
  const visual = getDepartmentVisualProfile(dept?.code);

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Departmental Command Overview</h2>
        <p className="text-sm text-slate-600">
          Verified backend identity context and active Visakhapatnam agency coordination directory.
        </p>
      </div>

      {/* Live Foundation Cards (strictly real endpoint data) */}
      <div className="grid gap-4 md:grid-cols-3">
        <Card className={`border-l-4 ${visual.accentBorderClass}`}>
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center gap-1.5 text-xs font-semibold uppercase">
              <Building2 className="h-3.5 w-3.5" />
              Active Workspace Identity
            </CardDescription>
            <CardTitle className="text-lg">{authContext?.department_name}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1 text-xs text-slate-600">
            <div>
              Code: <code className="font-mono text-slate-900">{dept?.code}</code>
            </div>
            <div>
              Department UUID: <code className="font-mono text-[11px]">{authContext?.department_id}</code>
            </div>
            <div>
              Account Status:{" "}
              <Badge variant="success" className="ml-1">
                {authContext?.account_status}
              </Badge>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center gap-1.5 text-xs font-semibold uppercase">
              <KeyRound className="h-3.5 w-3.5" />
              Authenticated Operator
            </CardDescription>
            <CardTitle className="text-lg">{authContext?.full_name}</CardTitle>
          </CardHeader>
          <CardContent className="space-y-1 text-xs text-slate-600">
            <div>Role: {authContext?.role.name}</div>
            <div>Token Issued: {formatUtcTimestamp(authContext?.issued_at)}</div>
            <div>Capabilities Granted: {authContext?.authorized_capabilities.length ?? 0}</div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription className="flex items-center gap-1.5 text-xs font-semibold uppercase">
              <CheckCircle2 className="h-3.5 w-3.5" />
              FastAPI Connectivity (`/health`)
            </CardDescription>
            <CardTitle className="text-lg">
              {healthQuery.isSuccess ? "Connected" : healthQuery.isLoading ? "Checking..." : "Unavailable"}
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-1 text-xs text-slate-600">
            <div>Service: {healthQuery.data?.service ?? "pravah-api"}</div>
            <div>Environment: {healthQuery.data?.environment ?? "—"}</div>
            <div>Last Probe: {formatUtcTimestamp(healthQuery.data?.timestamp)}</div>
          </CardContent>
        </Card>
      </div>

      {/* Live Interdepartmental Roster from GET /api/v1/departments */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Active Interdepartmental Directory</CardTitle>
              <CardDescription>
                Loaded live from PostgreSQL (`departments.is_active = TRUE`, source:{" "}
                <code>{departmentsQuery.data?.source ?? "loading"}</code>)
              </CardDescription>
            </div>
            <Badge variant="operational">
              {departmentsQuery.data?.pagination.total ?? "—"} Active Departments
            </Badge>
          </div>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="py-2 pr-4">Department</th>
                  <th className="py-2 pr-4">Code</th>
                  <th className="py-2 pr-4">Category</th>
                  <th className="py-2 pr-4">Headquarters</th>
                  <th className="py-2">Workspace</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {(departmentsQuery.data?.items ?? []).map((item) => {
                  const isOwn = item.id === authContext?.department_id;
                  return (
                    <tr key={item.id}>
                      <td className="py-2.5 pr-4 font-medium text-slate-900">{item.name}</td>
                      <td className="py-2.5 pr-4 font-mono text-xs text-slate-600">{item.code}</td>
                      <td className="py-2.5 pr-4 text-xs text-slate-600">{item.category}</td>
                      <td className="py-2.5 pr-4 text-xs text-slate-600">
                        {item.headquarters_address || "Visakhapatnam"}
                      </td>
                      <td className="py-2.5">
                        {isOwn ? (
                          <Badge variant="success" className="gap-1">
                            <ShieldCheck className="h-3 w-3" />
                            Your Authorized Portal
                          </Badge>
                        ) : (
                          <Badge variant="neutral">Partner Agency (Isolated)</Badge>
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

      <PendingModuleNotice
        moduleName="Operational Command KPIs & Live Incident Dispatch"
        summary="Live incident counts, urgency rankings, resource allocation dispatch, and claim queues remain disabled in Subphase 1.3 so no simulated figures appear as active emergencies."
        preparedCapabilities={[
          "Supabase Auth + PostgreSQL RLS department boundary verified",
          "Authorized Realtime channel prepared for department alerts",
          "Dynamic database-driven department configuration active",
          "Shared TypeScript contracts aligned with FastAPI Pydantic v2 schemas",
        ]}
        upcomingLibraries={["MapLibre GL JS", "TanStack Table", "Zustand", "Zod + React Hook Form"]}
      />
    </div>
  );
}
