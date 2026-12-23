import type { AxiosInstance } from "axios";
import type {
  AllocationPlanComparisonDetailResponse,
  AllocationPlanDetailResponse,
  AppHealthResponse,
  AuditRecordResponse,
  AuthContextResponse,
  DatabaseHealthResponse,
  DepartmentAdminDetailResponse,
  DepartmentCreateRequest,
  DepartmentListResponse,
  DepartmentUpdateRequest,
  DepartmentalMapLayersResponse,
  DeveloperSimulationResponse,
  GeospatialAnalyticsSummaryResponse,
  HazardType,
  Phase2AnalyticsSummaryResponse,
  Phase3AnalyticsSummaryResponse,
  Phase4AnalyticsSummaryResponse,
  ResourceInventoryItemResponse,
  UrgencyFactorInputs,
  UrgencyRankingListResponse,
  UrgencyWeightSimulateResponse,
  UrgencyWeightsInput,
} from "@shared/contracts/pravah-contracts";

export class DeveloperPortalApi {
  constructor(private readonly http: AxiosInstance) {}

  async getRootHealth(): Promise<AppHealthResponse> {
    const { data } = await this.http.get<AppHealthResponse>("/health");
    return data;
  }

  /**
   * Call /api/v1/health/database strictly from authorized developer/system views.
   */
  async getDatabaseHealth(isAuthorizedDeveloper: boolean): Promise<DatabaseHealthResponse> {
    if (!isAuthorizedDeveloper) {
      throw new Error(
        "Unauthorized: database health inspection requires developer or system analyst authorization.",
      );
    }
    const { data } = await this.http.get<DatabaseHealthResponse>("/api/v1/health/database");
    return data;
  }

  async getGeospatialAnalyticsSummary(): Promise<GeospatialAnalyticsSummaryResponse> {
    const { data } = await this.http.get<GeospatialAnalyticsSummaryResponse>(
      "/api/v1/analytics/geospatial/summary",
    );
    return data;
  }

  async getPhase2AnalyticsSummary(): Promise<Phase2AnalyticsSummaryResponse> {
    const { data } = await this.http.get<Phase2AnalyticsSummaryResponse>(
      "/api/v1/analytics/phase2/summary",
    );
    return data;
  }

  async listAuditRecords(limit = 50): Promise<AuditRecordResponse[]> {
    const { data } = await this.http.get<AuditRecordResponse[]>("/api/v1/analytics/audit-records", {
      params: { limit, offset: 0 },
    });
    return data;
  }

  async getAuthMe(): Promise<AuthContextResponse> {
    const { data } = await this.http.get<AuthContextResponse>("/api/v1/auth/me");
    return data;
  }

  async listDepartments(activeOnly = false): Promise<DepartmentListResponse> {
    const { data } = await this.http.get<DepartmentListResponse>("/api/v1/departments", {
      params: { active_only: activeOnly, limit: 100, offset: 0 },
    });
    return data;
  }

  // Phase 3 Analytical & Isolated Sandbox APIs
  async getPhase3AnalyticsSummary(): Promise<Phase3AnalyticsSummaryResponse> {
    const { data } = await this.http.get<Phase3AnalyticsSummaryResponse>(
      "/api/v1/allocations/analytics/phase3",
    );
    return data;
  }

  async getUrgencyRankings(includeSimulated = true): Promise<UrgencyRankingListResponse> {
    const { data } = await this.http.get<UrgencyRankingListResponse>("/api/v1/urgency/rankings", {
      params: { include_simulated: includeSimulated, include_operational: true },
    });
    return data;
  }

  async simulateUrgencyWeights(payload: {
    weights: UrgencyWeightsInput;
    waiting_reference_minutes?: number;
    include_simulated?: boolean;
    include_operational?: boolean;
    run_simulated_allocation?: boolean;
  }): Promise<UrgencyWeightSimulateResponse> {
    const { data } = await this.http.post<UrgencyWeightSimulateResponse>(
      "/api/v1/urgency/simulate",
      payload,
    );
    return data;
  }

  async listResources(): Promise<ResourceInventoryItemResponse[]> {
    const { data } = await this.http.get<ResourceInventoryItemResponse[]>("/api/v1/resources", {
      params: { include_simulated: true, include_operational: true },
    });
    return data;
  }

  async listAllocationPlans(includeSimulations = true, limit = 20): Promise<AllocationPlanDetailResponse[]> {
    const { data } = await this.http.get<AllocationPlanDetailResponse[]>("/api/v1/allocations/plans", {
      params: { include_simulations: includeSimulations, limit },
    });
    return data;
  }

  async comparePlans(
    candidatePlanId: string,
    baselinePlanId?: string,
  ): Promise<AllocationPlanComparisonDetailResponse> {
    const { data } = await this.http.get<AllocationPlanComparisonDetailResponse>(
      `/api/v1/allocations/plans/${candidatePlanId}/compare`,
      { params: baselinePlanId ? { baseline_plan_id: baselinePlanId } : undefined },
    );
    return data;
  }

  async runDeveloperSandbox(payload: {
    scenario_title: string;
    weights?: UrgencyWeightsInput;
    include_existing_simulated_incidents?: boolean;
    additional_incidents?: Array<{
      incident_code: string;
      title: string;
      hazard_type: HazardType;
      latitude: number;
      longitude: number;
      severity: number;
      threat_to_life: number;
      affected_population: number;
      escalation_potential: number;
      waiting_minutes: number;
    }>;
    factor_overrides?: Record<string, UrgencyFactorInputs>;
    resource_overrides?: Array<{
      resource_id: string;
      available_override: boolean;
    }>;
    baseline_plan_id?: string | null;
    persist_sandbox_plan?: boolean;
  }): Promise<DeveloperSimulationResponse> {
    const { data } = await this.http.post<DeveloperSimulationResponse>(
      "/api/v1/allocations/sandbox/run",
      payload,
    );
    return data;
  }

  async getPhase4AnalyticsSummary(): Promise<Phase4AnalyticsSummaryResponse> {
    const { data } = await this.http.get<Phase4AnalyticsSummaryResponse>("/api/v1/analytics/phase4");
    return data;
  }

  async listDepartmentsAdmin(): Promise<DepartmentAdminDetailResponse[]> {
    const { data } = await this.http.get<DepartmentAdminDetailResponse[]>(
      "/api/v1/departments/admin/all",
    );
    return data;
  }

  async createDepartment(payload: DepartmentCreateRequest): Promise<DepartmentAdminDetailResponse> {
    const { data } = await this.http.post<DepartmentAdminDetailResponse>(
      "/api/v1/departments",
      payload,
    );
    return data;
  }

  async updateDepartment(
    departmentId: string,
    payload: DepartmentUpdateRequest,
  ): Promise<DepartmentAdminDetailResponse> {
    const { data } = await this.http.patch<DepartmentAdminDetailResponse>(
      `/api/v1/departments/${departmentId}`,
      payload,
    );
    return data;
  }

  async getDeveloperMapLayers(params?: {
    department_id?: string;
    hazard_type?: string;
    severity?: string;
    status_filter?: string;
  }): Promise<DepartmentalMapLayersResponse> {
    const { data } = await this.http.get<DepartmentalMapLayersResponse>(
      "/api/v1/map/developer/layers",
      { params },
    );
    return data;
  }
}
