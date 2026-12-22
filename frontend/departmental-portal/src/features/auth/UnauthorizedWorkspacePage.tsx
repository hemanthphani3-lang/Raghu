import { Link } from "react-router-dom";
import { ShieldX } from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/features/auth/AuthContext";

export interface UnauthorizedWorkspacePageProps {
  requestedDepartmentCode?: string;
}

export function UnauthorizedWorkspacePage({ requestedDepartmentCode }: UnauthorizedWorkspacePageProps) {
  const { authContext, logout, errorMessage } = useAuth();
  const authorizedCode = authContext?.profile?.department?.code;

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-4">
      <Card className="w-full max-w-lg border-red-200 shadow-md">
        <CardHeader className="space-y-3 border-b border-slate-100">
          <BrandLogo />
          <div className="flex items-center gap-2 text-red-700">
            <ShieldX className="h-5 w-5" />
            <CardTitle className="text-lg text-red-800">Workspace Authorization Rejected (403)</CardTitle>
          </div>
          <CardDescription>
            PRAVAH enforces strict backend departmental isolation. Arbitrary workspace URLs and non-departmental
            accounts cannot access protected command portals.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 pt-5">
          <Alert variant="destructive">
            {requestedDepartmentCode && authorizedCode ? (
              <span>
                Your profile belongs to <strong>{authContext?.department_name}</strong> (
                <code>{authorizedCode}</code>) and is not authorized to open workspace{" "}
                <code>{requestedDepartmentCode}</code>.
              </span>
            ) : (
              <span>
                {errorMessage ||
                  "Your authenticated role or department binding does not permit departmental workspace access."}
              </span>
            )}
          </Alert>

          <div className="flex flex-wrap gap-3">
            {authorizedCode && authContext?.workspace_scope === "department" && (
              <Button asChild variant="default">
                <Link to={`/workspace/${authorizedCode}/overview`}>
                  Return to {authContext.department_name} Workspace
                </Link>
              </Button>
            )}
            <Button variant="outline" onClick={() => void logout()}>
              Sign Out
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
