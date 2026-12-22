# PRAVAH Backend (`backend/`)

Centralized FastAPI backend for **PRAVAH — Priority-based Resource Allocation through Visual Analysis of Hazards** (Visakhapatnam).

## Package Layout

- `app/main.py` — FastAPI application factory, lifespan, middleware, exception handlers, and root health check.
- `app/core/` — Environment configuration (`Pydantic Settings`), structured logging, and standardized exception handling.
- `app/auth/` — Authentication principal contracts and future Supabase JWT/RBAC dependency interfaces.
- `app/db/` — SQLAlchemy 2.0 engine/session lifecycle, PostGIS geography helper type, and unconfigured-safe health probing.
- `app/models/` — SQLAlchemy declarative models mirroring `infrastructure/supabase/migrations/`.
- `app/schemas/` — Shared Pydantic v2 API contracts and status enumerations.
- `app/services/` — Domain and diagnostic service layer (`health_service`, `department_service`).
- `app/api/v1/` — Versioned `/api/v1` FastAPI routers.
- `tests/` — Automated unit, validation, contract, and pending integration tests.

## Quickstart (Windows PowerShell)

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

## Running Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
