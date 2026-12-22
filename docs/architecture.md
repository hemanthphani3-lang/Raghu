# PRAVAH System Architecture

## 1. High-Level Platform Topology

**PRAVAH** (**Priority-based Resource Allocation through Visual Analysis of Hazards**) coordinates civilian hazard ingestion, multimodal LLM-assisted classification (without mandatory custom model training), multi-agency incident management, and constraint-based rescue resource dispatch across Visakhapatnam.

```text
+---------------------------+     +---------------------------+
|   Civilian Mobile App     |     | Universal Rescue Team App |
|  (frontend/civilian-app)  |     |  (frontend/rescue-app)    |
+-------------+-------------+     +-------------+-------------+
              |                                 |
              +----------------+----------------+
                               |
+------------------------------v------------------------------+
|              Centralized FastAPI Backend (backend/)         |
|  - /health, /api/v1/...                                     |
|  - Pydantic v2 contract validation & error envelope         |
|  - Structured JSON logging + X-Request-ID correlation       |
|  - Subphase 1.2: Supabase Auth JWT/JWKS, Storage, Realtime  |
|  - Subphase 1.3+: Multimodal LLM, ST-DBSCAN, MCDA, CP-SAT   |
+------------------------------+------------------------------+
                               |
          +--------------------+--------------------+
          |                                         |
+---------v---------+                     +---------v---------+
| Unified 5-Dept    |                     | Developer Monitor |
| Web Workspace     |                     | Portal            |
| (departmental-    |                     | (developer-       |
|  portal)          |                     |  portal)          |
+-------------------+                     +-------------------+
                               |
+------------------------------v------------------------------+
|        One Shared Supabase Infrastructure (Subphase 1.2)    |
|  PostgreSQL 17 + PostGIS | Auth (ES256/HS256) | Storage | RT|
+-------------------------------------------------------------+
```

## 2. Reusable Five-Department Workspace & Universal Rescue App Design

Instead of maintaining separate frontend codebases per department, `frontend/departmental-portal/` uses **one reusable frontend codebase** serving five independent departmental web workspaces:

- Authentication binds each operator's profile to a backend-authoritative `department_id` and `role_code` (`department_officer`, `department_dispatcher`, `department_operator`, or `department_admin`).
- Departmental availability is loaded dynamically from PostgreSQL (`departments.is_active = TRUE`) rather than restricted by hardcoded department counts.
- API queries, targeted and fallback broadcast alerts, atomic incident claim workflows, resource inventories, interdepartmental resource/assistance requests, external resource requests, and war-room messaging channels scope dynamically to the signed-in department context and PostgreSQL RLS policies.

### Finalized Five Active Departments

| Retained UUID Suffix | Code | Department | Category |
| :--- | :--- | :--- | :--- |
| `...0001` | `police` | Police Department | `law_enforcement` |
| `...0002` | `fire_rescue` | Fire and Emergency Services | `fire_rescue` |
| `...0003` | `medical_health` | Medical and Health Services | `medical_health` |
| `...0009` | `transport` | Transport Department | `transport` |
| `...0006` | `power_epdcl` | APEPDCL | `power_utility` |

*(Removed from current implementation scope: Disaster Management, GVMC, and Factories / Industrial Safety; existing records are deactivated non-destructively in migration `0009`.)*

### Universal Rescue Team Mobile Application

- `frontend/rescue-app/` is **one universal mobile application** shared across all active departments (separate per-department rescue apps must not be created).
- Field responders authenticate via Supabase Auth and associate with their respective `department_id` and `team_id` through `rescue_personnel` and `rescue_teams` records.

## 3. Departmental Alerting & Coordination Flow (Contract-Level)

1. **Report Ingestion:** Civilian mobile clients submit either standard hazard reports (optional category, optional static photo, optional text description, GPS + accuracy + timestamp) or **One-Tap SOS** payloads. Reporter coordinates establish `incidents.initial_location` and support later authorized correction.
2. **Multimodal Classification (Future Subphase):** Structured classification records capture `primary_category`, `secondary_categories`, `supporting_evidence`, `recommended_departments`, and `review_status` / `requires_human_review` without custom model training.
3. **Targeted vs. Broadcast Alerts:** Identifiable incidents emit `targeted` notifications to concerned departments; if interpretation fails or remains uncertain, `broadcast` alerts notify all active authorized departments.
4. **Atomic Claiming & Post-Claim Notification:** One department claims lead responsibility atomically (`uq_active_incident_claim`), automatically triggering `claim_notification` alerts to other departments.
5. **Interdepartmental & External Escalation:** Departments coordinate via `communication_channels` / `messages`, request additional assistance (`supporting_department_assignments`) or equipment (`resource_requests`), and escalate to `external_resource_requests` when internal resources are insufficient.

## 4. Backend Layered Architecture (`backend/app/`)

| Layer | Directory / File | Responsibility |
| :--- | :--- | :--- |
| **Entry Point & Middleware** | `app/main.py` | App factory `create_application()`, lifespan logging, CORS middleware, `X-Request-ID` timing middleware, OpenAPI setup. |
| **Core Infrastructure** | `app/core/` | `config.py` (`Pydantic Settings`), `logging.py` (UTC JSON/text logging), `exceptions.py` (canonical `ErrorResponse` handlers). |
| **API Layer** | `app/api/v1/` | Versioned HTTP routers (`/api/v1/health/database`, `/api/v1/departments`, `/api/v1/auth/...`, `/api/v1/storage/...`, `/api/v1/reports/...`, `/api/v1/incidents/...`, `/api/v1/notifications/...`, `/api/v1/analytics/...`, `/api/v1/urgency/...`, `/api/v1/resources/...`, `/api/v1/allocations/...`) and DI dependencies (`app/api/deps.py`). |
| **Authentication & RBAC** | `app/auth/` | `jwt.py` (Supabase JWKS `ES256`/`RS256`/`EdDSA` & optional `HS256` validation), `dependencies.py` (DB-authoritative profile/team lookup, `require_roles`, `require_scopes`, `require_department_member`, `require_capability`), and `guest.py` (restricted guest reporting tokens). |
| **Service Layer** | `app/services/` | `HealthService`, `DepartmentService`, `AuthService`, `StorageService`, `GeospatialService` (Haversine/Shapely/GeoPandas/PostGIS), `llm_provider.py` (Gemini REST + labeled mock), `ClusteringService` (Adaptive ST-DBSCAN + Pillow dHash), `DepartmentalRoutingPolicyService` (A01/A02), `IncidentIntelligenceService` (Section 4.3 fast-path + background enrichment), `UrgencyAssessmentService` (MCDA WSM + simulator), `ResourceInventoryService`, `OSRMRoutingService`, `AllocationOptimizationService` (Google OR-Tools CP-SAT lexicographic optimizer + sandbox), `realtime_service.py`, `supabase_client.py`. |
| **Contract Schemas** | `app/schemas/` | Shared Pydantic v2 models (`common.py`, `incident.py`, `phase2.py`, `phase3.py`, `coordination.py`, `routing.py`, `map.py`, `storage.py`), UTC normalization, PostGIS `GeoPoint`, and domain `StrEnum` definitions. |
| **Database & ORM** | `app/db/`, `app/models/` | SQLAlchemy 2.0 engine/session lifecycle, `Geography` PostGIS type, and 36 domain tables/ORM models matching SQL migrations `0001`–`0020`. |

## 5. Subphase 1.2 Infrastructure: Auth, Authorization/RLS, Storage, & Realtime

- **Authentication (JWKS + Authoritative Profile Resolution):** FastAPI validates Supabase Auth Bearer tokens via project JWKS (`ES256`/`RS256`/`EdDSA`) or `SUPABASE_JWT_SECRET` (`HS256`), then loads the user's canonical role, `department_id`, `assigned_rescue_team`, `account_status`, and capabilities from PostgreSQL (`profiles`, `roles`, `departments`, `rescue_personnel`, `rescue_teams`). Untrusted client metadata never grants elevated roles (`handle_new_auth_user` defaults all new signups to `civilian`; `trg_profiles_guard_privileged_fields` (`SECURITY INVOKER`) and `ProfileUpdateRequest` with `extra="forbid"` block self-escalation).
- **Restricted Guest Reporting Mechanism:** `POST /api/v1/auth/guest-session` issues a short-lived (`scope="guest"`) token strictly for civilian hazard & SOS submission. Guest tokens are rejected by `/api/v1/auth/me` (`401`) and cannot access departmental, rescue, analytics, or private storage URLs.
- **Defense-in-Depth Authorization & RLS:** PostgreSQL Row Level Security (migrations `0010`, `0013`–`0017`) enforces least-privilege access across all 32 domain tables for `authenticated` clients while keeping `anon` revoked. FastAPI routes independently enforce role/scope/department/capability dependencies and `department_can_access_incident`.
- **Protected Supabase Storage:** `pravah-incident-media` and `pravah-incident-documents` are configured with `public = FALSE` (`10 MiB` size limit, strict MIME & binary header magic-byte validation). FastAPI stores objects under `<profile_id>/<uuid>.<ext>` or `guest-<guest_session_id>/<uuid>.<ext>` and issues short-lived signed URLs (`300s`) only to owners, authorized departmental personnel on that incident, or `system_admin`.
- **Authoritative State + Supabase Realtime:** Official state changes are validated by FastAPI and committed to PostgreSQL first. Fourteen operational tables are registered in `supabase_realtime` (`REPLICA IDENTITY FULL`), enabling live RLS-scoped updates alongside reconnect recovery via `GET /api/v1/notifications?since=...`.
- **Secret Protection & Error Sanitization:** Credentials (`database_url`, `supabase_*`, `gemini_api_key`) use `SecretStr`, never appear in logs or health responses, and unhandled/DB errors strip stack traces and credentials.

---

## 6. Consolidated Architectural Amendments (A01, A02, A03)

### Amendments A01 & A02 — Deterministic Departmental Routing Policy
Emergency routing is enforced deterministically in backend code ([`routing_policy.py`](file:///y:/Raghu/backend/app/services/routing_policy.py)) rather than relying on probabilistic LLM recall. It applies uniformly across server-side multimodal LLM API triage, manual routing, and interdepartmental assistance requests:

| Initial Triggered Departments | Final Notified Departments | Police Support Status & Rules |
| :--- | :--- | :--- |
| `fire_rescue` | `fire_rescue` + `police` | Auto-notified supporting (`A01_FIRE_POLICE_ALERT`) |
| `transport` | `transport` + `police` | Auto-notified supporting (`A02_TRANSPORT_POLICE_ALERT`) |
| `fire_rescue` + `transport` | `fire_rescue` + `transport` + `police` | Single deduplicated supporting Police alert (`A01_A02_COMBINED_POLICE_ALERT`) |
| `medical_health` | `medical_health` | Targeted primary routing |
| `power_epdcl` | `power_epdcl` | Targeted primary routing |
| `police` | `police` | Targeted primary routing |
| `medical_health` + `fire_rescue` | `medical_health` + `fire_rescue` + `police` | Auto-notified Police supporting (`A01_FIRE_POLICE_ALERT`) |
| `power_epdcl` + `transport` | `power_epdcl` + `transport` + `police` | Auto-notified Police supporting (`A02_TRANSPORT_POLICE_ALERT`) |
| Unidentified / uncertain incident | All 5 active departments | Broadcast fallback (`FALLBACK_BROADCAST_ALL`) |
| Unclassified One-Tap SOS | All 5 active departments | Broadcast fallback (`ONE_TAP_SOS_BROADCAST_ALL`) |

**Key Invariants:**
- **Single Incident Record:** All alerted departments reference the same `incident_id`.
- **Concurrency-Safe Deduplication:** `notifications.deduplication_key` (`uq_notifications_dedup_key`) guarantees repeated or concurrent triggers never emit duplicate alerts to the Police Department.
- **No Auto-Deployment & Claim Preservation:** Automatic Police notification sets `auto_deploy_triggered = FALSE` and preserves atomic lead-claim authority (`incident_claims`).
- **Auditability:** All automatic Police alerts write explicit provenance entries to `audit_records`, `notifications.notification_reason`, and `supporting_department_assignments`.

### Amendment A03 — GIS Architecture & Role-Based Map Boundaries
- **PostgreSQL + PostGIS Core:** Spatial coordinates (`SRID 4326`), GIST indexes, proximity queries, clustering, and boundary checks execute server-side in PostgreSQL/PostGIS and backend geospatial services.
- **Civilian Mobile App (`civilian-app`):** Acquires automatic GPS coordinates via `geolocator` (with last-known and unavailable fallback), camera/gallery photo attachment via `image_picker`, and persistent `sqflite` offline queueing independently of map permissions. Contains **zero** interactive maps, MapLibre packages, rescue unit locations, civilian crowd maps, or resource locations.
- **Departmental Web Portals (`departmental-portal`):** Authorized `map:view_departmental` context alongside live Phase 2 Incident Management Inbox, private photo viewing via signed URLs, atomic claiming, location/classification correction, and notification acknowledgement.
- **Universal Rescue App (`rescue-app`):** Single shared mobile app foundation across all 5 departments using `map:view_rescue` context for mission-scoped MapLibre layers (operational mission execution in Phase 4).
- **Developer Portal (`developer-portal`):** Read-only statistical and geospatial aggregate monitoring (`analytics:read_geospatial_aggregates`) with Recharts & non-PII tables. Excludes interactive GIS maps and raw citizen photos/coordinates/PII.

---

## 7. Phase 2 Pipeline: Incident Intelligence & Geospatial Processing

```text
Civilian App (GPS + Optional Photo/Text + One-Tap SOS + Sqflite Offline Queue)
  │  POST /api/v1/reports (JSON or multipart, idempotent via client_submission_id)
  ▼
Durable Ingestion (`public.civilian_reports`, status='received')
  │  Abuse rate limiting (SOS exempt), private Supabase Storage upload
  ▼
Geospatial Validation (`GeospatialService`)
  │  WGS84 check, Haversine (R=6371 km), Shapely/GeoPandas Visakhapatnam approximate boundary flag
  ▼
Multimodal LLM Classification (`llm_provider.py`, PII-stripped, prompt-injection wrapped)
  │  Section 6.4 fallback matrix: Category-only | Gemini REST | Labeled Mock | Outage Fallback
  ▼
Adaptive ST-DBSCAN Clustering (`ClusteringService` + `pg_advisory_xact_lock`)
  │  Spatial + Temporal + Category Compatibility + Text Jaccard + Pillow dHash (optional)
  │  Preserves provenance (`incident_report_associations`); supports Merge / Split / Reassociate
  ▼
Deterministic Departmental Routing (`DepartmentalRoutingPolicyService` — A01/A02/All-5)
  │  Deduplicated notifications + `incident_department_states` + `incident_processing_events`
  ▼
Departmental Verification, Claiming (`409` on race), & Phase 3 Handoff Contract (`/phase3-contract`)
```

---

## 8. Phase 3 Engines: Urgency Assessment, OSRM Routing & CP-SAT Optimization

```text
Engine 1: Incident Intelligence (Phase 2 + Prioritized Fast-Path Delivery)
  │  Manual hazard + GPS / One-Tap SOS persisted -> provisional alert + template demand seeded immediately;
  │  optional image/text LLM enrichment executes asynchronously & refines classification/routing safely.
  ▼
Engine 2: MCDA Weighted Sum Urgency (UrgencyAssessmentService)
  │  U = 100 * (0.35S + 0.30L + 0.15P + 0.10E + 0.10W), S/L/P/E in 0..5, W = min(elapsed / ref, 1)
  │  Preserves unknown factors explicitly (never coerced to 0; verified mode requires complete 0..5 inputs)
  │  Developer weight simulator normalizes w_k = q_k / sum(q_j) cleanly in isolated sandbox
  ▼
Engine 3: Resource Optimization (OSRMRoutingService + AllocationOptimizationService)
  │  1) Road travel matrix t_ij (OSRM /table/v1/driving or labeled fallback_haversine_estimate >= 60s)
  │  2) OR-Tools CP-SAT strict 3-pass lexicographic solver:
  │       Pass 1 min Z1 (weighted unmet demand) -> lock Z1*
  │       Pass 2 min Z2 (driving duration seconds) -> lock Z2*
  │       Pass 3 min Z3 (churn vs previous plan)
  │     Indivisible availability, shared multi-cap non-double-counting, commitment protection, route feasibility
  │  3) Deterministic constraint explanations, honest unmet shortage suggestions, plan diffs & coalesced reopt
  │  4) Human Planning Review (`accepted_for_planning | rejected | revision_requested`) -> creates_rescue_mission = FALSE
```

- **Development Roadmap:**
  - **Phase 1 (Complete + Amended):** Monorepo topology, PostGIS schema (`0001`–`0016`), Supabase Auth/RLS/Storage/Realtime, A01/A02 deterministic routing policy, A03 role-based GIS boundaries, and four integrated frontend foundations.
  - **Phase 2 (Complete):** End-to-end civilian reporting + offline `sqflite` sync, durable backend ingestion, PII-minimized multimodal LLM triage (`GeminiMultimodalProvider` + labeled `MockMultimodalLLMProvider`), Geospatial boundary/Haversine/PostGIS engine, Adaptive ST-DBSCAN incremental clustering + merge/split, operational claiming & departmental inboxes, persistent/Realtime notifications, non-PII developer monitoring dashboards, and Phase 3 incident handoff contract (`0017`–`0018`).
  - **Phase 3 (Complete on `feat/phase-3-integration-optimization`):** Connected civilian-to-department prioritized pipeline, MCDA WSM Urgency Engine + weight simulator, resource inventory & provisional demand templates (`0019`–`0020`), OSRM road travel-cost matrix with labeled fallback, Google OR-Tools CP-SAT strict 3-pass lexicographic optimizer, dynamic coalesced reoptimization, human review gate (zero auto-dispatch), isolated developer scenario sandbox, and installable civilian & rescue Android APKs.
  - **Phase 4 (Next):** Full interactive MapLibre visualization in departmental workspaces & rescue app, live rescue mission dispatch execution, turn-by-turn navigation, background GPS tracking, interdepartmental chat, and complete resource loan workflows.
