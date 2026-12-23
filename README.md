# PRAVAH — Priority-based Resource Allocation through Visual Analysis of Hazards

**PRAVAH** is a multi-agency emergency intelligence, multimodal hazard triage, constraint-based resource optimization, and operational dispatch platform engineered for **Visakhapatnam** (greater metropolitan area).

It unifies citizen hazard reporting, **Groq** multimodal AI triage, geospatial validation, **Adaptive ST-DBSCAN** clustering, deterministic inter-departmental routing, **MCDA Weighted Sum Model (WSM)** urgency scoring, **OSRM** road travel-time matrices, **Google OR-Tools CP-SAT** lexicographic optimization, live **MapLibre GL** GIS telemetry, and **Supabase Realtime** field coordination into one centralized platform.

---

## Table of Contents

1. [System Overview](#1-system-overview)
2. [System Architecture](#2-system-architecture)
3. [Technology Stack](#3-technology-stack)
4. [Logical Models & Domain Architecture](#4-logical-models--domain-architecture)
5. [Mathematical Models & Algorithms](#5-mathematical-models--algorithms)
6. [Core Operational Workflows & Logics](#6-core-operational-workflows--logics)
7. [Applications & Feature Matrix](#7-applications--feature-matrix)
8. [Repository Structure](#8-repository-structure)
9. [API Modules & Live Documentation](#9-api-modules--live-documentation)
10. [Local Setup, Migrations & Deployment](#10-local-setup-migrations--deployment)
11. [Testing & Verification](#11-testing--verification)
12. [Project Documentation Index](#12-project-documentation-index)

---

## 1. System Overview

PRAVAH coordinates emergency response across dynamically managed city departments (starting with Visakhapatnam’s five core agencies — **Police Department**, **Fire & Emergency Services**, **Medical & Health Services**, **Transport Department**, and **APEPDCL Power Utility** — plus any dynamically added emergency-response agencies):

| Component | Directory | Role |
| :--- | :--- | :--- |
| **Centralized Backend API** | [`backend/`](backend/) | FastAPI REST service (`/api/v1/*`), RBAC, Groq AI pipeline, ST-DBSCAN clustering, MCDA urgency, OSRM routing, OR-Tools CP-SAT solver, mission/org orchestration. |
| **Departmental Command Portal** | [`frontend/departmental-portal/`](frontend/departmental-portal/) | Multi-tenant React web workspace shared across all active departments (department-scoped auth, MapLibre GIS, urgency, CP-SAT plans, employee/rescue-team management, comms). |
| **Developer Monitoring Portal** | [`frontend/developer-portal/`](frontend/developer-portal/) | React observability, cross-department GIS analytics, weight simulator, isolated CP-SAT sandbox, dynamic department provisioning, and audit log explorer. |
| **Universal Rescue Team App** | [`frontend/rescue-app/`](frontend/rescue-app/) | Flutter mobile app shared by field rescue squads across all departments (missions, MapLibre routing, live GPS tracking, mission state transitions, department/tactical comms, offline queue). |
| **Civilian Hazard App** | [`frontend/civilian-app/`](frontend/civilian-app/) | Flutter mobile app for citizens and guest reporters (camera/photo upload, GPS capture, One-Tap SOS, offline `sqflite` outbox, lifecycle status tracking — **strictly zero maps**). |
| **Shared TypeScript Contracts** | [`frontend/shared/`](frontend/shared/) | Shared API TypeScript interfaces, error normalizers, and brand design tokens used across web portals. |
| **Supabase Infrastructure** | [`infrastructure/supabase/`](infrastructure/supabase/) | PostgreSQL + PostGIS schema (`0001`–`0023`), Row-Level Security (RLS), Auth, Private Storage buckets, and Realtime replication. |

---

## 2. System Architecture

### High-Level Platform Topology

```mermaid
flowchart LR
    subgraph Clients["Client Applications"]
        CIV["Civilian App\n(Flutter · Zero Maps)"]
        RES["Universal Rescue App\n(Flutter · All Departments)"]
        DEPT["Departmental Command Portal\n(React + Vite · Multi-Tenant)"]
        DEV["Developer Monitoring Portal\n(React + Vite · System Telemetry)"]
    end

    subgraph Core["Centralized FastAPI Core (/api/v1)"]
        API["FastAPI + Pydantic v2\nServer-Authoritative RBAC"]
        AI["Multimodal AI Engine\nGroq + Policy Fallback"]
        GEO["Geospatial & Clustering\nPostGIS + ST-DBSCAN + dHash"]
        OPT["Urgency & Allocation\nMCDA WSM + OSRM + CP-SAT"]
        OPS["Ops, Org & Comms\nMissions, Teams, Employees, Chat"]
    end

    subgraph Infra["Supabase & External Services"]
        PG["PostgreSQL + PostGIS\n(35 Domain Tables + RLS)"]
        AUTH["Supabase Auth + Admin API"]
        STOR["Supabase Private Storage\n(Signed URL Media)"]
        RT["Supabase Realtime\n(Notifications, GPS, Chat)"]
        GROQ["Groq Cloud REST API\n(11-Key Rotation Pool)"]
        OSRM["OSRM Road Routing API\n(Driving Matrix + Polyline)"]
    end

    CIV -->|"HTTPS / Multipart + Bearer JWT"| API
    RES -->|"HTTPS + GPS Telemetry"| API
    DEPT -->|"HTTPS + Bearer JWT"| API
    DEV -->|"HTTPS + Bearer JWT"| API

    DEPT <-->|"WebSocket Subscriptions"| RT
    RES <-->|"WebSocket Subscriptions"| RT

    API --- AI
    API --- GEO
    API --- OPT
    API --- OPS

    AI -->|"Primary Vision/Text"| GROQ
    OPT -->|"Driving Matrix/Geometry"| OSRM
    API -->|"SQLAlchemy + psycopg3"| PG
    API -->|"JWT Verify + User Provisioning"| AUTH
    API -->|"Upload & Signed URLs"| STOR
    PG -->|"CDC Replication"| RT
```

### Architectural Invariants

1. **Multi-Tenant Single-Codebase Portals:** Both the **Departmental Portal** and **Universal Rescue App** use a single shared codebase that dynamically binds workspace theme, navigation, incidents, resources, and staff strictly from `/api/v1/auth/me` and Supabase RLS. Adding a new department in the Developer Portal immediately unlocks its portal route (`/workspace/{department_code}/*`) without building separate apps.
2. **Server-Authoritative RBAC + Database RLS:** Client UI checks are purely ergonomic; every endpoint enforces capability gates via `ROLE_CAPABILITIES` in [`backend/app/auth/types.py`](backend/app/auth/types.py), backed by Supabase Row-Level Security (`0010`–`0023`).
3. **Human-in-the-Loop Dispatch Safety:** Automated routing (`A01`/`A02`), urgency scoring, and CP-SAT optimization plans (`creates_rescue_mission = False`) **never** auto-deploy rescue teams. Deployment occurs strictly via explicit human plan authorization (`POST /api/v1/missions/authorize-plan/{plan_id}`) or direct departmental team dispatch (`POST /api/v1/missions/assign-team`).
4. **Amendment A03 GIS Privacy Boundaries:**
   - **Civilian App:** Zero interactive maps, zero nearby incident maps, and zero team telemetry.
   - **Departmental Portal:** Scoped MapLibre view showing own/supporting/broadcast incidents, resources, own deployed teams, and mission OSRM routes.
   - **Universal Rescue App:** Scoped MapLibre navigation for the team's assigned mission route and cooperating supporting team markers only.
   - **Developer Monitoring Portal:** Cross-department citywide operations telemetry (`GET /api/v1/map/developer/layers`) with read-only analytical visibility and zero dispatch controls.

---

## 3. Technology Stack

### Backend (`backend/requirements.txt` & `backend/Dockerfile`)
- **Runtime:** Python `3.12+` (`python:3.12-slim` Docker image with `libpq5`, `libgomp1`), `uvicorn==0.58.0`
- **Web & Validation:** `fastapi==0.168.4`, `pydantic==2.14.4`, `pydantic-settings==2.16.4`, `python-multipart==0.0.37`
- **Database & Spatial ORM:** `SQLAlchemy==2.1.10`, `psycopg[binary]==3.3.10`, **PostgreSQL + PostGIS**
- **Optimization & Data:** `ortools==9.15.6755` (Google OR-Tools CP-SAT), `numpy==2.5.5`, `pandas==3.1.2`
- **Geospatial & Computer Vision Hashing:** `geopandas==1.2.1`, `shapely==2.2.0`, `pyproj==3.8.0`, `pyogrio==0.13.0`, `pillow==13.0.0`
- **Auth, HTTP & Supabase SDK:** `supabase==2.34.3`, `PyJWT==2.15.1`, `cryptography==51.0.1`, `httpx==0.28.1`
- **Testing:** `pytest==9.2.0`, `anyio==4.16.0`

### Web Portals (`frontend/departmental-portal/` & `frontend/developer-portal/`)
- **Core:** React `18.3.1`, TypeScript `5.7.2`, Vite `6.0.7`
- **State & Data Fetching:** `@tanstack/react-query ^5.62.0`, `axios ^1.7.9`, `react-router-dom ^6.28.0`
- **Mapping & Visualization:** `maplibre-gl ^6.23.1` (OpenStreetMap raster tiles, GeoJSON route polylines, custom telemetry markers), `recharts ^3.11.3` (Developer Portal analytics & weight sensitivity charts)
- **Styling & UI:** Tailwind CSS `^3.4.17`, `@radix-ui/react-slot`, `class-variance-authority`, `clsx`, `tailwind-merge`, `lucide-react`
- **Realtime:** `@supabase/supabase-js ^2.49.1`
- **Testing:** `vitest ^2.1.8`, `@testing-library/react ^16.1.0`, `jsdom ^25.0.1`
- **Hosting:** Vercel (`vercel.json` Vite SPA configuration)

### Mobile Applications (`frontend/civilian-app/` & `frontend/rescue-app/`)
- **Framework:** Flutter / Dart SDK `^3.12.2`
- **State & Routing:** `flutter_riverpod ^2.6.1`, `go_router ^14.6.3`
- **Networking & Realtime:** `dio ^5.7.0`, `supabase_flutter ^2.8.3`, `connectivity_plus ^6.1.1`
- **Offline Storage & Security:** `sqflite ^2.4.8`, `flutter_secure_storage ^9.2.4`, `path_provider ^2.1.6`
- **Sensors & Mapping:** `geolocator ^14.0.2`, `image_picker ^1.2.4` (Civilian App), `maplibre_gl ^0.28.1` (Rescue App only)

### Cloud & Infrastructure
- **Database, Auth, Storage, Realtime, Vault:** Supabase PostgreSQL (`0001`–`0023` sequential SQL migrations + `supabase_vault` available)
- **External AI:** Groq Cloud API (`qwen/qwen3.8-27b` multimodal vision/text primary; `openai/gpt-oss-120b` text fallback; optional Gemini `gemini-2.5-flash` secondary fallback)
- **External Routing:** OSRM Public Driving Server (`https://router.project-osrm.org`) with built-in Haversine fallback
- **Backend Hosting:** Render (`backend/Dockerfile`)

---

## 4. Logical Models & Domain Architecture

### Entity-Relationship Overview (`35` PostgreSQL Tables)

```mermaid
erDiagram
    roles ||--o{ profiles : "assigns role"
    departments ||--o{ profiles : "employs"
    departments ||--o{ rescue_teams : "owns"
    rescue_teams ||--o{ rescue_personnel : "assigns members"
    profiles ||--o| rescue_personnel : "staff identity"
    rescue_teams ||--o| resources : "synced 1-unit capacity"

    profiles ||--o{ civilian_reports : "submits"
    incidents ||--o{ incident_report_associations : "clusters"
    civilian_reports ||--o{ incident_report_associations : "linked into"
    incidents ||--o{ incident_classifications : "AI/manual classifications"
    incidents ||--o{ incident_claims : "atomic active lead"
    incidents ||--o{ incident_department_states : "dept inbox & ack"
    incidents ||--o{ supporting_department_assignments : "supporting agencies"

    incidents ||--o{ urgency_assessment_records : "MCDA WSM scores"
    incidents ||--o{ incident_resource_requirements : "capability demand"
    resources ||--o{ resource_capabilities : "proficiency & capacity_per_unit"
    allocation_plans ||--o{ allocation_assignments : "CP-SAT match"
    allocation_assignments ||--o| rescue_missions : "authorized dispatch"
    rescue_teams ||--o{ rescue_missions : "executes"
    rescue_missions ||--o{ mission_updates : "lifecycle FSM log"
    rescue_missions ||--o{ location_updates : "GPS track breadcrumbs"

    communication_channels ||--o{ channel_memberships : "enrolls"
    communication_channels ||--o{ messages : "persists chat"
    departments ||--o{ notifications : "alert inbox"
```

### Schema Domains (`infrastructure/supabase/migrations/0001`–`0023`)

| Domain | Tables | Key Logical Guarantees |
| :--- | :--- | :--- |
| **Identity & Dynamic Organization** | `roles`, `departments`, `profiles`, `rescue_teams`, `rescue_personnel` | Supports dynamic departments (`assigned_hazard_categories[]`, `is_emergency_response_eligible`), Supabase Auth admin account provisioning, strict own-department employee isolation, unique responder profile commitment (`rescue_personnel.profile_id`), unique department badge (`uq_rescue_personnel_dept_badge`), and transactional single-team checks (no double-booking). |
| **Civilian Ingestion & Triage** | `civilian_reports`, `incidents`, `incident_report_associations`, `incident_classifications`, `incident_processing_events`, `intelligence_policies` | Immutable `civilian_reports` saved before AI calls; atomic single-active lead claim enforced by partial unique index `uq_active_incident_claim`; spatial cell advisory locks prevent duplicate concurrent cluster creation. |
| **Department States & Alerts** | `incident_department_states`, `supporting_department_assignments`, `notifications`, `audit_records` | Idempotent notification creation guarded by `uq_notifications_dedup_key`; audit trail captures every routing, claim, optimization, dispatch, transfer, and closure event. |
| **Resource & Optimization Engine** | `resources`, `resource_capabilities`, `incident_resource_requirements`, `hazard_demand_templates`, `resource_availability_records`, `urgency_configurations`, `urgency_assessment_records`, `route_travel_estimates`, `allocation_plans`, `allocation_assignments`, `allocation_human_reviews`, `simulation_scenarios` | Rescue team creation/updates synchronize a corresponding `resources` row (`resource_type = 'rescue_team'`, `available_quantity = 1` when active & staffed) and set `resource_capabilities.capacity_per_unit = available_personnel`. Optimistic locking (`version`) + allocation plan hash comparison prevent stale commits. |
| **Operational Field Execution** | `rescue_missions`, `mission_updates`, `location_updates`, `resource_requests`, `external_resource_requests` | Tracks mission status FSM, time-series PostGIS team GPS tracks (`location_updates`), cross-department resource loans/releases, and NDRF/SDRF/Coast Guard external aid capacity injection. |
| **Realtime Coordination** | `communication_channels`, `channel_memberships`, `messages` | Covers **Department Internal Dispatch (`dept-{code}`)**, **Interdepartmental Direct (`DEPT-DM-...`)**, **Citywide Ops (`PRAVAH-INTERDEPT-OPS`)**, **Incident War Rooms (`INC-ROOM-{id}`)**, and **Mission Tactical Radio (`MIS-TAC-{id}`)**. |

### Server-Authoritative RBAC Matrix (`backend/app/auth/types.py`)

| Role Code | Workspace Scope | Core Operational Capabilities |
| :--- | :--- | :--- |
| `civilian` | `civilian` | Submit reports, upload own storage media, view own report lifecycle; **no** GIS, inbox, or internal operational endpoints. |
| `rescue_personnel` | `rescue` | View assigned team & missions (`mission:read_assigned`), update lifecycle & GPS (`mission:update_assigned`, `location:stream_own`), view scoped mission route (`map:view_rescue`), access own-dept dispatch & active tactical comms (`channel:participate_assigned`). Filtered out from executive interdepartmental DMs. |
| `department_officer` / `department_dispatcher` / `department_operator` | `department` | View department inbox, claim/acknowledge/verify incidents, split/merge/correct location, assess MCDA urgency, manage resources, create/edit rescue teams (`department:manage_teams`), run CP-SAT & dispatch missions, departmental MapLibre & chat (`channel:participate`). |
| `department_admin` | `department` | All departmental responder capabilities **plus** `department:manage_employees`, `allocation:approve_department`, and `audit:read_department` strictly scoped to their own `department_id`. |
| `developer_analyst` / `developer_monitor` | `developer` | Read-only citywide analytics, cross-department telemetry, MCDA weight simulator, isolated CP-SAT sandbox, audit viewer, and dynamic department provisioning (`admin:manage_departments`). Zero dispatch/claim/citizen PII write access. |
| `system_admin` | `system` | Full cross-department administrative authority (`admin:manage_roles`, `admin:manage_departments`, `department:manage_employees`, `allocation:approve_all`, `incident:read_all`, `audit:read_all`). |

---

## 5. Mathematical Models & Algorithms

All formulas below match the exact implementations in [`backend/app/services/`](backend/app/services/).

### 5.1 Geospatial Proximity & Boundary Model ([`geospatial_service.py`](backend/app/services/geospatial_service.py))

Given two WGS84 coordinates $(\phi_1, \lambda_1)$ and $(\phi_2, \lambda_2)$ in radians with mean Earth radius $R = 6371.0\text{ km}$:

$$a = \sin^2\!\left(\frac{\phi_2 - \phi_1}{2}\right) + \cos(\phi_1)\cos(\phi_2)\sin^2\!\left(\frac{\lambda_2 - \lambda_1}{2}\right)$$

$$d_{\text{hav}}(\text{km}) = 2 R \arcsin\!\left(\sqrt{\min(1, \max(0, a))}\right)$$

- **Use:** Strictly for spatial screening and clustering distance (`haversine_distance_m`), cross-checked with PostGIS geography `ST_DWithin` / `ST_Distance`.
- **Visakhapatnam Boundary Check:** Evaluated via Shapely/GeoPandas against active GeoJSON polygon `DEFAULT_VIZAG_BOUNDARY_GEOJSON` (stored in `intelligence_policies`), explicitly tagging coordinates outside bounds as `outside_city_boundary = true` **without rejecting emergency submissions**.

---

### 5.2 OSRM Road Travel-Cost Matrix & Fallback ([`osrm_service.py`](backend/app/services/osrm_service.py))

- **Primary Model (`travel_source = "osrm_live"`):** Queries OSRM driving `/table/v1/driving` & `/route/v1/driving` endpoints (`route_geometry` GeoJSON polyline cached for `30 minutes` in `route_travel_estimates`).
- **Fallback Estimation (`travel_source = "fallback_haversine_estimate"`):** When OSRM is unreachable, computes an explicit conservative road estimate using urban tortuosity factor $\tau = 1.35$, average urban speed $v_{\text{urban}} = 35.0\text{ km/h}$, and a non-zero floor $t_{\min} = 60\text{ s}$:

$$d_{\text{road}} = \tau \cdot d_{\text{hav}}(\text{km}) = 1.35 \cdot d_{\text{hav}}(\text{km})$$

$$t_{ij} = \max\!\left(60,\; \operatorname{round}\!\left(\frac{d_{\text{road}}}{35.0} \times 3600\right)\right)\text{ seconds}$$

Feasibility requires $t_{ij} \le T_{\max}$ (configurable `OSRM_MAX_TRAVEL_SECONDS = 3600`).

---

### 5.3 Perceptual Image dHash & Text Similarity ([`clustering_service.py`](backend/app/services/clustering_service.py))

1. **64-bit Difference Hash (`dHash`):** Uploaded image is converted to 8-bit grayscale and bilinearly resized to $9 \times 8$. For each row $r \in \{0..7\}$ and column $c \in \{0..7\}$, bit $b_{r,c} = \mathbb{I}(P_{r,c} > P_{r,c+1})$, forming a 64-bit integer. Given two hashes $h_a, h_b$:

$$S_{\text{vis}} = \max\!\left(0.0,\; 1.0 - \frac{\operatorname{popcount}(h_a \oplus h_b)}{64.0}\right)$$

2. **Tokenized Jaccard Text Similarity:** After stopword removal and alphanumeric tokenization into sets $T_a, T_b$:

$$S_{\text{text}} = \begin{cases} 0.5 & \text{if } T_a = \emptyset \text{ or } T_b = \emptyset \text{ (neutral prior so photo/GPS can cluster)} \\ \dfrac{|T_a \cap T_b|}{|T_a \cup T_b|} & \text{otherwise} \end{cases}$$

---

### 5.4 Adaptive ST-DBSCAN Spatiotemporal Clustering ([`clustering_service.py`](backend/app/services/clustering_service.py))

Concurrent ingestion in the same $\approx 500\text{ m}$ cell (`round(lat * 200), round(lon * 200)`) is serialized using PostgreSQL transaction advisory locks (`pg_advisory_xact_lock` over 64-bit `blake2b` digest) to prevent race-condition incident forks.

1. **Adaptive Spatial Threshold Expansion:** For category $c$ with base spatial threshold $T_{\text{base}}(c)$ and GPS reported accuracy $a_{\text{GPS}}$ (in meters):

$$T_{\text{spatial}} = T_{\text{base}}(c) + \min\!\left(E_{\max}(c),\; \max(0.0,\; 0.5 \cdot a_{\text{GPS}})\right)$$

| Hazard Class | Base Spatial $T_{\text{base}}$ | Max Expansion $E_{\max}$ | Temporal Window $T_{\text{temp}}$ | Min Score $\theta_{\text{min}}$ |
| :--- | :---: | :---: | :---: | :---: |
| `medical_emergency` | `120 m` | `100 m` | `30 min` | `0.55` |
| `traffic_accident` | `150 m` | `100 m` | `30 min` | `0.50` |
| `fire` | `350 m` | `200 m` | `60 min` | `0.40` |
| `power_outage` | `300 m` | `150 m` | `60 min` | `0.45` |
| `laboratory_industrial_fire` / `explosion` | `500 m` | `250 m` | `90 min` | `0.40` |
| Default (`other`, etc.) | `250 m` | `150 m` | `45 min` | `0.45` |

2. **Category Compatibility Score $C(c_a, c_b)$:**
   - $1.0$ if $c_a = c_b$
   - $0.78$ if $(c_a, c_b)$ belong to the same operational hazard group (e.g., `{fire, laboratory_industrial_fire, explosion}`, `{traffic_accident, transport_emergency}`, `{flood, cyclone, landslide, marine_coastal}`, `{chemical_hazmat, laboratory_industrial_fire, explosion}`)
   - $0.35$ if either category is `other`
   - $0.0$ if distinct unrelated categories (hard gate: **never merges unrelated incidents solely due to proximity**)

3. **Composite Spatiotemporal-Semantic Score:** With $S_{\text{spatial}} = \max(0, 1 - d_{\text{hav}} / T_{\text{spatial}})$ and $S_{\text{temp}} = \max(0, 1 - \Delta t / T_{\text{temp}})$:

$$S_{\text{cluster}} = \begin{cases} 0.35 C + 0.25 S_{\text{spatial}} + 0.15 S_{\text{temp}} + 0.15 S_{\text{text}} + 0.10 S_{\text{vis}} & \text{if image dHash matches exist} \\ 0.40 C + 0.25 S_{\text{spatial}} + 0.15 S_{\text{temp}} + 0.20 S_{\text{text}} & \text{otherwise} \end{cases}$$

A report merges into the highest-scoring candidate satisfying $C > 0$, $\Delta t \le T_{\text{temp}}$, $S_{\text{cluster}} \ge \theta_{\text{min}}$ (and no cross-category text mismatch $S_{\text{text}} < 0.05$ with $C < 1.0$).

---

### 5.5 MCDA Weighted Sum Model (WSM) Urgency Scoring ([`urgency_service.py`](backend/app/services/urgency_service.py))

Five evaluation criteria on normalized scale $[0, 1]$:

| Criterion | Symbol | Input Scale & Normalization | Default Weight $w_k$ |
| :--- | :---: | :--- | :---: |
| Severity | $S$ | Ordinal $\{1..5\} \to S = \text{raw} / 5$ | `0.35` |
| Threat to Life | $L$ | Ordinal $\{1..5\} \to L = \text{raw} / 5$ | `0.30` |
| Affected Population | $P$ | Ordinal $\{1..5\} \to P = \text{raw} / 5$ | `0.15` |
| Escalation Potential | $E$ | Ordinal $\{1..5\} \to E = \text{raw} / 5$ | `0.10` |
| Waiting Time | $W$ | $W = \min\!\left(\frac{\max(0, \Delta t_{\text{min}})}{T_{\text{ref}}},\; 1.0\right)$, default $T_{\text{ref}} = 60\text{ min}$ | `0.10` |

**Complete Case Formulation ($\sum w_k = 1$):**

$$U = 100 \cdot \left(w_S S + w_L L + w_P P + w_E E + w_W W\right) \in [0, 100]$$

**Missing-Factor Safety (Never Silent Zeroing):** Unknown `None` factors are recorded explicitly in `unknown_factors`, marked `is_complete = False` (`verification_status = "incomplete"`), and renormalized over the subset of known factors $\mathcal{K}$:

$$U_{\text{partial}} = 100 \sum_{k \in \mathcal{K}} \left(\frac{w_k}{\sum_{m \in \mathcal{K}} w_m}\right) x_k$$

**Prototype Urgency Tiers:**
- **Low:** $U < 25$
- **Moderate:** $25 \le U < 50$
- **High:** $50 \le U < 75$
- **Critical:** $U \ge 75$

*(Prototype-specific WSM policy bands; not a clinical triage standard.)*

---

### 5.6 Google OR-Tools CP-SAT Strict 3-Pass Lexicographic Optimization ([`allocation_service.py`](backend/app/services/allocation_service.py))

Let $\mathcal{I}$ be eligible active incidents, $\mathcal{R}$ operational eligible resources/rescue teams with effective available unit count $A_j \in \mathbb{Z}_{>0}$, capability set $\mathcal{C}_j$ with responders/units capacity $c_{jk}$, incident demand $d_{ik} \in \mathbb{Z}_{>0}$ with priority weight $p_k$, urgency $U_i$, and feasible OSRM/fallback road duration $t_{ij} \in \mathbb{Z}_{>0}$.

**Decision Variables:**
- $x_{ij} \in \{0, 1\}$ — whether physical resource/team $j$ is assigned to incident $i$ (exists iff $\mathcal{C}_j$ matches a demand of $i$ and $(i, j)$ travel is feasible)
- $u^{\text{alloc}}_{ijk} \in \{0, \dots, A_j\}$ — units of resource $j$ serving capability $k$ at incident $i$
- $s_{ik}, u_{ik} \in \{0, \dots, d_{ik}\}$ — served and unmet capability demand

**Constraints:**

$$s_{ik} + u_{ik} = d_{ik} \qquad \forall (i, k)$$

$$\sum_{k \in \mathcal{C}_{ij}} u^{\text{alloc}}_{ijk} \ge x_{ij}, \qquad \sum_{k \in \mathcal{C}_{ij}} u^{\text{alloc}}_{ijk} \le A_j \cdot x_{ij} \qquad \forall (i, j)$$

$$\sum_{i \in \mathcal{I}} \sum_{k \in \mathcal{C}_{ij}} u^{\text{alloc}}_{ijk} \le A_j \qquad \forall j \in \mathcal{R}$$

$$s_{ik} \le \sum_{j \in \mathcal{R}: k \in \mathcal{C}_j} c_{jk} \cdot u^{\text{alloc}}_{ijk} \qquad \forall (i, k)$$

**Strict 3-Pass Lexicographic Objectives** (integer-scaled with $\text{URGENCY\_SCALE}=100$, $\text{CAP\_WEIGHT\_SCALE}=10$; time budget $T/3$ per pass, `num_search_workers = 4`):

1. **Pass 1 — Minimize Urgency-Weighted Unmet Demand ($Z_1$):**
   $$\min Z_1 = \sum_{(i,k)} \operatorname{round}(100 U_i) \cdot \operatorname{round}(10 p_k) \cdot u_{ik}$$
   Solve to $Z_1^*$, then lock constraint $Z_1 \le Z_1^*$.

2. **Pass 2 — Minimize Total Road Travel Duration ($Z_2$):**
   $$\min Z_2 = \sum_{(i,j)} t_{ij} \cdot x_{ij}$$
   Solve to $Z_2^*$, then lock constraint $Z_2 \le Z_2^*$.

3. **Pass 3 — Minimize Plan Churn over Uncommitted Previous Proposals ($Z_3$):**
   $$\min Z_3 = z^{\text{fixed}}_{\text{dropped}} + \sum_{(i,j)} \left[(1 - x_{ij})\,\mathbb{I}(x^{\text{prev}}_{ij} > 0) + x_{ij}\,\mathbb{I}(x^{\text{prev}}_{ij} = 0)\right]$$

---

## 6. Core Operational Workflows & Logics

### 6.1 End-to-End Civilian Report & Dynamic Routing Pipeline
1. **Ingestion (`POST /api/v1/reports`):** Accepts civilian/guest reports (GPS + photo + description + optional category + SOS flag). Persists `civilian_reports` durably first so hardware/API failures never lose an emergency report.
2. **Multimodal AI Classification ([`llm_provider.py`](backend/app/services/llm_provider.py)):**
   - One-Tap SOS without text/photo skips AI for immediate broadcast triage.
   - Reliable manual category + photo/text triggers **provisional fast-path dispatch** immediately while running Groq enrichment in the background (`enrich_manual_report_with_llm`).
   - Photo/text without a manual category invokes **Groq (`qwen/qwen3.8-27b`)** synchronously (stripping all citizen PII and neutralizing prompt-injection patterns).
   - **Multi-Key & Fallback Resilience:** Rotates across all 11 `GROQ_API_KEYS` on `401/403/429/5xx`, upscales `<32px` thumbnails automatically, falls back to `openai/gpt-oss-120b` for text-only, falls back to Gemini if configured, and finally uses Section 6.4 deterministic fallback (`fallback_manual_category` or `fallback_broadcast`).
3. **ST-DBSCAN & Dynamic Routing ([`routing_policy.py`](backend/app/services/routing_policy.py)):**
   - Clusters compatible incidents within adaptive space/time tolerances or creates a new incident.
   - Maps classified hazard categories dynamically against active departments' `assigned_hazard_categories[]` (with `CATEGORY_PRIMARY_DEPARTMENTS` fallback for legacy mappings).
   - **Amendments A01 & A02:** Automatically alerts **`police`** (`A01_FIRE_POLICE_ALERT`, `A02_TRANSPORT_POLICE_ALERT`, or deduplicated `A01_A02_COMBINED_POLICE_ALERT`) whenever `fire_rescue` or `transport` is notified, without auto-deploying teams.
   - **SOS & Unidentified Broadcast:** Notifies all `is_emergency_response_eligible` active departments simultaneously (including dynamically added departments).

### 6.2 Dynamic Organization & Rescue Team Sync
- **Developer Portal (`/portal/department-monitoring`):** Authorized admins create/edit/activate/deactivate departments, assign incident hazard categories, toggle emergency eligibility, and provision/assign department administrators via Supabase Auth Admin API. New departments auto-seed their `dept-{code}` internal command channel.
- **Departmental Employees (`/workspace/{dept}/employees`):** `department_admin` provisions accounts strictly within their own department (`profile` + `rescue_personnel` + Supabase Auth user), manages availability (`standby`, `available`, `on_mission`, `off_duty`, `unavailable`), and edits designations/capabilities.
- **Rescue Teams (`/workspace/{dept}/rescue-teams`):** Prevents double-booking across active teams and rejects unavailable staff. Automatically synchronizes a linked `resources` record (`resource_type = 'rescue_team'`) and capability headcount (`capacity_per_unit = available_personnel`) directly into CP-SAT + triggers optional coalesced reoptimization.

### 6.3 Mission Execution Finite State Machine (`phase4_operations_service.py`)

```mermaid
stateDiagram-v2
    [*] --> assigned : Authorize CP-SAT Plan\nOR Direct Team Assign
    assigned --> acknowledged : Responder Ack
    acknowledged --> en_route : Unit En Route
    en_route --> on_scene : Arrived / On Scene
    on_scene --> in_progress : Active Operations
    in_progress --> completed : Responder Completes
    assigned --> aborted : Unable to Respond\n(Releases Unit + Reoptimizes)
    acknowledged --> aborted : Unable to Respond
    en_route --> aborted : Unable to Respond
    completed --> [*] : Dept Verify & Close Incident\n(Releases Remaining Resources)
```

### 6.4 Real-Time Communication & Resource Transfers
- **Channels (`communication_channels` + Supabase Realtime `messages`):**
  - `dept-{code}` (`department_internal`): Direct room linking departmental command/dispatchers and their field Rescue App units (works even before mission assignment).
  - `DEPT-DM-*` (`interdepartmental`): Direct peer-to-peer department chat without needing an active incident.
  - `PRAVAH-INTERDEPT-OPS` (`interdepartmental`): Shared citywide coordination room across all active departments.
  - `INC-ROOM-{id}` (`incident_war_room`): Incident-specific multi-agency war room.
  - `MIS-TAC-{id}` (`mission_tactical`): Mission-scoped tactical channel auto-created for active assigned rescue missions.
- **Cross-Department Assistance & External Aid:** Temporary resource transfers (`POST /api/v1/coordination/resource-requests` -> approve/reject -> release back to home inventory) and External Agency confirmations (`POST /api/v1/coordination/external-requests` for NDRF, SDRF, Coast Guard, etc.).

---

## 7. Applications & Feature Matrix

### Departmental Web Portal (`12` Views — 1 Multi-Tenant Codebase)
1. **Overview:** Live workspace KPIs, active incident cards, team & notification summary.
2. **Incident Management:** Department inbox, atomic claim (`lead`), acknowledge, verify, split/merge, manual location & category overrides.
3. **Geospatial Monitoring:** Interactive MapLibre GL map (color-coded urgency pins, resource markers, live rescue units, OSRM routes, zoom/pan/inspect).
4. **Resource Management:** Physical inventory, capability capacities, incident capability demand templates & confirmation.
5. **Allocation Centre:** Trigger OSRM travel matrix & OR-Tools CP-SAT optimization, inspect unmet-demand explainability, approve/reject plans, authorize deployment, or directly assign own-dept rescue teams.
6. **Employee Management:** Scoped roster registration (via Supabase Auth Admin), role/designation/capability editing, availability & deactivation.
7. **Rescue Team Management:** Configurable team sizing, leader/member selection without double-booking, live CP-SAT sync, direct incident/work assignment.
8. **Rescue Team Tracking:** Live field mission progress timeline, GPS coordinates & stale indicator (`>300s`), mission verification, and incident closure.
9. **Interdepartmental Communication:** Dynamic peer department sidebar (including newly added agencies), direct chats, dispatch/tactical/war rooms, Supabase Realtime delivery + unread counts, incident evidence sharing.
10. **Notifications:** Live department alert feed with acknowledge & mark-read actions.
11. **Incident History:** Closed/resolved historical incident archive and audit inspection.
12. **Settings:** Authenticated responder/admin context and workspace diagnostics.

### Developer Monitoring Portal (`12` Views — Read-Only Telemetry + Org Control)
1. **Global Overview** (`Live`) | 2. **Incident Intelligence** (`Live`) | 3. **Geospatial Analytics — Cross-Department Citywide Operations Map** (`Live`) | 4. **Clustering Analysis** (`Live`) | 5. **Urgency Analysis & Weight Simulator** (`Live`) | 6. **Resource Analytics** (`Live`) | 7. **Allocation Analysis** (`Live`) | 8. **Dynamic Reallocation** (`Live`) | 9. **Scenario Simulation — Isolated CP-SAT Sandbox** (`Live`) | 10. **Department Monitoring & Dynamic Department Provisioning** (`Live`) | 11. **System Health** (`Live`) | 12. **Audit Logs** (`Live`).

### Mobile Apps (Flutter)
- **Civilian App (`frontend/civilian-app/`):** GPS/manual-pin reporting, camera image capture, hazard selection/AI classification, One-Tap SOS, `sqflite` offline submission queue, live report lifecycle tracker (**zero GIS maps**).
- **Rescue App (`frontend/rescue-app/`):** Assigned team dashboard, interactive MapLibre GL + OSRM turn-by-turn navigation & supporting team overlays, one-tap lifecycle transitions, foreground GPS telemetry streaming, backup resource requests, and real-time Department Dispatch & Tactical Comms.

---

## 8. Repository Structure

```text
Raghu/
├── .editorconfig
├── .gitattributes
├── .gitignore
├── CONTRIBUTING.md
├── README.md
├── backend/
│   ├── .dockerignore
│   ├── .env.example
│   ├── Dockerfile                     # Production Python 3.12-slim + FastAPI + OR-Tools image
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── README.md
│   ├── app/
│   │   ├── main.py                    # FastAPI app factory, CORS, request-ID middleware, /health
│   │   ├── api/
│   │   │   ├── deps.py                # Service dependency injection
│   │   │   └── v1/
│   │   │       ├── router.py          # Top-level /api/v1 router registry (15 routers)
│   │   │       ├── auth.py            # /auth/me, /auth/guest-session
│   │   │       ├── departments.py     # Dynamic departments, admins, employees, rescue teams
│   │   │       ├── reports.py         # Ingestion + civilian lifecycle
│   │   │       ├── incidents.py       # Inbox, claim, ack, verify, split/merge, close
│   │   │       ├── routing.py         # Deterministic A01/A02 routing policy evaluator
│   │   │       ├── urgency.py         # MCDA WSM engine & weight simulator
│   │   │       ├── resources.py       # Inventory & incident demand requirements
│   │   │       ├── allocations.py     # OSRM travel matrix, CP-SAT plans, human review, sandbox
│   │   │       ├── missions.py        # Deployment auth, direct team assign, FSM, GPS telemetry
│   │   │       ├── coordination.py    # Channels, messages, transfers, external agency requests
│   │   │       ├── map.py             # Role-scoped MapLibre GIS layers & context (dept/rescue/dev)
│   │   │       ├── notifications.py   # Notification inbox, read & acknowledge
│   │   │       ├── analytics.py       # Phase 2/3/4 developer telemetry & audit logs
│   │   │       ├── storage.py         # Private bucket upload & signed URLs
│   │   │       └── health.py          # DB health probe
│   │   ├── auth/                      # JWT verification, DB profile hydration, RBAC capabilities
│   │   ├── core/                      # Config (Settings, Groq/Gemini secrets), exceptions, JSON logs
│   │   ├── db/                        # SQLAlchemy engine & session lifecycle
│   │   ├── models/                    # ORM models (identity, incident, optimization, resource, coordination)
│   │   ├── schemas/                   # Pydantic v2 contracts (common, phase2, phase3, phase4, org, etc.)
│   │   └── services/                  # Domain logic, AI, ST-DBSCAN, MCDA, OSRM, OR-Tools, Org, Comms
│   └── tests/                         # Unit & integration pytest suite
├── docs/                              # Architecture, contracts, schema, and phase completion reports
├── frontend/
│   ├── civilian-app/                  # Flutter civilian reporter + One-Tap SOS app
│   ├── rescue-app/                    # Flutter universal rescue responder app
│   ├── departmental-portal/           # React + Vite + Vercel multi-tenant command portal
│   ├── developer-portal/              # React + Vite + Vercel developer monitoring portal
│   └── shared/                        # Shared TypeScript contracts, error utilities & design tokens
└── infrastructure/
    └── supabase/
        ├── apply_migrations.py        # Idempotent PostgreSQL migration runner
        ├── config.toml
        └── migrations/                # Authoritative SQL schema migrations 0001 through 0023
```

---

## 9. API Modules & Live Documentation

FastAPI automatically generates interactive Swagger UI, ReDoc, and OpenAPI v3 specifications (`76` registered endpoints):

- **Swagger UI:** `/docs` (e.g., `http://127.0.0.1:8000/docs` or `https://raghu-6jz4.onrender.com/docs`)
- **ReDoc:** `/redoc`
- **OpenAPI JSON:** `/api/v1/openapi.json`

### Route Group Summary (`/api/v1`)
- **Health & Auth:** `/health`, `/api/v1/health/database`, `/api/v1/auth/me`, `/api/v1/auth/guest-session`
- **Organization & Teams:** `/api/v1/departments`, `/api/v1/departments/admin/all`, `/api/v1/departments/employees`, `/api/v1/departments/rescue-teams`
- **Ingestion & Incidents:** `/api/v1/reports*`, `/api/v1/incidents*` (`claim`, `acknowledge`, `verify`, `location`, `classification`, `supporting-departments`, `merge`, `split`, `close`), `/api/v1/routing/evaluate`
- **Urgency & Resources:** `/api/v1/urgency*` (`config`, `rankings`, `assess`, `history`, `simulate`), `/api/v1/resources*`
- **Optimization & Missions:** `/api/v1/allocations*` (`travel-matrix`, `optimize`, `plans`, `compare`, `review`, `sandbox/run`), `/api/v1/missions*` (`authorize-plan/{id}`, `assign-team`, `status`, `telemetry`, `verify-complete`)
- **GIS & Analytics:** `/api/v1/map/departmental/context`, `/api/v1/map/departmental/layers`, `/api/v1/map/rescue/context`, `/api/v1/map/rescue/missions/{id}`, `/api/v1/map/developer/layers`, `/api/v1/analytics/*`
- **Coordination & Storage:** `/api/v1/coordination/channels*`, `/api/v1/coordination/resource-requests*`, `/api/v1/coordination/external-requests*`, `/api/v1/notifications*`, `/api/v1/storage/objects*`

---

## 10. Local Setup, Migrations & Deployment

### 10.1 Backend Setup (`backend/`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
Copy-Item .env.example .env
```

Populate `backend/.env` with your authorized keys (never commit `.env`):
- **Database & Auth:** `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY` / `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`
- **CORS:** `CORS_ALLOWED_ORIGINS` and optional `CORS_ALLOW_ORIGIN_REGEX=^https://.*\.vercel\.app$`
- **Groq AI (Primary):** `LLM_PROVIDER=auto`, `GROQ_API_KEY` / `GROQ_API_KEYS`, `GROQ_MODEL=qwen/qwen3.8-27b`, `GROQ_TEXT_FALLBACK_MODEL=openai/gpt-oss-120b`
- **OSRM:** `OSRM_BASE_URL=https://router.project-osrm.org`

Apply migrations `0001`–`0023`:

```powershell
.\.venv\Scripts\python.exe ..\infrastructure\supabase\apply_migrations.py
```

Run the API server:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 10.2 Web Portals (`departmental-portal` & `developer-portal`)

```powershell
# Departmental Portal (http://localhost:3000)
cd frontend\departmental-portal
Copy-Item .env.example .env
npm install
npm run dev -- --host 0.0.0.0 --port 3000

# Developer Monitoring Portal (http://localhost:5174)
cd frontend\developer-portal
Copy-Item .env.example .env
npm install
npm run dev -- --host 0.0.0.0 --port 5174
```

### 10.3 Mobile Applications (Flutter)

```powershell
# Civilian App
cd frontend\civilian-app
Copy-Item .env.example .env
flutter pub get
flutter build apk --release --dart-define-from-file=.env

# Universal Rescue Team App
cd frontend\rescue-app
Copy-Item .env.example .env
flutter pub get
flutter build apk --release --dart-define-from-file=.env
```

### 10.4 Cloud Deployment Architecture
- **Frontend (Vercel):** Both web portals deploy from `main` via `frontend/*/vercel.json` (`VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY`).
- **Backend (Render):** Deploys from `main` with **Root Directory** `backend` using [`backend/Dockerfile`](backend/Dockerfile). Configure `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, `CORS_ALLOW_ORIGIN_REGEX`, `LLM_PROVIDER=auto`, `GROQ_MODEL=qwen/qwen3.8-27b`, and `GROQ_API_KEYS` in Render Environment Variables.

---

## 11. Testing & Verification

| Component | Test Command | Scope Covered |
| :--- | :--- | :--- |
| **Backend (`pytest`)** | `.\.venv\Scripts\python.exe -m pytest -v` | Config & secret masking, startup & CORS, RBAC capabilities, A01/A02 policy rules, Groq/Gemini/fallback AI + prompt injection defense, ST-DBSCAN + dHash, MCDA WSM, OR-Tools CP-SAT lexicographic passes, OSRM fallback, Phase 4 org/comms/missions. |
| **Departmental Portal** | `npm run build && npm test` | TypeScript compilation (`tsc -b`), production Vite bundle, Vitest UI & RBAC/workflow integration specs. |
| **Developer Portal** | `npm run build && npm test` | TypeScript compilation, Vite bundle, Recharts/MapLibre/simulation UI Vitest specs. |
| **Flutter Apps** | `flutter analyze --no-fatal-infos` | Static Dart/Flutter lint & type analysis across Civilian and Rescue applications. |

---

## 12. Project Documentation Index

- [Backend & Platform Architecture](docs/architecture.md)
- [Frontend Architecture & Design System](docs/frontend-architecture.md)
- [Database Schema & Migrations](docs/database-schema.md)
- [Shared API Contracts](docs/api-contracts.md)
- [Subphase 1.1 Report](docs/subphase-1.1-report.md) & [Amendment Report](docs/subphase-1.1-amendment-report.md)
- [Subphase 1.2 Report](docs/subphase-1.2-report.md) & [Subphase 1.3 Report](docs/subphase-1.3-report.md)
- [Phase 1 Report](docs/phase-1-completion-report.md) & [Amendments Report](docs/phase-1-amendments-report.md)
- [Phase 2 Completion Report](docs/phase-2-completion-report.md)
- [Phase 3 Completion Report](docs/phase-3-completion-report.md)
- [Parallel Development Workflow](CONTRIBUTING.md)
