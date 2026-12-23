import type { AxiosInstance } from "axios";
import type {
  AllocationHumanReviewResponse,
  AllocationPlanComparisonDetailResponse,
  AllocationPlanDetailResponse,
  AppHealthResponse,
  AuthContextResponse,
  ChannelOverviewResponse,
  ChannelType,
  DepartmentalMapLayersResponse,
  DepartmentListResponse,
  DepartmentMapContextResponse,
  DirectTeamMissionAssignRequest,
  EmployeeCreateRequest,
  EmployeeRecordResponse,
  EmployeeUpdateRequest,
  EnrichedMessageResponse,
  ExternalAgencyType,
  IncidentClaimResponse,
  IncidentClassificationOverrideRequest,
  IncidentClosureResponse,
  IncidentDepartmentStateResponse,
  IncidentDetailResponse,
  IncidentInboxResponse,
  IncidentLocationCorrectionRequest,
  IncidentRequirementItemResponse,
  IncidentSummary,
  IncidentVerifyRequest,
  MessageType,
  NotificationListResponse,
  NotificationResponse,
  Phase4ExternalRequestResponse,
  Phase4MissionDetailResponse,
  Phase4MissionSummaryResponse,
  Phase4ResourceRequestResponse,
  PlanDeploymentAuthorizeResponse,
  PriorityLevel,
  ProfileUpdateRequest,
  RescueTeamCreateRequest,
  RescueTeamManagementResponse,
  RescueTeamUpdateRequest,
  ResourceAvailabilityHistoryItem,
  ResourceInventoryItemResponse,
  ResourceStatus,
  SupportingDepartmentNotifyRequest,
  TravelMatrixResponse,
  UrgencyFactorInputs,
  UrgencyRankedIncidentItem,
  UrgencyRankingListResponse,
} from "@shared/contracts/pravah-contracts";

export class DepartmentalPortalApi {
  constructor(private readonly http: AxiosInstance) {}

  async getRootHealth(): Promise<AppHealthResponse> {
    const { data } = await this.http.get<AppHealthResponse>("/health");
    return data;
  }

  async getAuthMe(): Promise<AuthContextResponse> {
    const { data } = await this.http.get<AuthContextResponse>("/api/v1/auth/me");
    return data;
  }

  async updateOwnProfile(payload: ProfileUpdateRequest): Promise<AuthContextResponse> {
    const { data } = await this.http.patch<AuthContextResponse>("/api/v1/auth/me", payload);
    return data;
  }

  async listActiveDepartments(): Promise<DepartmentListResponse> {
    const { data } = await this.http.get<DepartmentListResponse>("/api/v1/departments", {
      params: { active_only: true, limit: 100, offset: 0 },
    });
    return data;
  }

  async getDepartmentMapContext(departmentId?: string | null): Promise<DepartmentMapContextResponse> {
    const { data } = await this.http.get<DepartmentMapContextResponse>(
      "/api/v1/map/departmental/context",
      { params: departmentId ? { department_id: departmentId } : undefined },
    );
    return data;
  }

  async getIncidentInbox(params?: {
    status_filter?: string;
    unclaimed_only?: boolean;
  }): Promise<IncidentInboxResponse> {
    const { data } = await this.http.get<IncidentInboxResponse>("/api/v1/incidents/inbox", {
      params,
    });
    return data;
  }

  async getIncidentDetail(incidentId: string): Promise<IncidentDetailResponse> {
    const { data } = await this.http.get<IncidentDetailResponse>(`/api/v1/incidents/${incidentId}`);
    return data;
  }

  async claimIncident(incidentId: string, claimNotes?: string): Promise<IncidentClaimResponse> {
    const { data } = await this.http.post<IncidentClaimResponse>(
      `/api/v1/incidents/${incidentId}/claim`,
      claimNotes ? { claim_notes: claimNotes } : {},
    );
    return data;
  }

  async acknowledgeIncident(incidentId: string): Promise<IncidentDepartmentStateResponse> {
    const { data } = await this.http.post<IncidentDepartmentStateResponse>(
      `/api/v1/incidents/${incidentId}/acknowledge`,
    );
    return data;
  }

  async verifyIncident(incidentId: string, payload: IncidentVerifyRequest): Promise<IncidentSummary> {
    const { data } = await this.http.post<IncidentSummary>(
      `/api/v1/incidents/${incidentId}/verify`,
      payload,
    );
    return data;
  }

  async correctIncidentLocation(
    incidentId: string,
    payload: IncidentLocationCorrectionRequest,
  ): Promise<IncidentSummary> {
    const { data } = await this.http.patch<IncidentSummary>(
      `/api/v1/incidents/${incidentId}/location`,
      payload,
    );
    return data;
  }

  async overrideIncidentClassification(
    incidentId: string,
    payload: IncidentClassificationOverrideRequest,
  ): Promise<IncidentSummary> {
    const { data } = await this.http.patch<IncidentSummary>(
      `/api/v1/incidents/${incidentId}/classification`,
      payload,
    );
    return data;
  }

  async requestSupportingDepartment(
    incidentId: string,
    payload: SupportingDepartmentNotifyRequest,
  ): Promise<unknown> {
    const { data } = await this.http.post(
      `/api/v1/incidents/${incidentId}/supporting-departments`,
      payload,
    );
    return data;
  }

  async listNotifications(since?: string): Promise<NotificationListResponse> {
    const { data } = await this.http.get<NotificationListResponse>("/api/v1/notifications", {
      params: since ? { since } : undefined,
    });
    return data;
  }

  async markNotificationsRead(notificationIds: string[]): Promise<{ updated: number }> {
    const { data } = await this.http.post<{ updated: number }>("/api/v1/notifications/read", {
      notification_ids: notificationIds,
    });
    return data;
  }

  async acknowledgeNotification(notificationId: string): Promise<NotificationResponse> {
    const { data } = await this.http.post<NotificationResponse>(
      `/api/v1/notifications/${notificationId}/acknowledge`,
    );
    return data;
  }

  // Phase 3 Decision Support APIs
  async getUrgencyRankings(includeSimulated = true): Promise<UrgencyRankingListResponse> {
    const { data } = await this.http.get<UrgencyRankingListResponse>("/api/v1/urgency/rankings", {
      params: { include_simulated: includeSimulated, include_operational: true },
    });
    return data;
  }

  async assessIncidentUrgency(payload: {
    incident_id: string;
    factors: UrgencyFactorInputs;
    is_verified: boolean;
    trigger_reoptimization?: boolean;
  }): Promise<UrgencyRankedIncidentItem> {
    const { data } = await this.http.post<UrgencyRankedIncidentItem>(
      "/api/v1/urgency/assess",
      payload,
    );
    return data;
  }

  async listResources(includeSimulated = true): Promise<ResourceInventoryItemResponse[]> {
    const { data } = await this.http.get<ResourceInventoryItemResponse[]>("/api/v1/resources", {
      params: { include_simulated: includeSimulated, include_operational: true },
    });
    return data;
  }

  async createResource(payload: {
    owner_department_id: string;
    resource_code: string;
    name: string;
    resource_type: string;
    total_quantity: number;
    available_quantity: number;
    unit_label: string;
    home_station_name?: string;
    home_location?: { latitude: number; longitude: number };
    is_simulated?: boolean;
    capabilities: Array<{
      capability_code: string;
      capability_name: string;
      proficiency_level: number;
      capacity_per_unit: number;
      capacity_unit: string;
    }>;
  }): Promise<ResourceInventoryItemResponse> {
    const { data } = await this.http.post<ResourceInventoryItemResponse>("/api/v1/resources", payload);
    return data;
  }

  async updateResource(
    resourceId: string,
    payload: {
      status?: ResourceStatus;
      available_quantity?: number;
      total_quantity?: number;
      current_location?: { latitude: number; longitude: number };
      trigger_reoptimization?: boolean;
      notes?: string;
    },
  ): Promise<ResourceInventoryItemResponse> {
    const { data } = await this.http.patch<ResourceInventoryItemResponse>(
      `/api/v1/resources/${resourceId}`,
      payload,
    );
    return data;
  }

  async getIncidentRequirements(incidentId: string): Promise<IncidentRequirementItemResponse[]> {
    const { data } = await this.http.get<IncidentRequirementItemResponse[]>(
      `/api/v1/resources/incidents/${incidentId}/requirements`,
    );
    return data;
  }

  async updateIncidentRequirements(
    incidentId: string,
    payload: {
      requirements: Array<{
        required_capability_code: string;
        required_quantity: number;
        priority_rank: number;
        capability_weight: number;
        notes?: string;
      }>;
      trigger_reoptimization?: boolean;
    },
  ): Promise<IncidentRequirementItemResponse[]> {
    const { data } = await this.http.put<IncidentRequirementItemResponse[]>(
      `/api/v1/resources/incidents/${incidentId}/requirements`,
      payload,
    );
    return data;
  }

  async refreshTravelMatrix(forceRefresh = true): Promise<TravelMatrixResponse> {
    const { data } = await this.http.post<TravelMatrixResponse>("/api/v1/allocations/travel-matrix", {
      force_refresh: forceRefresh,
    });
    return data;
  }

  async optimizeAllocationPlan(payload?: {
    trigger_event?: string;
    include_simulated?: boolean;
    refresh_travel_matrix?: boolean;
  }): Promise<AllocationPlanDetailResponse> {
    const { data } = await this.http.post<AllocationPlanDetailResponse>(
      "/api/v1/allocations/optimize",
      payload ?? { trigger_event: "departmental_portal_optimize", include_simulated: true },
    );
    return data;
  }

  async listAllocationPlans(limit = 10): Promise<AllocationPlanDetailResponse[]> {
    const { data } = await this.http.get<AllocationPlanDetailResponse[]>("/api/v1/allocations/plans", {
      params: { include_simulations: false, limit },
    });
    return data;
  }

  async compareAllocationPlans(
    candidatePlanId: string,
    baselinePlanId?: string,
  ): Promise<AllocationPlanComparisonDetailResponse> {
    const { data } = await this.http.get<AllocationPlanComparisonDetailResponse>(
      `/api/v1/allocations/plans/${candidatePlanId}/compare`,
      { params: baselinePlanId ? { baseline_plan_id: baselinePlanId } : undefined },
    );
    return data;
  }

  async reviewAllocationPlan(
    planId: string,
    payload: {
      decision: "accepted_for_planning" | "rejected" | "revision_requested";
      reason: string;
      incident_id?: string | null;
    },
  ): Promise<AllocationHumanReviewResponse> {
    const { data } = await this.http.post<AllocationHumanReviewResponse>(
      `/api/v1/allocations/plans/${planId}/review`,
      payload,
    );
    return data;
  }

  // --- Phase 4 Operational Methods ---

  async getDepartmentalMapLayers(params?: {
    hazard_type?: string;
    severity?: string;
    status_filter?: string;
  }): Promise<DepartmentalMapLayersResponse> {
    const { data } = await this.http.get<DepartmentalMapLayersResponse>(
      "/api/v1/map/departmental/layers",
      { params },
    );
    return data;
  }

  async authorizePlanDeployment(
    planId: string,
    payload: {
      assignment_ids?: string[];
      decision_reason: string;
      instructions_override?: string | null;
    },
  ): Promise<PlanDeploymentAuthorizeResponse> {
    const { data } = await this.http.post<PlanDeploymentAuthorizeResponse>(
      `/api/v1/missions/authorize-plan/${planId}`,
      payload,
    );
    return data;
  }

  async listMissions(params?: {
    status_filter?: string;
    incident_id?: string;
    limit?: number;
  }): Promise<Phase4MissionSummaryResponse[]> {
    const { data } = await this.http.get<Phase4MissionSummaryResponse[]>("/api/v1/missions", {
      params,
    });
    return data;
  }

  async getMissionDetail(missionId: string): Promise<Phase4MissionDetailResponse> {
    const { data } = await this.http.get<Phase4MissionDetailResponse>(
      `/api/v1/missions/${missionId}`,
    );
    return data;
  }

  async verifyCompleteMission(
    missionId: string,
    payload: {
      verification_notes: string;
      release_resources?: boolean;
      trigger_reoptimization?: boolean;
    },
  ): Promise<Phase4MissionDetailResponse> {
    const { data } = await this.http.post<Phase4MissionDetailResponse>(
      `/api/v1/missions/${missionId}/verify-complete`,
      payload,
    );
    return data;
  }

  async closeIncident(
    incidentId: string,
    payload: { closure_notes: string; trigger_reoptimization?: boolean },
  ): Promise<IncidentClosureResponse> {
    const { data } = await this.http.post<IncidentClosureResponse>(
      `/api/v1/incidents/${incidentId}/close`,
      payload,
    );
    return data;
  }

  async getResourceHistory(resourceId: string): Promise<ResourceAvailabilityHistoryItem[]> {
    const { data } = await this.http.get<ResourceAvailabilityHistoryItem[]>(
      `/api/v1/resources/${resourceId}/history`,
    );
    return data;
  }

  async listChannels(): Promise<ChannelOverviewResponse[]> {
    const { data } = await this.http.get<ChannelOverviewResponse[]>("/api/v1/coordination/channels");
    return data;
  }

  async ensureChannel(payload: {
    channel_type: ChannelType;
    incident_id?: string | null;
    mission_id?: string | null;
    target_department_id?: string | null;
    name?: string | null;
  }): Promise<ChannelOverviewResponse> {
    const { data } = await this.http.post<ChannelOverviewResponse>(
      "/api/v1/coordination/channels/ensure",
      payload,
    );
    return data;
  }

  async listChannelMessages(
    channelId: string,
    params?: { since?: string; limit?: number },
  ): Promise<EnrichedMessageResponse[]> {
    const { data } = await this.http.get<EnrichedMessageResponse[]>(
      `/api/v1/coordination/channels/${channelId}/messages`,
      { params },
    );
    return data;
  }

  async sendChannelMessage(
    channelId: string,
    payload: {
      channel_id: string;
      message_type?: MessageType;
      body: string;
      metadata?: Record<string, unknown>;
    },
  ): Promise<EnrichedMessageResponse> {
    const { data } = await this.http.post<EnrichedMessageResponse>(
      `/api/v1/coordination/channels/${channelId}/messages`,
      payload,
    );
    return data;
  }

  async markChannelRead(channelId: string): Promise<void> {
    await this.http.post(`/api/v1/coordination/channels/${channelId}/read`);
  }

  async listResourceRequests(): Promise<Phase4ResourceRequestResponse[]> {
    const { data } = await this.http.get<Phase4ResourceRequestResponse[]>(
      "/api/v1/coordination/resource-requests",
    );
    return data;
  }

  async createResourceRequest(payload: {
    incident_id: string;
    target_department_id: string;
    requested_capability_code: string;
    requested_quantity: number;
    priority_level?: PriorityLevel;
    justification: string;
  }): Promise<Phase4ResourceRequestResponse> {
    const { data } = await this.http.post<Phase4ResourceRequestResponse>(
      "/api/v1/coordination/resource-requests",
      payload,
    );
    return data;
  }

  async respondResourceRequest(
    requestId: string,
    payload: {
      decision: "approved" | "partially_approved" | "rejected";
      approved_quantity?: number | null;
      assigned_resource_id?: string | null;
      response_notes: string;
      trigger_reoptimization?: boolean;
    },
  ): Promise<Phase4ResourceRequestResponse> {
    const { data } = await this.http.post<Phase4ResourceRequestResponse>(
      `/api/v1/coordination/resource-requests/${requestId}/respond`,
      payload,
    );
    return data;
  }

  async releaseResourceTransfer(requestId: string): Promise<Phase4ResourceRequestResponse> {
    const { data } = await this.http.post<Phase4ResourceRequestResponse>(
      `/api/v1/coordination/resource-requests/${requestId}/release`,
    );
    return data;
  }

  async listExternalRequests(): Promise<Phase4ExternalRequestResponse[]> {
    const { data } = await this.http.get<Phase4ExternalRequestResponse[]>(
      "/api/v1/coordination/external-requests",
    );
    return data;
  }

  async createExternalRequest(payload: {
    incident_id: string;
    external_agency_name: string;
    external_agency_type: ExternalAgencyType;
    requested_capability_code: string;
    requested_quantity: number;
    notes?: string | null;
  }): Promise<Phase4ExternalRequestResponse> {
    const { data } = await this.http.post<Phase4ExternalRequestResponse>(
      "/api/v1/coordination/external-requests",
      payload,
    );
    return data;
  }

  async confirmExternalRequest(
    requestId: string,
    payload: {
      confirmed_quantity: number;
      external_reference_code?: string | null;
      notes?: string | null;
      trigger_reoptimization?: boolean;
    },
  ): Promise<Phase4ExternalRequestResponse> {
    const { data } = await this.http.post<Phase4ExternalRequestResponse>(
      `/api/v1/coordination/external-requests/${requestId}/confirm`,
      payload,
    );
    return data;
  }

  async listEmployees(): Promise<EmployeeRecordResponse[]> {
    const { data } = await this.http.get<EmployeeRecordResponse[]>("/api/v1/departments/employees");
    return data;
  }

  async createEmployee(payload: EmployeeCreateRequest): Promise<EmployeeRecordResponse> {
    const { data } = await this.http.post<EmployeeRecordResponse>(
      "/api/v1/departments/employees",
      payload,
    );
    return data;
  }

  async updateEmployee(
    profileId: string,
    payload: EmployeeUpdateRequest,
  ): Promise<EmployeeRecordResponse> {
    const { data } = await this.http.patch<EmployeeRecordResponse>(
      `/api/v1/departments/employees/${profileId}`,
      payload,
    );
    return data;
  }

  async listRescueTeams(): Promise<RescueTeamManagementResponse[]> {
    const { data } = await this.http.get<RescueTeamManagementResponse[]>(
      "/api/v1/departments/rescue-teams",
    );
    return data;
  }

  async createRescueTeam(payload: RescueTeamCreateRequest): Promise<RescueTeamManagementResponse> {
    const { data } = await this.http.post<RescueTeamManagementResponse>(
      "/api/v1/departments/rescue-teams",
      payload,
    );
    return data;
  }

  async updateRescueTeam(
    teamId: string,
    payload: RescueTeamUpdateRequest,
  ): Promise<RescueTeamManagementResponse> {
    const { data } = await this.http.patch<RescueTeamManagementResponse>(
      `/api/v1/departments/rescue-teams/${teamId}`,
      payload,
    );
    return data;
  }

  async assignRescueTeamMission(
    payload: DirectTeamMissionAssignRequest,
  ): Promise<Phase4MissionDetailResponse> {
    const { data } = await this.http.post<Phase4MissionDetailResponse>(
      "/api/v1/missions/assign-team",
      payload,
    );
    return data;
  }
}
