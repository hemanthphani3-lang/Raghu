import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useOutletContext } from "react-router-dom";
import { Bell, CheckCheck, Radio, RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/features/auth/AuthContext";
import type {
  RealtimeConnectionStatus,
  RealtimeNotificationEvent,
} from "@/services/realtimeFoundation";
import { formatUtcTimestamp } from "@shared/utils/error-parser";

interface OutletCtx {
  realtimeStatus: RealtimeConnectionStatus;
  realtimeEvents: RealtimeNotificationEvent[];
}

export function NotificationsSection() {
  const { authContext, api } = useAuth();
  const queryClient = useQueryClient();
  const { realtimeStatus, realtimeEvents } = useOutletContext<OutletCtx>();

  const notifQuery = useQuery({
    queryKey: ["dept-notifications-feed", authContext?.department_id],
    queryFn: () => api.listNotifications(),
    refetchInterval: 15000,
  });

  const ackMut = useMutation({
    mutationFn: (id: string) => api.acknowledgeNotification(id),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["dept-notifications-feed"] });
    },
  });

  const items = notifQuery.data?.items ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900">Departmental Notifications</h2>
          <p className="text-sm text-slate-600">
            Persistent alerts, automatic Police routing notices (A01/A02), and claim updates scoped to{" "}
            <strong>{authContext?.department_name}</strong>.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={realtimeStatus === "subscribed" ? "success" : "moderate"} className="gap-1.5">
            <Radio className="h-3.5 w-3.5" />
            Supabase Realtime: {realtimeStatus}
          </Badge>
          <Button variant="outline" size="sm" onClick={() => notifQuery.refetch()}>
            <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
            Sync Missed Alerts
          </Button>
        </div>
      </div>

      {/* Persistent PostgreSQL Notification Inbox */}
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Bell className="h-4 w-4 text-blue-600" />
                Persistent Departmental Alert Inbox ({items.length})
              </CardTitle>
              <CardDescription>
                Unread: <strong>{notifQuery.data?.unread_count ?? 0}</strong> &middot; Unacknowledged:{" "}
                <strong>{notifQuery.data?.unacknowledged_count ?? 0}</strong> &middot;{" "}
                {notifQuery.data?.external_push_note ??
                  "In-app Supabase Realtime and PostgreSQL persistence active."}
              </CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent>
          {notifQuery.isLoading ? (
            <div className="py-6 text-center text-sm text-slate-500">
              Synchronizing persistent notifications...
            </div>
          ) : items.length === 0 ? (
            <div className="rounded-md border border-dashed border-slate-200 bg-slate-50 p-6 text-center text-sm text-slate-600">
              No departmental notifications recorded yet for {authContext?.department_name}.
            </div>
          ) : (
            <ul className="space-y-2.5">
              {items.map((n) => (
                <li
                  key={n.id}
                  className="flex flex-wrap items-start justify-between gap-3 rounded-md border border-slate-200 bg-white px-4 py-3 text-sm"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-slate-900">{n.title}</span>
                      <Badge variant={n.severity === "critical" || n.severity === "high" ? "critical" : "operational"}>
                        {n.severity}
                      </Badge>
                      {n.routing_rule_code && (
                        <Badge variant="neutral">{n.routing_rule_code}</Badge>
                      )}
                      {n.acknowledged_at ? (
                        <Badge variant="success">Acknowledged</Badge>
                      ) : (
                        <Badge variant="moderate">Pending Ack</Badge>
                      )}
                    </div>
                    <p className="text-xs text-slate-700">{n.body}</p>
                    <div className="text-[11px] text-slate-500">
                      {formatUtcTimestamp(n.created_at)}
                      {n.notification_reason ? ` · Reason: ${n.notification_reason}` : ""}
                      {n.auto_deploy_triggered === false ? " · Human claim/dispatch required" : ""}
                    </div>
                  </div>
                  {!n.acknowledged_at && (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={ackMut.isPending}
                      onClick={() => ackMut.mutate(n.id)}
                    >
                      <CheckCheck className="mr-1.5 h-3.5 w-3.5" />
                      Acknowledge
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      {/* Live Realtime Stream Activity */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-bold">Realtime Socket Stream Log</CardTitle>
          <CardDescription>
            Instant change events on <code>public.notifications</code> during this active browser session.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {realtimeEvents.length === 0 ? (
            <div className="text-xs text-slate-500">
              Subscribed via filter <code>recipient_department_id=eq.{authContext?.department_id}</code>. New events will appear here immediately and persist above.
            </div>
          ) : (
            <ul className="space-y-2">
              {realtimeEvents.map((ev) => (
                <li
                  key={ev.id}
                  className="flex items-center justify-between rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-xs"
                >
                  <div>
                    <div className="font-semibold text-slate-900">{ev.title}</div>
                    <div className="text-slate-500">{formatUtcTimestamp(ev.createdAt)}</div>
                  </div>
                  <Badge variant={ev.severity === "critical" ? "critical" : "operational"}>
                    {ev.severity}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
