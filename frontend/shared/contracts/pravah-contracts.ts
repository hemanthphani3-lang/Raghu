/**
 * PRAVAH Shared Frontend API Contracts (Subphase 1.2)
 * Mirrors backend/app/schemas/*.py and docs/api-contracts.md.
 */

export type UUID = string;
export type UTCDatetime = string; // ISO-8601 UTC timestamp, e.g. 2026-12-22T13:30:00Z

export interface GeoPoint {
  latitude: number; // -90 to 90
  longitude: number; // -180 to 180
}

export type RoleScope = "civilian" | "rescue" | "department" | "developer" | "system";

export type DepartmentCategory =
  | "law_enforcement"
  | "fire_rescue"
  | "medical_health"
  | "transport"
  | "power_utility"
  | "municipal"
  | "disaster_force"
  | "civil_administration"
  | "coastal_industrial";

export type HazardType =
  | "flood"
  | "cyclone"
  | "fire"
  | "laboratory_industrial_fire"
  | "explosion"
  | "chemical_hazmat"
  | "structural_collapse"
  | "medical_emergency"
  | "power_outage"
  | "landslide"
  | "marine_coastal"
  | "traffic_accident"
  | "public_safety"
  | "transport_emergency"
  | "other";

export type SeverityLevel = "low" | "moderate" | "high" | "critical" | "extreme";

export type IncidentStatus =
  | "reported"
  | "classified"
  | "awaiting_claim"
  | "claimed"
  | "dispatching"
  | "active"
  | "resolved"
  | "closed"
  | "duplicate_merged";

export type ReportIngestionStatus =
  | "received"
  | "processing"
  | "classified"
  | "associated_with_incident"
  | "routed"
  | "manual_review_required"
  | "processing_failed_recoverable"
  | "queued_for_classification"
  | "clustered"
  | "rejected"
  | "archived";

export type ClassificationModality = "text" | "image" | "multimodal" | "human_override";

export type ClassificationReviewStatus =
  | "auto_accepted"
  | "uncertain_needs_review"
  | "human_verified"
  | "human_overridden";

export type ClaimStatus = "active" | "released" | "transferred" | "completed";
export type SupportAssignmentStatus = "requested" | "accepted" | "active" | "declined" | "completed";

export type ResourceStatus =
  | "available"
  | "reserved"
  | "deployed"
  | "maintenance"
  | "offline"
  | "decommissioned";

export type AvailabilityState =
  | "available"
  | "soft_reserved"
  | "committed_reserved"
  | "deployed"
  | "maintenance"
  | "unavailable";

export type PriorityLevel = "low" | "normal" | "high" | "critical";

export type ResourceRequestStatus =
  | "pending"
  | "approved"
  | "partially_approved"
  | "rejected"
  | "fulfilled"
  | "cancelled";

export type ExternalAgencyType =
  | "state_agency"
  | "central_force"
  | "port_authority"
  | "private_contractor"
  | "ngo"
  | "neighboring_district";

export type ExternalRequestStatus =
  | "draft"
  | "submitted"
  | "acknowledged"
  | "approved"
  | "en_route"
  | "fulfilled"
  | "rejected"
  | "cancelled";

export type AllocationScopeType = "citywide" | "incident_scoped" | "department_scoped";

export type AllocationPlanStatus =
  | "draft"
  | "proposed"
  | "approved"
  | "executing"
  | "superseded"
  | "rejected"
  | "completed";

export type AssignmentChangeType = "unchanged" | "added" | "modified" | "reassigned" | "removed";
export type AssignmentStatus = "planned" | "reserved" | "dispatched" | "completed" | "cancelled";

export type MissionStatus =
  | "assigned"
  | "acknowledged"
  | "en_route"
  | "on_scene"
  | "in_progress"
  | "completed"
  | "aborted"
  | "failed";

export type ChannelType =
  | "incident_war_room"
  | "interdepartmental"
  | "department_internal"
  | "mission_tactical"
  | "broadcast";

export type MessageType = "text" | "system_event" | "resource_alert" | "location_pin" | "attachment";
export type NotificationSeverity = "info" | "warning" | "high" | "critical";
export type DeliveryChannel = "in_app" | "push" | "sms" | "email" | "realtime";

export type AlertScope =
  | "targeted"
  | "broadcast"
  | "claim_notification"
  | "resource_request"
  | "system";

export interface ErrorDetail {
  field: string | null;
  message: string;
  issue_type: string;
}

export interface ErrorResponse {
  error: {
    code: string;
    message: string;
    details: ErrorDetail[];
  };
  request_id: string | null;
  timestamp: UTCDatetime;
}

export interface PaginationMeta {
  total: number;
  limit: number;
  offset: number;
}

export interface AppHealthResponse {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  database_configured: boolean;
  timestamp: UTCDatetime;
}

export interface DatabaseHealthResponse {
  status: "unconfigured" | "healthy" | "unhealthy";
  configured: boolean;
  reachable: boolean;
  backend: "postgresql+psycopg";
  message: string;
  timestamp: UTCDatetime;
}

export interface DepartmentRecord {
  id: UUID;
  code: string;
  name: string;
  short_name: string;
  category: DepartmentCategory;
  description?: string | null;
  contact_phone?: string | null;
  contact_email?: string | null;
  headquarters_address?: string | null;
  headquarters_location?: GeoPoint | null;
  is_active: boolean;
  is_emergency_response_eligible?: boolean;
  assigned_hazard_categories?: HazardType[];
  admin_emails?: string[];
  created_at: UTCDatetime;
  updated_at: UTCDatetime;
}

export interface DepartmentListResponse {
  source: "reference_catalog" | "database";
  items: DepartmentRecord[];
  pagination: PaginationMeta;
}

export type TeamStatus =
  | "standby"
  | "mobilizing"
  | "deployed"
  | "returning"
  | "off_duty"
  | "unavailable";

export interface RescueTeamSummary {
  id: UUID;
  team_code: string;
  name: string;
  status: TeamStatus;
}

export interface ProfileSummary {
  id: UUID;
  role: { id: UUID; code: string; name: string; scope: RoleScope };
  department: Omit<
    DepartmentRecord,
    "description" | "contact_phone" | "contact_email" | "headquarters_address" | "headquarters_location" | "created_at" | "updated_at"
  > | null;
  assigned_rescue_team?: RescueTeamSummary | null;
  full_name: string;
  phone?: string | null;
  email?: string | null;
  avatar_url?: string | null;
  preferred_language: string;
  is_active: boolean;
  created_at: UTCDatetime;
  updated_at: UTCDatetime;
}

export interface ProfileUpdateRequest {
  full_name?: string | null;
  phone?: string | null;
  avatar_url?: string | null;
  preferred_language?: string | null;
}

export interface AuthContextResponse {
  authenticated: boolean;
  user_id: UUID;
  full_name: string;
  role: { id: UUID; code: string; name: string; scope: RoleScope };
  department_id?: UUID | null;
  department_name?: string | null;
  assigned_rescue_team?: RescueTeamSummary | null;
  account_status: "active" | "inactive";
  authorized_capabilities: string[];
  profile: ProfileSummary;
  permissions: string[];
  workspace_scope: RoleScope;
  issued_at: UTCDatetime;
  expires_at?: UTCDatetime | null;
}

export interface GuestSessionResponse {
  guest_session_id: UUID;
  token_type: "Bearer";
  access_token: string;
  scope: "guest";
  authorized_capabilities: string[];
  expires_at: UTCDatetime;
}

export type StorageBucketKind = "incident_media" | "incident_documents";

export interface StorageUploadResponse {
  object_id: UUID;
  bucket: string;
  object_path: string;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  sha256: string;
  uploaded_by_profile_id: UUID;
  uploaded_at: UTCDatetime;
  is_private: boolean;
}

export interface StorageSignedUrlResponse {
  bucket: string;
  object_path: string;
  signed_url: string;
  expires_in_seconds: number;
  expires_at: UTCDatetime;
}

export interface CivilianReportCreateRequest {
  client_submission_id?: UUID | null;
  is_sos?: boolean;
  incident_category?: HazardType | null;
  reported_hazard_hint?: HazardType | null;
  raw_title?: string | null;
  raw_description?: string | null;
  photo_url?: string | null;
  media_urls?: string[];
  location: GeoPoint;
  location_accuracy_m?: number | null;
  location_captured_at?: UTCDatetime | null;
  address_text?: string | null;
  ward_or_zone?: string | null;
  reported_at?: UTCDatetime | null;
}

export interface CivilianReportResponse {
  id: UUID;
  reporter_profile_id: UUID | null;
  client_submission_id: UUID | null;
  is_sos: boolean;
  is_guest_submission?: boolean;
  guest_session_id?: UUID | null;
  incident_category: HazardType | null;
  reported_hazard_hint: HazardType | null;
  raw_title: string | null;
  raw_description: string | null;
  photo_url: string | null;
  media_urls: string[];
  media_metadata?: Record<string, unknown>;
  location: GeoPoint | null;
  location_accuracy_m: number | null;
  location_captured_at: UTCDatetime | null;
  location_source?: string | null;
  is_last_known_location?: boolean;
  location_unavailable?: boolean;
  requires_location_assistance?: boolean;
  location_uncertainty_note?: string | null;
  address_text: string | null;
  ward_or_zone: string | null;
  ingestion_status: ReportIngestionStatus;
  processing_error?: string | null;
  last_processed_at?: UTCDatetime | null;
  linked_incident_id: UUID | null;
  duplicate_submission?: boolean;
  reported_at: UTCDatetime;
  created_at: UTCDatetime;
  updated_at: UTCDatetime;
}

export interface IncidentLocationCorrectionRequest {
  corrected_location: GeoPoint;
  correction_reason: string;
}

export interface IncidentClassificationResponse {
  id: UUID;
  incident_id: UUID | null;
  civilian_report_id: UUID | null;
  primary_category: HazardType;
  hazard_type: HazardType;
  secondary_categories: HazardType[];
  severity_level: SeverityLevel;
  modality: ClassificationModality;
  confidence_score: number;
  model_name: string;
  model_version: string;
  incident_summary?: string | null;
  supporting_evidence: Record<string, unknown>;
  evidence_conflicts?: string[];
  suggested_capabilities?: string[];
  recommended_departments: string[];
  review_status: ClassificationReviewStatus;
  requires_human_review: boolean;
  uncertainty_reason: string | null;
  classification_source?: string;
  provider_name?: string | null;
  is_mock_provider?: boolean;
  latency_ms?: number | null;
  fallback_used?: boolean;
  error_detail?: string | null;
  raw_labels: Record<string, unknown>;
  is_current: boolean;
  classified_by_profile_id: UUID | null;
  classified_at: UTCDatetime;
}

export interface ResourceResponse {
  id: UUID;
  owner_department_id: UUID;
  resource_code: string;
  name: string;
  resource_type: string;
  status: ResourceStatus;
  total_quantity: number;
  available_quantity: number;
  unit_label: string;
  home_station_name: string | null;
  home_location: GeoPoint | null;
  current_location: GeoPoint | null;
  version: number;
  created_at: UTCDatetime;
  updated_at: UTCDatetime;
}

export interface UrgencyAssessmentResponse {
  id: UUID;
  incident_id: UUID;
  urgency_configuration_id: UUID;
  urgency_score: number;
  priority_tier: SeverityLevel;
  factor_breakdown: Record<string, number>;
  is_current: boolean;
  assessed_at: UTCDatetime;
}

export interface AllocationPlanResponse {
  id: UUID;
  plan_group_id: UUID;
  plan_version: number;
  parent_plan_id: UUID | null;
  scope_type: AllocationScopeType;
  incident_id: UUID | null;
  department_id: UUID | null;
  plan_status: AllocationPlanStatus;
  solver_name: string;
  solver_status: string;
  objective_value: number | null;
  baseline_metrics: Record<string, unknown>;
  projected_metrics: Record<string, unknown>;
  comparison_summary: Record<string, unknown>;
  created_at: UTCDatetime;
  updated_at: UTCDatetime;
}

export interface RescueMissionResponse {
  id: UUID;
  mission_code: string;
  incident_id: UUID;
  allocation_assignment_id: UUID | null;
  department_id: UUID;
  rescue_team_id: UUID | null;
  lead_personnel_id: UUID | null;
  mission_status: MissionStatus;
  priority_level: PriorityLevel;
  target_location: GeoPoint;
  instructions: string | null;
  dispatched_at: UTCDatetime | null;
  arrived_at: UTCDatetime | null;
  completed_at: UTCDatetime | null;
  created_at: UTCDatetime;
  updated_at: UTCDatetime;
}

export interface MessageResponse {
  id: UUID;
  channel_id: UUID;
  sender_profile_id: UUID | null;
  sender_department_id: UUID | null;
  reply_to_message_id: UUID | null;
  message_type: MessageType;
  body: string;
  metadata: Record<string, unknown>;
  sent_at: UTCDatetime;
  edited_at: UTCDatetime | null;
}

export interface ResourceRequestResponse {
  id: UUID;
  incident_id: UUID;
  requesting_department_id: UUID;
  target_department_id: UUID;
  requested_by_profile_id: UUID;
  reviewed_by_profile_id: UUID | null;
  requested_capability_code: string;
  requested_quantity: number;
  priority_level: PriorityLevel;
  request_status: ResourceRequestStatus;
  justification: string | null;
  response_notes: string | null;
  requested_at: UTCDatetime;
  responded_at: UTCDatetime | null;
}

export interface ExternalResourceRequestResponse {
  id: UUID;
  incident_id: UUID;
  requesting_department_id: UUID;
  requested_by_profile_id: UUID;
  external_agency_name: string;
  external_agency_type: ExternalAgencyType;
  requested_capability_code: string;
  requested_quantity: number;
  request_status: ExternalRequestStatus;
  external_reference_code: string | null;
  contact_details: Record<string, unknown>;
  estimated_arrival_at: UTCDatetime | null;
  notes: string | null;
  created_at: UTCDatetime;
  updated_at: UTCDatetime;
}

export interface NotificationResponse {
  id: UUID;
  recipient_profile_id: UUID | null;
  recipient_department_id: UUID | null;
  alert_scope: AlertScope;
  notification_type: string;
  severity: NotificationSeverity;
  title: string;
  body: string;
  entity_type: string | null;
  entity_id: UUID | null;
  notification_reason?: string | null;
  routing_rule_code?: string | null;
  triggered_by_department_id?: UUID | null;
  deduplication_key?: string | null;
  auto_deploy_triggered?: boolean;
  delivery_channel: DeliveryChannel;
  incident_category?: string | null;
  incident_summary?: string | null;
  location_metadata?: Record<string, unknown> | null;
  acknowledged_at?: UTCDatetime | null;
  acknowledged_by_profile_id?: UUID | null;
  push_delivery_status?: string;
  is_read: boolean;
  read_at: UTCDatetime | null;
  created_at: UTCDatetime;
}

export interface NotificationListResponse {
  items: NotificationResponse[];
  unread_count: number;
  unacknowledged_count: number;
  external_push_configured: boolean;
  external_push_note: string;
  sync_timestamp: UTCDatetime;
}

export interface DepartmentMapContextResponse {
  map_engine: "maplibre";
  access_scope: "departmental";
  authorized_department_id: UUID;
  authorized_department_code: string;
  authorized_department_name: string;
  viewport_center: GeoPoint;
  permitted_layers: string[];
  department_anchor: DepartmentRecord | null;
  live_layers_status: "pending_phase_2";
  auto_deployment_enabled: false;
}

export interface RescueMapContextResponse {
  map_engine: "maplibre";
  access_scope: "rescue";
  authorized_department_id: UUID;
  authorized_department_code: string | null;
  authorized_department_name: string;
  assigned_rescue_team: RescueTeamSummary;
  viewport_center: GeoPoint;
  permitted_layers: string[];
  mission_restricted_only: true;
  citywide_browsing_permitted: false;
  live_layers_status: "pending_phase_2";
}

export interface GeospatialAnalyticsSummaryResponse {
  access_scope: "analytics_aggregate";
  interactive_map_permitted: false;
  live_location_records_exposed: false;
  active_departments_count: number;
  spatial_index_engine: string;
  cluster_metrics_status: string;
  category_distribution: Array<{ category: string; active_departments_count: number }>;
  generated_at: UTCDatetime;
}

export type RoutingTriggerSource =
  | "ai_classification"
  | "manual_routing"
  | "interdepartmental_assistance"
  | "unidentified_fallback"
  | "one_tap_sos_unclassified";

export interface RoutedDepartmentTarget {
  department_id: UUID;
  department_code: string;
  department_name: string;
  assignment_role: "primary" | "supporting" | "broadcast_candidate";
  is_auto_notified: boolean;
  support_role: string | null;
  alert_scope: AlertScope;
  notification_reason: string;
  routing_rule_code: string;
  triggered_by_department_codes: string[];
  deduplication_key: string;
  notification_already_exists: boolean;
  auto_deploy_rescue_teams: false;
}

export interface DepartmentRoutingEvaluateResponse {
  incident_id: UUID;
  trigger_source: RoutingTriggerSource;
  is_broadcast: boolean;
  single_incident_preserved: true;
  lead_authority_preserved: true;
  auto_deploy_triggered: false;
  police_auto_alert_applied: boolean;
  triggered_rules: string[];
  final_department_codes: string[];
  targets: RoutedDepartmentTarget[];
  suppressed_duplicate_departments: string[];
  audit_records: Array<{
    action: string;
    entity_type: "incident";
    entity_id: UUID;
    reason: string;
    rule_codes: string[];
    metadata: Record<string, unknown>;
  }>;
}

export interface IncidentSummary {
  id: UUID;
  incident_code: string;
  primary_department_id: UUID | null;
  title: string;
  summary: string | null;
  hazard_type: HazardType;
  secondary_categories: HazardType[];
  severity_level: SeverityLevel;
  status: IncidentStatus;
  initial_location: GeoPoint | null;
  centroid_location: GeoPoint | null;
  location_uncertain: boolean;
  location_uncertainty_m: number | null;
  location_assistance_required: boolean;
  outside_city_boundary: boolean;
  city_boundary_status: string;
  is_all_department_broadcast: boolean;
  requires_verification: boolean;
  verified_by_profile_id: UUID | null;
  verified_at: UTCDatetime | null;
  verification_notes: string | null;
  location_corrected_by_profile_id: UUID | null;
  location_corrected_at: UTCDatetime | null;
  location_correction_reason: string | null;
  affected_radius_m: number;
  report_count: number;
  estimated_affected_people: number | null;
  first_reported_at: UTCDatetime;
  last_reported_at: UTCDatetime;
  resolved_at: UTCDatetime | null;
  version: number;
}

export interface IncidentClaimResponse {
  id: UUID;
  incident_id: UUID;
  department_id: UUID;
  claimed_by_profile_id: UUID;
  claim_status: ClaimStatus;
  claim_notes: string | null;
  claimed_at: UTCDatetime;
  released_at: UTCDatetime | null;
}

export interface SupportingDepartmentAssignmentResponse {
  id: UUID;
  incident_id: UUID;
  department_id: UUID;
  assigned_by_department_id: UUID | null;
  assigned_by_profile_id: UUID | null;
  support_role: string;
  assignment_status: SupportAssignmentStatus;
  is_auto_notified: boolean;
  notification_reason: string | null;
  routing_rule_code: string | null;
  notes: string | null;
  assigned_at: UTCDatetime;
  responded_at: UTCDatetime | null;
  completed_at: UTCDatetime | null;
}

export interface IncidentDepartmentStateResponse {
  id: UUID;
  incident_id: UUID;
  department_id: UUID;
  department_code: string;
  department_name: string;
  responsibility_role: string;
  is_lead: boolean;
  is_auto_notified: boolean;
  notification_reason: string | null;
  routing_rule_code: string | null;
  acknowledged_at: UTCDatetime | null;
  acknowledged_by_profile_id: UUID | null;
  created_at: UTCDatetime;
  updated_at: UTCDatetime;
}

export interface IncidentProcessingEventResponse {
  id: UUID;
  incident_id: UUID | null;
  civilian_report_id: UUID | null;
  event_type: string;
  actor_profile_id: UUID | null;
  department_id: UUID | null;
  provider_name: string | null;
  is_mock_provider: boolean;
  latency_ms: number | null;
  processing_status: string;
  error_detail: string | null;
  payload: Record<string, unknown>;
  created_at: UTCDatetime;
}

export interface AssociatedReportDetail {
  report: CivilianReportResponse;
  link_method: string;
  is_primary_report: boolean;
  is_active: boolean;
  confidence_score: number | null;
  provenance_metadata: Record<string, unknown>;
  linked_at: UTCDatetime;
  signed_photo_url: string | null;
}

export interface IncidentInboxItem {
  incident: IncidentSummary;
  department_state: IncidentDepartmentStateResponse | null;
  lead_department_id: UUID | null;
  lead_department_code: string | null;
  lead_department_name: string | null;
  active_claim: IncidentClaimResponse | null;
  current_classification: IncidentClassificationResponse | null;
  notification_reason: string | null;
  routing_rule_code: string | null;
  is_auto_notified_to_viewer: boolean;
  requires_claim_action: boolean;
  report_count: number;
  acknowledged_by_viewer: boolean;
}

export interface IncidentInboxResponse {
  items: IncidentInboxItem[];
  total_count: number;
  unclaimed_broadcast_count: number;
  unacknowledged_count: number;
}

export interface IncidentDetailResponse {
  incident: IncidentSummary;
  department_states: IncidentDepartmentStateResponse[];
  active_claim: IncidentClaimResponse | null;
  supporting_assignments: SupportingDepartmentAssignmentResponse[];
  current_classification: IncidentClassificationResponse | null;
  associated_reports: AssociatedReportDetail[];
  processing_events: IncidentProcessingEventResponse[];
}

export interface IncidentVerifyRequest {
  verification_notes: string;
  severity_level?: SeverityLevel;
  estimated_affected_people?: number | null;
}

export interface IncidentClassificationOverrideRequest {
  primary_category: HazardType;
  secondary_categories?: HazardType[];
  severity_level: SeverityLevel;
  reason: string;
  re_evaluate_routing?: boolean;
}

export interface SupportingDepartmentNotifyRequest {
  department_id: UUID;
  support_role: string;
  notes?: string | null;
}

export interface Phase3IncidentContractResponse {
  contract_version: string;
  incident_id: UUID;
  incident_code: string;
  primary_category: HazardType;
  secondary_categories: HazardType[];
  classification_state: "verified" | "provisional";
  incident_location: GeoPoint | null;
  location_uncertain: boolean;
  location_uncertainty_m: number | null;
  location_assistance_required: boolean;
  outside_city_boundary: boolean;
  city_boundary_status: string;
  first_reported_at: UTCDatetime;
  last_reported_at: UTCDatetime;
  associated_report_ids: UUID[];
  supporting_evidence: Record<string, unknown>;
  lead_department_id: UUID | null;
  lead_department_code: string | null;
  supporting_departments: Array<Record<string, unknown>>;
  verification_state: "verified" | "requires_verification" | "pending_review";
  lifecycle_state: IncidentStatus;
  human_reviewed_severity: SeverityLevel | null;
  estimated_affected_people: number | null;
  urgency_ready: boolean;
  note_no_phase3_scoring: string;
  lifecycle_events: IncidentProcessingEventResponse[];
}

export interface CategoryMetricItem {
  category: string;
  count: number;
}

export interface DepartmentNotificationMetricItem {
  department_code: string;
  department_name: string;
  notifications_count: number;
  auto_notified_count: number;
  acknowledged_count: number;
}

export interface Phase2AnalyticsSummaryResponse {
  total_reports_received: number;
  unique_incidents_created: number;
  reports_consolidated_into_existing: number;
  duplicate_report_reduction_pct: number;
  unidentified_incidents_count: number;
  claimed_incidents_count: number;
  unclaimed_incidents_count: number;
  manual_review_required_count: number;
  processing_failures_count: number;
  outside_boundary_incidents_count: number;
  location_uncertain_incidents_count: number;
  avg_ai_latency_ms: number | null;
  mock_classifications_count: number;
  real_llm_classifications_count: number;
  classification_distribution: CategoryMetricItem[];
  uncertainty_distribution: CategoryMetricItem[];
  department_notifications: DepartmentNotificationMetricItem[];
  recent_clustering_events: IncidentProcessingEventResponse[];
  privacy_notice: string;
  evaluation_metrics_notice: string;
  generated_at: UTCDatetime;
}

export interface AuditRecordResponse {
  id: UUID;
  actor_profile_id: UUID | null;
  actor_department_id: UUID | null;
  actor_role_code: string | null;
  action: string;
  entity_type: string;
  entity_id: UUID | null;
  request_id: string | null;
  metadata: Record<string, unknown>;
  occurred_at: UTCDatetime;
}

// ---------------------------------------------------------------------------
// Phase 3: MCDA Urgency, OSRM Travel Matrix, Resources, CP-SAT & Sandbox
// ---------------------------------------------------------------------------

export interface UrgencyFactorInputs {
  severity?: number | null;
  threat_to_life?: number | null;
  affected_population?: number | null;
  escalation_potential?: number | null;
  notes?: string | null;
}

export interface UrgencyFactorBreakdownDetail {
  raw_factors: Record<string, number | null>;
  normalized_factors: Record<string, number | null>;
  factor_weights: Record<string, number>;
  weighted_contributions: Record<string, number>;
  waiting_minutes_elapsed: number;
  waiting_reference_minutes: number;
  unknown_factors: string[];
  is_complete: boolean;
  verification_status: "verified" | "provisional" | "incomplete";
  assessment_source: "department_verified" | "provisional" | "mixed_with_unknowns";
  prototype_disclaimer: string;
}

export interface UrgencyRankedIncidentItem {
  incident_id: UUID;
  incident_code: string;
  title: string;
  hazard_type: HazardType;
  status: string;
  primary_department_id: UUID | null;
  primary_department_code: string | null;
  urgency_score: number;
  priority_tier: SeverityLevel;
  ranking_position: number;
  config_version: number;
  is_verified: boolean;
  is_simulated: boolean;
  first_reported_at: UTCDatetime;
  assessed_at: UTCDatetime;
  breakdown: UrgencyFactorBreakdownDetail;
}

export interface UrgencyRankingListResponse {
  config_version: number;
  config_name: string;
  weights: Record<string, number>;
  thresholds: Record<string, unknown>;
  items: UrgencyRankedIncidentItem[];
}

export interface UrgencyWeightsInput {
  severity: number;
  threat_to_life: number;
  affected_population: number;
  escalation_potential: number;
  waiting_time: number;
}

export interface UrgencySimulationComparisonRow {
  incident_id: UUID;
  incident_code: string;
  title: string;
  is_simulated: boolean;
  original_score: number;
  simulated_score: number;
  score_delta: number;
  original_rank: number;
  simulated_rank: number;
  rank_delta: number;
  original_tier: SeverityLevel;
  simulated_tier: SeverityLevel;
  simulated_contributions: Record<string, number>;
}

export interface ResourceCapabilityDetailResponse {
  id: UUID;
  capability_code: string;
  capability_name: string;
  proficiency_level: number;
  capacity_per_unit: number;
  capacity_unit: string;
  specifications: Record<string, unknown>;
}

export interface ResourceInventoryItemResponse {
  id: UUID;
  owner_department_id: UUID;
  owner_department_code: string | null;
  owner_department_name: string | null;
  resource_code: string;
  name: string;
  resource_type: string;
  status: ResourceStatus;
  total_quantity: number;
  available_quantity: number;
  unit_label: string;
  home_station_name: string | null;
  home_location: GeoPoint | null;
  current_location: GeoPoint | null;
  location_updated_at: UTCDatetime;
  travel_constraints: Record<string, unknown>;
  operational_eligible: boolean;
  is_simulated: boolean;
  active_commitments_count: number;
  capabilities: ResourceCapabilityDetailResponse[];
  version: number;
  created_at: UTCDatetime;
  updated_at: UTCDatetime;
}

export interface IncidentRequirementItemResponse {
  id: UUID;
  incident_id: UUID;
  required_capability_code: string;
  preferred_department_id: UUID | null;
  preferred_department_code: string | null;
  required_quantity: number;
  fulfilled_quantity: number;
  priority_rank: number;
  requirement_status: string;
  source: string;
  capability_weight: number;
  notes: string | null;
  is_simulated: boolean;
}

export interface TravelEstimateResponse {
  incident_id: UUID;
  incident_code: string | null;
  resource_id: UUID;
  resource_code: string | null;
  travel_source: "osrm_live" | "fallback_haversine_estimate";
  provider_name: string;
  osrm_profile: string;
  travel_distance_m: number | null;
  travel_duration_s: number | null;
  estimated_travel_minutes: number | null;
  is_feasible: boolean;
  infeasibility_reason: string | null;
  estimated_at: UTCDatetime;
}

export interface TravelMatrixResponse {
  osrm_configured: boolean;
  osrm_reachable: boolean;
  osrm_base_url: string | null;
  max_travel_seconds: number;
  estimates: TravelEstimateResponse[];
  warnings: string[];
}

export interface CrossDepartmentSuggestion {
  department_id: UUID;
  department_code: string;
  department_name: string;
  available_resource_count: number;
  available_capacity: number;
  sample_resource_codes: string[];
}

export interface UnmetDemandDetailItem {
  incident_id: UUID;
  incident_code: string;
  incident_title: string | null;
  incident_urgency_score: number;
  required_capability_code: string;
  required_quantity: number;
  served_quantity: number;
  unmet_quantity: number;
  capability_weight: number;
  shortage_severity: "partial" | "total";
  cross_department_suggestions: CrossDepartmentSuggestion[];
  external_escalation_recommended: boolean;
  explanation: string;
}

export interface AllocationAssignmentDetailResponse {
  id: UUID;
  allocation_plan_id: UUID;
  incident_id: UUID;
  incident_code: string | null;
  incident_title: string | null;
  incident_urgency_score: number | null;
  resource_id: UUID;
  resource_code: string | null;
  resource_name: string | null;
  requirement_id: UUID | null;
  assigned_department_id: UUID;
  assigned_department_code: string | null;
  assigned_quantity: number;
  served_capabilities: Array<{
    capability_code: string;
    units_allocated: number;
    capacity_per_unit: number;
    capacity_contributed: number;
  }>;
  change_type: AssignmentChangeType;
  previous_incident_id: UUID | null;
  previous_quantity: number | null;
  estimated_travel_seconds: number | null;
  estimated_travel_minutes: number | null;
  travel_distance_m: number | null;
  travel_source: string;
  assignment_score: number | null;
  assignment_status: AssignmentStatus;
  review_status: string;
  explanation: Record<string, unknown>;
}

export interface AllocationPlanDetailResponse {
  id: UUID;
  plan_group_id: UUID;
  plan_version: number;
  parent_plan_id: UUID | null;
  scope_type: AllocationScopeType;
  incident_id: UUID | null;
  department_id: UUID | null;
  plan_status: AllocationPlanStatus;
  review_status: string;
  review_notes: string | null;
  reviewed_by_profile_id: UUID | null;
  reviewed_at: UTCDatetime | null;
  trigger_event: string | null;
  incident_state_version: number;
  resource_state_version: number;
  urgency_config_version: number | null;
  solver_name: string;
  solver_status: string;
  optimality_proven: boolean;
  time_limit_seconds: number | null;
  solver_duration_ms: number | null;
  objective_value: number | null;
  z1_unmet_demand: number | null;
  z2_travel_cost_seconds: number | null;
  z3_churn_count: number | null;
  baseline_metrics: Record<string, unknown>;
  projected_metrics: Record<string, unknown>;
  comparison_summary: Record<string, unknown>;
  explanation_summary: Record<string, unknown>;
  assignments: AllocationAssignmentDetailResponse[];
  unmet_demands: UnmetDemandDetailItem[];
  is_simulation: boolean;
  creates_rescue_mission: boolean;
  created_at: UTCDatetime;
  updated_at: UTCDatetime;
}

export interface AllocationPlanComparisonDetailResponse {
  baseline_plan_id: UUID | null;
  candidate_plan_id: UUID;
  baseline_version: number | null;
  candidate_version: number;
  added_count: number;
  removed_count: number;
  reassigned_count: number;
  unchanged_count: number;
  unmet_demand_delta: number;
  travel_seconds_delta: number;
  ranking_changes: Array<Record<string, unknown>>;
  assignment_diffs: Array<{
    incident_id: UUID;
    incident_code: string;
    resource_id: UUID;
    resource_code: string;
    change_type: AssignmentChangeType;
    previous_incident_id: UUID | null;
    previous_quantity: number | null;
    new_quantity: number | null;
    reason: string;
  }>;
  summary_notes: string[];
}

export interface AllocationHumanReviewResponse {
  id: UUID;
  allocation_plan_id: UUID;
  incident_id: UUID | null;
  reviewer_profile_id: UUID;
  reviewer_department_id: UUID | null;
  decision: "accepted_for_planning" | "rejected" | "revision_requested";
  reason: string;
  creates_rescue_mission: boolean;
  reviewed_at: UTCDatetime;
}

export interface UrgencyWeightSimulateResponse {
  normalized_weights: Record<string, number>;
  waiting_reference_minutes: number;
  comparisons: UrgencySimulationComparisonRow[];
  simulated_allocation_plan: AllocationPlanDetailResponse | null;
  operational_state_modified: boolean;
  prototype_disclaimer: string;
}

export interface DeveloperSimulationResponse {
  scenario_title: string;
  normalized_weights: Record<string, number>;
  ranked_incidents: UrgencySimulationComparisonRow[];
  simulated_plan: AllocationPlanDetailResponse;
  comparison_vs_baseline: AllocationPlanComparisonDetailResponse | null;
  operational_state_modified: boolean;
  creates_rescue_mission: boolean;
}

export interface Phase3AnalyticsSummaryResponse {
  urgency_band_distribution: Array<{ tier: string; count: number }>;
  latest_operational_plan: AllocationPlanDetailResponse | null;
  latest_simulation_plan: AllocationPlanDetailResponse | null;
  resource_utilization_by_department: Array<{
    department_code: string;
    department_name: string;
    resource_records: number;
    total_units: number;
    available_units: number;
    unavailable_units: number;
  }>;
  osrm_metrics: {
    osrm_configured: boolean;
    osrm_base_url: string | null;
    total_cached_routes: number;
    osrm_live_routes: number;
    fallback_routes: number;
    infeasible_routes: number;
    avg_travel_seconds: number;
  };
  recent_plan_versions: Array<{
    id: string;
    plan_version: number;
    trigger_event: string | null;
    solver_status: string;
    optimality_proven: boolean;
    solver_duration_ms: number;
    z1_unmet_demand: number;
    z2_travel_cost_seconds: number;
    review_status: string;
    is_simulation: boolean;
    created_at: UTCDatetime;
  }>;
  recent_human_reviews: AllocationHumanReviewResponse[];
  measured_accuracy_disclaimer: string;
}

// ---------------------------------------------------------------------------
// Phase 4 Operational Deployment, Tracking, GIS, Coordination & Closure Types
// ---------------------------------------------------------------------------

export interface AuthorizedMissionBrief {
  mission_id: UUID;
  mission_code: string;
  incident_id: UUID;
  incident_code: string | null;
  resource_id: UUID | null;
  resource_code: string | null;
  rescue_team_id: UUID | null;
  rescue_team_code: string | null;
  mission_status: MissionStatus;
  route_source: string | null;
  estimated_distance_m: number | null;
  estimated_duration_s: number | null;
}

export interface PlanDeploymentAuthorizeResponse {
  allocation_plan_id: UUID;
  authorized_by_profile_id: UUID;
  department_id: UUID | null;
  missions_created: AuthorizedMissionBrief[];
  already_dispatched_assignment_ids: UUID[];
  skipped_conflicts: string[];
  reoptimization_triggered: boolean;
  authorized_at: UTCDatetime;
}

export interface TeamLocationSnapshotResponse {
  rescue_team_id: UUID | null;
  team_code: string | null;
  team_name: string | null;
  mission_id: UUID | null;
  location: GeoPoint;
  accuracy_m: number | null;
  heading_deg: number | null;
  speed_mps: number | null;
  recorded_at: UTCDatetime;
  age_seconds: number;
  is_stale: boolean;
}

export interface MissionUpdateItemResponse {
  id: UUID;
  mission_id: UUID;
  updated_by_profile_id: UUID | null;
  status_from: MissionStatus | null;
  status_to: MissionStatus;
  summary: string;
  casualties_assisted: number | null;
  field_notes: Record<string, unknown>;
  recorded_at: UTCDatetime;
}

export interface Phase4MissionSummaryResponse {
  id: UUID;
  mission_code: string;
  incident_id: UUID;
  incident_code: string | null;
  incident_title: string | null;
  hazard_type: HazardType | null;
  severity_level: SeverityLevel | null;
  urgency_score: number | null;
  department_id: UUID;
  department_code: string | null;
  department_name: string | null;
  rescue_team_id: UUID | null;
  rescue_team_code: string | null;
  rescue_team_name: string | null;
  resource_id: UUID | null;
  resource_code: string | null;
  resource_name: string | null;
  allocation_plan_id: UUID | null;
  allocation_assignment_id: UUID | null;
  mission_status: MissionStatus;
  priority_level: PriorityLevel;
  target_location: GeoPoint;
  instructions: string | null;
  estimated_distance_m: number | null;
  estimated_duration_s: number | null;
  route_source: string | null;
  completion_verified_at: UTCDatetime | null;
  dispatched_at: UTCDatetime | null;
  arrived_at: UTCDatetime | null;
  completed_at: UTCDatetime | null;
  created_at: UTCDatetime;
  latest_team_location: TeamLocationSnapshotResponse | null;
}

export interface Phase4MissionDetailResponse extends Phase4MissionSummaryResponse {
  incident_summary: string | null;
  route_geometry: Record<string, unknown> | null;
  verification_notes: string | null;
  updates: MissionUpdateItemResponse[];
  supporting_teams: TeamLocationSnapshotResponse[];
}

export interface IncidentClosureResponse {
  incident_id: UUID;
  incident_code: string;
  status: string;
  closed_by_profile_id: UUID;
  closed_at: UTCDatetime;
  closure_notes: string;
  released_resources_count: number;
  reoptimization_triggered: boolean;
}

export interface ChannelOverviewResponse {
  id: UUID;
  channel_code: string;
  name: string;
  channel_type: ChannelType;
  incident_id: UUID | null;
  mission_id: UUID | null;
  peer_department_id?: UUID | null;
  participant_department_ids?: UUID[];
  unread_count: number;
  last_message_preview: string | null;
  last_message_at: UTCDatetime | null;
  created_at: UTCDatetime;
}

export interface EnrichedMessageResponse {
  id: UUID;
  channel_id: UUID;
  sender_profile_id: UUID | null;
  sender_name: string | null;
  sender_department_id: UUID | null;
  sender_department_code: string | null;
  sender_department_name: string | null;
  reply_to_message_id: UUID | null;
  message_type: MessageType;
  body: string;
  metadata: Record<string, unknown>;
  sent_at: UTCDatetime;
}

export interface Phase4ResourceRequestResponse {
  id: UUID;
  incident_id: UUID;
  incident_code: string | null;
  requesting_department_id: UUID;
  requesting_department_code: string | null;
  requesting_department_name: string | null;
  target_department_id: UUID;
  target_department_code: string | null;
  target_department_name: string | null;
  requested_capability_code: string;
  requested_quantity: number;
  approved_quantity: number | null;
  assigned_resource_id: UUID | null;
  assigned_resource_code: string | null;
  priority_level: PriorityLevel;
  request_status: ResourceRequestStatus;
  transfer_status: string;
  is_temporary_transfer: boolean;
  justification: string | null;
  response_notes: string | null;
  requested_at: UTCDatetime;
  responded_at: UTCDatetime | null;
  released_at: UTCDatetime | null;
}

export interface Phase4ExternalRequestResponse {
  id: UUID;
  incident_id: UUID;
  incident_code: string | null;
  requesting_department_id: UUID;
  requesting_department_name: string | null;
  external_agency_name: string;
  external_agency_type: ExternalAgencyType;
  requested_capability_code: string;
  requested_quantity: number;
  confirmed_quantity: number;
  request_status: ExternalRequestStatus;
  external_reference_code: string | null;
  added_resource_id: UUID | null;
  notes: string | null;
  confirmed_at: UTCDatetime | null;
  created_at: UTCDatetime;
}

export interface ResourceAvailabilityHistoryItem {
  id: UUID;
  resource_id: UUID;
  incident_id: UUID | null;
  allocation_plan_id: UUID | null;
  availability_state: string;
  quantity: number;
  is_active: boolean;
  notes: string | null;
  valid_from: UTCDatetime;
  valid_until: UTCDatetime | null;
}

export interface MapIncidentMarker {
  incident_id: UUID;
  incident_code: string;
  title: string;
  hazard_type: HazardType;
  severity_level: SeverityLevel;
  status: string;
  urgency_score: number | null;
  report_count: number;
  location: GeoPoint;
  primary_department_code: string | null;
  outside_city_boundary: boolean;
}

export interface MapResourceMarker {
  resource_id: UUID;
  resource_code: string;
  name: string;
  resource_type: string;
  status: string;
  owner_department_code: string;
  available_quantity: number;
  total_quantity: number;
  location: GeoPoint;
  is_simulated: boolean;
}

export interface MapRouteFeature {
  mission_id: UUID;
  mission_code: string;
  incident_id: UUID;
  rescue_team_code: string | null;
  mission_status: MissionStatus;
  route_source: string | null;
  estimated_distance_m: number | null;
  estimated_duration_s: number | null;
  route_geometry: Record<string, unknown> | null;
}

export interface DepartmentalMapLayersResponse {
  map_engine: "maplibre";
  tile_attribution: string;
  viewport_center: GeoPoint;
  incidents: MapIncidentMarker[];
  resources: MapResourceMarker[];
  rescue_teams: TeamLocationSnapshotResponse[];
  routes: MapRouteFeature[];
  generated_at: UTCDatetime;
}

export interface Phase4AnalyticsSummaryResponse {
  active_missions_count: number;
  completed_missions_count: number;
  verified_missions_count: number;
  aborted_unable_missions_count: number;
  mission_status_distribution: Array<{ status: string; count: number }>;
  avg_dispatch_to_arrival_minutes: number | null;
  avg_dispatch_to_completion_minutes: number | null;
  assistance_requests_total: number;
  approved_transfers_total: number;
  released_transfers_total: number;
  external_requests_total: number;
  confirmed_external_requests_total: number;
  plan_reviews_approved_total: number;
  plan_reviews_rejected_total: number;
  incidents_resolved_or_closed_total: number;
  privacy_notice: string;
  generated_at: UTCDatetime;
}

export type DutyStatus = "available" | "on_mission" | "standby" | "off_duty" | "unavailable";

export interface DepartmentAdminAssignInput {
  email: string;
  full_name: string;
  password?: string | null;
  phone?: string | null;
}

export interface DepartmentCreateRequest {
  code: string;
  name: string;
  short_name: string;
  category: DepartmentCategory;
  description?: string | null;
  contact_phone?: string | null;
  contact_email?: string | null;
  headquarters_address?: string | null;
  headquarters_location?: GeoPoint | null;
  assigned_hazard_categories?: HazardType[];
  is_emergency_response_eligible?: boolean;
  is_active?: boolean;
  admin_user?: DepartmentAdminAssignInput | null;
}

export interface DepartmentUpdateRequest {
  name?: string | null;
  short_name?: string | null;
  category?: DepartmentCategory | null;
  description?: string | null;
  contact_phone?: string | null;
  contact_email?: string | null;
  headquarters_address?: string | null;
  headquarters_location?: GeoPoint | null;
  assigned_hazard_categories?: HazardType[] | null;
  is_emergency_response_eligible?: boolean | null;
  is_active?: boolean | null;
  admin_user?: DepartmentAdminAssignInput | null;
}

export interface DepartmentAdminBrief {
  profile_id: UUID;
  full_name: string;
  email?: string | null;
  is_active: boolean;
}

export interface DepartmentAdminDetailResponse extends DepartmentRecord {
  admins: DepartmentAdminBrief[];
  employee_count: number;
  active_team_count: number;
}

export type EmployeeRoleCode =
  | "rescue_personnel"
  | "department_officer"
  | "department_dispatcher"
  | "department_admin";

export interface EmployeeCreateRequest {
  full_name: string;
  employee_code: string;
  email: string;
  password: string;
  phone?: string | null;
  designation?: string | null;
  role_code?: EmployeeRoleCode;
  capabilities?: string[];
  availability_status?: DutyStatus;
}

export interface EmployeeUpdateRequest {
  full_name?: string | null;
  employee_code?: string | null;
  phone?: string | null;
  designation?: string | null;
  role_code?: EmployeeRoleCode | null;
  capabilities?: string[] | null;
  availability_status?: DutyStatus | null;
  is_active?: boolean | null;
  reset_password?: string | null;
}

export interface EmployeeRecordResponse {
  profile_id: UUID;
  personnel_id: UUID | null;
  department_id: UUID;
  department_code: string;
  department_name: string;
  team_id: UUID | null;
  team_code: string | null;
  team_name: string | null;
  employee_code: string;
  full_name: string;
  email: string | null;
  phone: string | null;
  designation: string | null;
  role_code: string;
  role_name: string;
  capabilities: string[];
  availability_status: DutyStatus;
  is_team_lead: boolean;
  is_active: boolean;
  created_at: UTCDatetime;
}

export interface RescueTeamMemberBrief {
  profile_id: UUID;
  personnel_id: UUID;
  employee_code: string;
  full_name: string;
  designation: string | null;
  availability_status: DutyStatus;
  is_team_lead: boolean;
  capabilities: string[];
}

export interface RescueTeamCreateRequest {
  team_code: string;
  name: string;
  capacity: number;
  capabilities?: string[];
  member_profile_ids?: UUID[];
  leader_profile_id?: UUID | null;
  status?: TeamStatus;
  base_location?: GeoPoint | null;
}

export interface RescueTeamUpdateRequest {
  name?: string | null;
  capacity?: number | null;
  capabilities?: string[] | null;
  member_profile_ids?: UUID[] | null;
  leader_profile_id?: UUID | null;
  status?: TeamStatus | null;
  is_active?: boolean | null;
  base_location?: GeoPoint | null;
  trigger_reoptimization?: boolean;
}

export interface RescueTeamManagementResponse {
  id: UUID;
  department_id: UUID;
  department_code: string;
  department_name: string;
  team_code: string;
  name: string;
  status: TeamStatus;
  capacity: number;
  active_available_members_count: number;
  linked_resource_id: UUID | null;
  linked_resource_code: string | null;
  leader_profile_id: UUID | null;
  leader_name: string | null;
  capabilities: string[];
  base_location: GeoPoint | null;
  is_active: boolean;
  members: RescueTeamMemberBrief[];
  created_at: UTCDatetime;
  updated_at: UTCDatetime;
}

export interface DirectTeamMissionAssignRequest {
  incident_id: UUID;
  rescue_team_id: UUID;
  priority_level?: PriorityLevel | null;
  instructions: string;
  trigger_reoptimization?: boolean;
}




