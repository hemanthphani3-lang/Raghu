import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, AlertTriangle, Lock, ServerCrash } from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { getDeveloperEnv } from "@/config/env";
import { useDevAuth } from "@/features/auth/AuthContext";

export function LoginPage() {
  const { api, signInWithPassword, status, errorMessage } = useDevAuth();
  const env = getDeveloperEnv();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // Only call public /health pre-login (database health requires verified developer auth)
  const rootHealth = useQuery({
    queryKey: ["dev-root-health"],
    queryFn: () => api.getRootHealth(),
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
    <div className="flex min-h-screen flex-col justify-between bg-slate-100 px-4 py-10">
      <div className="mx-auto w-full max-w-md space-y-6">
        <div className="flex items-center justify-between">
          <BrandLogo subtitle="System Observability & Diagnostics" />
          <Badge variant={rootHealth.isSuccess ? "success" : "critical"} className="gap-1">
            {rootHealth.isSuccess ? (
              <>
                <Activity className="h-3 w-3" />
                API Ready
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
              <Alert variant="destructive" className="mb-4 flex items-start gap-2">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{formError || errorMessage}</span>
              </Alert>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor="dev-email">Developer Email</Label>
                <Input
                  id="dev-email"
                  type="email"
                  autoComplete="email"
                  placeholder="analyst@pravah.visakhapatnam.example"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="dev-password">Password</Label>
                <Input
                  id="dev-password"
                  type="password"
                  autoComplete="current-password"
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
