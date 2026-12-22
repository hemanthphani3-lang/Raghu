import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Lock, ServerCrash } from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { getPortalEnv } from "@/config/env";
import { useAuth } from "@/features/auth/AuthContext";

export function LoginPage() {
  const { api, signInWithPassword, status, errorMessage } = useAuth();
  const env = getPortalEnv();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const healthQuery = useQuery({
    queryKey: ["root-health"],
    queryFn: () => api.getRootHealth(),
    retry: 1,
    refetchInterval: 30000,
  });

  const departmentsQuery = useQuery({
    queryKey: ["public-active-departments"],
    queryFn: () => api.listActiveDepartments(),
    retry: 1,
  });

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setSubmitting(true);
    try {
      await signInWithPassword(email.trim(), password);
    } catch (err) {
      setFormError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen flex-col justify-between bg-slate-100 px-4 py-8">
      <div className="mx-auto w-full max-w-md space-y-6">
        <div className="flex items-center justify-between">
          <BrandLogo subtitle="Visakhapatnam Departmental Command" />
          <Badge variant={healthQuery.isSuccess ? "success" : "critical"} className="gap-1">
            {healthQuery.isSuccess ? (
              <>
                <CheckCircle2 className="h-3 w-3" />
                API Online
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
              <Alert variant="destructive" className="mb-4 flex items-start gap-2">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{formError || errorMessage}</span>
              </Alert>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor="email">Official Email</Label>
                <Input
                  id="email"
                  type="email"
                  autoComplete="email"
                  placeholder="officer@visakhapatnam.gov.in"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="password">Password</Label>
                <Input
                  id="password"
                  type="password"
                  autoComplete="current-password"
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
