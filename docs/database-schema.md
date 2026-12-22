# PRAVAH Database Schema Design

All migrations reside in `infrastructure/supabase/migrations/` and target PostgreSQL 15+ with `pgcrypto` and `postgis`.

## 1. Design Principles

- **UUID Primary Keys:** Every table uses `UUID PRIMARY KEY DEFAULT gen_random_uuid()`.
- **UTC Timestamps:** All timestamps use `TIMESTAMPTZ` defaulted to `TIMEZONE('UTC', NOW())`, with `trg_*_updated_at` triggers keeping `updated_at` synchronized.
- **PostGIS Spatial Columns:** Point and polygon geometries use `GEOGRAPHY(Point, 4326)`, `GEOGRAPHY(Polygon, 4326)`, and `GEOGRAPHY(MultiPolygon, 4326)` with GIST indexes for meter-accurate spatial queries across Visakhapatnam.
- **Database-Driven Department Availability:** Active departments are governed by `departments.is_active` rather than hardcoded department counts, allowing non-destructive deactivation (`is_active = FALSE`) while preserving historical FKs.
- **Raw Report vs. Unique Incident Separation:** `civilian_reports` captures immutable citizen submissions (including **One-Tap SOS**, optional static photo `photo_url`, optional text `raw_description`, GPS coordinates, `location_accuracy_m`, and `location_captured_at`); `incidents` tracks deduplicated hazard events and preserves `initial_location` alongside authorized location correction fields (`location_corrected_by_profile_id`, `location_corrected_at`, `location_correction_reason`).
- **Consolidation Provenance:** `incident_report_associations` stores `merged_from_incident_id`, `link_method`, `is_primary_report`, `is_active`, and `provenance_metadata` alongside a partial unique index (`uq_active_report_incident`) so re-clustering or incident merges never erase origin history.
- **Structured Multimodal Classification Storage:** `incident_classifications` stores `primary_category`, `secondary_categories`, `supporting_evidence`, `recommended_departments`, `review_status`, `requires_human_review`, and `uncertainty_reason` to support multimodal LLM outputs without custom model training.
- **Atomic Incident Claims:** `incident_claims` enforces `CREATE UNIQUE INDEX uq_active_incident_claim ON public.incident_claims (incident_id) WHERE claim_status = 'active';` so concurrent claim attempts across departments resolve atomically at the database transaction layer.
- **Transactional Resource Reservations:** `resource_availability_records` supports `soft_reserved`, `committed_reserved`, `deployed`, time bounds (`valid_from`, `valid_until`), `allocation_plan_id`, and idempotent `reservation_token`.
- **Versioned Allocation Plans (Before vs. After):** `allocation_plans` carries `(plan_group_id, plan_version)`, `parent_plan_id`, `baseline_metrics`, `projected_metrics`, and `comparison_summary`; `allocation_assignments` carries `change_type`, `previous_incident_id`, and `previous_quantity`.

## 2. Migration Inventory & Entity Catalog (29 Tables)

### `0001_extensions_and_types.sql`
- Installs `pgcrypto` and `postgis`, creates `public.set_updated_at()`, and defines domain PostgreSQL `ENUM` types (including `'transport'` in `department_category`, plus retained historical enum values).

### `0002_identity_and_organization.sql`
| Table | Purpose | Key Constraints & Indexes |
| :--- | :--- | :--- |
| `roles` | System/workspace role definitions | `code UNIQUE`, `scope` enum |
| `departments` | Configurable emergency response departments (5 finalized active Visakhapatnam departments) | `code UNIQUE`, `is_active`, GIST on `headquarters_location` and `jurisdiction_area` |
| `profiles` | User identity & optional department binding | FK `role_id`, nullable FK `department_id`, case-insensitive unique email |
| `rescue_teams` | Operational field units | `UNIQUE(department_id, team_code)`, `capacity > 0`, GIST locations |
| `rescue_personnel` | Authenticated responders associating personnel with `department_id` & `team_id` | `profile_id UNIQUE`, `UNIQUE(department_id, badge_number)` |

### `0003_incident_intelligence.sql`
| Table | Purpose | Key Constraints & Indexes |
| :--- | :--- | :--- |
| `civilian_reports` | Individual citizen hazard submissions & One-Tap SOS | `client_submission_id UNIQUE`, GIST `location`, nullable `raw_description`, `photo_url`, `location_captured_at`, `is_sos` |
| `incidents` | Consolidated real-world emergency events | `incident_code UNIQUE`, optimistic `version`, GIST `initial_location`, `centroid_location`, `affected_area` |
| `incident_report_associations` | Provenance links between reports & incidents | Partial unique active link per report, `merged_from_incident_id` self-exclusion check |
| `incident_classifications` | Multimodal LLM / text / image / manual classification results | `primary_category`, `secondary_categories`, `supporting_evidence`, `recommended_departments`, `review_status` |
| `incident_claims` | Lead department incident ownership | Partial unique `uq_active_incident_claim` for atomic claiming |
| `supporting_department_assignments` | Multi-agency assistance & supporting assignments | Partial unique active assignment per `(incident_id, department_id, support_role)` |

### `0004_resource_management.sql`
| Table | Purpose | Key Constraints & Indexes |
| :--- | :--- | :--- |
| `resources` | Departmental vehicles, equipment, and beds/units | `resource_code UNIQUE`, `0 <= available_quantity <= total_quantity`, `version`, GIST locations |
| `resource_capabilities` | Normalized capability tags per resource | `UNIQUE(resource_id, capability_code)`, proficiency `1..5` |
| `incident_resource_requirements` | Capability demand lines per incident | `required_quantity > 0`, `fulfilled_quantity >= 0` |
| `resource_availability_records` | Ledger for time-windowed reservations & state | `reservation_token UNIQUE`, `valid_until > valid_from`, deferred FK to `allocation_plans` |
| `resource_requests` | Interdepartmental resource sharing requests | `requesting_department_id <> target_department_id` |
| `external_resource_requests` | External mutual-aid / contractor requests | `requested_quantity > 0`, agency type enum |

### `0005_optimization_and_deployment.sql`
| Table | Purpose | Key Constraints & Indexes |
| :--- | :--- | :--- |
| `urgency_configurations` | Versioned MCDA weight & threshold schemas | `config_version UNIQUE`, partial unique single active config |
| `urgency_assessment_records` | Scored incident urgency snapshots | Score `[0, 100]`, partial unique current assessment per incident |
| `allocation_plans` | Versioned CP-SAT / optimization plans | `UNIQUE(plan_group_id, plan_version)`, `parent_plan_id` before/after lineage |
| `allocation_assignments` | Resource-to-incident rows inside a plan | `UNIQUE(allocation_plan_id, incident_id, resource_id)`, `change_type` diff tracking |
| `rescue_missions` | Dispatched field missions | `mission_code UNIQUE`, GIST `target_location` |
| `mission_updates` | Chronological field status & casualty logs | Non-empty summary, status transition columns |
| `location_updates` | GPS telemetry from teams, personnel, or assets | Must link to team, personnel, or resource; GIST `location` |

### `0006_coordination_and_monitoring.sql`
| Table | Purpose | Key Constraints & Indexes |
| :--- | :--- | :--- |
| `communication_channels` | War-room, interdepartmental, mission, or broadcast channels | `channel_code UNIQUE` |
| `channel_memberships` | Channel participant roster & read state | `UNIQUE(channel_id, profile_id)` |
| `messages` | Threaded coordination messages | Non-empty `body`, `reply_to_message_id` self-FK |
| `notifications` | Targeted, broadcast, claim, & request alerts | `alert_scope` enum, requires `recipient_profile_id` or `recipient_department_id` |
| `audit_records` | Append-only governance & state-diff log | Indexed by `(entity_type, entity_id)`, actor, department, `occurred_at` |

### `0007_seed_reference_data.sql`, `0008_amendment_schema_and_enums.sql`, & `0009_amendment_departments_and_deactivation.sql`
- `0007` seeds 6 baseline roles, the 5 finalized Visakhapatnam departments (preserving `.0001`, `.0002`, `.0003`, `.0006` and adding `.0009` for `transport`), and 1 inactive draft `urgency_configurations` placeholder.
- `0008` safely adds `'transport'` to `department_category`, creates `classification_review_status` and `alert_scope` enums, and adds amended columns to `civilian_reports`, `incidents`, `incident_classifications`, and `notifications`.
- `0009` safely deactivates excluded legacy departments (`municipal_gvmc`, `ndr_sdrf`, `revenue_civil`, `coastal_industrial` -> `is_active = FALSE`) while preserving all historical FKs and upserts the 5 active departments.

### `0010_supabase_auth_profiles_and_rls.sql`
- Adds fine-grained operational roles (`department_officer`, `department_dispatcher`, `developer_analyst`), bringing the active role catalog to 9 roles.
- Adds `SECURITY DEFINER STABLE` lookup helpers (`current_user_role_code`, `current_user_scope`, `current_user_department_id`, `current_user_rescue_team_id`, `current_user_personnel_id`, `is_channel_member`, `department_can_access_incident`).
- Installs `trg_profiles_guard_privileged_fields` (blocks self-escalation of `role_id`, `department_id`, or `is_active` by non-admins) and `on_auth_user_created` (`handle_new_auth_user` defaults every Supabase Auth signup to `civilian`).
- Enables Row Level Security (`ENABLE ROW LEVEL SECURITY`) and defines least-privilege policies across all 29 domain tables.

### `0011_storage_and_realtime_setup.sql`
- Creates private Supabase Storage buckets `pravah-incident-media` (`image/jpeg`, `image/png`, `image/webp`) and `pravah-incident-documents` (`application/pdf`, `text/plain`, `application/json`) with `public = FALSE`, `file_size_limit = 10 MiB`, and scoped `storage.objects` policies.
- Registers 12 operational tables idempotently into PostgreSQL `supabase_realtime` publication (`incidents`, `incident_claims`, `supporting_department_assignments`, `notifications`, `messages`, `resources`, `resource_availability_records`, `resource_requests`, `rescue_missions`, `mission_updates`, `location_updates`, `allocation_plans`).

### `0012_seed_simulated_operational_data.sql`
- Adds explicit `is_simulated BOOLEAN NOT NULL DEFAULT FALSE` flags (plus supporting indexes) to `profiles`, `rescue_teams`, `resources`, `incidents`, and `incident_resource_requirements`.
- Idempotently seeds 5 simulated Visakhapatnam rescue teams (`SIM-POL-TEAM-01`, `SIM-FIRE-TEAM-01`, `SIM-MED-TEAM-01`, `SIM-TRN-TEAM-01`, `SIM-EPDCL-TEAM-01`), 8 simulated resources (`SIM-POL-PATROL-01`, `SIM-FIRE-ENG-01`, `SIM-FIRE-RESCUE-TEAM-01`, `SIM-MED-AMB-01`, `SIM-MED-TEAM-01`, `SIM-TRN-BUS-01`, `SIM-TRN-REC-01`, `SIM-EPDCL-CREW-01`), 8 capability tags, 2 simulated Visakhapatnam incidents (`SIM-VSP-2026-001`, `SIM-VSP-2026-002`), and 4 PS-5 demand rows.

### `0013_fix_rls_recursion_and_realtime.sql`
- Breaks mutual RLS recursion (`42P17`) across `civilian_reports`, `incident_report_associations`, and `incidents` via `SECURITY DEFINER` helpers (`is_report_owner`, `department_can_access_report`, `is_incident_reporter`).
- Sets explicit least-privilege table grants (`SELECT` + RLS-matching `INSERT`/`UPDATE`/`DELETE`) for `authenticated` and CRUD for `service_role`, while revoking all privileges on the 29 domain tables and `_pravah_schema_migrations` from `anon`.
- Sets `REPLICA IDENTITY FULL` on all 12 `supabase_realtime` tables so Realtime WAL filter checks and diffs evaluate cleanly.

### `0014_fix_profile_guard_trigger.sql`
- Switches `guard_profile_privileged_fields()` to `SECURITY INVOKER` so direct PostgREST `authenticated` sessions are checked as `CURRENT_USER = 'authenticated'` and cannot modify `role_id`, `department_id`, or `is_active`.

### `0015_phase1_consolidated_amendments.sql` (Amendments A01, A02, A03)
- **Notification Deduplication & Provenance (`public.notifications`):** Adds `notification_reason`, `routing_rule_code`, `triggered_by_department_id`, `deduplication_key`, and `auto_deploy_triggered` (default `FALSE`), protected by partial unique index `uq_notifications_dedup_key` (`ON (deduplication_key) WHERE deduplication_key IS NOT NULL`) and DB constraint `chk_notifications_auto_police_no_auto_deploy` preventing automatic rescue deployment on A01/A02 alerts.
- **Auto Supporting Department Tracking (`public.supporting_department_assignments`):** Adds `is_auto_notified` (default `FALSE`), `notification_reason`, and `routing_rule_code`, leveraging `uq_active_support_assignment` for concurrent safety.
- **Role-Based GIS & Supporting Team RLS Helpers:** Adds non-recursive `SECURITY DEFINER` helpers `rescue_can_access_incident(UUID)`, `rescue_can_access_team(UUID)`, and `department_can_view_team(UUID, UUID)`.
- **Hardened Spatial Telemetry RLS (`location_updates`, `rescue_teams`, `rescue_missions`):**
  - Removes `'developer'` scope from direct `SELECT` access on live responder GPS telemetry (`location_updates`), live unit locations (`rescue_teams`), and `rescue_missions` (limiting Developer Portal to non-map aggregates).
  - Enables universal rescue personnel to view `rescue_teams` and `location_updates` for **authorized supporting teams** co-assigned to the same active incident while blocking unrelated teams and non-assigned incidents.

### `0016_refine_mission_and_team_dept_rls.sql`
- Introduces `department_has_operational_incident_link(UUID, UUID)` so external departmental `rescue_missions`, `rescue_teams`, and `location_updates` visibility requires explicit primary ownership, an active `incident_claims` lock, or an active `supporting_department_assignments` link rather than broad `awaiting_claim` incident browsing.

### `0017_phase2_incident_intelligence.sql` & `0018_phase2_seed_policies_and_scenarios.sql`
- **Enum Extensions (`0017`):** Adds `laboratory_industrial_fire`, `explosion`, `public_safety`, `transport_emergency` to `hazard_type`, and Phase 2 lifecycle states (`processing`, `classified`, `associated_with_incident`, `routed`, `manual_review_required`, `processing_failed_recoverable`) to `report_ingestion_status`.
- **Geospatial & Classification Extensions (`0017`):** Relaxes `civilian_reports.location` & `incidents.centroid_location` nullability for GPS-unavailable fallback while adding GPS uncertainty/boundary/verification flags (`location_source`, `is_last_known_location`, `location_unavailable`, `requires_location_assistance`, `outside_city_boundary`, `city_boundary_status`, `is_all_department_broadcast`, `requires_verification`, `verified_at`), LLM telemetry (`incident_summary`, `evidence_conflicts`, `provider_name`, `is_mock_provider`, `latency_ms`, `fallback_used`), and notification ack/push metadata (`incident_category`, `acknowledged_at`, `push_delivery_status`).
- **New Phase 2 Tables (`0017`, total 32 tables):**
  - `public.incident_department_states`: Per-department `primary | supporting | broadcast_candidate | claimed_lead` responsibility, acknowledgement timestamps, and A01/A02 `routing_rule_code` while preserving one shared `incidents` row.
  - `public.incident_processing_events`: Chronological processing telemetry and Phase 3 contract lifecycle events (`incident_created`, `incident_classification_changed`, `incident_location_changed`, `incident_verification_changed`, `incident_merged`, `incident_split`, `incident_responsibility_changed`).
  - `public.intelligence_policies`: Configurable approximate Visakhapatnam demonstration polygon (`is_approximate_boundary = TRUE`) and category-adaptive ST-DBSCAN thresholds (`min_cluster_size = 2`).
- **RLS & Realtime (`0017`):** Tightens `department_can_access_incident` using `incident_department_states`, enables RLS across all 3 new tables, and publishes `incident_department_states` and `incident_processing_events` to `supabase_realtime`.
- **Policy Seed & Backfill (`0018`):** Applied in a separate transaction after `0017` commits per PostgreSQL enum rules; seeds `phase2-visakhapatnam-v1` policy and idempotently backfills `incident_department_states`.

### `0019_phase3_urgency_osrm_allocation.sql` & `0020_phase3_seed_scorable_demo.sql`
- **Phase 3 Schema Extensions (`0019`):**
  - `public.resources` & `public.resource_capabilities`: Adds `travel_constraints`, `operational_eligible`, `location_updated_at`, `capacity_per_unit` (`>= 1`), and `capacity_unit`.
  - `public.incident_resource_requirements`: Adds `source` (`template_provisional | department_confirmed`) and capability demand weight `capability_weight` ($p_k$), with `UNIQUE (incident_id, required_capability_code)`.
  - `public.urgency_assessment_records`: Adds transparent factor storage (`raw_factors`, `normalized_factors`, `factor_weights`, `weighted_contributions`), unknown-factor tracking (`is_complete`, `unknown_factors`), verification metadata (`assessment_source`, `verification_status`, `assessed_by_profile_id`), `ranking_position`, `notes`, and `is_simulated`.
  - `public.allocation_plans` & `public.allocation_assignments`: Adds lexicographic objective telemetry (`z1_unmet_demand`, `z2_travel_cost_seconds`, `z3_churn_count`), solver status/optimality flags (`optimality_proven`, `solver_duration_ms`, `time_limit_seconds`), `unmet_demands`, `explanation_summary`, `review_status`, `is_simulation`, per-assignment `served_capabilities`, OSRM/fallback timing & distance (`estimated_travel_seconds`, `travel_distance_m`, `travel_source`), and model-derived `explanation`.
- **New Phase 3 Tables (`0019`, total 36 domain tables):**
  - `public.hazard_demand_templates`: Configurable provisional hazard-to-capability demand baselines ($d_{ik}, p_k$).
  - `public.route_travel_estimates`: Cached / refreshed driving time matrix entries ($t_{ij}$, feasibility $F_{ij}$) explicitly tagged `osrm_live` or `fallback_haversine_estimate`.
  - `public.allocation_human_reviews`: Authorized departmental review log (`accepted_for_planning | rejected | revision_requested`) enforcing DB constraint `CHECK (creates_rescue_mission = FALSE)` so planning review never triggers automated dispatch.
  - `public.simulation_scenarios`: Isolated developer sandbox simulation records (`operational_state_modified = FALSE`, RLS scoped exclusively to `developer`/`system`).
- **RLS & Realtime (`0019`):** Enables RLS on all 4 new tables, updates `alloc_assign_select_authorized` for handling/owning departments, and publishes `urgency_assessment_records`, `allocation_plans`, `resources`, and `incident_resource_requirements` to `supabase_realtime` (`18` Realtime-enabled domain tables total).
- **Seed Calibration & Scenario Data (`0020`):** Activates `urgency_configurations` v2 (`0.35S + 0.30L + 0.15P + 0.10E + 0.10W`, prototype bands `<25/<50/<75/<=100`), seeds 17 active `hazard_demand_templates`, adds expanded station inventory (`SIM-FIRE-ENG-02`, `SIM-POL-PATROL-02`, dual-capability `SIM-FIRE-RESCUE-TEAM-01`), creates third scorable incident `SIM-VSP-2026-003`, and backfills Scenario D demands/urgency.

## 3. Resolved & Ongoing Schema Assumptions (Phase 3)

1. **`auth.users` Sync & RLS Enforcement (`0010`, `0013`–`0019`):** `on_auth_user_created` syncs live Supabase Auth users to `public.profiles` as `civilian`, `trg_profiles_guard_privileged_fields` (`SECURITY INVOKER`) prevents privilege escalation, and RLS enforces role-scoped boundaries across all 36 domain tables.
2. **Department Roster & Jurisdictions:** The 5 finalized Visakhapatnam department codes, headquarters coordinates, and approximate city boundary remain database-configurable via `departments.is_active` and `intelligence_policies`.
3. **Authenticated vs. Restricted Guest Reporting:** `civilian_reports.reporter_profile_id` remains nullable (`ON DELETE SET NULL`) to accommodate restricted guest submissions (`is_guest_submission`, `guest_session_id`) alongside authenticated civilian reports, without requiring map permissions.
4. **Incident Claim Release/Transfer Policy:** Multiple historical `incident_claims` rows per incident are preserved when released/transferred; atomic claiming (`uq_active_incident_claim`) preserves single active lead ownership regardless of A01/A02 supporting notifications.
5. **Strict Unknown Factor Preservation & Human Review Guard:** `urgency_assessment_records` explicitly lists omitted `0–5` criteria in `unknown_factors` with `is_complete = FALSE` and never coerces unknown inputs to `0`; `allocation_human_reviews` guarantees `creates_rescue_mission = FALSE` at the database schema level.
6. **External Push & AI Credentials:** `notifications.push_delivery_status` records `'in_app_realtime_only'` when external push credentials are absent; AI classification records `is_mock_provider = TRUE` unless `GEMINI_API_KEY` is configured; route timing explicitly distinguishes `osrm_live` vs `fallback_haversine_estimate`.
