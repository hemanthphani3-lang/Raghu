# PRAVAH Database Schema Design

All migrations reside in `infrastructure/supabase/migrations/` and target PostgreSQL 15+ with `pgcrypto` and `postgis`.

## 1. Design Principles

- **UUID Primary Keys:** Every table uses `UUID PRIMARY KEY DEFAULT gen_random_uuid()`.
- **UTC Timestamps:** All timestamps use `TIMESTAMPTZ` defaulted to `TIMEZONE('UTC', NOW())`, with `trg_*_updated_at` triggers keeping `updated_at` synchronized.
- **PostGIS Spatial Columns:** Point and polygon geometries use `GEOGRAPHY(Point, 4326)`, `GEOGRAPHY(Polygon, 4326)`, and `GEOGRAPHY(MultiPolygon, 4326)` with GIST indexes for meter-accurate spatial queries across Visakhapatnam.
- **Raw Report vs. Unique Incident Separation:** `civilian_reports` captures immutable citizen submissions; `incidents` tracks deduplicated hazard events.
- **Consolidation Provenance:** `incident_report_associations` stores `merged_from_incident_id`, `link_method`, `is_primary_report`, `is_active`, and `provenance_metadata` alongside a partial unique index (`uq_active_report_incident`) so re-clustering or incident merges never erase origin history.
- **Atomic Incident Claims:** `incident_claims` enforces `CREATE UNIQUE INDEX uq_active_incident_claim ON public.incident_claims (incident_id) WHERE claim_status = 'active';` so concurrent claim attempts across departments resolve atomically at the database transaction layer.
- **Transactional Resource Reservations:** `resource_availability_records` supports `soft_reserved`, `committed_reserved`, `deployed`, time bounds (`valid_from`, `valid_until`), `allocation_plan_id`, and idempotent `reservation_token`.
- **Versioned Allocation Plans (Before vs. After):** `allocation_plans` carries `(plan_group_id, plan_version)`, `parent_plan_id`, `baseline_metrics`, `projected_metrics`, and `comparison_summary`; `allocation_assignments` carries `change_type`, `previous_incident_id`, and `previous_quantity`.

## 2. Migration Inventory & Entity Catalog (29 Tables)

### `0001_extensions_and_types.sql`
- Installs `pgcrypto` and `postgis`, creates `public.set_updated_at()`, and defines 26 domain PostgreSQL `ENUM` types matching `backend/app/schemas/common.py`.

### `0002_identity_and_organization.sql`
| Table | Purpose | Key Constraints & Indexes |
| :--- | :--- | :--- |
| `roles` | System/workspace role definitions | `code UNIQUE`, `scope` enum |
| `departments` | Eight Visakhapatnam emergency agencies | `code UNIQUE`, GIST on `headquarters_location` and `jurisdiction_area` |
| `profiles` | User identity & optional department binding | FK `role_id`, nullable FK `department_id`, case-insensitive unique email |
| `rescue_teams` | Operational field units | `UNIQUE(department_id, team_code)`, `capacity > 0`, GIST locations |
| `rescue_personnel` | Individual responders linked to profiles/teams | `profile_id UNIQUE`, `UNIQUE(department_id, badge_number)` |

### `0003_incident_intelligence.sql`
| Table | Purpose | Key Constraints & Indexes |
| :--- | :--- | :--- |
| `civilian_reports` | Individual citizen hazard submissions | `client_submission_id UNIQUE`, GIST on `location`, non-empty description |
| `incidents` | Consolidated real-world emergency events | `incident_code UNIQUE`, optimistic `version`, GIST `centroid_location` & `affected_area` |
| `incident_report_associations` | Provenance links between reports & incidents | Partial unique active link per report, `merged_from_incident_id` self-exclusion check |
| `incident_classifications` | Text/image/multimodal/manual hazard labels | Requires `incident_id` or `civilian_report_id`, confidence `[0, 1]` |
| `incident_claims` | Lead department incident ownership | Partial unique `uq_active_incident_claim` for atomic claiming |
| `supporting_department_assignments` | Multi-agency supporting assignments | Partial unique active assignment per `(incident_id, department_id, support_role)` |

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
| `communication_channels` | War-room, interdepartmental, or mission channels | `channel_code UNIQUE` |
| `channel_memberships` | Channel participant roster & read state | `UNIQUE(channel_id, profile_id)` |
| `messages` | Threaded coordination messages | Non-empty `body`, `reply_to_message_id` self-FK |
| `notifications` | User or department targeted alerts | Must specify `recipient_profile_id` or `recipient_department_id` |
| `audit_records` | Append-only governance & state-diff log | Indexed by `(entity_type, entity_id)`, actor, department, `occurred_at` |

### `0007_seed_reference_data.sql`
- Seeds 6 baseline roles, 8 Visakhapatnam departments (deterministic UUIDs matching `DepartmentService`), and 1 inactive draft `urgency_configurations` schema placeholder.

## 3. Unresolved Schema Assumptions (To Confirm in Subphase 1.2)

1. **`auth.users` Foreign Key Binding:** `profiles.id` intentionally omits a direct `REFERENCES auth.users(id)` FK in Subphase 1.1 so migrations remain valid on plain PostgreSQL/PostGIS instances prior to Supabase linkage. In Subphase 1.2, add the FK and `auth.users` signup sync trigger plus Row Level Security (RLS) policies.
2. **Department Roster & Jurisdictions:** The 8 Visakhapatnam department codes, headquarters coordinates, and `jurisdiction_area` polygons (`NULL` in seed data) are baseline assumptions pending municipal/district stakeholder confirmation.
3. **Anonymous Civilian Reporting:** `civilian_reports.reporter_profile_id` is currently nullable (`ON DELETE SET NULL`) to tolerate anonymized or relayed offline reports; decide in Subphase 1.2 whether authenticated-only reporting (`NOT NULL`) is mandatory.
4. **Incident Claim Release/Transfer Policy:** Multiple historical `incident_claims` rows per incident are preserved when released/transferred (`claim_status` transitions); escalation rules for administrative force-transfer are deferred to Subphase 1.2.
5. **High-Volume Telemetry Partitioning:** `location_updates` and `audit_records` are single tables in Subphase 1.1; evaluate PostgreSQL time-range partitioning once Visakhapatnam field telemetry volumes grow.
6. **Capability Taxonomy Standardization:** `capability_code` fields (`TEXT`) are open strings until a standardized Visakhapatnam equipment/capability dictionary table is ratified.
