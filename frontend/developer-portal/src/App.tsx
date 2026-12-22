import { Navigate, Route, Routes } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { DeveloperLayout } from "@/components/layout/DeveloperLayout";
import { AuthProvider, useDevAuth } from "@/features/auth/AuthContext";
import { LoginPage } from "@/features/auth/LoginPage";
import { UnauthorizedRolePage } from "@/features/auth/UnauthorizedRolePage";
import { DepartmentMonitoringSection } from "@/features/sections/DepartmentMonitoringSection";
import { GlobalOverviewSection } from "@/features/sections/GlobalOverviewSection";
import {
  AuditLogsSection,
  ClusteringAnalysisSection,
  GeospatialAnalyticsSection,
  IncidentIntelligenceSection,
} from "@/features/sections/PendingAnalyticsSections";
import {
  AllocationAnalysisSection,
  DynamicReallocationSection,
  ResourceAnalyticsSection,
  ScenarioSimulationSection,
  UrgencyAnalysisSection,
} from "@/features/sections/PhaseThreeAnalyticsSections";
import { SystemHealthSection } from "@/features/sections/SystemHealthSection";

function DeveloperRouter() {
  const { status } = useDevAuth();

  if (status === "initializing" || status === "loading_profile") {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-700">
        <div className="flex items-center gap-2 text-sm font-medium">
          <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
          Validating developer monitoring authorization...
        </div>
      </div>
    );
  }

  return (
    <Routes>
      <Route
        path="/login"
        element={
          status === "authorized" ? (
            <Navigate to="/portal/overview" replace />
          ) : status === "unauthorized_role" ? (
            <UnauthorizedRolePage />
          ) : (
            <LoginPage />
          )
        }
      />
      <Route
        path="/portal"
        element={
          status === "authorized" ? (
            <DeveloperLayout />
          ) : status === "unauthorized_role" ? (
            <UnauthorizedRolePage />
          ) : (
            <Navigate to="/login" replace />
          )
        }
      >
        <Route index element={<Navigate to="overview" replace />} />
        <Route path="overview" element={<GlobalOverviewSection />} />
        <Route path="incident-intelligence" element={<IncidentIntelligenceSection />} />
        <Route path="geospatial-analytics" element={<GeospatialAnalyticsSection />} />
        <Route path="clustering-analysis" element={<ClusteringAnalysisSection />} />
        <Route path="urgency-analysis" element={<UrgencyAnalysisSection />} />
        <Route path="resource-analytics" element={<ResourceAnalyticsSection />} />
        <Route path="allocation-analysis" element={<AllocationAnalysisSection />} />
        <Route path="dynamic-reallocation" element={<DynamicReallocationSection />} />
        <Route path="scenario-simulation" element={<ScenarioSimulationSection />} />
        <Route path="department-monitoring" element={<DepartmentMonitoringSection />} />
        <Route path="system-health" element={<SystemHealthSection />} />
        <Route path="audit-logs" element={<AuditLogsSection />} />
      </Route>
      <Route
        path="*"
        element={
          status === "authorized" ? (
            <Navigate to="/portal/overview" replace />
          ) : status === "unauthorized_role" ? (
            <UnauthorizedRolePage />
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
      <DeveloperRouter />
    </AuthProvider>
  );
}

export default App;
