import { useRef, useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, KeyRound, Loader2, Lock, RefreshCw, ServerCrash, Zap } from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { getDepartmentVisualProfile } from "@/config/departments";
import { getPortalEnv } from "@/config/env";
import { useAuth } from "@/features/auth/AuthContext";
import { cn } from "@/lib/utils";

interface QuickAccessDepartment {
  code: string;
  label: string;
  email: string;
  roleSummary: string;
}

const QUICK_ACCESS_DEPARTMENTS: readonly QuickAccessDepartment[] = [
  { code: "police", label: "Police", email: "police@pravah.local", roleSummary: "Law & Perimeter" },
  { code: "fire_rescue", label: "Fire & Emergency", email: "fire@pravah.local", roleSummary: "Fire & Rescue" },
  { code: "medical_health", label: "Medical & Health", email: "medical@pravah.local", roleSummary: "Trauma & EMS" },
  { code: "transport", label: "Transport", email: "transport@pravah.local", roleSummary: "Traffic & Recovery" },
  { code: "power_epdcl", label: "APEPDCL", email: "apepdcl@pravah.local", roleSummary: "Power Utility" },
];

export function LoginPage() {
  const { api, signInWithPassword, refreshProfile, status, errorMessage } = useAuth();
  const env = getPortalEnv();
  const passwordInputRef = useRef<HTMLInputElement | null>(null);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [activeQuickDept, setActiveQuickDept] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [quickAccessHint, setQuickAccessHint] = useState<string | null>(null);

  const healthQuery = useQuery({
    queryKey: ["root-health"],
    queryFn: () => api.getRootHealth(),
    retry: 4,
    retryDelay: 3000,
    refetchInterval: (query) => (query.state.status === "success" ? 30000 : 5000),
  });

  const departmentsQuery = useQuery({
    queryKey: ["public-active-departments"],
    queryFn: () => api.listActiveDepartments(),
    retry: 3,
    retryDelay: 3000,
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
      setActiveQuickDept(null);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    await authenticate(email, password);
  };

  const handleQuickAccess = async (dept: QuickAccessDepartment) => {
    if (!env.isConfigured || submitting) return;
    setEmail(dept.email);
    setFormError(null);
    const effectivePassword = env.demoQuickAccessPassword || password;
    if (!effectivePassword) {
      setQuickAccessHint(
        `Selected ${dept.label} (${dept.email}). Enter your password below to sign in, or configure VITE_DEMO_QUICK_ACCESS_PASSWORD for 1-click access.`,
      );
      passwordInputRef.current?.focus();
      return;
    }
    setActiveQuickDept(dept.code);
    await authenticate(dept.email, effectivePassword);
  };

  const isOneClickReady = Boolean(env.demoQuickAccessPassword || password);
  const isApiOnline = healthQuery.isSuccess || departmentsQuery.isSuccess;
  const isCheckingApi =
    !isApiOnline &&
    (healthQuery.isPending ||
      healthQuery.isFetching ||
      departmentsQuery.isPending ||
      departmentsQuery.isFetching);

  return (
    <div className="flex min-h-screen flex-col justify-between bg-slate-100 px-4 py-8">
      <div className="mx-auto w-full max-w-lg space-y-6">
        <div className="flex items-center justify-between">
          <BrandLogo subtitle="Visakhapatnam Departmental Command" />
          <Badge
            variant={isApiOnline ? "success" : isCheckingApi ? "moderate" : "critical"}
            className="gap-1"
          >
            {isApiOnline ? (
              <>
                <CheckCircle2 className="h-3 w-3" />
                API Online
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
                Department-Authorized Access
              </span>
            </div>
            <CardTitle className="text-xl">Sign In to Command Workspace</CardTitle>
            <CardDescription>
              Your assigned emergency department workspace is determined strictly from backend authentication
              after Supabase sign-in.
            </CardDescription>
          </CardHeader>
          <CardContent className="pt-5">
            {!env.isConfigured && (
              <Alert variant="warning" className="mb-4">
                Supabase client environment variables (`VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY`) are not configured.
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
                    Quick Access &mdash; 5 Departments
                  </span>
                </div>
                <Badge variant={isOneClickReady ? "success" : "neutral"} className="text-[10px]">
                  {isOneClickReady ? "1-Click Ready" : "Select & Enter Password"}
                </Badge>
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {QUICK_ACCESS_DEPARTMENTS.map((dept, idx) => {
                  const visual = getDepartmentVisualProfile(dept.code);
                  const DeptIcon = visual.icon;
                  const isSelected = email.trim().toLowerCase() === dept.email;
                  const isLoadingThis = submitting && activeQuickDept === dept.code;
                  return (
                    <button
                      key={dept.code}
                      type="button"
                      disabled={submitting || !env.isConfigured}
                      onClick={() => void handleQuickAccess(dept)}
                      aria-label={`Quick Access ${dept.label}`}
                      className={cn(
                        "flex items-center gap-2.5 rounded-md border bg-white px-3 py-2 text-left transition hover:border-blue-400 hover:bg-blue-50/40 disabled:cursor-not-allowed disabled:opacity-60",
                        idx === QUICK_ACCESS_DEPARTMENTS.length - 1 && "sm:col-span-2",
                        isSelected ? "border-blue-600 ring-1 ring-blue-600" : "border-slate-200",
                      )}
                    >
                      <span
                        className={cn(
                          "flex h-8 w-8 shrink-0 items-center justify-center rounded-md border",
                          visual.badgeClass,
                        )}
                      >
                        <DeptIcon className="h-4 w-4" />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-xs font-semibold text-slate-900">
                          {isLoadingThis ? `Signing into ${dept.label}...` : dept.label}
                        </span>
                        <span className="block truncate text-[11px] text-slate-500">
                          {dept.email} &middot; {dept.roleSummary}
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
                <Label htmlFor="email">Official Email</Label>
                <Input
                  id="email"
                  type="email"
                  autoComplete="email"
                  placeholder="police@pravah.local"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="password">Password</Label>
                <Input
                  ref={passwordInputRef}
                  id="password"
                  type="password"
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </div>

              <Button type="submit" className="w-full" disabled={submitting || !env.isConfigured}>
                {submitting || status === "loading_profile"
                  ? "Verifying Departmental Authorization..."
                  : "Authenticate & Enter Workspace"}
              </Button>
            </form>

            <div className="mt-6 border-t border-slate-100 pt-4">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                Active Database Agencies ({departmentsQuery.data?.pagination.total ?? "—"})
              </p>
              <div className="flex flex-wrap gap-1.5">
                {(departmentsQuery.data?.items ?? []).map((dept) => (
                  <Badge key={dept.id} variant="neutral">
                    {dept.short_name}
                  </Badge>
                ))}
                {departmentsQuery.isError && (
                  <span className="text-xs text-slate-500">Department directory unavailable until API is reachable.</span>
                )}
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <p className="mx-auto mt-8 text-center text-xs text-slate-500">
        PRAVAH &mdash; Priority-based Resource Allocation through Visual Analysis of Hazards &middot; Visakhapatnam
      </p>
    </div>
  );
}
