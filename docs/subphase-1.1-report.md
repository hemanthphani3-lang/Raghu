# PRAVAH — Subphase 1.1 Completion Report

**Project:** PRAVAH (Priority-based Resource Allocation through Visual Analysis of Hazards — Visakhapatnam)  
**Status:** Subphase 1.1 Complete (stopped prior to Subphase 1.2 as instructed)

---

## 1. Repository Structure

```text
PRAVAH (y:\Raghu)
├── .editorconfig
├── .gitattributes
├── .gitignore
├── CONTRIBUTING.md
├── README.md
├── backend/
│   ├── .env.example
│   ├── .venv/                       (local Python 3.13.5 venv; gitignored)
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── README.md
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   ├── deps.py
│   │   │   └── v1/
│   │   │       ├── __init__.py
│   │   │       ├── departments.py
│   │   │       ├── health.py
│   │   │       └── router.py
│   │   ├── auth/
│   │   │   ├── __init__.py
│   │   │   ├── dependencies.py
│   │   │   └── types.py
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── config.py
│   │   │   ├── exceptions.py
│   │   │   └── logging.py
│   │   ├── db/
│   │   │   ├── __init__.py
│   │   │   ├── base.py
│   │   │   ├── session.py
│   │   │   └── types.py
│   │   ├── models/
│   │   │   ├── __init__.py
│   │   │   ├── coordination.py
│   │   │   ├── identity.py
│   │   │   ├── incident.py
│   │   │   ├── mixins.py
│   │   │   ├── optimization.py
│   │   │   └── resource.py
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   ├── auth.py
│   │   │   ├── common.py
│   │   │   ├── coordination.py
│   │   │   ├── department.py
│   │   │   ├── health.py
│   │   │   ├── incident.py
│   │   │   ├── mission.py
│   │   │   ├── optimization.py
│   │   │   └── resource.py
│   │   └── services/
│   │       ├── __init__.py
│   │       ├── department_service.py
│   │       └── health_service.py
│   └── tests/
│       ├── __init__.py
│       ├── conftest.py
│       ├── test_app_startup.py
│       ├── test_auth_and_db_deps.py
│       ├── test_config.py
│       ├── test_departments.py
│       ├── test_health.py
│       ├── test_supabase_integration.py
│       └── test_validation_and_errors.py
├── docs/
│   ├── api-contracts.md
│   ├── architecture.md
│   ├── database-schema.md
│   └── subphase-1.1-report.md
├── frontend/
│   ├── civilian-app/README.md
│   ├── departmental-portal/README.md
│   ├── developer-portal/README.md
│   ├── rescue-app/README.md
│   └── shared/
│       ├── README.md
│       └── contracts/
│           └── pravah-contracts.ts
└── infrastructure/
    └── supabase/
        ├── apply_migrations.py
        ├── config.toml
        ├── README.md
        └── migrations/
            ├── 0001_extensions_and_types.sql
            ├── 0002_identity_and_organization.sql
            ├── 0003_incident_intelligence.sql
            ├── 0004_resource_management.sql
            ├── 0005_optimization_and_deployment.sql
            ├── 0006_coordination_and_monitoring.sql
            └── 0007_seed_reference_data.sql
```

Git was initialized on branch `main` with `origin` configured to `https://github.com/hemanthphani3-lang/Raghu.git`.

---

## 2. Files Created or Modified

Tracked repository files created in the workspace (zero pre-existing files were present in `y:\Raghu`):

- **Root & Collaboration:** `.editorconfig`, `.gitattributes`, `.gitignore`, `CONTRIBUTING.md`, `README.md`
- **Backend Core, API, Auth, DB, Models, Schemas, Services:** 41 files under `backend/app/` plus `backend/.env.example`, `backend/pytest.ini`, `backend/README.md`, `backend/requirements.txt` (plus gitignored local `backend/.env` configured with `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `SUPABASE_PUBLISHABLE_KEY`)
- **Backend Automated Tests:** 8 files under `backend/tests/`
- **Database Migrations & Runner:** 10 files under `infrastructure/supabase/` (including `apply_migrations.py`)
- **Frontend Placeholders & Shared Contracts:** 6 files under `frontend/`
- **Documentation:** `docs/architecture.md`, `docs/database-schema.md`, `docs/api-contracts.md`, `docs/subphase-1.1-report.md`

---

## 3. Installed Backend Dependencies

Installed inside `backend/.venv` (Python 3.13.5) and pinned in `backend/requirements.txt`:

| Package | Installed Version | Purpose |
| :--- | :--- | :--- |
| `fastapi` | `0.168.4` | Web API framework and OpenAPI schema generation |
| `uvicorn` (`[standard]`) | `0.58.0` | ASGI server |
| `pydantic` | `2.14.4` | Request/response contract validation |
| `pydantic-settings` | `2.16.4` | Typed `.env` configuration validation |
| `SQLAlchemy` | `2.1.10` | ORM declarative models and PostgreSQL engine/session management |
| `psycopg` (`[binary]`) | `3.3.10` | PostgreSQL 3 driver |
| `pytest` | `9.2.0` | Automated testing framework |
| `httpx` | `0.29.0` | HTTP client used by FastAPI `TestClient` |

---

## 4. Working API Endpoints

Verified both via `TestClient` and live `uvicorn` HTTP execution:

| Method & Path | Response Behavior in Subphase 1.1 |
| :--- | :--- |
| `GET /health` | Returns `200 OK` with `status="ok"`, `service="pravah-api"`, `version="0.1.0"`, `database_configured=false`, UTC `timestamp` (no secrets exposed). |
| `GET /api/v1/health/database` | Returns `200 OK` with `status="unconfigured"`, `configured=false`, `reachable=false`, `backend="postgresql+psycopg"`, and a clear message that Supabase PostgreSQL connectivity is unconfigured (returns sanitized `503` without secrets if configured and unreachable). |
| `GET /api/v1/departments` | Returns `200 OK` with `source="reference_catalog"` (or `"database"` when configured), `pagination.total=5` for the five finalized Visakhapatnam departments; supports validated `active_only`, `category`, `limit`, and `offset` parameters. |
| `GET /docs`, `GET /api/v1/openapi.json` | Interactive OpenAPI/Swagger documentation and JSON specification. |

---

## 5. Database Migrations Prepared

Nine sequential PostgreSQL + PostGIS migration scripts prepared in `infrastructure/supabase/migrations/` (plus `infrastructure/supabase/apply_migrations.py`) covering all 29 normalized entities:

- `0001_extensions_and_types.sql`: `pgcrypto`, `postgis`, `set_updated_at()`, domain enums (including `transport`).
- `0002_identity_and_organization.sql`: `roles`, `departments`, `profiles`, `rescue_teams`, `rescue_personnel`.
- `0003_incident_intelligence.sql`: `civilian_reports`, `incidents`, `incident_report_associations`, `incident_classifications`, `incident_claims` (with `uq_active_incident_claim` partial unique index for atomic claiming), `supporting_department_assignments`.
- `0004_resource_management.sql`: `resources`, `resource_capabilities`, `incident_resource_requirements`, `resource_availability_records`, `resource_requests`, `external_resource_requests`.
- `0005_optimization_and_deployment.sql`: `urgency_configurations`, `urgency_assessment_records`, `allocation_plans` (`plan_group_id`, `plan_version`, `parent_plan_id`, before/after metrics), `allocation_assignments` (`change_type`, `previous_incident_id`, `previous_quantity`), `rescue_missions`, `mission_updates`, `location_updates`, plus deferred FK from `resource_availability_records`.
- `0006_coordination_and_monitoring.sql`: `communication_channels`, `channel_memberships`, `messages`, `notifications`, `audit_records`.
- `0007_seed_reference_data.sql`: Reference roles, 5 finalized Visakhapatnam departments, and inactive draft urgency configuration placeholder.
- `0008_amendment_schema_and_enums.sql`: Incremental enum/column additions for One-Tap SOS, optional photo/text, location timestamps/correction, multimodal LLM classification fields, and `alert_scope`.
- `0009_amendment_departments_and_deactivation.sql`: Idempotent upsert of the 5 finalized departments and non-destructive deactivation (`is_active = FALSE`) of excluded departments.

---

## 6. API Contracts Prepared

Shared Pydantic v2 contracts (`backend/app/schemas/`), TypeScript contract mirrors (`frontend/shared/contracts/pravah-contracts.ts`), and JSON payload specifications (`docs/api-contracts.md`) cover all 11 areas:

1. Authentication and profile information (`auth.py`)
2. Department records (`department.py`)
3. Civilian incident reports & One-Tap SOS / location correction (`incident.py`)
4. Multimodal incident classification results (`incident.py`)
5. Resource records and availability (`resource.py`)
6. Urgency scores (`optimization.py`)
7. Allocation plans (`optimization.py`)
8. Rescue missions (`mission.py`)
9. Interdepartmental messages (`coordination.py`)
10. Resource & assistance requests (`resource.py`, `incident.py`)
11. Targeted, broadcast, and claim notifications (`coordination.py`)

---

## 7. Commands Required to Start the Backend

From `y:\Raghu\backend`:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

To run tests:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

## 8. Actual Test Results

Executed `.\.venv\Scripts\python.exe -m pytest -v` in `y:\Raghu\backend` (details in `docs/subphase-1.1-amendment-report.md`):

- **Collected:** 28 tests
- **Passed:** 26 tests (`test_app_startup.py`, `test_auth_and_db_deps.py`, `test_config.py`, `test_departments.py`, `test_health.py`, `test_validation_and_errors.py`, plus live `test_live_supabase_auth_and_jwks_reachable`)
- **Skipped (Pending `DATABASE_URL`):** 2 PostgreSQL/schema integration tests (`test_supabase_integration.py` skipped explicitly because `DATABASE_URL` is not yet configured in `backend/.env`)
- **Failed:** 0

---

## 9. Known Issues

1. **PostgreSQL `DATABASE_URL` & `SUPABASE_SERVICE_ROLE_KEY` Pending:** `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `SUPABASE_PUBLISHABLE_KEY` are configured in gitignored `backend/.env` and verified live against Supabase Auth/JWKS (`ES256`), while PostgreSQL `DATABASE_URL` (containing the DB password) and `SUPABASE_SERVICE_ROLE_KEY` are still required before running `apply_migrations.py`.
2. **Starlette Deprecation Warning:** `fastapi.testclient` emits `StarletteDeprecationWarning: Using 'httpx' with 'starlette.testclient' is deprecated; install 'httpx2' instead` under `fastapi==0.168.4` / `starlette==1.11.2` / `httpx==0.29.0` (test suite runs cleanly with `httpx` as requested).
3. **Auth Stubs Active:** Passing an `Authorization: Bearer ...` header currently returns `503 SERVICE_UNAVAILABLE` because JWT signature verification is deferred to Subphase 1.2.
4. **Placeholder Reference Catalog:** `GET /api/v1/departments` returns an in-memory reference catalog (`source="reference_catalog"`) matching the seed SQL until PostgreSQL persistence is enabled.
5. **Unresolved Schema Assumptions:** Documented in `docs/database-schema.md` (`auth.users` FK linkage, jurisdiction polygons, anonymous vs. authenticated civilian report policy, capability taxonomy).

---

## 10. Requirements Remaining for Subphase 1.2

1. Provide `DATABASE_URL` (PostgreSQL URI with password) and `SUPABASE_SERVICE_ROLE_KEY` in gitignored `backend/.env`.
2. Apply migrations `0001` through `0009` using `infrastructure/supabase/apply_migrations.py` and verify all 28 tests in `pytest -v` pass against live Supabase PostgreSQL + PostGIS.
3. Add Supabase-specific auth trigger (`auth.users` -> `public.profiles`), `profiles.id` -> `auth.users(id)` FK, and department-scoped Row Level Security (RLS) policies.
4. Implement real Supabase JWT validation (via JWKS `ES256`) and department/role RBAC resolution in `backend/app/auth/`.
5. Wire PostgreSQL persistence for civilian reporting, atomic incident claiming, resource availability reservations, messaging, and notifications.
6. Confirm unresolved schema assumptions (jurisdiction polygons and capability dictionary) with project stakeholders.
