import { Navigate, Route, Routes } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { CommandLayout } from "@/components/layout/CommandLayout";
import { AuthProvider, useAuth } from "@/features/auth/AuthContext";
import { LoginPage } from "@/features/auth/LoginPage";
import { UnauthorizedWorkspacePage } from "@/features/auth/UnauthorizedWorkspacePage";
import { GeospatialMonitoringSection } from "@/features/sections/GeospatialMonitoringSection";
import { NotificationsSection } from "@/features/sections/NotificationsSection";
import { OverviewSection } from "@/features/sections/OverviewSection";
import {
  CommunicationSection,
  IncidentHistorySection,
  IncidentManagementSection,
  RescueTeamTrackingSection,
} from "@/features/sections/PhaseTwoSections";
import {
  AllocationCentreSection,
  ResourceManagementSection,
} from "@/features/sections/PhaseThreeSections";
import {
  EmployeeManagementSection,
  RescueTeamManagementSection,
} from "@/features/sections/DepartmentOrgSection";
import { SettingsSection } from "@/features/sections/SettingsSection";

function PortalRouter() {
  const { status, authContext } = useAuth();

  if (status === "initializing" || status === "loading_profile") {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-700">
        <div className="flex items-center gap-2 text-sm font-medium">
          <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
          Verifying departmental authorization...
        </div>
      </div>
    );
  }

  const authorizedCode = authContext?.profile?.department?.code;

  return (
    <Routes>
      <Route
        path="/login"
        element={
          status === "authorized" && authorizedCode ? (
            <Navigate to={`/workspace/${authorizedCode}/overview`} replace />
          ) : status === "unauthorized_role" ? (
            <UnauthorizedWorkspacePage />
          ) : (
            <LoginPage />
          )
        }
      />
      <Route
        path="/workspace/:departmentCode"
        element={
          status === "authorized" ? (
            <CommandLayout />
          ) : status === "unauthorized_role" ? (
            <UnauthorizedWorkspacePage />
          ) : (
            <Navigate to="/login" replace />
          )
        }
      >
        <Route index element={<Navigate to="overview" replace />} />
        <Route path="overview" element={<OverviewSection />} />
        <Route path="incidents" element={<IncidentManagementSection />} />
        <Route path="geospatial" element={<GeospatialMonitoringSection />} />
        <Route path="resources" element={<ResourceManagementSection />} />
        <Route path="allocation" element={<AllocationCentreSection />} />
        <Route path="employees" element={<EmployeeManagementSection />} />
        <Route path="rescue-teams" element={<RescueTeamManagementSection />} />
        <Route path="teams" element={<RescueTeamTrackingSection />} />
        <Route path="communication" element={<CommunicationSection />} />
        <Route path="notifications" element={<NotificationsSection />} />
        <Route path="history" element={<IncidentHistorySection />} />
        <Route path="settings" element={<SettingsSection />} />
      </Route>
      <Route
        path="*"
        element={
          status === "authorized" && authorizedCode ? (
            <Navigate to={`/workspace/${authorizedCode}/overview`} replace />
          ) : status === "unauthorized_role" ? (
            <UnauthorizedWorkspacePage />
          ) : (
            <Navigate to="/login" replace />
          )
        }
      />
    </Routes>
  );
}

export function App() {
  return (
    <AuthProvider>
      <PortalRouter />
    </AuthProvider>
  );
}

export default App;
