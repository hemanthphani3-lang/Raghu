/**
 * PRAVAH Shared Frontend API Contracts (Subphase 1.1)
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
  | "municipal"
  | "disaster_force"
  | "power_utility"
  | "civil_administration"
  | "coastal_industrial";

export type HazardType =
  | "flood"
  | "cyclone"
  | "fire"
  | "chemical_hazmat"
  | "structural_collapse"
  | "medical_emergency"
  | "power_outage"
  | "landslide"
  | "marine_coastal"
  | "traffic_accident"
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
  | "queued_for_classification"
  | "clustered"
  | "rejected"
  | "archived";

export type ClassificationModality = "text" | "image" | "multimodal" | "human_override";

export type ClaimStatus = "active" | "released" | "transferred" | "completed";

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
  created_at: UTCDatetime;
  updated_at: UTCDatetime;
}

export interface DepartmentListResponse {
  source: "reference_catalog" | "database";
  items: DepartmentRecord[];
  pagination: PaginationMeta;
}

export interface AuthContextResponse {
  authenticated: boolean;
  profile: {
    id: UUID;
    role: { id: UUID; code: string; name: string; scope: RoleScope };
    department: Omit<
      DepartmentRecord,
      "description" | "contact_phone" | "contact_email" | "headquarters_address" | "headquarters_location" | "created_at" | "updated_at"
    > | null;
    full_name: string;
    phone?: string | null;
    email?: string | null;
    avatar_url?: string | null;
    preferred_language: string;
    is_active: boolean;
    created_at: UTCDatetime;
    updated_at: UTCDatetime;
  };
  permissions: string[];
  workspace_scope: RoleScope;
  issued_at: UTCDatetime;
  expires_at?: UTCDatetime | null;
}

export interface CivilianReportCreateRequest {
  client_submission_id?: UUID | null;
  raw_title?: string | null;
  raw_description: string;
  reported_hazard_hint?: HazardType | null;
  media_urls?: string[];
  location: GeoPoint;
  location_accuracy_m?: number | null;
  address_text?: string | null;
  ward_or_zone?: string | null;
  reported_at?: UTCDatetime | null;
}

export interface CivilianReportResponse {
  id: UUID;
  reporter_profile_id: UUID | null;
  client_submission_id: UUID | null;
  raw_title: string | null;
  raw_description: string;
  reported_hazard_hint: HazardType | null;
  media_urls: string[];
  location: GeoPoint;
  location_accuracy_m: number | null;
  address_text: string | null;
  ward_or_zone: string | null;
  ingestion_status: ReportIngestionStatus;
  linked_incident_id: UUID | null;
  reported_at: UTCDatetime;
  created_at: UTCDatetime;
  updated_at: UTCDatetime;
}

export interface IncidentClassificationResponse {
  id: UUID;
  incident_id: UUID | null;
  civilian_report_id: UUID | null;
  hazard_type: HazardType;
  severity_level: SeverityLevel;
  modality: ClassificationModality;
  confidence_score: number;
  model_name: string;
  model_version: string;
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

export interface NotificationResponse {
  id: UUID;
  recipient_profile_id: UUID | null;
  recipient_department_id: UUID | null;
  notification_type: string;
  severity: NotificationSeverity;
  title: string;
  body: string;
  entity_type: string | null;
  entity_id: UUID | null;
  delivery_channel: DeliveryChannel;
  is_read: boolean;
  read_at: UTCDatetime | null;
  created_at: UTCDatetime;
}
