# PRAVAH System Architecture

## 1. High-Level Platform Topology

PRAVAH (Priority-based Resource Allocation through Visual Analysis of Hazards) coordinates civilian hazard ingestion, multi-agency incident management, and constraint-based rescue resource dispatch across Visakhapatnam.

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
|  - Future: Auth verification, ST-DBSCAN, MCDA, CP-SAT       |
+------------------------------+------------------------------+
                               |
          +--------------------+--------------------+
          |                                         |
+---------v---------+                     +---------v---------+
| Unified 8-Dept    |                     | Developer Monitor |
| Web Workspace     |                     | Portal            |
| (departmental-    |                     | (developer-       |
|  portal)          |                     |  portal)          |
+-------------------+                     +-------------------+
                               |
+------------------------------v------------------------------+
|       Shared Supabase Infrastructure (Subphase 1.2+)        |
|  PostgreSQL + PostGIS | Auth JWT | Storage | Realtime       |
+-------------------------------------------------------------+
```

## 2. Reusable Eight-Department Workspace Design

Instead of maintaining eight separate frontend codebases, `frontend/departmental-portal/` uses **one reusable frontend codebase**:

- Authentication binds each operator's profile to a canonical `department_id` and `role_code` (`department_operator` or `department_admin`).
- API queries, incident claim workflows, resource inventory views, interdepartmental resource requests, and war-room messaging channels scope dynamically to the signed-in department context and PostgreSQL RLS policies.

The eight Visakhapatnam departments modeled in Subphase 1.1:

| Code | Department | Category |
| :--- | :--- | :--- |
| `police` | Visakhapatnam City Police | `law_enforcement` |
| `fire_rescue` | AP State Disaster Response & Fire Services (Visakhapatnam) | `fire_rescue` |
| `medical_health` | District Medical & Health / 108 EMS | `medical_health` |
| `municipal_gvmc` | Greater Visakhapatnam Municipal Corporation (GVMC) Engineering | `municipal` |
| `ndr_sdrf` | NDRF / SDRF Disaster Response Force | `disaster_force` |
| `power_epdcl` | APEPDCL Power & Electrical Utility Response | `power_utility` |
| `revenue_civil` | District Collectorate, Revenue & Civil Supplies | `civil_administration` |
| `coastal_industrial` | Coastal Security, Port & Industrial Hazmat Response | `coastal_industrial` |

## 3. Backend Layered Architecture (`backend/app/`)

| Layer | Directory / File | Responsibility |
| :--- | :--- | :--- |
| **Entry Point & Middleware** | `app/main.py` | App factory `create_application()`, lifespan logging, CORS middleware, `X-Request-ID` timing middleware, OpenAPI setup. |
| **Core Infrastructure** | `app/core/` | `config.py` (`Pydantic Settings`), `logging.py` (UTC JSON/text logging), `exceptions.py` (canonical `ErrorResponse` handlers). |
| **API Layer** | `app/api/v1/` | Versioned HTTP routers (`/api/v1/health/database`, `/api/v1/departments`) and DI dependencies (`app/api/deps.py`). |
| **Auth Scaffolding** | `app/auth/` | `AuthenticatedPrincipal` dataclass and Bearer token dependency stubs ready for Subphase 1.2 JWT validation. |
| **Service Layer** | `app/services/` | Database-independent `HealthService` and `DepartmentService` decoupling business logic from HTTP transport. |
| **Contract Schemas** | `app/schemas/` | Shared Pydantic v2 models, UTC datetime normalization, PostGIS `GeoPoint`, and domain `StrEnum` definitions. |
| **Database & ORM** | `app/db/`, `app/models/` | SQLAlchemy 2.0 engine/session lifecycle, `Geography` PostGIS type, and 29 ORM models matching SQL migrations. |

## 4. Security & Privacy Posture (Subphase 1.1)

- **Secret Protection:** Sensitive settings (`database_url`, `supabase_anon_key`, `supabase_service_role_key`, `supabase_jwt_secret`) use `SecretStr` and are never emitted in logs or health responses.
- **Unconfigured-Safe Startup:** Backend boots and passes health checks cleanly without Supabase credentials.
- **Sanitized Errors:** Unhandled 500 errors and unreachable-DB 503 diagnostics strip stack traces, credentials, and hostnames before returning JSON responses.
