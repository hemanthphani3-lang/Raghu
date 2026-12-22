import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import type { AuthContextResponse } from "@shared/contracts/pravah-contracts";
import { hasDepartmentWorkspaceAccess, normalizeApiError } from "@shared/utils/error-parser";
import { createPravahApiClient } from "@/services/apiClient";
import { DepartmentalPortalApi } from "@/services/pravahApi";
import { getSupabaseClient } from "@/services/supabaseClient";

export type PortalAuthStatus =
  | "initializing"
  | "unauthenticated"
  | "loading_profile"
  | "authorized"
  | "unauthorized_role"
  | "session_expired"
  | "error";

export interface AuthState {
  status: PortalAuthStatus;
  session: Session | null;
  accessToken: string | null;
  authContext: AuthContextResponse | null;
  errorMessage: string | null;
  api: DepartmentalPortalApi;
  signInWithPassword: (email: string, password: string) => Promise<void>;
  refreshProfile: () => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [authContext, setAuthContext] = useState<AuthContextResponse | null>(null);
  const [status, setStatus] = useState<PortalAuthStatus>("initializing");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const tokenRef = useRef<string | null>(null);
  tokenRef.current = session?.access_token ?? null;
  const preservingErrorRef = useRef(false);

  const handleUnauthorized = useCallback(() => {
    preservingErrorRef.current = true;
    tokenRef.current = null;
    setSession(null);
    setAuthContext(null);
    setStatus("session_expired");
    setErrorMessage("Your session expired or was rejected by FastAPI. Please sign in again.");
    const sb = getSupabaseClient();
    if (sb) {
      void sb.auth.signOut();
    }
  }, []);

  const api = useMemo(() => {
    const http = createPravahApiClient({
      getAccessToken: () => tokenRef.current,
      onUnauthorized: handleUnauthorized,
    });
    return new DepartmentalPortalApi(http);
  }, [handleUnauthorized]);

  const resolveAuthoritativeProfile = useCallback(
    async (nextSession: Session | null) => {
      if (!nextSession?.access_token) {
        tokenRef.current = null;
        setAuthContext(null);
        if (preservingErrorRef.current) {
          preservingErrorRef.current = false;
          setStatus("session_expired");
        } else {
          setStatus("unauthenticated");
          setErrorMessage(null);
        }
        return;
      }

      preservingErrorRef.current = false;
      tokenRef.current = nextSession.access_token;
      setStatus("loading_profile");
      setErrorMessage(null);
      try {
        const profile = await api.getAuthMe();
        setAuthContext(profile);
        if (hasDepartmentWorkspaceAccess(profile)) {
          setStatus("authorized");
        } else {
          setStatus("unauthorized_role");
          setErrorMessage(
            `Account role '${profile.role.name}' (${profile.workspace_scope}) is not authorized for a departmental workspace.`,
          );
        }
      } catch (err) {
        const parsed = normalizeApiError(err);
        setAuthContext(null);
        if (parsed.isUnauthorized) {
          handleUnauthorized();
          return;
        }
        setStatus("error");
        setErrorMessage(parsed.message);
      }
    },
    [api, handleUnauthorized],
  );

  useEffect(() => {
    const sb = getSupabaseClient();
    if (!sb) {
      setStatus("unauthenticated");
      setErrorMessage("Supabase environment variables are missing. Configure .env before authenticating.");
      return;
    }

    let mounted = true;
    void sb.auth.getSession().then(({ data }) => {
      if (!mounted) return;
      setSession(data.session ?? null);
      void resolveAuthoritativeProfile(data.session ?? null);
    });

    const {
      data: { subscription },
    } = sb.auth.onAuthStateChange((_event, nextSession) => {
      if (!mounted) return;
      setSession(nextSession ?? null);
      void resolveAuthoritativeProfile(nextSession ?? null);
    });

    return () => {
      mounted = false;
      subscription.unsubscribe();
    };
  }, [resolveAuthoritativeProfile]);

  const signInWithPassword = useCallback(async (email: string, password: string) => {
    const sb = getSupabaseClient();
    if (!sb) {
      throw new Error("Supabase configuration is missing.");
    }
    setErrorMessage(null);
    const { data, error } = await sb.auth.signInWithPassword({ email, password });
    if (error) {
      throw error;
    }
    setSession(data.session ?? null);
  }, []);

  const refreshProfile = useCallback(async () => {
    await resolveAuthoritativeProfile(session);
  }, [resolveAuthoritativeProfile, session]);

  const logout = useCallback(async () => {
    preservingErrorRef.current = false;
    tokenRef.current = null;
    setSession(null);
    setAuthContext(null);
    setErrorMessage(null);
    setStatus("unauthenticated");
    const sb = getSupabaseClient();
    if (sb) {
      await sb.auth.signOut();
    }
  }, []);

  const value = useMemo<AuthState>(
    () => ({
      status,
      session,
      accessToken: session?.access_token ?? null,
      authContext,
      errorMessage,
      api,
      signInWithPassword,
      refreshProfile,
      logout,
    }),
    [accessTokenFromSession(session), api, authContext, errorMessage, logout, refreshProfile, session, signInWithPassword, status],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

function accessTokenFromSession(session: Session | null): string | null {
  return session?.access_token ?? null;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used within AuthProvider");
  }
  return ctx;
}
