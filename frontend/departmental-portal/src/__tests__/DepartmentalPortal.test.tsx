import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { AuthContextResponse } from "@shared/contracts/pravah-contracts";
import {
  canReadDatabaseHealth,
  hasDepartmentWorkspaceAccess,
  normalizeApiError,
} from "@shared/utils/error-parser";
import { CommandLayout } from "@/components/layout/CommandLayout";
import { DEPARTMENTAL_NAV_ITEMS } from "@/config/navigation";
import { OverviewSection } from "@/features/sections/OverviewSection";

const mockLogout = vi.fn(async () => {});
const mockSignInWithPassword = vi.fn(async () => {});
let mockStatus = "authorized";
let mockAuthContext: AuthContextResponse | null = null;

vi.mock("@/features/auth/AuthContext", () => ({
  useAuth: () => ({
    status: mockStatus,
    session: null,
    accessToken: "mock-jwt-token",
    authContext: mockAuthContext,
    errorMessage: null,
    api: {
      getRootHealth: async () => ({
        status: "ok",
        service: "pravah-api",
        version: "0.1.0",
        environment: "test",
        database_configured: true,
        timestamp: "2026-12-22T15:00:00Z",
      }),
      listActiveDepartments: async () => ({
        source: "database",
        items: [
          {
            id: "11111111-1111-4111-8111-000000000001",
            code: "police",
            name: "Police Department",
            short_name: "Police",
            category: "law_enforcement",
            headquarters_address: "Police Commissionerate, Suryabagh, Visakhapatnam",
            headquarters_location: { latitude: 17.7118, longitude: 83.3025 },
            is_active: true,
            created_at: "2026-12-22T00:00:00Z",
            updated_at: "2026-12-22T00:00:00Z",
          },
          {
            id: "11111111-1111-4111-8111-000000000002",
            code: "fire_rescue",
            name: "Fire and Emergency Services",
            short_name: "Fire & Emergency",
            category: "fire_rescue",
            headquarters_address: "Marripalem, Visakhapatnam",
            headquarters_location: { latitude: 17.7385, longitude: 83.2584 },
            is_active: true,
            created_at: "2026-12-22T00:00:00Z",
            updated_at: "2026-12-22T00:00:00Z",
          },
        ],
        pagination: { total: 2, limit: 100, offset: 0 },
      }),
      getDepartmentMapContext: async (departmentId?: string | null) => ({
        map_engine: "maplibre" as const,
        access_scope: "departmental" as const,
        authorized_department_id: departmentId || "11111111-1111-4111-8111-000000000001",
        authorized_department_code: "police",
        authorized_department_name: "Police Department",
        viewport_center: { latitude: 17.7118, longitude: 83.3025 },
        permitted_layers: [
          "incident_locations",
          "clustered_incidents",
          "available_resources",
          "deployed_resources",
          "rescue_team_locations",
          "route_visualization",
          "travel_eta",
          "incident_distribution",
        ],
        department_anchor: null,
        live_layers_status: "pending_phase_2" as const,
        auto_deployment_enabled: false as const,
      }),
      getIncidentInbox: async () => ({
        total_count: 1,
        unclaimed_broadcast_count: 1,
        unacknowledged_count: 1,
        items: [
          {
            incident: {
              id: "inc-phase2-1",
              incident_code: "INC-20261223-TEST01",
              primary_department_id: "11111111-1111-4111-8111-000000000002",
              title: "Fire Alert — Industrial Lab",
              summary: "Smoke reported near lab block",
              hazard_type: "fire" as const,
              secondary_categories: [],
              severity_level: "high" as const,
              status: "classified" as const,
              initial_location: { latitude: 17.73, longitude: 83.26 },
              centroid_location: { latitude: 17.73, longitude: 83.26 },
              location_uncertain: false,
              location_uncertainty_m: 15,
              location_assistance_required: false,
              outside_city_boundary: false,
              city_boundary_status: "inside_approximate_boundary",
              is_all_department_broadcast: false,
              requires_verification: false,
              verified_by_profile_id: null,
              verified_at: null,
              verification_notes: null,
              location_corrected_by_profile_id: null,
              location_corrected_at: null,
              location_correction_reason: null,
              affected_radius_m: 350,
              report_count: 2,
              estimated_affected_people: null,
              first_reported_at: "2026-12-23T00:00:00Z",
              last_reported_at: "2026-12-23T00:05:00Z",
              resolved_at: null,
              version: 1,
            },
            department_state: null,
            lead_department_id: "11111111-1111-4111-8111-000000000002",
            lead_department_code: "fire_rescue",
            lead_department_name: "Fire and Emergency Services",
            active_claim: null,
            current_classification: null,
            notification_reason: "Automatic Police notification alongside Fire (Amendment A01).",
            routing_rule_code: "A01_FIRE_POLICE_ALERT",
            is_auto_notified_to_viewer: true,
            requires_claim_action: true,
            report_count: 2,
            acknowledged_by_viewer: false,
          },
        ],
      }),
      getIncidentDetail: async () => ({
        incident: {
          id: "inc-phase2-1",
          incident_code: "INC-20261223-TEST01",
          primary_department_id: "11111111-1111-4111-8111-000000000002",
          title: "Fire Alert — Industrial Lab",
          summary: "Smoke reported near lab block",
          hazard_type: "fire" as const,
          secondary_categories: [],
          severity_level: "high" as const,
          status: "classified" as const,
          initial_location: { latitude: 17.73, longitude: 83.26 },
          centroid_location: { latitude: 17.73, longitude: 83.26 },
          location_uncertain: false,
          location_uncertainty_m: 15,
          location_assistance_required: false,
          outside_city_boundary: false,
          city_boundary_status: "inside_approximate_boundary",
          is_all_department_broadcast: false,
          requires_verification: false,
          verified_by_profile_id: null,
          verified_at: null,
          verification_notes: null,
          location_corrected_by_profile_id: null,
          location_corrected_at: null,
          location_correction_reason: null,
          affected_radius_m: 350,
          report_count: 2,
          estimated_affected_people: null,
          first_reported_at: "2026-12-23T00:00:00Z",
          last_reported_at: "2026-12-23T00:05:00Z",
          resolved_at: null,
          version: 1,
        },
        department_states: [],
        active_claim: null,
        supporting_assignments: [],
        current_classification: null,
        associated_reports: [],
        processing_events: [],
      }),
      listNotifications: async () => ({
        items: [],
        unread_count: 0,
        unacknowledged_count: 0,
        external_push_configured: false,
        external_push_note: "In-app active",
        sync_timestamp: "2026-12-23T00:00:00Z",
      }),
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
              raw_factors: {
                severity: 4,
                threat_to_life: 4,
                affected_population: 3,
                escalation_potential: 4,
              },
              normalized_factors: {
                severity: 0.8,
                threat_to_life: 0.8,
                affected_population: 0.6,
                escalation_potential: 0.8,
                waiting_time: 0.25,
              },
              factor_weights: {
                severity: 0.35,
                threat_to_life: 0.3,
                affected_population: 0.15,
                escalation_potential: 0.1,
                waiting_time: 0.1,
              },
              weighted_contributions: {
                severity: 28,
                threat_to_life: 24,
                affected_population: 9,
                escalation_potential: 8,
                waiting_time: 2.5,
              },
              waiting_minutes_elapsed: 15,
              waiting_reference_minutes: 60,
              unknown_factors: [],
              is_complete: true,
              verification_status: "verified" as const,
              assessment_source: "department_verified" as const,
              prototype_disclaimer: "Prototype WSM parameters; not validated medical triage.",
            },
          },
        ],
      }),
      listResources: async () => [
        {
          id: "res-1",
          owner_department_id: "11111111-1111-4111-8111-000000000001",
          owner_department_code: "police",
          owner_department_name: "Police Department",
          resource_code: "SIM-POL-PATROL-01",
          name: "Police Highway Patrol 01",
          resource_type: "patrol_unit",
          status: "available" as const,
          total_quantity: 1,
          available_quantity: 1,
          unit_label: "unit",
          home_station_name: "Suryabagh HQ",
          home_location: { latitude: 17.7118, longitude: 83.3025 },
          current_location: { latitude: 17.7118, longitude: 83.3025 },
          location_updated_at: "2026-12-23T00:00:00Z",
          travel_constraints: {},
          operational_eligible: true,
          is_simulated: true,
          active_commitments_count: 0,
          capabilities: [
            {
              id: "cap-1",
              capability_code: "traffic_perimeter",
              capability_name: "Traffic & Perimeter Control",
              proficiency_level: 1,
              capacity_per_unit: 1,
              capacity_unit: "unit",
              specifications: {},
            },
          ],
          version: 1,
          created_at: "2026-12-23T00:00:00Z",
          updated_at: "2026-12-23T00:00:00Z",
        },
      ],
      getIncidentRequirements: async () => [
        {
          id: "req-1",
          incident_id: "inc-phase3-1",
          required_capability_code: "traffic_perimeter",
          preferred_department_id: "11111111-1111-4111-8111-000000000001",
          preferred_department_code: "police",
          required_quantity: 1,
          fulfilled_quantity: 0,
          priority_rank: 1,
          requirement_status: "pending",
          source: "department_confirmed",
          capability_weight: 1.0,
          notes: "Perimeter security",
          is_simulated: true,
        },
      ],
      createResource: vi.fn(),
      updateResource: vi.fn(),
      putIncidentRequirements: vi.fn(),
      assessIncidentUrgency: vi.fn(),
      listAllocationPlans: async () => [
        {
          id: "plan-v2",
          plan_group_id: "grp-1",
          plan_version: 2,
          parent_plan_id: "plan-v1",
          scope_type: "global" as const,
          incident_id: null,
          department_id: null,
          plan_status: "draft" as const,
          review_status: "pending_review",
          review_notes: null,
          reviewed_by_profile_id: null,
          reviewed_at: null,
          trigger_event: "incident_assessment_updated",
          incident_state_version: 2,
          resource_state_version: 1,
          urgency_config_version: 2,
          solver_name: "ortools_cp_sat_lexicographic",
          solver_status: "OPTIMAL",
          optimality_proven: true,
          time_limit_seconds: 5,
          solver_duration_ms: 42,
          objective_value: 155,
          z1_unmet_demand: 78,
          z2_travel_cost_seconds: 540,
          z3_churn_count: 1,
          baseline_metrics: {},
          projected_metrics: {},
          comparison_summary: {},
          explanation_summary: {},
          assignments: [
            {
              id: "asgn-1",
              allocation_plan_id: "plan-v2",
              incident_id: "inc-phase3-1",
              incident_code: "SIM-VSP-2026-001",
              incident_title: "Industrial Chemical Lab Fire — Marripalem",
              incident_urgency_score: 77.5,
              resource_id: "res-1",
              resource_code: "SIM-POL-PATROL-01",
              resource_name: "Police Highway Patrol 01",
              requirement_id: "req-1",
              assigned_department_id: "11111111-1111-4111-8111-000000000001",
              assigned_department_code: "police",
              assigned_quantity: 1,
              served_capabilities: [
                {
                  capability_code: "traffic_perimeter",
                  units_allocated: 1,
                  capacity_per_unit: 1,
                  capacity_contributed: 1,
                },
              ],
              change_type: "added" as const,
              previous_incident_id: null,
              previous_quantity: null,
              estimated_travel_seconds: 540,
              estimated_travel_minutes: 9.0,
              travel_distance_m: 4200,
              travel_source: "osrm_live",
              assignment_score: 77.5,
              assignment_status: "proposed" as const,
              review_status: "pending_review",
              explanation: {
                summary_text: "Selected SIM-POL-PATROL-01 (9.0 min via osrm_live) to minimize Z1 unmet demand.",
              },
            },
          ],
          unmet_demands: [
            {
              incident_id: "inc-phase3-1",
              incident_code: "SIM-VSP-2026-001",
              incident_title: "Industrial Chemical Lab Fire — Marripalem",
              incident_urgency_score: 77.5,
              required_capability_code: "hazmat_response",
              required_quantity: 1,
              served_quantity: 0,
              unmet_quantity: 1,
              capability_weight: 1.0,
              shortage_severity: "total" as const,
              cross_department_suggestions: [],
              external_escalation_recommended: true,
              explanation: "No hazmat_response resource available; external mutual aid advised.",
            },
          ],
          is_simulation: false,
          creates_rescue_mission: false,
          created_at: "2026-12-23T00:16:00Z",
          updated_at: "2026-12-23T00:16:00Z",
        },
      ],
      optimizeAllocationPlan: vi.fn(),
      compareAllocationPlans: async () => ({
        baseline_plan_id: "plan-v1",
        candidate_plan_id: "plan-v2",
        baseline_version: 1,
        candidate_version: 2,
        added_count: 1,
        removed_count: 0,
        reassigned_count: 0,
        unchanged_count: 0,
        unmet_demand_delta: -78,
        travel_seconds_delta: 540,
        ranking_changes: [],
        assignment_diffs: [
          {
            incident_id: "inc-phase3-1",
            incident_code: "SIM-VSP-2026-001",
            resource_id: "res-1",
            resource_code: "SIM-POL-PATROL-01",
            change_type: "added" as const,
            previous_incident_id: null,
            previous_quantity: null,
            new_quantity: 1,
            reason: "Assigned to minimize urgency-weighted unmet demand.",
          },
        ],
        summary_notes: ["Added SIM-POL-PATROL-01 assignment."],
      }),
      reviewAllocationPlan: async () => ({
        id: "rev-1",
        allocation_plan_id: "plan-v2",
        incident_id: null,
        reviewer_profile_id: "user-123",
        reviewer_department_id: "11111111-1111-4111-8111-000000000001",
        decision: "accepted_for_planning" as const,
        reason: "Verified constraints",
        creates_rescue_mission: false,
        reviewed_at: "2026-12-23T00:18:00Z",
      }),
      getDepartmentalMapLayers: async () => ({
        map_engine: "maplibre" as const,
        tile_attribution: "© OpenStreetMap contributors",
        viewport_center: { latitude: 17.721512, longitude: 83.301284 },
        incidents: [],
        resources: [],
        rescue_teams: [],
        routes: [],
        generated_at: "2026-12-23T00:18:00Z",
      }),
      listResourceRequests: async () => [],
      listExternalRequests: async () => [],
      listMissions: async () => [],
      listChannels: async () => [],
      listEmployees: async () => [
        {
          profile_id: "emp-1",
          personnel_id: "pers-1",
          department_id: "11111111-1111-4111-8111-000000000001",
          department_code: "police",
          department_name: "Police Department",
          team_id: null,
          team_code: null,
          team_name: null,
          employee_code: "POL-101",
          full_name: "Inspector Kavya",
          email: "kavya.pol@pravah.local",
          phone: null,
          designation: "Inspector",
          role_code: "rescue_personnel",
          role_name: "Rescue Personnel",
          capabilities: ["crowd_control"],
          availability_status: "standby" as const,
          is_team_lead: false,
          is_active: true,
          created_at: "2026-12-23T00:00:00Z",
        },
      ],
      createEmployee: async (payload: { full_name: string; employee_code: string; email: string; role_code: string }) => ({
        profile_id: "emp-2",
        personnel_id: "pers-2",
        department_id: "11111111-1111-4111-8111-000000000001",
        department_code: "police",
        department_name: "Police Department",
        team_id: null,
        team_code: null,
        team_name: null,
        employee_code: payload.employee_code,
        full_name: payload.full_name,
        email: payload.email,
        phone: null,
        designation: "Responder",
        role_code: payload.role_code,
        role_name: "Rescue Personnel",
        capabilities: [],
        availability_status: "standby" as const,
        is_team_lead: false,
        is_active: true,
        created_at: "2026-12-23T00:00:00Z",
      }),
      updateEmployee: vi.fn(),
      listRescueTeams: async () => [
        {
          id: "team-existing-1",
          department_id: "11111111-1111-4111-8111-000000000001",
          department_code: "police",
          department_name: "Police Department",
          team_code: "POL-QRT-01",
          name: "Existing Alpha Squad",
          status: "standby" as const,
          capacity: 4,
          active_available_members_count: 1,
          linked_resource_id: "res-team-0",
          linked_resource_code: "TEAM-POL-QRT-01",
          leader_profile_id: "emp-1",
          leader_name: "Inspector Kavya",
          capabilities: ["crowd_control"],
          base_location: { latitude: 17.7118, longitude: 83.3025 },
          is_active: true,
          members: [],
          created_at: "2026-12-23T00:00:00Z",
          updated_at: "2026-12-23T00:00:00Z",
        },
      ],
      createRescueTeam: async (payload: { team_code: string; name: string; capacity: number }) => ({
        id: "team-new-1",
        department_id: "11111111-1111-4111-8111-000000000001",
        department_code: "police",
        department_name: "Police Department",
        team_code: payload.team_code,
        name: payload.name,
        status: "standby" as const,
        capacity: payload.capacity,
        active_available_members_count: 1,
        linked_resource_id: "res-team-1",
        linked_resource_code: `TEAM-POL-${payload.team_code}`,
        leader_profile_id: "emp-1",
        leader_name: "Inspector Kavya",
        capabilities: [],
        base_location: { latitude: 17.7118, longitude: 83.3025 },
        is_active: true,
        members: [],
        created_at: "2026-12-23T00:00:00Z",
        updated_at: "2026-12-23T00:00:00Z",
      }),
      updateRescueTeam: vi.fn(),
      assignRescueTeamMission: async (payload: { incident_id: string; rescue_team_id: string; instructions: string }) => ({
        id: "mis-direct-1",
        mission_code: "MIS-DIRECT-01",
        incident_id: payload.incident_id,
        incident_code: "INC-20261223-TEST01",
        incident_title: "Fire Alert — Industrial Lab",
        hazard_type: "fire" as const,
        severity_level: "high" as const,
        urgency_score: 75,
        department_id: "11111111-1111-4111-8111-000000000001",
        department_code: "police",
        department_name: "Police Department",
        rescue_team_id: payload.rescue_team_id,
        rescue_team_code: "POL-QRT-01",
        rescue_team_name: "Existing Alpha Squad",
        resource_id: "res-team-0",
        resource_code: "TEAM-POL-QRT-01",
        resource_name: "Alpha Resource",
        allocation_plan_id: null,
        allocation_assignment_id: null,
        mission_status: "assigned" as const,
        priority_level: "high" as const,
        target_location: { latitude: 17.73, longitude: 83.26 },
        instructions: payload.instructions,
        estimated_distance_m: 1200,
        estimated_duration_s: 180,
        route_source: "osrm_live",
        completion_verified_at: null,
        dispatched_at: "2026-12-23T01:00:00Z",
        arrived_at: null,
        completed_at: null,
        created_at: "2026-12-23T01:00:00Z",
        latest_team_location: null,
        incident_summary: null,
        route_geometry: null,
        verification_notes: null,
        updates: [],
        supporting_teams: [],
      }),
    },
    signInWithPassword: mockSignInWithPassword,
    refreshProfile: vi.fn(),
    logout: mockLogout,
  }),
}));

vi.mock("@/services/realtimeFoundation", () => ({
  subscribeDepartmentNotificationsFoundation: (
    _deptId: string,
    _token: string,
    onStatus: (s: string) => void,
  ) => {
    onStatus("subscribed");
    return () => {};
  },
}));

function makeDepartmentAuth(deptCode: string, deptName: string, deptId: string): AuthContextResponse {
  return {
    authenticated: true,
    user_id: "user-123",
    full_name: "Inspector Arjun Rao",
    role: { id: "role-1", code: "department_officer", name: "Department Officer", scope: "department" },
    department_id: deptId,
    department_name: deptName,
    assigned_rescue_team: null,
    account_status: "active",
    authorized_capabilities: ["profile:read_own", "incident:read_department", "map:view_departmental"],
    profile: {
      id: "user-123",
      role: { id: "role-1", code: "department_officer", name: "Department Officer", scope: "department" },
      department: {
        id: deptId,
        code: deptCode,
        name: deptName,
        short_name: deptName,
        category: "law_enforcement",
        is_active: true,
      },
      full_name: "Inspector Arjun Rao",
      preferred_language: "en",
      is_active: true,
      created_at: "2026-12-22T00:00:00Z",
      updated_at: "2026-12-22T00:00:00Z",
    },
    permissions: ["profile:read_own", "incident:read_department", "map:view_departmental"],
    workspace_scope: "department",
    issued_at: "2026-12-22T15:00:00Z",
    expires_at: "2026-12-22T16:00:00Z",
  };
}

function renderWorkspace(initialEntry: string) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <Routes>
          <Route path="/workspace/:departmentCode" element={<CommandLayout />}>
            <Route path="overview" element={<OverviewSection />} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("PRAVAH Unified Departmental Portal", () => {
  beforeEach(() => {
    vi.unstubAllEnvs();
    mockLogout.mockClear();
    mockSignInWithPassword.mockClear();
    mockStatus = "authorized";
    mockAuthContext = makeDepartmentAuth(
      "police",
      "Police Department",
      "11111111-1111-4111-8111-000000000001",
    );
  });

  it("renders authorized workspace identity, all 10 navigation sections, and triggers logout", async () => {
    renderWorkspace("/workspace/police/overview");

    expect(screen.getAllByText("Police Department").length).toBeGreaterThan(0);
    for (const nav of DEPARTMENTAL_NAV_ITEMS) {
      expect(screen.getByText(nav.label)).toBeInTheDocument();
    }

    expect(await screen.findByText(/Your Authorized Portal/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /logout/i }));
    expect(mockLogout).toHaveBeenCalledTimes(1);
  });

  it("blocks URL tampering into another department workspace with 403 rejection", () => {
    renderWorkspace("/workspace/fire_rescue/overview");

    expect(screen.getByText(/Workspace Authorization Rejected \(403\)/i)).toBeInTheDocument();
    expect(screen.getByText(/not authorized to open workspace/i)).toBeInTheDocument();
  });

  it("rejects non-departmental roles from workspace, map, and database health access", async () => {
    const { hasDepartmentMapAccess } = await import("@shared/utils/error-parser");
    const { GeospatialMonitoringSection } = await import("@/features/sections/GeospatialMonitoringSection");
    const civilianAuth: AuthContextResponse = {
      ...makeDepartmentAuth("police", "Police Department", "1"),
      workspace_scope: "civilian",
      department_id: null,
      department_name: null,
      authorized_capabilities: ["location:submit_report"],
      permissions: ["location:submit_report"],
      role: { id: "r-civ", code: "civilian", name: "Civilian", scope: "civilian" },
      profile: {
        ...makeDepartmentAuth("police", "Police Department", "1").profile,
        department: null,
      },
    };
    expect(hasDepartmentWorkspaceAccess(civilianAuth)).toBe(false);
    expect(hasDepartmentMapAccess(civilianAuth)).toBe(false);
    expect(hasDepartmentWorkspaceAccess(mockAuthContext)).toBe(true);
    expect(hasDepartmentMapAccess(mockAuthContext)).toBe(true);
    expect(canReadDatabaseHealth(mockAuthContext)).toBe(false);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <GeospatialMonitoringSection />
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/Geospatial GIS Operations Map/i)).toBeInTheDocument();
    expect(screen.getByText(/Correct Incident Coordinates/i)).toBeInTheDocument();
  });

  it("renders Phase 2 Incident Management Inbox with auto-notified Police rule and Claim control", async () => {
    const { IncidentManagementSection } = await import("@/features/sections/PhaseTwoSections");
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <IncidentManagementSection />
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/INC-20261223-TEST01/i)).toBeInTheDocument();
    expect(screen.getByText(/Auto-Notified Police Rule/i)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /Claim Lead Ownership/i })).toBeInTheDocument();
  });

  it("supports all five finalized departments cleanly via shared workspace access checks", () => {
    const five = [
      ["police", "Police Department"],
      ["fire_rescue", "Fire and Emergency Services"],
      ["medical_health", "Medical and Health Services"],
      ["transport", "Transport Department"],
      ["power_epdcl", "APEPDCL"],
    ];
    for (const [code, name] of five) {
      expect(hasDepartmentWorkspaceAccess(makeDepartmentAuth(code, name, `id-${code}`))).toBe(true);
    }

    const err = normalizeApiError({
      response: { status: 401, data: { error: { code: "UNAUTHORIZED", message: "Expired" }, request_id: "r1" } },
    });
    expect(err.isUnauthorized).toBe(true);
    expect(err.code).toBe("UNAUTHORIZED");
  });

  it("renders Phase 3 AllocationCentreSection with WSM rankings, CP-SAT plan, unmet escalation, and zero auto-dispatch review", async () => {
    const { AllocationCentreSection } = await import("@/features/sections/PhaseThreeSections");
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <AllocationCentreSection />
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/MCDA Urgency & CP-SAT Allocation Centre/i)).toBeInTheDocument();
    expect((await screen.findAllByText(/SIM-POL-PATROL-01/i)).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/hazmat_response/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/External Agency Assistance Recommended/i)).toBeInTheDocument();
    expect(screen.getByText(/creates_rescue_mission = false/i)).toBeInTheDocument();

    const acceptBtn = await screen.findByRole("button", { name: /Accept Plan for Planning/i });
    fireEvent.click(acceptBtn);
    expect(await screen.findByText(/creates_rescue_mission=false/i)).toBeInTheDocument();
  });

  it("renders Phase 3 ResourceManagementSection with inventory and incident capability requirements", async () => {
    const { ResourceManagementSection } = await import("@/features/sections/PhaseThreeSections");
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <ResourceManagementSection />
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/SIM-POL-PATROL-01/i)).toBeInTheDocument();
    expect(await screen.findAllByText(/traffic_perimeter/i)).not.toHaveLength(0);
    expect(screen.getByRole("button", { name: /Add Resource Record/i })).toBeInTheDocument();
  });

  it("renders LoginPage Quick Access for all 5 departments and triggers sign-in or email prefill", async () => {
    vi.stubEnv("VITE_SUPABASE_URL", "https://example.supabase.co");
    vi.stubEnv("VITE_SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test");
    vi.stubEnv("VITE_DEMO_QUICK_ACCESS_PASSWORD", "");
    mockStatus = "unauthenticated";
    mockAuthContext = null;

    const { LoginPage } = await import("@/features/auth/LoginPage");
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <LoginPage />
      </QueryClientProvider>,
    );

    expect(await screen.findByText(/API Online/i)).toBeInTheDocument();

    const expectedQuickButtons: Array<[string, string]> = [
      ["Quick Access Police", "police@pravah.local"],
      ["Quick Access Fire & Emergency", "fire@pravah.local"],
      ["Quick Access Medical & Health", "medical@pravah.local"],
      ["Quick Access Transport", "transport@pravah.local"],
      ["Quick Access APEPDCL", "apepdcl@pravah.local"],
    ];

    for (const [label] of expectedQuickButtons) {
      expect(screen.getByRole("button", { name: label })).toBeInTheDocument();
    }

    fireEvent.click(screen.getByRole("button", { name: "Quick Access Fire & Emergency" }));
    expect(screen.getByLabelText(/Official Email/i)).toHaveValue("fire@pravah.local");
    expect(mockSignInWithPassword).not.toHaveBeenCalled();

    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: "demo-secret" } });
    fireEvent.click(screen.getByRole("button", { name: "Quick Access APEPDCL" }));
    await waitFor(() => {
      expect(mockSignInWithPassword).toHaveBeenCalledWith("apepdcl@pravah.local", "demo-secret");
    });

    vi.stubEnv("VITE_DEMO_QUICK_ACCESS_PASSWORD", "env-quick-secret");
    fireEvent.change(screen.getByLabelText(/Password/i), { target: { value: "stale-autofill" } });
    fireEvent.click(screen.getByRole("button", { name: "Quick Access Police" }));
    await waitFor(() => {
      expect(mockSignInWithPassword).toHaveBeenCalledWith("police@pravah.local", "env-quick-secret");
    });
  });

  it("allows a department admin to register an employee and form a rescue team with department personnel", async () => {
    const policeAdmin = makeDepartmentAuth(
      "police",
      "Police Department",
      "11111111-1111-4111-8111-000000000001",
    );
    policeAdmin.role.code = "department_admin";
    policeAdmin.permissions = [
      "profile:read_own",
      "department:read",
      "department:manage_employees",
      "department:manage_teams",
      "resource:read_department",
    ];
    mockAuthContext = policeAdmin;

    const { EmployeeManagementSection, RescueTeamManagementSection } = await import(
      "@/features/sections/DepartmentOrgSection"
    );
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <EmployeeManagementSection />
        <RescueTeamManagementSection />
      </QueryClientProvider>,
    );

    expect((await screen.findAllByText(/Inspector Kavya/i)).length).toBeGreaterThan(0);

    fireEvent.click(screen.getByRole("button", { name: /Register Employee/i }));
    expect(screen.getByText(/Assigned Department \(Locked to Your Dept\): Police Department/i)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Full Name/i), { target: { value: "Sgt. Vikram" } });
    fireEvent.change(screen.getByLabelText(/Employee \/ Badge ID/i), { target: { value: "POL-202" } });
    fireEvent.change(screen.getByLabelText(/Login Email/i), { target: { value: "vikram.pol@pravah.local" } });
    fireEvent.change(screen.getByLabelText(/Initial Password/i), { target: { value: "Pravah!2026" } });
    fireEvent.submit(screen.getByLabelText(/Login Email/i).closest("form")!);
    expect(await screen.findByText(/Registered Sgt\. Vikram \(POL-202\)/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Create Rescue Team/i }));
    fireEvent.change(screen.getByLabelText(/Team Code/i), { target: { value: "POL-DELTA-01" } });
    fireEvent.change(screen.getByLabelText(/Team Name/i), { target: { value: "Delta Quick Response" } });
    const memberCheckboxes = screen.getAllByRole("checkbox").filter((el) =>
      el.closest("label")?.textContent?.includes("Inspector Kavya"),
    );
    expect(memberCheckboxes.length).toBeGreaterThan(0);
    fireEvent.click(memberCheckboxes[0]);
    fireEvent.submit(screen.getByLabelText(/Team Code/i).closest("form")!);
    expect(await screen.findByText(/Rescue Team "Delta Quick Response" \(POL-DELTA-01\) created/i)).toBeInTheDocument();

    // Assign existing standby team POL-QRT-01 directly to incident INC-20261223-TEST01
    fireEvent.click(screen.getByRole("button", { name: /^Assign Incident$/i }));
    fireEvent.change(screen.getByLabelText(/Department Incident/i), {
      target: { value: "inc-phase2-1" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Assign Incident to Team/i }));
    expect(
      await screen.findByText(/Assigned POL-QRT-01 to INC-20261223-TEST01 \(MIS-DIRECT-01\)/i),
    ).toBeInTheDocument();
  });
});
