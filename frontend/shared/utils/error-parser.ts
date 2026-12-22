import type { AuthContextResponse, ErrorResponse } from "../contracts/pravah-contracts";

export interface NormalizedApiError {
  status: number | null;
  code: string;
  message: string;
  requestId: string | null;
  isNetworkError: boolean;
  isUnauthorized: boolean;
  isForbidden: boolean;
}

export function normalizeApiError(err: unknown): NormalizedApiError {
  if (typeof err === "object" && err !== null) {
    const maybeAxios = err as {
      message?: string;
      code?: string;
      response?: {
        status?: number;
        data?: Partial<ErrorResponse> | { detail?: unknown };
      };
    };

    const status = maybeAxios.response?.status ?? null;
    const data = maybeAxios.response?.data as Partial<ErrorResponse> | undefined;

    if (data && typeof data === "object" && "error" in data && data.error) {
      return {
        status,
        code: data.error.code || "API_ERROR",
        message: data.error.message || "Request failed.",
        requestId: data.request_id ?? null,
        isNetworkError: false,
        isUnauthorized: status === 401,
        isForbidden: status === 403,
      };
    }

    if (status !== null) {
      return {
        status,
        code: status === 401 ? "UNAUTHORIZED" : status === 403 ? "FORBIDDEN" : `HTTP_${status}`,
        message: maybeAxios.message || `Server responded with status ${status}.`,
        requestId: null,
        isNetworkError: false,
        isUnauthorized: status === 401,
        isForbidden: status === 403,
      };
    }

    return {
      status: null,
      code: maybeAxios.code || "NETWORK_ERROR",
      message: maybeAxios.message || "Unable to reach PRAVAH backend API.",
      requestId: null,
      isNetworkError: true,
      isUnauthorized: false,
      isForbidden: false,
    };
  }

  return {
    status: null,
    code: "UNKNOWN_ERROR",
    message: "An unexpected client error occurred.",
    requestId: null,
    isNetworkError: false,
    isUnauthorized: false,
    isForbidden: false,
  };
}

export const DEVELOPER_PORTAL_ROLES = new Set([
  "developer_analyst",
  "developer_monitor",
  "system_admin",
]);

export function hasDepartmentWorkspaceAccess(auth: AuthContextResponse | null | undefined): boolean {
  if (!auth || !auth.authenticated || auth.account_status !== "active") {
    return false;
  }
  return (
    auth.workspace_scope === "department" &&
    Boolean(auth.department_id) &&
    Boolean(auth.profile?.department?.code) &&
    Boolean(auth.profile?.department?.is_active)
  );
}

export function hasDeveloperPortalAccess(auth: AuthContextResponse | null | undefined): boolean {
  if (!auth || !auth.authenticated || auth.account_status !== "active") {
    return false;
  }
  return (
    DEVELOPER_PORTAL_ROLES.has(auth.role.code) &&
    (auth.workspace_scope === "developer" || auth.workspace_scope === "system")
  );
}

export function canReadDatabaseHealth(auth: AuthContextResponse | null | undefined): boolean {
  if (!hasDeveloperPortalAccess(auth)) {
    return false;
  }
  return (
    auth?.authorized_capabilities.includes("health:read") === true ||
    auth?.permissions.includes("health:read") === true
  );
}

export function hasDepartmentMapAccess(auth: AuthContextResponse | null | undefined): boolean {
  if (!hasDepartmentWorkspaceAccess(auth)) {
    return false;
  }
  return (
    auth?.authorized_capabilities.includes("map:view_departmental") === true ||
    auth?.permissions.includes("map:view_departmental") === true
  );
}

export function hasRescueMapAccess(auth: AuthContextResponse | null | undefined): boolean {
  if (!auth || !auth.authenticated || auth.account_status !== "active") {
    return false;
  }
  return (
    auth.workspace_scope === "rescue" &&
    Boolean(auth.department_id) &&
    Boolean(auth.assigned_rescue_team) &&
    (auth.authorized_capabilities.includes("map:view_rescue") ||
      auth.permissions.includes("map:view_rescue"))
  );
}

export function hasGeospatialAggregateAccess(auth: AuthContextResponse | null | undefined): boolean {
  if (!hasDeveloperPortalAccess(auth)) {
    return false;
  }
  return (
    auth?.authorized_capabilities.includes("analytics:read_geospatial_aggregates") === true ||
    auth?.permissions.includes("analytics:read_geospatial_aggregates") === true
  );
}

export function formatUtcTimestamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return iso;
  return parsed.toISOString().replace("T", " ").replace(/\.\d+Z$/, " UTC");
}
