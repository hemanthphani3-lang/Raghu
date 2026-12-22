# PRAVAH — Subphase 1.1 Amendment Report

**Project:** PRAVAH — Priority-based Resource Allocation through Visual Analysis of Hazards  
**Scope:** Minimal, backward-compatible Subphase 1.1 amendment aligning departments, architecture, report/SOS contracts, multimodal LLM classification storage, and alerting flows without implementing Subphase 1.2+ operational logic.

---

## 1. Changes Identified

Inspection of the completed Subphase 1.1 codebase and migrations surfaced five targeted adjustment areas:

1. **Department Roster Alignment (8 -> 5 Finalized Departments):**
   - Previously configured 8 Visakhapatnam agencies including `municipal_gvmc` (GVMC), `ndr_sdrf` (Disaster Management), `revenue_civil`, and `coastal_industrial`.
   - Finalized scope keeps **Police Department**, **Fire and Emergency Services**, **Medical and Health Services**, and **APEPDCL**, and introduces **Transport Department** (`transport`), while removing Disaster Management, GVMC, and Factories / Industrial Safety from active scope.
   - `DepartmentService` previously served only the static list; it needed database-backed querying when configured so department availability is configurable through `departments.is_active` without hardcoded counts.
2. **DepartmentCategory Enum Update:**
   - Added `transport` to `DepartmentCategory` while keeping legacy enum values intact so historical references and enum DDL never break.
3. **Civilian Report & Incident Location Contracts:**
   - `civilian_reports.raw_description` was `NOT NULL` / required (`min_length=5`), blocking **One-Tap SOS** and photo-only submissions.
   - Added `is_sos`, optional `photo_url`, optional `incident_category` compatibility, and explicit `location_captured_at` (location timestamp), plus `incidents.initial_location` and authorized location-correction audit columns.
4. **Multimodal LLM Classification Storage:**
   - Extended `incident_classifications` schema and Pydantic contracts with `primary_category`, `secondary_categories`, `supporting_evidence`, `recommended_departments`, `review_status`, `requires_human_review`, and `uncertainty_reason` (no LLM runtime logic added).
5. **Alerting & Coordination Documentation / Contracts:**
   - Added `alert_scope` (`targeted | broadcast | claim_notification | resource_request | system`) on `notifications` and `DepartmentAlertCreateRequest`, plus explicit schemas/examples for `SupportingDepartmentAssignmentRequest`/`Response`, `IncidentLocationCorrectionRequest`, and `ExternalResourceRequestCreate`/`Response`.

---

## 2. Files Modified & Created

### Modified Files
- `infrastructure/supabase/migrations/0001_extensions_and_types.sql`
- `infrastructure/supabase/migrations/0007_seed_reference_data.sql`
- `infrastructure/supabase/README.md`
- `backend/app/schemas/common.py`
- `backend/app/schemas/incident.py`
- `backend/app/schemas/coordination.py`
- `backend/app/schemas/__init__.py`
- `backend/app/models/incident.py`
- `backend/app/models/coordination.py`
- `backend/app/services/department_service.py`
- `backend/app/api/v1/departments.py`
- `backend/tests/test_departments.py`
- `backend/tests/test_validation_and_errors.py`
- `backend/tests/test_supabase_integration.py`
- `frontend/civilian-app/README.md`
- `frontend/rescue-app/README.md`
- `frontend/departmental-portal/README.md`
- `frontend/shared/contracts/pravah-contracts.ts`
- `README.md`
- `docs/architecture.md`
- `docs/database-schema.md`
- `docs/api-contracts.md`
- `docs/subphase-1.1-report.md`

### New Files Added
- `infrastructure/supabase/migrations/0008_amendment_schema_and_enums.sql`
- `infrastructure/supabase/migrations/0009_amendment_departments_and_deactivation.sql`
- `docs/subphase-1.1-amendment-report.md`

---

## 3. Configuration Changes

- Active department configuration in `backend/app/services/department_service.py` and `0007` / `0009` migrations:
  - `11111111-1111-4111-8111-000000000001` — `police` — **Police Department** (`law_enforcement`) — *UUID retained*
  - `11111111-1111-4111-8111-000000000002` — `fire_rescue` — **Fire and Emergency Services** (`fire_rescue`) — *UUID retained*
  - `11111111-1111-4111-8111-000000000003` — `medical_health` — **Medical and Health Services** (`medical_health`) — *UUID retained*
  - `11111111-1111-4111-8111-000000000009` — `transport` — **Transport Department** (`transport`) — *new deterministic UUID; no renumbering of existing IDs*
  - `11111111-1111-4111-8111-000000000006` — `power_epdcl` — **APEPDCL** (`power_utility`) — *UUID retained*
- `DepartmentService` queries PostgreSQL `departments` dynamically when `DATABASE_URL` is configured (filtering `is_active` only when `active_only=True`) and accepts an injectable catalog/session factory, avoiding any hardcoded count constraint.
- `backend/.env` retains existing Supabase URL and client keys without adding Subphase 1.2 database/service-role integration.

---

## 4. Schema & Migration Amendments

- **`0008_amendment_schema_and_enums.sql`:**
  - `ALTER TYPE public.department_category ADD VALUE IF NOT EXISTS 'transport'`.
  - Idempotent creation of `classification_review_status` and `alert_scope` enums.
  - `civilian_reports`: dropped `NOT NULL` and non-empty check on `raw_description`; added `photo_url`, `location_captured_at`, `is_sos`, and `chk_civilian_reports_payload_present` (allowing One-Tap SOS with coordinates only).
  - `incidents`: added `initial_location`, `location_corrected_by_profile_id`, `location_corrected_at`, `location_correction_reason`.
  - `incident_classifications`: added `primary_category`, `secondary_categories`, `supporting_evidence`, `recommended_departments`, `review_status`, `requires_human_review`, `uncertainty_reason`.
  - `notifications`: added `alert_scope`.
- **`0009_amendment_departments_and_deactivation.sql`:**
  - Separate transaction after `0008` so PostgreSQL safely commits `'transport'` before referencing it.
  - Non-destructively sets `is_active = FALSE` on `municipal_gvmc`, `ndr_sdrf`, `revenue_civil`, and `coastal_industrial` while preserving all historical rows and FKs.
  - Upserts the five finalized active departments with their retained UUIDs.

---

## 5. Documentation Updates

- Updated `README.md`, `docs/architecture.md`, `docs/database-schema.md`, `docs/api-contracts.md`, `docs/subphase-1.1-report.md`, `infrastructure/supabase/README.md`, and `frontend/*/README.md`:
  - Standardized project naming (`PRAVAH` — *Priority-based Resource Allocation through Visual Analysis of Hazards*).
  - Updated workspace architecture to **five** independent departmental web workspaces sharing one reusable frontend codebase, plus **one** universal rescue mobile app linked via `rescue_personnel`.
  - Removed outdated references to eight departmental workspaces, excluded departments (`GVMC`, `Disaster Management`, `Factories / Industrial Safety`), and mandatory custom model training.
  - Documented One-Tap SOS, optional photo/text, GPS accuracy & timestamp, authorized location correction, multimodal LLM classification storage, targeted vs. broadcast alerts, claim notifications, interdepartmental messaging, assistance/resource requests, and external resource requests.

---

## 6. Actual Test Results & Verification

Executed `backend\.venv\Scripts\python.exe -m pytest -v backend/tests -c backend/pytest.ini` plus live Uvicorn HTTP probe after amendments:

- **Pytest Results:** **28 collected — 26 passed, 2 skipped, 0 failed**
  - Verified startup, OpenAPI schema, correlation IDs, CORS, settings validation, sanitized errors (404/405/422/409/500), `/health`, `/api/v1/health/database`, `/api/v1/departments` (5 active departments with retained IDs + configurable catalog counts), One-Tap SOS & photo-only/text-optional report contracts, multimodal LLM classification contracts, targeted/broadcast alert contracts, SQLAlchemy ORM metadata across all 29 tables, and live Supabase Auth/JWKS reachability (`test_live_supabase_auth_and_jwks_reachable`).
  - `test_live_postgresql_connectivity_and_postgis_extension` and `test_live_supabase_schema_seed_departments_present` remain cleanly **SKIPPED** pending `DATABASE_URL` configuration.

---

## 7. Remaining Issues

1. `DATABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` are still unset in `backend/.env`; live PostgreSQL/PostGIS migration execution (`0001`–`0009`) awaits those credentials.
2. `fastapi.testclient` emits `StarletteDeprecationWarning` regarding `httpx` vs `httpx2` during pytest execution.
3. Auth bearer verification (`503 SERVICE_UNAVAILABLE` stub) and operational CRUD/LLM/clustering/optimization endpoints remain intentionally deferred beyond Subphase 1.1.

---

## 8. Readiness for Subphase 1.2

Subphase 1.1 is cleanly amended, verified, and **ready for Subphase 1.2** once `DATABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` are supplied to apply migrations `0001`–`0009` and enable Supabase Auth + PostgreSQL connectivity.
