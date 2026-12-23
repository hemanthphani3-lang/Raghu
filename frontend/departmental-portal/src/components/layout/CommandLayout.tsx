import { useEffect, useState } from "react";
import { NavLink, Outlet, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, LogOut, Menu, Radio, Server, X } from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { getDepartmentVisualProfile } from "@/config/departments";
import { DEPARTMENTAL_NAV_ITEMS } from "@/config/navigation";
import { useAuth } from "@/features/auth/AuthContext";
import { UnauthorizedWorkspacePage } from "@/features/auth/UnauthorizedWorkspacePage";
import { cn } from "@/lib/utils";
import {
  subscribeDepartmentNotificationsFoundation,
  type RealtimeConnectionStatus,
  type RealtimeNotificationEvent,
} from "@/services/realtimeFoundation";

export function CommandLayout() {
  const { departmentCode } = useParams<{ departmentCode: string }>();
  const { authContext, accessToken, api, logout } = useAuth();
  const queryClient = useQueryClient();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [realtimeStatus, setRealtimeStatus] = useState<RealtimeConnectionStatus>("idle");
  const [realtimeEvents, setRealtimeEvents] = useState<RealtimeNotificationEvent[]>([]);

  const healthQuery = useQuery({
    queryKey: ["root-health"],
    queryFn: () => api.getRootHealth(),
    refetchInterval: 30000,
    retry: 1,
  });

  const authorizedDeptCode = authContext?.profile?.department?.code;
  const authorizedDeptId = authContext?.department_id;
  const isWorkspaceAuthorized =
    Boolean(authContext) &&
    authContext?.workspace_scope === "department" &&
    Boolean(authorizedDeptCode) &&
    departmentCode === authorizedDeptCode;

  const commChannelsQuery = useQuery({
    queryKey: ["dept-comm-channels", authorizedDeptId],
    queryFn: () => (typeof api.listChannels === "function" ? api.listChannels() : Promise.resolve([])),
    enabled: isWorkspaceAuthorized && Boolean(authorizedDeptId),
    refetchInterval: 12000,
  });

  const unreadCommsCount = (commChannelsQuery.data ?? []).reduce(
    (acc, ch) => acc + (ch.unread_count ?? 0),
    0,
  );

  useEffect(() => {
    if (!isWorkspaceAuthorized || !authorizedDeptId || !accessToken) {
      return;
    }
    return subscribeDepartmentNotificationsFoundation(
      authorizedDeptId,
      accessToken,
      setRealtimeStatus,
      (ev) => {
        setRealtimeEvents((prev) => [ev, ...prev].slice(0, 15));
        void queryClient.invalidateQueries({ queryKey: ["dept-incident-inbox"] });
        void queryClient.invalidateQueries({ queryKey: ["dept-incident-detail"] });
        void queryClient.invalidateQueries({ queryKey: ["dept-notifications-feed"] });
        void queryClient.invalidateQueries({ queryKey: ["dept-urgency-rankings"] });
        void queryClient.invalidateQueries({ queryKey: ["dept-allocation-plans"] });
        void queryClient.invalidateQueries({ queryKey: ["dept-comm-channels"] });
        void queryClient.invalidateQueries({ queryKey: ["dept-channel-messages"] });
      },
    );
  }, [accessToken, authorizedDeptId, isWorkspaceAuthorized, queryClient]);

  if (!isWorkspaceAuthorized) {
    return <UnauthorizedWorkspacePage requestedDepartmentCode={departmentCode} />;
  }

  const visual = getDepartmentVisualProfile(authorizedDeptCode);
  const DeptIcon = visual.icon;

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50 text-slate-900">
      {/* Mobile drawer backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Left Command Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-72 shrink-0 flex-col bg-slate-900 text-slate-100 transition-transform lg:static lg:h-full lg:translate-x-0",
          sidebarOpen ? "translate-x-0" : "-translate-x-full",
        )}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-800 px-4">
          <BrandLogo inverted subtitle="Emergency Command Centre" />
          <button
            type="button"
            className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation menu"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className={cn("mx-3 mt-3 rounded-lg border border-slate-700 bg-slate-800/70 p-3 border-l-4", visual.accentBorderClass)}>
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
            <DeptIcon className="h-4 w-4 text-slate-200" />
            <span>Authorized Workspace</span>
          </div>
          <div className="mt-1 text-sm font-bold text-white">{authContext?.department_name}</div>
          <div className="mt-0.5 font-mono text-[11px] text-slate-300">
            {authorizedDeptCode} &middot; {authContext?.role.name}
          </div>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4" aria-label="Departmental Portal Sections">
          {DEPARTMENTAL_NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.slug}
                to={`/workspace/${authorizedDeptCode}/${item.slug}`}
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
                {item.slug === "notifications" && realtimeEvents.length > 0 && (
                  <span className="rounded-full bg-red-600 px-1.5 py-0.5 text-[10px] font-bold text-white">
                    {realtimeEvents.length}
                  </span>
                )}
                {item.slug === "communication" && unreadCommsCount > 0 && (
                  <span className="rounded-full bg-amber-500 px-1.5 py-0.5 text-[10px] font-bold text-slate-950">
                    {unreadCommsCount}
                  </span>
                )}
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 p-3 text-xs text-slate-400">
          <div className="flex items-center justify-between">
            <span>FastAPI Core</span>
            <span className={healthQuery.isSuccess ? "font-semibold text-emerald-400" : "font-semibold text-red-400"}>
              {healthQuery.isSuccess ? "Online" : "Offline"}
            </span>
          </div>
          <div className="mt-1 flex items-center justify-between">
            <span>Realtime Channel</span>
            <span
              className={
                realtimeStatus === "subscribed"
                  ? "font-semibold text-emerald-400"
                  : realtimeStatus === "error"
                    ? "font-semibold text-orange-400"
                    : "text-slate-400"
              }
            >
              {realtimeStatus}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content Frame */}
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
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h1 className="truncate text-sm font-bold text-slate-900 sm:text-base">
                  {authContext?.department_name}
                </h1>
                <Badge className={visual.badgeClass}>{authorizedDeptCode}</Badge>
              </div>
              <p className="hidden truncate text-xs text-slate-500 sm:block">{visual.operationalDomain}</p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <Badge variant={healthQuery.isSuccess ? "success" : "critical"} className="hidden gap-1 sm:inline-flex">
              <Server className="h-3 w-3" />
              {healthQuery.isSuccess ? "Backend Connected" : "Backend Unreachable"}
            </Badge>

            <Badge
              variant={realtimeStatus === "subscribed" ? "operational" : "neutral"}
              className="hidden gap-1 md:inline-flex"
            >
              <Radio className="h-3 w-3" />
              RT: {realtimeStatus}
            </Badge>

            <NavLink
              to={`/workspace/${authorizedDeptCode}/notifications`}
              className="relative rounded-md border border-slate-200 p-2 text-slate-600 hover:bg-slate-100"
              aria-label="Department notifications"
            >
              <Bell className="h-4 w-4" />
              {realtimeEvents.length > 0 && (
                <span className="absolute -right-1 -top-1 h-2.5 w-2.5 rounded-full bg-red-600" />
              )}
            </NavLink>

            <div className="hidden border-l border-slate-200 pl-3 text-right sm:block">
              <div className="text-xs font-semibold text-slate-900">{authContext?.full_name}</div>
              <div className="text-[11px] text-slate-500">{authContext?.role.name}</div>
            </div>

            <Button variant="outline" size="sm" onClick={() => void logout()} className="gap-1.5">
              <LogOut className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Logout</span>
            </Button>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-4 sm:p-6">
          <Outlet context={{ realtimeStatus, realtimeEvents }} />
        </main>
      </div>
    </div>
  );
}
