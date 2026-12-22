import { useQuery } from "@tanstack/react-query";
import { LogOut, RefreshCw, Shield } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/features/auth/AuthContext";
import { formatUtcTimestamp } from "@shared/utils/error-parser";

export function SettingsSection() {
  const { authContext, api, refreshProfile, logout } = useAuth();
  const healthQuery = useQuery({
    queryKey: ["root-health"],
    queryFn: () => api.getRootHealth(),
  });

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold tracking-tight text-slate-900">Workspace Profile & Settings</h2>
        <p className="text-sm text-slate-600">
          Backend-authoritative operator credentials and session security state.
        </p>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Shield className="h-4 w-4 text-blue-600" />
              Authoritative Operator Context
            </CardTitle>
            <CardDescription>Resolved live from `GET /api/v1/auth/me`</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <div>
              <span className="font-medium text-slate-500">Name:</span> {authContext?.full_name}
            </div>
            <div>
              <span className="font-medium text-slate-500">Email:</span> {authContext?.profile.email || "—"}
            </div>
            <div>
              <span className="font-medium text-slate-500">Role:</span> {authContext?.role.name} (
              <code>{authContext?.role.code}</code>)
            </div>
            <div>
              <span className="font-medium text-slate-500">Department:</span> {authContext?.department_name}
            </div>
            <div>
              <span className="font-medium text-slate-500">Session Expires:</span>{" "}
              {formatUtcTimestamp(authContext?.expires_at)}
            </div>
            <div className="pt-2">
              <div className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
                Authorized Capabilities
              </div>
              <div className="flex flex-wrap gap-1.5">
                {(authContext?.authorized_capabilities ?? []).map((cap) => (
                  <Badge key={cap} variant="neutral" className="font-mono text-[11px]">
                    {cap}
                  </Badge>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Session Controls & Connectivity</CardTitle>
            <CardDescription>Verify FastAPI `/health` connectivity or end active workspace session.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700">
              Backend Status:{" "}
              <strong>{healthQuery.isSuccess ? healthQuery.data.status.toUpperCase() : "UNREACHABLE"}</strong> (
              {healthQuery.data?.environment ?? "unknown"})
            </div>
            <div className="flex flex-wrap gap-3">
              <Button variant="outline" size="sm" onClick={() => void refreshProfile()} className="gap-1.5">
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh Profile (`/auth/me`)
              </Button>
              <Button variant="destructive" size="sm" onClick={() => void logout()} className="gap-1.5">
                <LogOut className="h-3.5 w-3.5" />
                Sign Out
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
