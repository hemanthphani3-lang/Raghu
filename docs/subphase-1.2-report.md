# PRAVAH — Subphase 1.2 Completion Report

**Project:** PRAVAH (*Priority-based Resource Allocation through Visual Analysis of Hazards* — Visakhapatnam)  
**Scope:** Centralized Infrastructure, Supabase PostgreSQL + PostGIS Connectivity, Authentication, Authorization & RLS, Protected Storage, Supabase Realtime, Simulated Operational Datasets, and Live Verification  
**Status:** Subphase 1.2 Complete (stopped prior to Subphase 1.3 as instructed)

---

## 1. Supabase Connection Status

- **Status:** **Connected & Verified** to the authorized Supabase development project (`jbuwzxjdumptuiibeihz`).
- **API Endpoint:** `https://jbuwzxjdumptuiibeihz.supabase.co` (Auth JWKS, PostgREST, Storage, and Realtime WebSockets verified over TLS).
- **PostgreSQL Connection:** Connected via Supabase's **IPv4 Session Pooler** (`aws-1-eu-west-1.pooler.supabase.com:5432`, `sslmode=require`, `PostgreSQL 17.12`).
  - *Connectivity Note:* Direct `db.jbuwzxjdumptuiibeihz.supabase.co` resolves exclusively to IPv6 (`AAAA`), which is unreachable on IPv4-only local Windows networks; the Session Pooler provides stable IPv4 connectivity without altering database semantics or prepared-statement compatibility.

---

## 2. Environment Variables Required

Configured in gitignored [`backend/.env`](file:///y:/Raghu/backend/.env) and documented with placeholders only in [`backend/.env.example`](file:///y:/Raghu/backend/.env.example):

- **Core Runtime:** `APP_NAME`, `APP_VERSION`, `APP_ENV` (aliases `ENVIRONMENT`), `DEBUG`, `API_V1_PREFIX`, `LOG_LEVEL`, `LOG_FORMAT`
- **CORS:** `CORS_ALLOWED_ORIGINS`, `CORS_ALLOW_CREDENTIALS`, `CORS_ALLOW_METHODS`, `CORS_ALLOW_HEADERS`
- **Supabase & PostgreSQL:** `DATABASE_URL` (`postgresql+psycopg://...`), `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_ANON_KEY`, `SUPABASE_SECRET_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`
- **Protected Storage & Pooling:** `SUPABASE_STORAGE_INCIDENT_BUCKET` (`pravah-incident-media`), `SUPABASE_STORAGE_DOCUMENT_BUCKET` (`pravah-incident-documents`), `STORAGE_MAX_FILE_SIZE_BYTES` (`10485760`), `STORAGE_SIGNED_URL_TTL_SECONDS` (`300`), `STORAGE_ALLOWED_IMAGE_MIME_TYPES`, `STORAGE_ALLOWED_DOCUMENT_MIME_TYPES`, `DB_POOL_SIZE`, `DB_MAX_OVERFLOW`, `DB_CONNECT_TIMEOUT_SECONDS`

All credential fields in [`Settings`](file:///y:/Raghu/backend/app/core/config.py#L20-L219) use Pydantic `SecretStr` and are never emitted in logs, health payloads, or committed files.

---

## 3. Database Migrations Applied

Single authoritative migration workflow in [`infrastructure/supabase/migrations/`](file:///y:/Raghu/infrastructure/supabase/migrations) driven by [`apply_migrations.py`](file:///y:/Raghu/infrastructure/supabase/apply_migrations.py) (tracked in `public._pravah_schema_migrations`):

| Migration | Scope | Status |
| :--- | :--- | :--- |
| `0001_extensions_and_types.sql` | `pgcrypto`, `postgis`, `set_updated_at()`, domain enums | Applied (baselined & verified) |
| `0002_identity_and_organization.sql` | Roles, departments, profiles, rescue teams, rescue personnel | Applied |
| `0003_incident_intelligence.sql` | Reports, incidents, provenance associations, classifications, claims, support assignments | Applied |
| `0004_resource_management.sql` | Resources, capabilities, demand requirements, availability ledger, internal/external requests | Applied |
| `0005_optimization_and_deployment.sql` | Urgency configs/assessments, allocation plans/assignments, missions, updates, location telemetry | Applied |
| `0006_coordination_and_monitoring.sql` | Communication channels, memberships, messages, notifications, audit records | Applied |
| `0007_seed_reference_data.sql` | Initial roles, Visakhapatnam department seeds, draft urgency config | Applied |
| `0008_amendment_schema_and_enums.sql` | `'transport'` enum, One-Tap SOS / photo / location timestamps, LLM fields, `alert_scope` | Applied |
| `0009_amendment_departments_and_deactivation.sql` | Upserts 5 finalized departments; deactivates 4 legacy departments (`is_active = FALSE`) | Applied |
| `0010_supabase_auth_profiles_and_rls.sql` | Adds 3 operational roles (9 total), signup trigger, self-escalation guard, RLS on all 29 tables | Applied |
| `0011_storage_and_realtime_setup.sql` | Private Storage buckets + `storage.objects` policies; `supabase_realtime` publication (12 tables) | Applied |
| `0012_seed_simulated_operational_data.sql` | Adds `is_simulated` flags; idempotently seeds teams, resources, capabilities, incidents, demands | Applied |
| `0013_fix_rls_recursion_and_realtime.sql` | Non-recursive `SECURITY DEFINER` RLS helpers, least-privilege role grants, `REPLICA IDENTITY FULL` | Applied |
| `0014_fix_profile_guard_trigger.sql` | Switches `guard_profile_privileged_fields()` to `SECURITY INVOKER` blocking client self-escalation | Applied |

---

## 4. Table & Relationship Summary

All **29 domain tables** (plus `public._pravah_schema_migrations` and PostGIS `public.spatial_ref_sys`) are deployed and verified across five normalized domains:

1. **Identity & Organization:** `roles` (9 seeded roles across 5 scopes), `departments` (5 active + 4 inactive), `profiles` (linked to `roles` and optional `departments`), `rescue_teams` (`UNIQUE(department_id, team_code)`), `rescue_personnel` (`profile_id UNIQUE`, links personnel to `departments` & `rescue_teams`).
2. **Incident Intelligence:** `civilian_reports` (nullable `reporter_profile_id` for future restricted guest reports), `incidents` (`initial_location` + `centroid_location` + `affected_area`), `incident_report_associations` (provenance & partial unique active report link), `incident_classifications` (structured multimodal LLM fields), `incident_claims` (atomic active claim partial unique index), `supporting_department_assignments`.
3. **Resource Management:** `resources`, `resource_capabilities`, `incident_resource_requirements`, `resource_availability_records` (ledger with deferred FK to `allocation_plans`), `resource_requests`, `external_resource_requests`.
4. **Optimization & Deployment:** `urgency_configurations`, `urgency_assessment_records`, `allocation_plans` (`plan_group_id`, `plan_version`, `parent_plan_id`), `allocation_assignments`, `rescue_missions`, `mission_updates`, `location_updates`.
5. **Coordination & Monitoring:** `communication_channels`, `channel_memberships`, `messages`, `notifications` (`alert_scope`), `audit_records`.

---

## 5. PostGIS Verification

- **Verified Extension:** `PostGIS 3.3 USE_GEOS=1 USE_PROJ=1 USE_STATS=1`.
- **Geographic Types & Spatial Indexes:** Point/Polygon columns use `GEOGRAPHY(Point, 4326)` / `GEOGRAPHY(Polygon, 4326)` / `GEOGRAPHY(MultiPolygon, 4326)` backed by GIST indexes on `departments`, `rescue_teams`, `civilian_reports`, `incidents`, `resources`, `rescue_missions`, and `location_updates`.
- **Live Query Check:** `ST_Distance(departments.headquarters_location, incidents.centroid_location)` computed meter-accurate Visakhapatnam distances between Fire headquarters and simulated incident `SIM-VSP-2026-001` (`1000.0 < distance_m < 20000.0`).

---

## 6. Authentication Implementation

Implemented in [`app/auth/`](file:///y:/Raghu/backend/app/auth) and [`app/api/v1/auth.py`](file:///y:/Raghu/backend/app/api/v1/auth.py):

- **JWT Signature Validation ([`verify_supabase_jwt`](file:///y:/Raghu/backend/app/auth/jwt.py#L32-L96)):** Verifies Supabase Auth Bearer tokens via project JWKS (`ES256`, `RS256`, `EdDSA`) with `HS256` fallback via `SUPABASE_JWT_SECRET`; rejects `alg=none`, missing subjects, invalid issuers/audiences, and expired tokens with HTTP `401`.
- **Backend-Authoritative Identity & RBAC ([`load_principal_from_db`](file:///y:/Raghu/backend/app/auth/dependencies.py#L47-L120)):** Resolves user `role`, `department_id`, `department_name`, `assigned_rescue_team`, `account_status`, and server-defined [`ROLE_CAPABILITIES`](file:///y:/Raghu/backend/app/auth/types.py#L12-L120) strictly from PostgreSQL — never trusting client-submitted roles or metadata.
- **Signup Sync & Self-Escalation Defense:** `handle_new_auth_user` (`on_auth_user_created`) automatically assigns new Auth signups to `'civilian'`; `guard_profile_privileged_fields` (`SECURITY INVOKER`, migration `0014`) raises `42501` if non-admins alter `role_id`, `department_id`, or `is_active`; [`ProfileUpdateRequest`](file:///y:/Raghu/backend/app/schemas/auth.py#L43-L56) sets `extra="forbid"`.
- **Restricted Guest Mechanism ([`guest.py`](file:///y:/Raghu/backend/app/auth/guest.py)):** `POST /api/v1/auth/guest-session` issues short-lived `scope="guest"` tokens scoped solely to `report:submit_restricted` for future Subphase 1.3+ anonymous reporting and explicitly rejected by `/api/v1/auth/me` and protected endpoints.

---

## 7. Authorization & RLS Policies

Enforced across **all 29 domain tables** in migrations `0010`, `0013`, and `0014`, mirrored in FastAPI dependencies:

- **Role Matrix (9 Roles):**
  - **Civilians (`civilian`):** View/insert own `civilian_reports`; update non-privileged own `profiles` fields; denied access to other citizens' reports, `resources`, `rescue_missions`, and departmental channels.
  - **Department Personnel (`department_officer`, `department_dispatcher`, `department_operator`, `department_admin`):** Access relevant/unclaimed/shared incidents, claim own-department incidents, mutate only own-department `resources` and `rescue_missions`, participate in authorized channels.
  - **Rescue Personnel (`rescue_personnel`):** Read own profile, team details, and assigned `rescue_missions`, and post `mission_updates` for assigned missions; denied creating missions or accessing unrelated departments/teams.
  - **Developers / Analysts (`developer_analyst`, `developer_monitor`):** Read permitted operational telemetry, audit records, and aggregate/incident tables; denied raw citizen PII (`profiles` restricted to own row, `civilian_reports` restricted) and allocation/deployment mutations.
  - **System Admin (`system_admin`):** Explicit privileged access.
- **SQL Grants & Backend Parity:** `anon` has all DML privileges revoked across all 29 domain tables and `_pravah_schema_migrations` (`0013`); `authenticated` receives `SELECT` + strictly RLS-matched write grants; `service_role` receives CRUD; FastAPI endpoints enforce matching dependencies (`require_authenticated_principal`, `require_roles`, `require_scopes`, `require_department_member`, `require_capability`, `StorageService.authorize_object_access`) so backend connections never expose unauthorized data.

---

## 8. Storage Configuration

Configured via migration `0011` and [`StorageService`](file:///y:/Raghu/backend/app/services/storage_service.py):

- **Private Buckets:**
  - `pravah-incident-media` (`public = FALSE`, `10 MiB` max, `image/jpeg`, `image/png`, `image/webp`)
  - `pravah-incident-documents` (`public = FALSE`, `10 MiB` max, `application/pdf`, `text/plain`, `application/json`)
- **Security Controls:** Server-side binary header magic-byte validation prevents MIME spoofing; objects upload into caller-owned prefixes (`<profile_id>/<uuid>.<ext>`); `storage.objects` RLS + FastAPI RBAC allow signed URL generation (`300s` default TTL, `30..3600s` bounded) strictly to the uploader, active departmental scope, or `system_admin` (unrelated civilians and `developer_analyst` receive HTTP `403`).

---

## 9. Realtime Configuration

Configured via migrations `0011`, `0013`, and [`realtime_service.py`](file:///y:/Raghu/backend/app/services/realtime_service.py):

- **Published Tables (`supabase_realtime` with `REPLICA IDENTITY FULL`):** `incidents`, `incident_claims`, `supporting_department_assignments`, `notifications`, `messages`, `resources`, `resource_availability_records`, `resource_requests`, `rescue_missions`, `mission_updates`, `location_updates`, `allocation_plans`.
- **Architecture:** Official changes are validated by FastAPI and committed to PostgreSQL first; Supabase Realtime streams RLS-filtered `postgres_changes` events directly to JWT-authenticated clients without redundant Redis or custom WebSocket brokers.

---

## 10. Five Active Departments

Queried dynamically from PostgreSQL `departments.is_active = TRUE` by `GET /api/v1/departments` (no hardcoded count logic):

| UUID | Code | Name | Category | Status |
| :--- | :--- | :--- | :--- | :--- |
| `11111111-1111-4111-8111-000000000001` | `police` | Police Department | `law_enforcement` | Active |
| `11111111-1111-4111-8111-000000000002` | `fire_rescue` | Fire and Emergency Services | `fire_rescue` | Active |
| `11111111-1111-4111-8111-000000000003` | `medical_health` | Medical and Health Services | `medical_health` | Active |
| `11111111-1111-4111-8111-000000000009` | `transport` | Transport Department | `transport` | Active |
| `11111111-1111-4111-8111-000000000006` | `power_epdcl` | APEPDCL | `power_utility` | Active |

*(Deactivated legacy records retained with `is_active = FALSE` for FK preservation: `coastal_industrial`, `municipal_gvmc`, `ndr_sdrf`, `revenue_civil`.)*

---

## 11. Simulated Operational Data Summary (`is_simulated = TRUE`)

Idempotently seeded in `0012_seed_simulated_operational_data.sql` across Visakhapatnam (`SRID 4326`), clearly isolated with `is_simulated = TRUE`:

- **5 Simulated Rescue Teams:** `SIM-POL-TEAM-01` (Police), `SIM-FIRE-TEAM-01` (Fire), `SIM-MED-TEAM-01` (Medical), `SIM-TRN-TEAM-01` (Transport), `SIM-EPDCL-TEAM-01` (APEPDCL).
- **8 Simulated Resources & 8 Capabilities:**
  - `SIM-POL-PATROL-01` — Police Highway Interceptor SUV #1 (`police_response_vehicle`, qty `2`, `available`)
  - `SIM-FIRE-ENG-01` — Heavy Water Tender Fire Engine #1 (`fire_engine`, qty `2`, `available`)
  - `SIM-FIRE-RESCUE-TEAM-01` — Fire Urban Search & Extrication Team Unit (`fire_rescue_team`, qty `1`, `available`)
  - `SIM-MED-AMB-01` — Advanced Life Support (ALS) Ambulance #1 (`ambulance`, qty `3`, `available`)
  - `SIM-MED-TEAM-01` — Mobile Trauma Stabilization Medical Team (`medical_response_team`, qty `1`, `available`)
  - `SIM-TRN-BUS-01` — Evacuation Shuttle Bus Fleet (`transport_vehicle`, qty `4`, `available`)
  - `SIM-TRN-REC-01` — Heavy Wrecker & Road Recovery Vehicle (`recovery_vehicle`, qty `2`, `available`)
  - `SIM-EPDCL-CREW-01` — APEPDCL 33kV Emergency Line Maintenance Crew (`electrical_maintenance_team`, qty `2`, `available`)
- **2 Simulated Incidents & 4 PS-5 Resource Demands:** `SIM-VSP-2026-001` (Simulated Commercial Warehouse Fire — Autonagar, `high`, `awaiting_claim`) and `SIM-VSP-2026-002` (Simulated Downed 33kV Feeder & Road Collision — NAD Junction, `critical`, `awaiting_claim`) with 4 linked `incident_resource_requirements` lines (`is_simulated = TRUE`).

---

## 12. Implemented API Endpoints

- `GET /health` — Application liveness and configuration flag (`database_configured: true`)
- `GET /api/v1/health/database` — Live PostgreSQL probe (`status: "healthy"`, `reachable: true`; masked diagnostics on failure)
- `GET /api/v1/departments` — Database-driven active department list (`source: "database"`, `5` active Visakhapatnam departments)
- `GET /api/v1/auth/me` — Authoritative authenticated user profile, role, department, rescue team, status, and capabilities
- `PATCH /api/v1/auth/me` — Restricted non-privileged self-profile update (`full_name`, `phone`, `avatar_url`, `preferred_language`)
- `POST /api/v1/auth/guest-session` — Issues restricted guest token (`scope="guest"`) for future civilian hazard reporting
- `POST /api/v1/storage/objects` — Validated upload to private Supabase Storage (`incident_media` / `incident_documents`)
- `GET /api/v1/storage/objects/{bucket}/{object_path}/signed-url` — RBAC-authorized short-lived signed URL generation

*(ML/LLM classification, ST-DBSCAN, MCDA, CP-SAT, OSRM, messaging, and live deployment workflows remain intentionally unimplemented per Subphase 1.2 scope.)*

---

## 13. Files Created or Modified (Subphase 1.2)

### Created Files
- `backend/app/api/v1/auth.py`
- `backend/app/api/v1/storage.py`
- `backend/app/auth/guest.py`
- `backend/app/auth/jwt.py`
- `backend/app/schemas/storage.py`
- `backend/app/services/auth_service.py`
- `backend/app/services/realtime_service.py`
- `backend/app/services/storage_service.py`
- `backend/app/services/supabase_client.py`
- `backend/tests/test_realtime_unit.py`
- `backend/tests/test_storage_unit.py`
- `infrastructure/supabase/migrations/0010_supabase_auth_profiles_and_rls.sql`
- `infrastructure/supabase/migrations/0011_storage_and_realtime_setup.sql`
- `infrastructure/supabase/migrations/0012_seed_simulated_operational_data.sql`
- `infrastructure/supabase/migrations/0013_fix_rls_recursion_and_realtime.sql`
- `infrastructure/supabase/migrations/0014_fix_profile_guard_trigger.sql`
- `docs/subphase-1.2-report.md`
- `backend/.env` *(local gitignored runtime configuration with live project settings; excluded from Git)*

### Modified Files
- `README.md`
- `backend/.env.example`
- `backend/requirements.txt`
- `backend/app/api/deps.py`
- `backend/app/api/v1/router.py`
- `backend/app/auth/__init__.py`
- `backend/app/auth/dependencies.py`
- `backend/app/auth/types.py`
- `backend/app/core/config.py`
- `backend/app/models/identity.py`
- `backend/app/models/incident.py`
- `backend/app/models/resource.py`
- `backend/app/schemas/__init__.py`
- `backend/app/schemas/auth.py`
- `backend/app/services/__init__.py`
- `backend/app/services/department_service.py`
- `backend/tests/test_app_startup.py`
- `backend/tests/test_auth_and_db_deps.py`
- `backend/tests/test_config.py`
- `backend/tests/test_supabase_integration.py`
- `frontend/shared/contracts/pravah-contracts.ts`
- `infrastructure/supabase/README.md`
- `infrastructure/supabase/apply_migrations.py`
- `docs/architecture.md`
- `docs/database-schema.md`
- `docs/api-contracts.md`

*(Uncommitted Subphase 1.1 Amendment edits from prior work also remain in the working tree alongside Subphase 1.2 changes.)*

---

## 14. Actual Test Results

1. **Migration Execution (`apply_migrations.py`):** Migrations `0001` through `0014` applied and verified cleanly against live Supabase PostgreSQL 17.12 (`0` errors).
2. **Full Pytest Suite (`.\.venv\Scripts\python.exe -m pytest -v` in `y:\Raghu\backend`):**
   - **Result:** **37 collected — 37 passed, 0 failed, 0 skipped** (`121.20s`, `1` non-blocking `StarletteDeprecationWarning` regarding `httpx` vs `httpx2`).
   - **Covered Unit Suites (30 tests):** Startup/OpenAPI/CORS/request IDs (`3`), auth dependencies/guest token isolation/unconfigured DB (`3`), config validation & `SecretStr` masking (`7`), 5-department catalog & dynamic DB-count configurability (`3`), health & secret masking (`3`), Realtime channel auth helpers (`1`), Storage magic-byte & RBAC unit checks (`2`), and Subphase 1.1/1.1-Amendment contract regression & ORM metadata across 29 tables (`8`).
   - **Covered Live Supabase Integration Tests (7 tests):**
     - `test_live_supabase_auth_and_jwks_reachable`: Live `/auth/v1/settings` and `.well-known/jwks.json` verified.
     - `test_live_postgresql_migrations_postgis_spatial_and_fk_integrity`: Live DB health, `0001`–`0014` applied, PostGIS `3.3` `ST_Distance` query, and FK `IntegrityError` enforcement verified.
     - `test_live_five_active_departments_and_simulated_inventory_seeded_idempotently`: Exact 5 active / 4 inactive departments, 5 simulated teams, 8 simulated resources, 2 simulated incidents, conflict-safe idempotency, and live `/health`, `/api/v1/health/database`, `/api/v1/departments` verified.
     - `test_live_authentication_auth_me_rescue_team_and_token_rejection`: `GET /api/v1/auth/me` for civilian and Fire rescue personnel (`SIM-FIRE-TEAM-01`), rejection (`401`) of missing, invalid, `alg=none`, and guest tokens.
     - `test_live_authorization_and_supabase_rls_isolation`: `anon` client blocked (`401`), civilian cross-report isolation (`civ_b` sees 0 rows), own-profile `PATCH` allowed vs `role_id` escalation rejected (`422` API & `42501` trigger via direct Supabase client), cross-department resource modification blocked (`0` rows), assigned rescue team mission read allowed vs outsider/creation blocked, and `developer_analyst` PII isolation & plan insert blocked.
     - `test_live_private_storage_upload_authorized_retrieval_and_isolation`: Spoofed PNG rejected (`422`), valid PNG upload (`201`, `is_private=True`), direct public URL blocked, owner and department officer signed URL download verified (exact bytes), unrelated civilian and analyst blocked (`403`).
     - `test_live_supabase_realtime_authorized_event_and_isolation`: Subscribed two live async Supabase Realtime clients (`user_a` & `user_b`) on `notifications` filter `recipient_profile_id=eq.<user_a>`; persisted notification delivered exclusively to `user_a` (`>= 1` event) with zero events received by unauthorized `user_b` (`0`).
3. **Live Uvicorn HTTP Verification (`uvicorn app.main:app --host 127.0.0.1 --port 8019`):**
   - `GET /health` -> `200` (`database_configured: True`)
   - `GET /api/v1/health/database` -> `200` (`status: "healthy"`, `reachable: True`)
   - `GET /api/v1/departments` -> `200` (`source: "database"`, `total: 5`)
   - `GET /api/v1/auth/me` (unauthenticated) -> `401` (`UNAUTHORIZED`)
   - `POST /api/v1/auth/guest-session` -> `200` (`scope: "guest"`, `["report:submit_restricted"]`)

---

## 15. Blocked or Pending Tasks

- **Blocked Tasks:** None. All Subphase 1.2 infrastructure, database, auth, RLS, storage, realtime, and integration tests ran live and passed cleanly.
- **Intentionally Deferred to Subphase 1.3+:** Complete web/mobile UIs, civilian incident submission endpoints, multimodal LLM interpretation, adaptive ST-DBSCAN clustering, MCDA urgency scoring, CP-SAT resource optimization, OSRM routing, operational messaging workflows, and live rescue deployment.
- **Secure Test Account Creation Procedure:** Test user credentials are never committed. Developers testing locally should either create users in the Supabase Dashboard (`Authentication -> Users`) or via an external admin script reading `SUPABASE_URL` / `SUPABASE_SECRET_KEY` from `backend/.env`, then set their authoritative `role_id` / `department_id` in `public.profiles` (and `public.rescue_personnel` for field responders).

---

## 16. Instructions for Frontend Developers

1. **Credentials & Environment Safety:** Configure frontends using **only** `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` / `SUPABASE_ANON_KEY`, plus `API_BASE_URL` pointing to FastAPI. Never bundle `SUPABASE_SECRET_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, or `DATABASE_URL` in browser or mobile binaries.
2. **Auth Bootstrap Flow:** Sign in using Supabase Auth SDK, include `Authorization: Bearer <access_token>` on FastAPI requests, and immediately fetch `GET /api/v1/auth/me` (typed by [`AuthContextResponse`](file:///y:/Raghu/frontend/shared/contracts/pravah-contracts.ts#L241-L256)) to bind UI state strictly from `workspace_scope`, `department_id`, `department_name`, `assigned_rescue_team`, and `authorized_capabilities`.
3. **Unified Five-Department Web Portal (`departmental-portal`):** Load active departments dynamically from `GET /api/v1/departments` rather than hardcoding counts; render the workspace shell scoped to the user's `department_id`.
4. **Universal Rescue Mobile App (`rescue-app`):** Build one shared app for all departments; inspect `assigned_rescue_team` and `department_id` from `GET /api/v1/auth/me` at login.
5. **Civilian App (`civilian-app`) & Private Storage:** Use signed-in sessions or request a restricted guest token via `POST /api/v1/auth/guest-session` for future reporting; upload hazard media through `POST /api/v1/storage/objects` (`incident_media`) and request temporary playback/preview URLs via `GET /api/v1/storage/objects/{bucket}/{object_path}/signed-url` (never construct public bucket URLs).
6. **Realtime Subscriptions:** After calling `supabase.realtime.setAuth(accessToken)`, subscribe to filtered `postgres_changes` (`notifications`, `messages`, etc.) using PostgreSQL column filters (`recipient_department_id=eq.<id>`, `recipient_profile_id=eq.<id>`, `channel_id=eq.<id>`), treating FastAPI + PostgreSQL as the single source of truth.

---

## 17. Readiness Assessment for Subphase 1.3

**READY FOR SUBPHASE 1.3.** Centralized FastAPI-to-Supabase PostgreSQL/PostGIS connectivity, migrations `0001`–`0014`, authoritative JWT authentication and RBAC, least-privilege RLS policies across all 29 domain tables, private encrypted object storage, verified Realtime subscriptions, 5 database-driven active departments, and simulated Visakhapatnam operational datasets are all operational and verified by live tests.
