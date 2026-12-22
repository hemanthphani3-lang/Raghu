# PRAVAH — Priority-based Resource Allocation through Visual Analysis of Hazards

PRAVAH is an emergency intelligence and constraint-based resource allocation platform designed for **Visakhapatnam**.

## System Overview

The target platform consists of:

- **One civilian mobile application** (`frontend/civilian-app/`) — Flutter app for citizen hazard reporting and One-Tap SOS alerts.
- **One universal rescue team mobile application** (`frontend/rescue-app/`) — Flutter app shared across field teams of all emergency departments (linked via authenticated personnel records).
- **Five independent departmental web workspaces** (`frontend/departmental-portal/`) — **one reusable frontend codebase** with department-scoped authentication and access control across Police Department, Fire and Emergency Services, Medical and Health Services, Transport Department, and APEPDCL.
- **One developer monitoring web portal** (`frontend/developer-portal/`) — observability, solver diagnostics, and audit log viewer.
- **One centralized FastAPI backend** (`backend/`) — versioned `/api/v1` REST APIs, contract validation, health checks, and future optimization/intelligence orchestration.
- **One shared Supabase infrastructure** (`infrastructure/supabase/`) — PostgreSQL + PostGIS migrations, Auth, Storage, and Realtime.

## Repository Structure

```text
PRAVAH/
├── .editorconfig
├── .gitattributes
├── .gitignore
├── CONTRIBUTING.md
├── README.md
├── backend/
│   ├── .env.example
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── README.md
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   │   ├── deps.py
│   │   │   └── v1/
│   │   ├── auth/
│   │   ├── core/
│   │   ├── db/
│   │   ├── models/
│   │   ├── schemas/
│   │   └── services/
│   └── tests/
├── docs/
│   ├── api-contracts.md
│   ├── architecture.md
│   ├── database-schema.md
│   └── subphase-1.1-report.md
├── frontend/
│   ├── civilian-app/
│   ├── departmental-portal/
│   ├── developer-portal/
│   ├── rescue-app/
│   └── shared/
│       └── contracts/
└── infrastructure/
    └── supabase/
        ├── config.toml
        └── migrations/
```

## Subphase 1.2 Quickstart (Backend & Supabase)

### 1. Create and verify the virtual environment

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
```

### 2. Configure environment variables

Copy `.env.example` to `.env` and populate your authorized Supabase project values (`DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY`, `SUPABASE_JWT_SECRET`, `APP_ENV`). Never commit `.env`:

```powershell
Copy-Item .env.example .env
```

### 3. Apply authoritative SQL migrations

From `backend/`:

```powershell
.\.venv\Scripts\python.exe ..\infrastructure\supabase\apply_migrations.py
```

*(If migrations `0001`–`0009` were already applied manually prior to migration tracking, pass `--baseline-through 0009` once.)*

### 4. Start the FastAPI server

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Foundation endpoints:

- `GET http://127.0.0.1:8000/health`
- `GET http://127.0.0.1:8000/api/v1/health/database`
- `GET http://127.0.0.1:8000/api/v1/departments`
- `GET http://127.0.0.1:8000/api/v1/auth/me` (Bearer JWT required)
- `PATCH http://127.0.0.1:8000/api/v1/auth/me` (safe self-update; blocks privileged fields)
- `POST http://127.0.0.1:8000/api/v1/auth/guest-session` (restricted guest reporting token)
- `POST http://127.0.0.1:8000/api/v1/storage/objects` (private bucket upload)
- `GET http://127.0.0.1:8000/api/v1/storage/objects/{bucket}/{object_path}/signed-url` (authorized signed retrieval)
- `POST http://127.0.0.1:8000/api/v1/routing/evaluate` (deterministic A01/A02 departmental routing policy preview)
- `GET http://127.0.0.1:8000/api/v1/map/departmental/context` (departmental MapLibre GIS context)
- `GET http://127.0.0.1:8000/api/v1/map/rescue/context` (rescue mission-scoped MapLibre GIS context)
- `GET http://127.0.0.1:8000/api/v1/analytics/geospatial/summary` (developer aggregate-only spatial stats)
- `POST http://127.0.0.1:8000/api/v1/reports/validate-location-payload` (independent civilian GPS draft validation)
- `POST /api/v1/reports` (civilian/guest hazard & One-Tap SOS ingestion — JSON or multipart photo upload)
- `GET /api/v1/reports/mine`, `GET /api/v1/reports/{id}` (caller-scoped report history)
- `GET /api/v1/incidents/inbox`, `GET /api/v1/incidents/{id}`, `POST /api/v1/incidents/{id}/claim`, `POST /api/v1/incidents/{id}/acknowledge`, `POST /api/v1/incidents/{id}/verify`, `PATCH /api/v1/incidents/{id}/location`, `PATCH /api/v1/incidents/{id}/classification`, `POST /api/v1/incidents/{id}/supporting-departments`, `POST /api/v1/incidents/{id}/merge`, `POST /api/v1/incidents/{id}/split`, `GET /api/v1/incidents/{id}/phase3-contract`
- `GET /api/v1/notifications`, `POST /api/v1/notifications/read`, `POST /api/v1/notifications/{id}/acknowledge`
- `GET /api/v1/analytics/phase2/summary`, `GET /api/v1/analytics/audit-records` (developer non-PII monitoring)
- `GET /api/v1/urgency/config`, `GET /api/v1/urgency/rankings`, `POST /api/v1/urgency/assess`, `GET /api/v1/urgency/incidents/{id}/history`, `POST /api/v1/urgency/simulate` (MCDA WSM Urgency & Weight Sensitivity Sandbox)
- `GET/POST /api/v1/resources`, `PATCH /api/v1/resources/{id}`, `GET/PUT /api/v1/resources/incidents/{id}/requirements` (inventory, capacities & template/confirmed demands)
- `POST /api/v1/allocations/travel-matrix`, `POST /api/v1/allocations/optimize`, `GET /api/v1/allocations/plans`, `GET /api/v1/allocations/plans/{id}/compare`, `POST /api/v1/allocations/plans/{id}/review`, `POST /api/v1/allocations/sandbox/run`, `GET /api/v1/allocations/analytics/phase3` (OSRM road travel matrix, Google OR-Tools CP-SAT strict 3-pass lexicographic optimization, human review with zero auto-dispatch, & isolated developer sandbox)
- `GET http://127.0.0.1:8000/docs` (Swagger UI)
- `GET http://127.0.0.1:8000/api/v1/openapi.json`

*(External provider configuration in `backend/.env`: set `GEMINI_API_KEY` for live Gemini multimodal classification—otherwise `MockMultimodalLLMProvider` (`is_mock_provider=true`) runs cleanly. `OSRM_BASE_URL` defaults to `https://router.project-osrm.org` with automatic labeled `fallback_haversine_estimate` degradation when unreachable.)*

### 5. Run automated tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

*(For physical Android devices on the same LAN, start FastAPI bound to `0.0.0.0` via `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload`.)*

## Subphase 1.3, Phase 2 & Phase 3 Workspace Quickstart

All frontend applications consume public configuration only (`SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, and `API_BASE_URL`). Populate each app's gitignored `.env` from its `.env.example` before starting (`http://127.0.0.1:8000` for desktop browsers; your LAN IP such as `http://172.16.9.250:8000` when building mobile APKs for physical devices).

- **Amendments A01 & A02:** Backend routing deterministically alerts the **Police Department** as an automatically notified supporting agency whenever **Fire and Emergency Services** or the **Transport Department** receives an incident alert (deduplicated once when both fire and transport apply, without automatic rescue deployment or overriding lead claims, and audited cleanly).
- **Amendment A03:** Interactive **MapLibre** workflows remain restricted strictly to the **Departmental Web Portal** and universal **Rescue Team App**, while **Civilian App** (GPS submission/camera/offline `sqflite` sync without map browsing) and **Developer Portal** (Recharts/tables aggregate stats, weight simulator & CP-SAT sandbox only) exclude interactive GIS maps and live unit/civilian GPS feeds.
- **AI Hazard Interpretation:** Designed for a **server-side multimodal LLM API** without custom model training.

### Departmental Web Portal (5 Workspaces, 1 Codebase — Port `3000` / `5173`)
```powershell
cd frontend\departmental-portal
Copy-Item .env.example .env
npm install
.\node_modules\.bin\vite.cmd --port 3000 --strictPort   # or npm run dev (5173 if free)
```

### Developer Monitoring Web Portal (Non-Map Analytics & Simulator — Port `5174`)
```powershell
cd frontend\developer-portal
Copy-Item .env.example .env
npm install
npm run dev      # http://localhost:5174
```

### Civilian Mobile Application (Flutter — Zero Maps, GPS + Camera + Sqflite + SOS)
```powershell
cd frontend\civilian-app
Copy-Item .env.example .env
flutter pub get
flutter build apk --release --dart-define-from-file=.env   # -> build\app\outputs\flutter-apk\pravah_civilian.apk
flutter run -d chrome --dart-define-from-file=.env
```

### Universal Rescue Team Mobile Application (Flutter — All 5 Departments)
```powershell
cd frontend\rescue-app
Copy-Item .env.example .env
flutter pub get
flutter build apk --release --dart-define-from-file=.env   # -> build\app\outputs\flutter-apk\pravah_rescue.apk
flutter run -d chrome --dart-define-from-file=.env
```

## Development Roadmap
- **Phase 1 (Complete + Amended):** Monorepo topology, PostgreSQL + PostGIS migrations (`0001`–`0016`), Supabase Auth/RLS/Storage/Realtime, deterministic A01/A02 routing & deduplication, role-based A03 GIS boundaries, and four integrated frontend foundations.
- **Phase 2 (Complete):** End-to-end civilian GPS/photo/One-Tap SOS & `sqflite` offline sync, durable report ingestion (`0017`–`0018`), PII-minimized multimodal LLM triage (Gemini REST + labeled mock), Geospatial Haversine + Visakhapatnam boundary engine, Adaptive ST-DBSCAN clustering & merge/split, atomic claiming, departmental inboxes, persistent notifications, developer Recharts telemetry, and Phase 3 incident handoff contracts.
- **Phase 3 (Complete on `feat/phase-3-integration-optimization`):** Connected civilian-to-department prioritized pipeline, MCDA WSM Urgency Engine + weight simulator, resource inventory & provisional demand templates (`0019`–`0020`), OSRM road travel-cost matrix with labeled fallback, Google OR-Tools CP-SAT strict 3-pass lexicographic optimizer, dynamic coalesced reoptimization, human planning review (`creates_rescue_mission=False`), isolated developer sandbox, departmental/developer UI consoles, and installable `pravah_civilian.apk` / `pravah_rescue.apk` development builds.
- **Phase 4 (Next):** Full interactive MapLibre visualization (departmental workspaces + rescue navigation), live mission execution workflows, background GPS tracking, interdepartmental chat, and complete resource transfers.

## Documentation Index

- [Backend & Platform Architecture](docs/architecture.md)
- [Frontend Architecture & Design System](docs/frontend-architecture.md)
- [Database Schema & Migrations](docs/database-schema.md)
- [Shared API Contracts](docs/api-contracts.md)
- [Subphase 1.1 Completion Report](docs/subphase-1.1-report.md)
- [Subphase 1.1 Amendment Report](docs/subphase-1.1-amendment-report.md)
- [Subphase 1.2 Completion Report](docs/subphase-1.2-report.md)
- [Subphase 1.3 Completion Report](docs/subphase-1.3-report.md)
- [Phase 1 Completion Report](docs/phase-1-completion-report.md)
- [Phase 1 Consolidated Amendments Report](docs/phase-1-amendments-report.md)
- [Phase 2 Completion Report](docs/phase-2-completion-report.md)
- [Phase 3 Completion Report](docs/phase-3-completion-report.md)
- [Two-Developer Parallel Workflow](CONTRIBUTING.md)
