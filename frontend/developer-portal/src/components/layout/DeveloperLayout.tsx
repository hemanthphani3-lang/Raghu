import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Activity, Eye, LogOut, Menu, X } from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DEVELOPER_NAV_ITEMS } from "@/config/navigation";
import { useDevAuth } from "@/features/auth/AuthContext";
import { cn } from "@/lib/utils";
import { canReadDatabaseHealth } from "@shared/utils/error-parser";

export function DeveloperLayout() {
  const { authContext, api, logout } = useDevAuth();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const authorizedDbHealth = canReadDatabaseHealth(authContext);
  const rootHealthQuery = useQuery({
    queryKey: ["dev-root-health"],
    queryFn: () => api.getRootHealth(),
    refetchInterval: 30000,
    retry: 1,
  });

  const dbHealthQuery = useQuery({
    queryKey: ["dev-db-health", authorizedDbHealth],
    queryFn: () => api.getDatabaseHealth(authorizedDbHealth),
    enabled: authorizedDbHealth,
    refetchInterval: 30000,
    retry: 1,
  });

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50 text-slate-900">
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-72 shrink-0 flex-col bg-slate-900 text-slate-100 transition-transform lg:static lg:h-full lg:translate-x-0",
          sidebarOpen ? "translate-x-0" : "-translate-x-full",
        )}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-800 px-4">
          <BrandLogo inverted />
          <button
            type="button"
            className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation menu"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="mx-3 mt-3 rounded-lg border border-slate-700 bg-slate-800/80 p-3">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-blue-300">
            <Eye className="h-3.5 w-3.5" />
            <span>Analytical Read-Only Mode</span>
          </div>
          <div className="mt-1 text-xs text-slate-300">
            No operational dispatch, rescue claim, or citizen PII access permitted.
          </div>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4" aria-label="Developer Portal Sections">
          {DEVELOPER_NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.slug}
                to={`/portal/${item.slug}`}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  cn(
                    "flex items-center justify-between rounded-md px-3 py-2 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-blue-600 text-white"
                      : "text-slate-300 hover:bg-slate-800 hover:text-white",
                  )
                }
              >
                <span className="flex items-center gap-2.5 truncate">
                  <Icon className="h-4 w-4 shrink-0" />
                  <span className="truncate">{item.label}</span>
                </span>
                <span
                  className={cn(
                    "rounded px-1.5 py-0.5 text-[10px] font-semibold",
                    item.mode === "Live" ? "bg-emerald-500/20 text-emerald-300" : "bg-slate-700 text-slate-400",
                  )}
                >
                  {item.mode}
                </span>
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 p-3 text-xs text-slate-400">
          <div className="flex items-center justify-between">
            <span>FastAPI Liveness</span>
            <span className={rootHealthQuery.isSuccess ? "text-emerald-400" : "text-red-400"}>
              {rootHealthQuery.isSuccess ? "ok" : "error"}
            </span>
          </div>
          <div className="mt-1 flex items-center justify-between">
            <span>Supabase PostgreSQL</span>
            <span className={dbHealthQuery.data?.reachable ? "text-emerald-400" : "text-amber-300"}>
              {dbHealthQuery.data?.status ?? (authorizedDbHealth ? "checking" : "restricted")}
            </span>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header className="sticky top-0 z-20 flex h-16 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              className="rounded-md border border-slate-200 p-2 text-slate-700 hover:bg-slate-100 lg:hidden"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div>
              <h1 className="text-sm font-bold text-slate-900 sm:text-base">
                PRAVAH Developer Monitoring Portal
              </h1>
              <p className="hidden text-xs text-slate-500 sm:block">
                Visakhapatnam Intelligence, Optimization & Infrastructure Telemetry
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <Badge variant={dbHealthQuery.data?.reachable ? "success" : "moderate"} className="hidden gap-1 sm:inline-flex">
              <Activity className="h-3 w-3" />
              DB: {dbHealthQuery.data?.status ?? (authorizedDbHealth ? "probing" : "restricted")}
            </Badge>

            <div className="hidden border-l border-slate-200 pl-3 text-right sm:block">
              <div className="text-xs font-semibold text-slate-900">{authContext?.full_name}</div>
              <div className="font-mono text-[11px] text-slate-500">{authContext?.role.code}</div>
            </div>

            <Button variant="outline" size="sm" onClick={() => void logout()} className="gap-1.5">
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Logout</span>
            </Button>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
