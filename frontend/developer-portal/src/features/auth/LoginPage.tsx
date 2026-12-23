import { useRef, useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  KeyRound,
  Loader2,
  Lock,
  RefreshCw,
  ServerCrash,
  ShieldCheck,
  Terminal,
  Zap,
} from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { getDeveloperEnv } from "@/config/env";
import { useDevAuth } from "@/features/auth/AuthContext";
import { cn } from "@/lib/utils";

const QUICK_ACCESS_ACCOUNTS = [
  {
    key: "developer",
    ariaLabel: "Quick Access Developer Analyst",
    label: "Developer Analyst",
    email: "dev@pravah.local",
    subtitle: "developer_analyst · Telemetry, GIS & Department Provisioning",
  },
  {
    key: "system_admin",
    ariaLabel: "Quick Access System Admin",
    label: "System Administrator",
    email: "admin@pravah.local",
    subtitle: "system_admin · Dynamic Department Administration",
  },
] as const;

export function LoginPage() {
  const { api, signInWithPassword, refreshProfile, status, errorMessage } = useDevAuth();
  const env = getDeveloperEnv();
  const passwordInputRef = useRef<HTMLInputElement | null>(null);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [quickLoadingKey, setQuickLoadingKey] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [quickAccessHint, setQuickAccessHint] = useState<string | null>(null);

  // Only call public /health pre-login (database health requires verified developer auth)
  const rootHealth = useQuery({
    queryKey: ["dev-root-health"],
    queryFn: () => api.getRootHealth(),
    retry: 4,
    retryDelay: 3000,
    refetchInterval: (query) => (query.state.status === "success" ? 30000 : 5000),
  });

  const authenticate = async (targetEmail: string, targetPassword: string) => {
    setFormError(null);
    setQuickAccessHint(null);
    setSubmitting(true);
    try {
      await signInWithPassword(targetEmail.trim(), targetPassword);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
      setQuickLoadingKey(null);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    await authenticate(email, password);
  };

  const handleQuickAccess = async (account: (typeof QUICK_ACCESS_ACCOUNTS)[number]) => {
    if (!env.isConfigured || submitting) return;
    setEmail(account.email);
    setFormError(null);
    const effectivePassword = env.demoQuickAccessPassword || password;
    if (!effectivePassword) {
      setQuickAccessHint(
        `Selected ${account.label} (${account.email}). Enter your password below to sign in, or configure VITE_DEMO_QUICK_ACCESS_PASSWORD for 1-click access.`,
      );
      passwordInputRef.current?.focus();
      return;
    }
    setQuickLoadingKey(account.key);
    await authenticate(account.email, effectivePassword);
  };

  const isOneClickReady = Boolean(env.demoQuickAccessPassword || password);
  const isApiOnline = rootHealth.isSuccess;
  const isCheckingApi = !isApiOnline && (rootHealth.isPending || rootHealth.isFetching);

  return (
    <div className="flex min-h-screen flex-col justify-between bg-slate-100 px-4 py-10">
      <div className="mx-auto w-full max-w-lg space-y-6">
        <div className="flex items-center justify-between">
          <BrandLogo subtitle="System Observability & Diagnostics" />
          <Badge
            variant={isApiOnline ? "success" : isCheckingApi ? "moderate" : "critical"}
            className="gap-1"
          >
            {isApiOnline ? (
              <>
                <Activity className="h-3 w-3" />
                API Ready
              </>
            ) : isCheckingApi ? (
              <>
                <Loader2 className="h-3 w-3 animate-spin" />
                Waking API...
              </>
            ) : (
              <>
                <ServerCrash className="h-3 w-3" />
                API Offline
              </>
            )}
          </Badge>
        </div>

        <Card className="border-slate-200 shadow-md">
          <CardHeader className="space-y-2 border-b border-slate-100 pb-4">
            <div className="flex items-center gap-2 text-blue-700">
              <Lock className="h-4 w-4" />
              <span className="text-xs font-semibold uppercase tracking-wider">
                Developer & System Analyst Gate
              </span>
            </div>
            <CardTitle className="text-xl">Developer Portal Sign In</CardTitle>
            <CardDescription>
              Restricted to verified <code>developer_analyst</code>, <code>developer_monitor</code>, and{" "}
              <code>system_admin</code> profiles. No operational deployment actions or citizen PII are accessible.
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-5">
            {!env.isConfigured && (
              <Alert variant="warning" className="mb-4">
                Supabase public environment variables are not configured in `.env`.
              </Alert>
            )}

            {(formError || (errorMessage && status !== "unauthenticated")) && (
              <Alert variant="destructive" className="mb-4 flex items-start justify-between gap-3">
                <div className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{formError || errorMessage}</span>
                </div>
                {status === "error" && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="shrink-0 bg-white text-slate-900"
                    onClick={() => void refreshProfile()}
                  >
                    <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
                    Retry
                  </Button>
                )}
              </Alert>
            )}

            <div className="mb-5 rounded-lg border border-slate-200 bg-slate-50/80 p-3.5">
              <div className="mb-2.5 flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <Zap className="h-3.5 w-3.5 text-blue-600" />
                  <span className="text-xs font-semibold uppercase tracking-wider text-slate-700">
                    Quick Access &mdash; Developer Console
                  </span>
                </div>
                <Badge variant={isOneClickReady ? "success" : "neutral"} className="text-[10px]">
                  {isOneClickReady ? "1-Click Ready" : "Select & Enter Password"}
                </Badge>
              </div>
              <div className="space-y-2">
                {QUICK_ACCESS_ACCOUNTS.map((account) => {
                  const isSelected = email.trim().toLowerCase() === account.email;
                  const isLoadingAccount = quickLoadingKey === account.key;
                  const isAdminAccount = account.key === "system_admin";
                  return (
                    <button
                      key={account.key}
                      type="button"
                      disabled={submitting || !env.isConfigured}
                      onClick={() => void handleQuickAccess(account)}
                      aria-label={account.ariaLabel}
                      className={cn(
                        "flex w-full items-center gap-3 rounded-md border bg-white px-3 py-2.5 text-left transition hover:border-blue-400 hover:bg-blue-50/40 disabled:cursor-not-allowed disabled:opacity-60",
                        isSelected ? "border-blue-600 ring-1 ring-blue-600" : "border-slate-200",
                      )}
                    >
                      <span
                        className={cn(
                          "flex h-8 w-8 shrink-0 items-center justify-center rounded-md border",
                          isAdminAccount
                            ? "border-indigo-200 bg-indigo-50 text-indigo-700"
                            : "border-blue-200 bg-blue-50 text-blue-700",
                        )}
                      >
                        {isAdminAccount ? <ShieldCheck className="h-4 w-4" /> : <Terminal className="h-4 w-4" />}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-xs font-semibold text-slate-900">
                          {isLoadingAccount ? `Signing in as ${account.label}...` : account.label}
                        </span>
                        <span className="block truncate text-[11px] text-slate-500">
                          {account.email} &middot; {account.subtitle}
                        </span>
                      </span>
                    </button>
                  );
                })}
              </div>
              {quickAccessHint && (
                <p className="mt-2.5 flex items-center gap-1.5 text-xs text-blue-700">
                  <KeyRound className="h-3.5 w-3.5 shrink-0" />
                  <span>{quickAccessHint}</span>
                </p>
              )}
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor="dev-email">Developer Email</Label>
                <Input
                  id="dev-email"
                  type="email"
                  autoComplete="email"
                  placeholder="dev@pravah.local"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="dev-password">Password</Label>
                <Input
                  ref={passwordInputRef}
                  id="dev-password"
                  type="password"
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </div>

              <Button type="submit" className="w-full" disabled={submitting || !env.isConfigured}>
                {submitting || status === "loading_profile"
                  ? "Verifying Developer Role..."
                  : "Sign In to Monitoring Console"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>

      <p className="mx-auto mt-8 text-center text-xs text-slate-500">
        PRAVAH Analytical Telemetry Console &middot; Read-Only Infrastructure Monitoring
      </p>
    </div>
  );
}
