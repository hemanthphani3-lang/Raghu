# PRAVAH — Priority-based Resource Allocation through Visual Analysis of Hazards

PRAVAH is an emergency intelligence and constraint-based resource allocation platform designed for **Visakhapatnam**.

## System Overview

The target platform consists of:

- **One civilian mobile application** (`frontend/civilian-app/`) — Flutter app for citizen hazard reporting and tracking.
- **One universal rescue team mobile application** (`frontend/rescue-app/`) — Flutter app shared across field teams of all emergency departments.
- **Eight independent departmental web workspaces** (`frontend/departmental-portal/`) — **one reusable frontend codebase** with department-scoped authentication and access control across all eight Visakhapatnam emergency response agencies.
- **One developer monitoring web portal** (`frontend/developer-portal/`) — observability, solver diagnostics, and audit log viewer.
- **One centralized FastAPI backend** (`backend/`) — versioned `/api/v1` REST APIs, contract validation, health checks, and future optimization/intelligence orchestration.
- **Shared Supabase infrastructure** (`infrastructure/supabase/`) — PostgreSQL + PostGIS migrations, Auth, Storage, and Realtime.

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

## Subphase 1.1 Quickstart (Backend)

### 1. Create and verify the virtual environment

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
```

### 2. Configure environment (optional in Subphase 1.1)

Copy `.env.example` to `.env` if you want to override local API settings such as `LOG_FORMAT` or `CORS_ALLOWED_ORIGINS`. Leave `DATABASE_URL` and Supabase variables unset during Subphase 1.1:

```powershell
Copy-Item .env.example .env
```

### 3. Start the FastAPI server

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Verify endpoints:

- `GET http://127.0.0.1:8000/health`
- `GET http://127.0.0.1:8000/api/v1/health/database`
- `GET http://127.0.0.1:8000/api/v1/departments`
- `GET http://127.0.0.1:8000/docs` (Swagger UI)
- `GET http://127.0.0.1:8000/api/v1/openapi.json`

### 4. Run automated tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

## Documentation Index

- [Architecture](docs/architecture.md)
- [Database Schema & Migrations](docs/database-schema.md)
- [Shared API Contracts](docs/api-contracts.md)
- [Subphase 1.1 Completion Report](docs/subphase-1.1-report.md)
- [Two-Developer Parallel Workflow](CONTRIBUTING.md)
