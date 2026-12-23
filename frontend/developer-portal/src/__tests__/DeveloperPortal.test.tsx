import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AuthContextResponse } from "@shared/contracts/pravah-contracts";
import { canReadDatabaseHealth, hasDeveloperPortalAccess } from "@shared/utils/error-parser";
import { DeveloperLayout } from "@/components/layout/DeveloperLayout";
import { DEVELOPER_NAV_ITEMS } from "@/config/navigation";
import { SystemHealthSection } from "@/features/sections/SystemHealthSection";

const mockLogout = vi.fn(async () => {});
const mockSignInWithPassword = vi.fn(async () => {});
let mockStatus = "authorized";
let mockDevAuth: AuthContextResponse | null = null;

vi.mock("@/features/auth/AuthContext", () => ({
  useDevAuth: () => ({
    status: mockStatus,
    session: null,
    authContext: mockDevAuth,
    errorMessage: null,
    api: {
      getRootHealth: async () => ({
        status: "ok",
        service: "pravah-api",
        version: "0.1.0",
        environment: "development",
        database_configured: true,
        timestamp: "2026-12-22T15:10:00Z",
      }),
      getDatabaseHealth: async () => ({
        status: "healthy",
        configured: true,
        reachable: true,
        backend: "postgresql+psycopg",
        message: "Database connectivity verified.",
        timestamp: "2026-12-22T15:10:01Z",
      }),
      getGeospatialAnalyticsSummary: async () => ({
        access_scope: "analytics_aggregate",
        interactive_map_permitted: false,
        live_location_records_exposed: false,
        active_departments_count: 5,
        spatial_index_engine: "PostgreSQL + PostGIS (SRID 4326 GIST)",
        cluster_metrics_status: "pending_phase_2",
        category_distribution: [{ category: "fire_rescue", active_departments_count: 1 }],
        generated_at: "2026-12-22T15:10:02Z",
      }),
      listDepartments: async () => ({
        source: "database",
        items: [],
        pagination: { total: 5, limit: 100, offset: 0 },
      }),
      getDeveloperMapLayers: async () => ({
        department_code: "ALL_ACTIVE",
        tile_attribution: "© OpenStreetMap contributors",
        viewport_center: { latitude: 17.721512, longitude: 83.301284 },
        incidents: [],
        resources: [],
        rescue_teams: [],
        routes: [],
      }),
      listDepartmentsAdmin: async () => [],
      createDepartment: async (payload: { code: string; name: string; short_name: string; category: "disaster_force" }) => ({
        id: "dept-new-1",
        code: payload.code,
        name: payload.name,
        short_name: payload.short_name,
        category: payload.category,
        is_active: true,
        is_emergency_response_eligible: true,
        assigned_hazard_categories: [],
        admins: [],
        admin_emails: [],
        employee_count: 0,
        active_team_count: 0,
        created_at: "2026-12-23T00:00:00Z",
        updated_at: "2026-12-23T00:00:00Z",
      }),
      updateDepartment: vi.fn(),
      getPhase2AnalyticsSummary: async () => ({
        total_reports_received: 5,
        unique_incidents_created: 3,
        reports_consolidated_into_existing: 2,
        duplicate_report_reduction_pct: 40.0,
        unidentified_incidents_count: 1,
        claimed_incidents_count: 1,
        unclaimed_incidents_count: 0,
        manual_review_required_count: 1,
        processing_failures_count: 0,
        outside_boundary_incidents_count: 0,
        location_uncertain_incidents_count: 0,
        avg_ai_latency_ms: 42.5,
        mock_classifications_count: 5,
        real_llm_classifications_count: 0,
        classification_distribution: [
          { category: "fire", count: 2 },
          { category: "traffic_accident", count: 1 },
        ],
        uncertainty_distribution: [{ category: "low_uncertainty", count: 4 }],
        department_notifications: [
          {
            department_code: "police",
            department_name: "Police Department",
            notifications_count: 4,
            auto_notified_count: 2,
            acknowledged_count: 1,
          },
        ],
        recent_clustering_events: [],
        privacy_notice: "Aggregate telemetry only; PII excluded.",
        evaluation_metrics_notice: "Precision/Recall/F1 omitted — no benchmark dataset attached.",
        generated_at: "2026-12-23T00:00:00Z",
      }),
      listAuditRecords: async () => [
        {
          id: "audit-1",
          actor_profile_id: null,
          actor_department_id: "11111111-1111-4111-8111-000000000001",
          actor_role_code: "department_officer",
          action: "incident.claimed",
          entity_type: "incident",
          entity_id: "inc-1",
          request_id: "req-1",
          metadata: {},
          occurred_at: "2026-12-23T00:00:00Z",
        },
      ],
      getUrgencyRankings: async () => ({
        config_version: 2,
        config_name: "pravah_phase3_wsm_v2",
        weights: {
          severity: 0.35,
          threat_to_life: 0.3,
          affected_population: 0.15,
          escalation_potential: 0.1,
          waiting_time: 0.1,
        },
        thresholds: { low: [0, 25], moderate: [25, 50], high: [50, 75], critical: [75, 100] },
        items: [
          {
            incident_id: "inc-phase3-1",
            incident_code: "SIM-VSP-2026-001",
            title: "Industrial Chemical Lab Fire — Marripalem",
            hazard_type: "fire" as const,
            status: "classified",
            primary_department_id: "11111111-1111-4111-8111-000000000002",
            primary_department_code: "fire_rescue",
            urgency_score: 77.5,
            priority_tier: "critical" as const,
            ranking_position: 1,
            config_version: 2,
            is_verified: true,
            is_simulated: true,
            first_reported_at: "2026-12-23T00:00:00Z",
            assessed_at: "2026-12-23T00:15:00Z",
            breakdown: {
              raw_factors: { severity: 4, threat_to_life: 4, affected_population: 3, escalation_potential: 4 },
              normalized_factors: { severity: 0.8, threat_to_life: 0.8, affected_population: 0.6, escalation_potential: 0.8, waiting_time: 0.25 },
              factor_weights: { severity: 0.35, threat_to_life: 0.3, affected_population: 0.15, escalation_potential: 0.1, waiting_time: 0.1 },
              weighted_contributions: { severity: 28, threat_to_life: 24, affected_population: 9, escalation_potential: 8, waiting_time: 2.5 },
              waiting_minutes_elapsed: 15,
              waiting_reference_minutes: 60,
              unknown_factors: [],
              is_complete: true,
              verification_status: "verified" as const,
              assessment_source: "department_verified" as const,
              prototype_disclaimer: "Prototype WSM calibration",
            },
          },
        ],
      }),
      simulateUrgencyWeights: async () => ({
        normalized_weights: {
          severity: 0.2,
          threat_to_life: 0.2,
          affected_population: 0.2,
          escalation_potential: 0.2,
          waiting_time: 0.2,
        },
        waiting_reference_minutes: 60,
        comparisons: [
          {
            incident_id: "inc-phase3-1",
            incident_code: "SIM-VSP-2026-001",
            title: "Industrial Chemical Lab Fire — Marripalem",
            is_simulated: true,
            original_score: 77.5,
            simulated_score: 65.0,
            score_delta: -12.5,
            original_rank: 1,
            simulated_rank: 1,
            rank_delta: 0,
            original_tier: "critical" as const,
            simulated_tier: "high" as const,
            simulated_contributions: { severity: 16, threat_to_life: 16, affected_population: 12, escalation_potential: 16, waiting_time: 5 },
          },
        ],
        simulated_allocation_plan: null,
        operational_state_modified: false,
        prototype_disclaimer: "Simulation only; operational state unchanged.",
      }),
      getPhase3AnalyticsSummary: async () => ({
        urgency_band_distribution: [{ tier: "critical", count: 1 }],
        latest_operational_plan: null,
        latest_simulation_plan: null,
        resource_utilization_by_department: [],
        osrm_metrics: {
          osrm_configured: true,
          osrm_base_url: "https://router.project-osrm.org",
          total_cached_routes: 4,
          osrm_live_routes: 4,
          fallback_routes: 0,
          infeasible_routes: 0,
          avg_travel_seconds: 420,
        },
        recent_plan_versions: [],
        recent_human_reviews: [],
        measured_accuracy_disclaimer: "No fabricated F1 metrics.",
      }),
      listResources: async () => [
        {
          id: "res-1",
          owner_department_id: "11111111-1111-4111-8111-000000000002",
          owner_department_code: "fire_rescue",
          owner_department_name: "Fire and Emergency Services",
          resource_code: "SIM-FIRE-ENG-01",
          name: "Marripalem Fire Tender 01",
          resource_type: "fire_tender",
          status: "available" as const,
          total_quantity: 1,
          available_quantity: 1,
          unit_label: "unit",
          home_station_name: "Marripalem Fire Station",
          home_location: { latitude: 17.7385, longitude: 83.2584 },
          current_location: { latitude: 17.7385, longitude: 83.2584 },
          location_updated_at: "2026-12-23T00:00:00Z",
          travel_constraints: {},
          operational_eligible: true,
          is_simulated: true,
          active_commitments_count: 0,
          capabilities: [],
          version: 1,
          created_at: "2026-12-23T00:00:00Z",
          updated_at: "2026-12-23T00:00:00Z",
        },
      ],
      listAllocationPlans: async () => [],
      comparePlans: vi.fn(),
      runDeveloperSandbox: async () => ({
        scenario_title: "Vizag Surge Stress Test",
        normalized_weights: {
          severity: 0.35,
          threat_to_life: 0.3,
          affected_population: 0.15,
          escalation_potential: 0.1,
          waiting_time: 0.1,
        },
        ranked_incidents: [
          {
            incident_id: "sbx-1",
            incident_code: "SIM-SANDBOX-FIRE-99",
            title: "Simulated Port Refinery Thermal Flash",
            is_simulated: true,
            original_score: 91.0,
            simulated_score: 91.0,
            score_delta: 0,
            original_rank: 1,
            simulated_rank: 1,
            rank_delta: 0,
            original_tier: "critical" as const,
            simulated_tier: "critical" as const,
            simulated_contributions: { severity: 35, threat_to_life: 30, affected_population: 12, escalation_potential: 9, waiting_time: 5 },
          },
        ],
        simulated_plan: {
          id: "sbx-plan-1",
          plan_group_id: "sbx-grp-1",
          plan_version: 1,
          parent_plan_id: null,
          scope_type: "simulation" as const,
          incident_id: null,
          department_id: null,
          plan_status: "simulation" as const,
          review_status: "simulation_only",
          review_notes: null,
          reviewed_by_profile_id: null,
          reviewed_at: null,
          trigger_event: "developer_sandbox",
          incident_state_version: 1,
          resource_state_version: 1,
          urgency_config_version: 2,
          solver_name: "ortools_cp_sat_lexicographic",
          solver_status: "OPTIMAL",
          optimality_proven: true,
          time_limit_seconds: 5,
          solver_duration_ms: 19,
          objective_value: 0,
          z1_unmet_demand: 0,
          z2_travel_cost_seconds: 410,
          z3_churn_count: 0,
          baseline_metrics: {},
          projected_metrics: {},
          comparison_summary: {},
          explanation_summary: {},
          assignments: [
            {
              id: "sbx-asgn-1",
              allocation_plan_id: "sbx-plan-1",
              incident_id: "sbx-1",
              incident_code: "SIM-SANDBOX-FIRE-99",
              incident_title: "Simulated Port Refinery Thermal Flash",
              incident_urgency_score: 91.0,
              resource_id: "res-1",
              resource_code: "SIM-FIRE-ENG-01",
              resource_name: "Marripalem Fire Tender 01",
              requirement_id: null,
              assigned_department_id: "11111111-1111-4111-8111-000000000002",
              assigned_department_code: "fire_rescue",
              assigned_quantity: 1,
              served_capabilities: [],
              change_type: "added" as const,
              previous_incident_id: null,
              previous_quantity: null,
              estimated_travel_seconds: 410,
              estimated_travel_minutes: 6.8,
              travel_distance_m: 3800,
              travel_source: "osrm_live",
              assignment_score: 91.0,
              assignment_status: "proposed" as const,
              review_status: "simulation_only",
              explanation: { summary_text: "Sandbox CP-SAT matched SIM-FIRE-ENG-01 via OSRM." },
            },
          ],
          unmet_demands: [],
          is_simulation: true,
          creates_rescue_mission: false,
          created_at: "2026-12-23T00:20:00Z",
          updated_at: "2026-12-23T00:20:00Z",
        },
        comparison_vs_baseline: null,
        operational_state_modified: false,
        creates_rescue_mission: false,
      }),
    },
    signInWithPassword: mockSignInWithPassword,
    refreshProfile: vi.fn(),
    logout: mockLogout,
  }),
}));

function makeRoleAuth(code: string, scope: "developer" | "system" | "department" | "civilian"): AuthContextResponse {
  return {
    authenticated: true,
    user_id: "dev-user-1",
    full_name: "PRAVAH Analyst",
    role: { id: "role-dev", code, name: code, scope },
    department_id: null,
    department_name: null,
    assigned_rescue_team: null,
    account_status: "active",
    authorized_capabilities:
      scope === "developer" || scope === "system"
        ? ["health:read", "analytics:read_geospatial_aggregates", "admin:manage_departments"]
        : ["profile:read_own"],
    profile: {
      id: "dev-user-1",
      role: { id: "role-dev", code, name: code, scope },
      department: null,
      full_name: "PRAVAH Analyst",
      preferred_language: "en",
      is_active: true,
      created_at: "2026-12-22T00:00:00Z",
      updated_at: "2026-12-22T00:00:00Z",
    },
    permissions:
      scope === "developer" || scope === "system"
        ? ["health:read", "analytics:read_geospatial_aggregates", "admin:manage_departments"]
        : ["profile:read_own"],
    workspace_scope: scope,
    issued_at: "2026-12-22T15:00:00Z",
    expires_at: "2026-12-22T16:00:00Z",
  };
}

describe("PRAVAH Developer Monitoring Portal", () => {
  beforeEach(() => {
    vi.unstubAllEnvs();
    mockLogout.mockClear();
    mockSignInWithPassword.mockClear();
    mockStatus = "authorized";
    mockDevAuth = makeRoleAuth("developer_analyst", "developer");
  });

  it("renders all 12 navigation items, displays live backend health, and logs out cleanly", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={["/portal/system-health"]}>
          <Routes>
            <Route path="/portal" element={<DeveloperLayout />}>
              <Route path="system-health" element={<SystemHealthSection />} />
            </Route>
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    for (const item of DEVELOPER_NAV_ITEMS) {
      expect(screen.getByText(item.label)).toBeInTheDocument();
    }

    expect(await screen.findByText(/Database connectivity verified\./i)).toBeInTheDocument();
    expect(screen.getByText("Analytical Read-Only Mode")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /logout/i }));
    expect(mockLogout).toHaveBeenCalledTimes(1);
  });

  it("renders Phase 2 Incident Intelligence & Clustering metrics without fabricated F1 or citizen PII", async () => {
    const { IncidentIntelligenceSection, AuditLogsSection } = await import(
      "@/features/sections/PendingAnalyticsSections"
    );
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <IncidentIntelligenceSection />
        <AuditLogsSection />
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/42.5 ms/i)).toBeInTheDocument();
    expect(screen.getByText(/Precision\/Recall\/F1 omitted/i)).toBeInTheDocument();
    expect(await screen.findByText(/incident\.claimed/i)).toBeInTheDocument();
    expect(screen.queryByText(/MapLibre/i)).not.toBeInTheDocument();
  });

  it("rejects unauthorized non-developer roles and renders cross-department GIS map in GeospatialAnalyticsSection", async () => {
    const { hasGeospatialAggregateAccess } = await import("@shared/utils/error-parser");
    const { GeospatialAnalyticsSection } = await import("@/features/sections/PendingAnalyticsSections");
    const officer = makeRoleAuth("department_officer", "department");
    const civilian = makeRoleAuth("civilian", "civilian");

    expect(hasDeveloperPortalAccess(officer)).toBe(false);
    expect(hasDeveloperPortalAccess(civilian)).toBe(false);
    expect(canReadDatabaseHealth(officer)).toBe(false);
    expect(canReadDatabaseHealth(civilian)).toBe(false);
    expect(hasGeospatialAggregateAccess(mockDevAuth)).toBe(true);
    expect(hasGeospatialAggregateAccess(officer)).toBe(false);

    expect(hasDeveloperPortalAccess(makeRoleAuth("developer_analyst", "developer"))).toBe(true);
    expect(hasDeveloperPortalAccess(makeRoleAuth("developer_monitor", "developer"))).toBe(true);
    expect(hasDeveloperPortalAccess(makeRoleAuth("system_admin", "system"))).toBe(true);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <GeospatialAnalyticsSection />
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/Cross-Department Citywide Operations Map/i)).toBeInTheDocument();
    expect(await screen.findByText(/0 Exposed \(RLS Enforced\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Cross-Department Monitoring \(MapLibre GL\)/i)).toBeInTheDocument();
  });

  it("renders Phase 3 UrgencyAnalysisSection weight simulator with zero-weight guard and isolated simulation", async () => {
    const { UrgencyAnalysisSection } = await import("@/features/sections/PhaseThreeAnalyticsSections");
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <UrgencyAnalysisSection />
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/Urgency Analysis & Weight Simulator Sandbox/i)).toBeInTheDocument();
    expect(screen.getByText(/operational_state_modified = false/i)).toBeInTheDocument();
    expect(screen.getByText(/Auto-normalized sum = 1.000/i)).toBeInTheDocument();

    const simBtn = screen.getByRole("button", { name: /Simulate Weight Sensitivity/i });
    fireEvent.click(simBtn);
    expect(await screen.findByText(/65\.0/)).toBeInTheDocument();
    expect(screen.getByText(/SIM-VSP-2026-001/i)).toBeInTheDocument();
  });

  it("renders Phase 3 ScenarioSimulationSection and executes isolated sandbox without auto-dispatch", async () => {
    const { ScenarioSimulationSection } = await import("@/features/sections/PhaseThreeAnalyticsSections");
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ScenarioSimulationSection />
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/Interactive Problem-Statement Simulation Sandbox/i)).toBeInTheDocument();
    const runBtn = screen.getByRole("button", { name: /Execute Sandbox Optimization/i });
    fireEvent.click(runBtn);
    expect(await screen.findByText(/Operational State Modified: false · Rescue Missions Created: false/i)).toBeInTheDocument();
    expect(screen.getAllByText(/SIM-SANDBOX-FIRE-99/i).length).toBeGreaterThan(0);
  });

  it("renders Developer LoginPage Quick Access for dev@pravah.local and triggers sign-in when password is available", async () => {
    vi.stubEnv("VITE_SUPABASE_URL", "https://example.supabase.co");
    vi.stubEnv("VITE_SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test");
    vi.stubEnv("VITE_DEMO_QUICK_ACCESS_PASSWORD", "");
    mockStatus = "unauthenticated";
    mockDevAuth = null;

    const { LoginPage } = await import("@/features/auth/LoginPage");
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <LoginPage />
      </QueryClientProvider>,
    );

    expect(await screen.findByText(/API Ready/i)).toBeInTheDocument();

    const quickBtn = screen.getByRole("button", { name: "Quick Access Developer Analyst" });
    fireEvent.click(quickBtn);
    expect(screen.getByLabelText(/Developer Email/i)).toHaveValue("dev@pravah.local");
    expect(mockSignInWithPassword).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: "demo-secret" } });
    fireEvent.click(quickBtn);
    await waitFor(() => {
      expect(mockSignInWithPassword).toHaveBeenCalledWith("dev@pravah.local", "demo-secret");
    });

    vi.stubEnv("VITE_DEMO_QUICK_ACCESS_PASSWORD", "env-quick-secret");
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: "stale-autofill" } });
    fireEvent.click(quickBtn);
    await waitFor(() => {
      expect(mockSignInWithPassword).toHaveBeenCalledWith("dev@pravah.local", "env-quick-secret");
    });
  });

  it("allows developer_analyst role to create a new department via DepartmentMonitoringSection", async () => {
    const { DepartmentMonitoringSection } = await import(
      "@/features/sections/DepartmentMonitoringSection"
    );
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <DepartmentMonitoringSection />
      </QueryClientProvider>,
    );

    const createToggle = await screen.findByRole("button", { name: /Create Department/i });
    fireEvent.click(createToggle);

    fireEvent.change(screen.getByLabelText(/Department Code/i), { target: { value: "coastal_security" } });
    fireEvent.change(screen.getByLabelText(/Department Name/i), { target: { value: "Coastal Security Patrol" } });
    fireEvent.change(screen.getByLabelText(/Short Name/i), { target: { value: "CSP" } });
    fireEvent.submit(screen.getByLabelText(/Department Code/i).closest("form")!);

    expect(
      await screen.findByText(/Department "Coastal Security Patrol" \(coastal_security\) created/i),
    ).toBeInTheDocument();
  });
});
