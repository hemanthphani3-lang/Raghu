import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import type { Session } from "@supabase/supabase-js";
import type { AuthContextResponse } from "@shared/contracts/pravah-contracts";
import { hasDeveloperPortalAccess, normalizeApiError } from "@shared/utils/error-parser";
import { createDeveloperApiClient } from "@/services/apiClient";
import { DeveloperPortalApi } from "@/services/developerApi";
import { getSupabaseClient } from "@/services/supabaseClient";

export type DevAuthStatus =
  | "initializing"
  | "unauthenticated"
  | "loading_profile"
  | "authorized"
  | "unauthorized_role"
  | "session_expired"
  | "error";

export interface DevAuthState {
  status: DevAuthStatus;
  session: Session | null;
  authContext: AuthContextResponse | null;
  errorMessage: string | null;
  api: DeveloperPortalApi;
  signInWithPassword: (email: string, password: string) => Promise<void>;
  refreshProfile: () => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<DevAuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [authContext, setAuthContext] = useState<AuthContextResponse | null>(null);
  const [status, setStatus] = useState<DevAuthStatus>("initializing");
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
    setErrorMessage("Your authentication session expired or was rejected. Sign in again.");
    const sb = getSupabaseClient();
    if (sb) void sb.auth.signOut();
  }, []);

  const api = useMemo(() => {
    const http = createDeveloperApiClient({
      getAccessToken: () => tokenRef.current,
      onUnauthorized: handleUnauthorized,
    });
    return new DeveloperPortalApi(http);
  }, [handleUnauthorized]);

  const resolveProfile = useCallback(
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
        if (hasDeveloperPortalAccess(profile)) {
          setStatus("authorized");
        } else {
          setStatus("unauthorized_role");
          setErrorMessage(
            `Role '${profile.role.name}' (${profile.workspace_scope}) is not permitted to access the Developer Monitoring Portal.`,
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
      setErrorMessage("Supabase environment variables are not configured.");
      return;
    }

    let mounted = true;
    void sb.auth.getSession().then(({ data }) => {
      if (!mounted) return;
      setSession(data.session ?? null);
      void resolveProfile(data.session ?? null);
    });

    const {
      data: { subscription },
    } = sb.auth.onAuthStateChange((_event, nextSession) => {
      if (!mounted) return;
      setSession(nextSession ?? null);
      void resolveProfile(nextSession ?? null);
    });

    return () => {
      mounted = false;
      subscription.unsubscribe();
    };
  }, [resolveProfile]);

  const signInWithPassword = useCallback(async (email: string, password: string) => {
    const sb = getSupabaseClient();
    if (!sb) throw new Error("Supabase client is not configured.");
    setErrorMessage(null);
    const { data, error } = await sb.auth.signInWithPassword({ email, password });
    if (error) throw error;
    setSession(data.session ?? null);
  }, []);

  const refreshProfile = useCallback(async () => {
    await resolveProfile(session);
  }, [resolveProfile, session]);

  const logout = useCallback(async () => {
    preservingErrorRef.current = false;
    tokenRef.current = null;
    setSession(null);
    setAuthContext(null);
    setErrorMessage(null);
    setStatus("unauthenticated");
    const sb = getSupabaseClient();
    if (sb) await sb.auth.signOut();
  }, []);

  const value = useMemo<DevAuthState>(
    () => ({
      status,
      session,
      authContext,
      errorMessage,
      api,
      signInWithPassword,
      refreshProfile,
      logout,
    }),
    [api, authContext, errorMessage, logout, refreshProfile, session, signInWithPassword, status],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useDevAuth(): DevAuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useDevAuth must be used inside AuthProvider");
  return ctx;
}
