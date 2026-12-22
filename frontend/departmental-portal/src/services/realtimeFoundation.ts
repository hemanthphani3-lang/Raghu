import type { RealtimeChannel } from "@supabase/supabase-js";
import { getSupabaseClient } from "@/services/supabaseClient";

export type RealtimeConnectionStatus = "idle" | "connecting" | "subscribed" | "error" | "unconfigured";

export interface RealtimeNotificationEvent {
  id: string;
  title: string;
  severity: string;
  createdAt: string;
}

export function subscribeDepartmentNotificationsFoundation(
  departmentId: string,
  accessToken: string,
  onStatusChange: (status: RealtimeConnectionStatus) => void,
  onEvent: (event: RealtimeNotificationEvent) => void,
): () => void {
  const client = getSupabaseClient();
  if (!client || !departmentId || !accessToken) {
    onStatusChange("unconfigured");
    return () => {};
  }

  onStatusChange("connecting");
  void client.realtime.setAuth(accessToken);

  const channel: RealtimeChannel = client
    .channel(`pravah:department:${departmentId}:notifications`)
    .on(
      "postgres_changes",
      {
        event: "INSERT",
        schema: "public",
        table: "notifications",
        filter: `recipient_department_id=eq.${departmentId}`,
      },
      (payload) => {
        const record = (payload.new || {}) as Record<string, unknown>;
        onEvent({
          id: String(record.id || crypto.randomUUID()),
          title: String(record.title || "Department Notification"),
          severity: String(record.severity || "info"),
          createdAt: String(record.created_at || new Date().toISOString()),
        });
      },
    )
    .subscribe((status) => {
      if (status === "SUBSCRIBED") {
        onStatusChange("subscribed");
      } else if (status === "CHANNEL_ERROR" || status === "TIMED_OUT") {
        onStatusChange("error");
      }
    });

  return () => {
    void client.removeChannel(channel);
  };
}
