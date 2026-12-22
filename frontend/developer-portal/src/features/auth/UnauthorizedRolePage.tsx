import { ShieldAlert } from "lucide-react";
import { BrandLogo } from "@/components/BrandLogo";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useDevAuth } from "@/features/auth/AuthContext";

export function UnauthorizedRolePage() {
  const { authContext, errorMessage, logout } = useDevAuth();

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 p-4">
      <Card className="w-full max-w-lg border-red-200 shadow-md">
        <CardHeader className="space-y-3 border-b border-slate-100">
          <BrandLogo />
          <div className="flex items-center gap-2 text-red-700">
            <ShieldAlert className="h-5 w-5" />
            <CardTitle className="text-lg text-red-800">Developer Portal Access Denied (403)</CardTitle>
          </div>
          <CardDescription>
            Only authorized developer, analyst, or system administrator roles may inspect backend telemetry.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 pt-5">
          <Alert variant="destructive">
            {errorMessage ||
              `Account role '${authContext?.role.code ?? "unknown"}' is not authorized for system telemetry.`}
          </Alert>
          <Button variant="outline" onClick={() => void logout()}>
            Sign Out
          </Button>
        </CardContent>
      </Card>
    </div>
  );
}
