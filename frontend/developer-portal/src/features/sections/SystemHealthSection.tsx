import { useQuery } from "@tanstack/react-query";
import { Activity, Database, RefreshCw, ShieldAlert } from "lucide-react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useDevAuth } from "@/features/auth/AuthContext";
import { canReadDatabaseHealth, formatUtcTimestamp } from "@shared/utils/error-parser";

export function SystemHealthSection() {
  const { authContext, api } = useDevAuth();
  const canInspectDb = canReadDatabaseHealth(authContext);

  const rootHealth = useQuery({
    queryKey: ["dev-root-health"],
    queryFn: () => api.getRootHealth(),
  });

  const dbHealth = useQuery({
    queryKey: ["dev-db-health", canInspectDb],
    queryFn: () => api.getDatabaseHealth(canInspectDb),
    enabled: canInspectDb,
  });

  const handleRefresh = () => {
    void rootHealth.refetch();
    if (canInspectDb) {
      void dbHealth.refetch();
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900">System Health Telemetry</h2>
          <p className="text-sm text-slate-600">
            Real-time responses from FastAPI `/health` and authorized `/api/v1/health/database`.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={handleRefresh} className="gap-1.5">
          <RefreshCw className="h-3.5 w-3.5" />
          Probe Health Now
        </Button>
      </div>

      {!canInspectDb && (
        <Alert variant="destructive" className="flex items-center gap-2">
          <ShieldAlert className="h-4 w-4 shrink-0" />
          <span>`health:read` capability is required before calling `/api/v1/health/database`.</span>
        </Alert>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-blue-600" />
                Application Liveness (`GET /health`)
              </CardTitle>
              <Badge variant={rootHealth.data?.status === "ok" ? "success" : "critical"}>
                {rootHealth.data?.status ?? "unavailable"}
              </Badge>
            </div>
            <CardDescription>FastAPI service metadata and configuration state</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <div>
              Service: <code className="font-mono">{rootHealth.data?.service ?? "—"}</code>
            </div>
            <div>
              Version: <code className="font-mono">{rootHealth.data?.version ?? "—"}</code>
            </div>
            <div>
              Environment: <code className="font-mono">{rootHealth.data?.environment ?? "—"}</code>
            </div>
            <div>
              Database Configured: <code className="font-mono">{String(rootHealth.data?.database_configured ?? "—")}</code>
            </div>
            <div>
              Timestamp: <code className="font-mono text-xs">{formatUtcTimestamp(rootHealth.data?.timestamp)}</code>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="flex items-center gap-2">
                <Database className="h-4 w-4 text-emerald-600" />
                Supabase PostgreSQL (`GET /api/v1/health/database`)
              </CardTitle>
              <Badge
                variant={
                  dbHealth.data?.status === "healthy"
                    ? "success"
                    : dbHealth.data?.status === "unconfigured"
                      ? "moderate"
                      : "critical"
                }
              >
                {dbHealth.data?.status ?? (canInspectDb ? "probing" : "restricted")}
              </Badge>
            </div>
            <CardDescription>Authorized live connectivity probe (credentials never exposed)</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <div>
              Configured: <code className="font-mono">{String(dbHealth.data?.configured ?? "—")}</code>
            </div>
            <div>
              Reachable: <code className="font-mono">{String(dbHealth.data?.reachable ?? "—")}</code>
            </div>
            <div>
              Backend Driver: <code className="font-mono">{dbHealth.data?.backend ?? "postgresql+psycopg"}</code>
            </div>
            <div>Message: {dbHealth.data?.message ?? (dbHealth.isError ? "Database probe failed." : "—")}</div>
            <div>
              Timestamp: <code className="font-mono text-xs">{formatUtcTimestamp(dbHealth.data?.timestamp)}</code>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
