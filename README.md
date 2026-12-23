<div align="center">

# PRAVAH
### Priority-based Resource Allocation through Visual Analysis of Hazards

*Multi-Agency Emergency Intelligence, Multimodal AI Triage, Spatiotemporal Clustering, MCDA Urgency Scoring & Google OR-Tools CP-SAT Dispatch Platform for **Visakhapatnam***

[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](backend/Dockerfile)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.168.4-009688?style=for-the-badge&logo=fastapi&logoColor=white)](backend/requirements.txt)
[![React](https://img.shields.io/badge/React-18.3%20%2B%20Vite%206-61DAFB?style=for-the-badge&logo=react&logoColor=black)](frontend/departmental-portal/package.json)
[![Flutter](https://img.shields.io/badge/Flutter-3.x%20(Dart%203.12)-02569B?style=for-the-badge&logo=flutter&logoColor=white)](frontend/rescue-app/pubspec.yaml)
[![Supabase](https://img.shields.io/badge/Supabase-Postgres%20%2B%20PostGIS%20%2B%20Realtime-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)](infrastructure/supabase/)
[![OR-Tools](https://img.shields.io/badge/OR--Tools-CP--SAT%209.15-4285F4?style=for-the-badge)](backend/app/services/allocation_service.py)
[![Groq](https://img.shields.io/badge/Groq-Qwen3.8--27B%20Vision-F55036?style=for-the-badge)](backend/app/services/llm_provider.py)
[![MapLibre](https://img.shields.io/badge/MapLibre-GL%20GIS-396CB9?style=for-the-badge)](frontend/departmental-portal/package.json)

---

**Unified Documentation Hub** — Merges platform architecture, backend core, multi-tenant web portals, Flutter mobile apps, shared contracts, replaceable branding guides, SQL schema migrations (`0001`–`0023`), mathematical formulations, and operational workflows into one structured guide.

[Architecture](#2-system-architecture) • [Workflows & Flowcharts](#3-end-to-end-operational-workflows) • [Mathematical Models](#4-mathematical-models--algorithms) • [Logical & Data Models](#5-logical-models--database-schema) • [Apps & Modules](#6-consolidated-component-guides) • [API & Setup](#8-api-endpoints--setup)

</div>

---

## 1. Executive Overview

**PRAVAH** solves multi-agency emergency fragmentation in Visakhapatnam by connecting citizens, field rescue squads, departmental command dispatchers, and citywide reliability monitors on a single real-time platform:

| Layer | Application / Directory | Purpose & Design Constraint |
| :--- | :--- | :--- |
| **Backend Core** | [`backend/`](backend/) | Centralized FastAPI `/api/v1` service (`76` endpoints), RBAC, Groq multimodal AI, ST-DBSCAN, MCDA WSM, OSRM, Google OR-Tools CP-SAT, org/team provisioning, and realtime comms. |
| **Departmental Web Portal** | [`frontend/departmental-portal/`](frontend/departmental-portal/) | **Single multi-tenant React codebase** powering all active Visakhapatnam departments (`/workspace/{dept_code}/*`), dynamically unlocking new agencies created in the Developer Portal. |
| **Developer Monitoring Portal** | [`frontend/developer-portal/`](frontend/developer-portal/) | System observability, cross-department citywide GIS telemetry, MCDA weight simulator, isolated CP-SAT sandbox, audit viewer, and dynamic department administration. |
| **Universal Rescue App** | [`frontend/rescue-app/`](frontend/rescue-app/) | **Single shared Flutter app** for all field teams across all departments (MapLibre route navigation, live GPS tracking, mission FSM transitions, department & tactical comms, backup requests). |
| **Civilian Hazard App** | [`frontend/civilian-app/`](frontend/civilian-app/) | Flutter citizen & guest emergency reporter (camera capture, GPS validation, AI-assisted classification, One-Tap SOS, offline `sqflite` sync, live status lifecycle — **strictly zero maps**). |
| **Shared Frontend Kit** | [`frontend/shared/`](frontend/shared/) | Canonical TypeScript DTO contracts (`pravah-contracts.ts`), normalized API error parsers, Tailwind design tokens, and replaceable SVG branding assets. |
| **Data & Auth Infra** | [`infrastructure/supabase/`](infrastructure/supabase/) | `35` PostgreSQL + PostGIS tables (`0001`–`0023`), Row-Level Security (RLS), Supabase Auth triggers, Private Storage buckets, and `supabase_realtime` publication. |

> [!IMPORTANT]
> **Safety & Privacy First:** Automated classification, `A01`/`A02` Police co-alerting, and OR-Tools CP-SAT optimization (`creates_rescue_mission = False`) **never automatically deploy rescue units**. Field deployment requires explicit departmental authorization (`authorize-plan` or direct `assign-team`). Citizen apps contain **zero maps** and **zero fleet telemetry**.

---

## 2. System Architecture

### 2.1 High-Level Platform & Deployment Topology

```mermaid
flowchart LR
    subgraph Clients["Client Layer (Vercel & Android / Web)"]
        CIV["Civilian Mobile App\nFlutter · Camera + GPS + SOS\nZero Maps Policy"]
        RES["Universal Rescue App\nFlutter · All Active Depts\nMapLibre + Telemetry + Comms"]
        DEPT["Departmental Command Portal\nReact + Vite · Multi-Tenant\n/workspace/:deptCode/*"]
        DEV["Developer Monitoring Portal\nReact + Vite · Telemetry + Org\n/portal/*"]
    end

    subgraph API["Centralized FastAPI Core (Render · Docker Python 3.12)"]
        GW["FastAPI /api/v1\nPydantic v2 + Request ID\nServer-Authoritative RBAC"]
        PIPE["Intelligence Pipeline\nIngestion · Clustering · Routing"]
        AI["Groq AI Engine\nQwen3.8-27B + GPT-OSS-120B\n11-Key Pool + Policy Fallback"]
        SOLVER["Decision Engine\nMCDA WSM + OSRM Matrix\n3-Pass OR-Tools CP-SAT"]
        ORG["Org & Field Orchestrator\nDepts · Staff · Teams · Missions\nGIS Layers · Tactical Chat"]
    end

    subgraph Infra["Supabase & External APIs"]
        DB["Supabase PostgreSQL + PostGIS\n35 Tables · Strict RLS · Advisory Locks"]
        AUTH["Supabase Auth + Admin API\nJWT + Provisioning"]
        STOR["Supabase Private Storage\nSigned Media URLs"]
        RT["Supabase Realtime CDC\nMessages · Missions · Alerts · GPS"]
        GROQ["Groq Cloud API\nPrimary Multimodal AI"]
        OSRM["OSRM Driving Router\nRoad Time + Polylines"]
    end

    CIV -->|"HTTPS / Multipart + JWT"| GW
    RES -->|"HTTPS + GPS Updates"| GW
    DEPT -->|"HTTPS + JWT"| GW
    DEV -->|"HTTPS + JWT"| GW

    DEPT <-->|"Realtime WebSocket"| RT
    RES <-->|"Realtime WebSocket"| RT

    GW --> PIPE
    GW --> ORG
    PIPE --- AI
    PIPE --- SOLVER

    AI -->|"Vision + Text"| GROQ
    SOLVER -->|"Road Duration + Geometry"| OSRM
    API_DB["SQLAlchemy 2.1 + psycopg3"]
    GW --- API_DB
    API_DB --> DB
    GW --> AUTH
    GW --> STOR
    DB --> RT
```

### 2.2 Role-Based GIS & Data Isolation Boundaries (Amendment A03)

```text
+---------------------------------------------------------------------------------------------------+
|                             AMENDMENT A03 ACCESS & GIS PRIVACY BOUNDARY                           |
+------------------------+--------------------+--------------------+--------------------------------+
| Application            | Interactive GIS    | Team GPS / Routes  | Primary Data Boundaries        |
+------------------------+--------------------+--------------------+--------------------------------+
| Civilian Mobile App    | NONE (Strictly Off)| Forbidden          | Own reports & lifecycle status |
| Universal Rescue App   | MapLibre (Scoped)  | Own + Coop Teams   | Assigned team missions & comms |
| Departmental Portal    | MapLibre (Dept)    | Own Dept Units     | Own/Supporting/Broadcast scope |
| Developer Portal       | MapLibre (Citywide)| Read-Only Snapshot | Citywide telemetry; NO PII     |
+------------------------+--------------------+--------------------+--------------------------------+
```

---

## 3. End-to-End Operational Workflows

### 3.1 Hazard Ingestion, Multimodal AI, ST-DBSCAN & Dynamic Routing

```mermaid
flowchart TD
    A["Citizen or Guest Submits Report\nGPS + Optional Photo + Text + Category + SOS"] --> B["Persist Raw Record First\ncivilian_reports table (Durable Save)"]
    B --> C["Geospatial Boundary Check\nHaversine + Visakhapatnam GeoJSON Polygon"]
    C --> D{"Submission Path?"}

    D -->|"One-Tap SOS Only"| E["Deterministic SOS Broadcast\nseverity = critical · requires_review = true"]
    D -->|"Manual Category + Media"| F["Fast-Path Provisional Dispatch\nImmediate Alert + Background Groq Enrichment"]
    D -->|"Photo or Text Without Category"| G["Groq Cloud AI Invocation\nQwen3.8-27B Vision (Upscale >=32px + PII Strip)"]

    G --> H{"Groq 11-Key Pool Succeeds?"}
    H -->|"Yes (429/5xx Auto-Rotates Key)"| I["Validated Hazard JSON\nprimary_category + suggested_depts"]
    H -->|"No (All Keys / Models Fail)"| J["Secondary Gemini Fallback ->\nSection 6.4 Policy Fallback Matrix"]

    E --> K["Acquire PostGIS Cell Advisory Lock\n~500m grid lock prevents fork races"]
    F --> K
    I --> K
    J --> K

    K --> L["Adaptive ST-DBSCAN Evaluation\nSpatial + Temporal + Compatibility + Jaccard + dHash"]
    L -->|"Match >= threshold"| M["Merge Report into Existing Incident\nIncrement report_count · Notify ONLY New Depts"]
    L -->|"No Match"| N["Create New Incident\nInitial Status: awaiting_claim or classified"]

    M --> O["Dynamic Department Resolver + Rules A01 & A02"]
    N --> O

    O --> P{"Fire or Transport Notified?"}
    P -->|"Yes"| Q["Auto-Add Police Supporting Alert\nDeduplicated via uq_notifications_dedup_key"]
    P -->|"No"| R["Dispatch Primary / Broadcast Targets"]
    Q --> R
    R --> S["Insert Deduplicated Notifications + Realtime Broadcast\n(auto_deploy_rescue_teams = False)"]
```

### 3.2 Dynamic Organization, CP-SAT Team Sync & Lexicographic Allocation

```mermaid
flowchart LR
    subgraph Org["1. Dynamic Org & Personnel Setup"]
        DEV["Developer Portal\nCreate Active Dept + Hazard Categories\nProvision Dept Admin Account"]
        EMP["Dept Portal: Employees\nStrict Own-Dept Registration\nRole, Designation, Capabilities, Duty Status"]
        TEAM["Dept Portal: Rescue Teams\nSelect Available Staff & Leader\nBlock Double-Booking"]
        DEV --> EMP --> TEAM
    end

    subgraph Sync["2. CP-SAT Resource Synchronization"]
        RES["Sync Linked Resource Row\nresource_type = rescue_team\navailable_quantity = 1 or 0"]
        CAP["Sync Capability Capacity\ncapacity_per_unit = available_personnel"]
        TEAM --> RES --> CAP
    end

    subgraph Solve["3. Strict 3-Pass Lexicographic Solver"]
        WSM["MCDA WSM Urgency Score\nU = 100 * sum(w_k * x_k)"]
        MAT["OSRM Road Travel Matrix\nLive /table or 1.35x Haversine Fallback"]
        P1["Pass 1: Minimize Z1\nUrgency-Weighted Unmet Demand"]
        P2["Pass 2: Minimize Z2\nTotal Road Travel Seconds (t_ij)"]
        P3["Pass 3: Minimize Z3\nUnnecessary Churn vs Prior Plans"]
        WSM --> P1
        MAT --> P1
        CAP --> P1
        P1 -->|"Lock Z1 <= Z1*"| P2 -->|"Lock Z2 <= Z2*"| P3
    end

    subgraph Human["4. Human Authorization"]
        REV["Department Plan Review\nApprove / Reject + Explainability"]
        EXEC["Authorize Plan OR\nDirect Assign Rescue Team"]
        P3 --> REV --> EXEC
    end
```

### 3.3 Mission Execution Finite State Machine (FSM)

```mermaid
stateDiagram-v2
    [*] --> assigned : Plan Authorized or Direct Rescue Team Assign
    assigned --> acknowledged : Unit Acknowledges
    assigned --> aborted : Unable to Respond
    acknowledged --> en_route : Depart Station
    acknowledged --> aborted : Unable to Respond
    en_route --> on_scene : Arrived / On Scene
    en_route --> aborted : Unable to Respond
    on_scene --> in_progress : Active Mitigation
    in_progress --> completed : Field Work Complete
    aborted --> [*] : Releases Unit and Triggers Reoptimization
    completed --> [*] : Dept Verifies Complete and Closes Incident
```

### 3.4 Bidirectional Field & Interdepartmental Realtime Comms

```mermaid
sequenceDiagram
    autonumber
    participant RES as Rescue App (Field Unit)
    participant API as FastAPI Coordination API
    participant PG as Supabase PostgreSQL
    participant RT as Supabase Realtime CDC
    participant DEPT as Departmental Portal

    RES->>API: POST /api/v1/coordination/channels/ensure (department_internal)
    API->>PG: Upsert dept-{code} + enroll active department & rescue profiles
    API-->>RES: Return ChannelOverviewResponse (plus active mission tactical rooms)

    RES->>API: POST /api/v1/coordination/channels/{cid}/messages
    API->>PG: Insert public.messages & notify recipients
    PG-->>RT: Postgres INSERT event on messages
    RT-->>DEPT: Live message & unread badge push
    RT-->>RES: Realtime confirmation & message append

    DEPT->>API: POST /api/v1/coordination/channels/{cid}/messages
    API->>PG: Insert public.messages
    PG-->>RT: Postgres INSERT event
    RT-->>RES: Instant delivery to field responder
```

---

## 4. Mathematical Models & Algorithms

All formulas match the exact backend implementations under [`backend/app/services/`](backend/app/services/).

### 4.1 Geospatial Haversine Screening ([`geospatial_service.py`](backend/app/services/geospatial_service.py))

For WGS84 coordinates $(\phi_1, \lambda_1)$ and $(\phi_2, \lambda_2)$ in radians with mean Earth radius $R = 6371.0\text{ km}$:

$$a = \sin^2\!\left(\frac{\phi_2 - \phi_1}{2}\right) + \cos(\phi_1)\cos(\phi_2)\sin^2\!\left(\frac{\lambda_2 - \lambda_1}{2}\right)$$

$$d_{\text{hav}}(\text{km}) = 2 R \arcsin\!\left(\sqrt{\min(1, \max(0, a))}\right)$$

Coordinates are checked against the active Visakhapatnam polygon GeoJSON (`Shapely`/`GeoPandas` + PostGIS `ST_DWithin`). Out-of-bounds incidents are tagged `outside_city_boundary = true` rather than dropped.

### 4.2 OSRM Road Matrix & Haversine Tortuosity Fallback ([`osrm_service.py`](backend/app/services/osrm_service.py))

- **Primary (`osrm_live`):** Driving durations and polyline GeoJSON fetched from OSRM and cached in `route_travel_estimates` (`TTL = 30 min`).
- **Fallback (`fallback_haversine_estimate`):** When OSRM is unreachable, computes non-zero conservative urban road duration using tortuosity factor $\tau = 1.35$, average speed $v = 35.0\text{ km/h}$, and minimum floor $t_{\min} = 60\text{ s}$:

$$d_{\text{road}} = 1.35 \cdot d_{\text{hav}}(\text{km}), \qquad t_{ij} = \max\!\left(60,\; \operatorname{round}\!\left(\frac{d_{\text{road}}}{35.0} \times 3600\right)\right)\text{ s}$$

Pairs exceeding `OSRM_MAX_TRAVEL_SECONDS` (`3600 s` default) are flagged infeasible and excluded from CP-SAT assignment variables.

### 4.3 Perceptual 64-bit Image `dHash` & Adaptive ST-DBSCAN ([`clustering_service.py`](backend/app/services/clustering_service.py))

1. **Perceptual Visual Hashing:** Images convert to grayscale and bilinearly downsample to $9 \times 8$. Adjacent pixel comparisons $b_{r,c} = \mathbb{I}(P_{r,c} > P_{r,c+1})$ yield a 64-bit hex fingerprint:
   $$S_{\text{vis}} = \max\!\left(0.0,\; 1.0 - \frac{\operatorname{popcount}(h_a \oplus h_b)}{64.0}\right)$$
2. **Tokenized Jaccard Text Similarity:** $S_{\text{text}} = \frac{|T_a \cap T_b|}{|T_a \cup T_b|}$ after stopword filtering (or `0.5` neutral prior when optional text is empty).
3. **GPS-Adaptive Spatial Tolerance:** $T_{\text{spatial}}(c) = T_{\text{base}}(c) + \min(E_{\max}(c), 0.5 \cdot a_{\text{GPS}})$, using category presets (`medical_emergency`: `120 m`/`30 min`, `traffic_accident`: `150 m`/`30 min`, `fire`: `350 m`/`60 min`, `power_outage`: `300 m`/`60 min`, `explosion` & `laboratory_industrial_fire`: `500 m`/`90 min`, default: `250 m`/`45 min`).
4. **Category Compatibility ($C \in \{1.0, 0.78, 0.35, 0.0\}$):** Exact match (`1.0`), operational hazard group (`0.78`), `other` (`0.35`), unrelated categories (`0.0` hard block against false proximity merges).
5. **Composite Clustering Score:**
   $$S_{\text{cluster}} = \begin{cases} 0.35 C + 0.25 S_{\text{spatial}} + 0.15 S_{\text{temp}} + 0.15 S_{\text{text}} + 0.10 S_{\text{vis}} & \text{if dHash present} \\ 0.40 C + 0.25 S_{\text{spatial}} + 0.15 S_{\text{temp}} + 0.20 S_{\text{text}} & \text{otherwise} \end{cases}$$

### 4.4 MCDA Weighted Sum Model (WSM) Urgency Engine ([`urgency_service.py`](backend/app/services/urgency_service.py))

Five criteria scaled cleanly to $[0, 1]$ (`S, L, P, E = raw / 5` for `{1..5}` scales; waiting factor $W = \min(\Delta t_{\text{min}} / T_{\text{ref}}, 1)$ with default $T_{\text{ref}} = 60\text{ min}$) using default weights $w_S=0.35,\; w_L=0.30,\; w_P=0.15,\; w_E=0.10,\; w_W=0.10$:

$$U = 100 \cdot \left(0.35 S + 0.30 L + 0.15 P + 0.10 E + 0.10 W\right) \in [0, 100]$$

Missing factors (`None`) are **never treated as zero**: they are recorded in `unknown_factors`, flagged `is_complete = False`, and known weights are proportionally renormalized over $\mathcal{K}$ via $w'_k = w_k / \sum_{m \in \mathcal{K}} w_m$.

```text
Urgency Tier Scale (Prototype Policy Thresholds):
  0 ────────── 25 ────────── 50 ────────── 75 ────────── 100
  │    Low     │  Moderate   │    High     │   Critical   │
```

### 4.5 Google OR-Tools CP-SAT 3-Pass Lexicographic Optimization ([`allocation_service.py`](backend/app/services/allocation_service.py))

- **Variables:** Binary dispatch $x_{ij} \in \{0, 1\}$, capability allocation $u^{\text{alloc}}_{ijk} \in \mathbb{Z}_{\ge 0}$, served/unmet demand $s_{ik}, u_{ik} \in \mathbb{Z}_{\ge 0}$.
- **Hard Constraints:**
  $$s_{ik} + u_{ik} = d_{ik}, \qquad \sum_{k} u^{\text{alloc}}_{ijk} \in [x_{ij},\; A_j x_{ij}], \qquad \sum_{i,k} u^{\text{alloc}}_{ijk} \le A_j, \qquad s_{ik} \le \sum_{j} c_{jk} u^{\text{alloc}}_{ijk}$$
- **Strict 3-Pass Objective Sequence** (`URGENCY_SCALE = 100`, `CAP_WEIGHT_SCALE = 10`, timeout budget $T/3$ per pass, `num_search_workers = 4`):
  1. **Minimize $Z_1$:** $\sum_{(i,k)} \operatorname{round}(100 U_i)\cdot\operatorname{round}(10 p_k)\cdot u_{ik}$ (urgency-weighted unmet demand), then lock $Z_1 \le Z_1^*$.
  2. **Minimize $Z_2$:** $\sum_{(i,j)} t_{ij} x_{ij}$ (road travel duration in seconds), then lock $Z_2 \le Z_2^*$.
  3. **Minimize $Z_3$:** $\sum_{(i,j)} |x_{ij} - x^{\text{prev}}_{ij}|$ (linearized churn over prior uncommitted plans).

---

## 5. Logical Models & Database Schema

### 5.1 Entity-Relationship Model (`35` PostgreSQL + PostGIS Tables)

```mermaid
erDiagram
    roles ||--o{ profiles : "authorizes"
    departments ||--o{ profiles : "employs"
    departments ||--o{ rescue_teams : "manages"
    rescue_teams ||--o{ rescue_personnel : "assigns"
    profiles ||--o| rescue_personnel : "responder"
    rescue_teams ||--o| resources : "syncs 1-unit resource"

    profiles ||--o{ civilian_reports : "reports"
    incidents ||--o{ incident_report_associations : "clusters"
    civilian_reports ||--o{ incident_report_associations : "associates"
    incidents ||--o{ incident_classifications : "records"
    incidents ||--o{ incident_claims : "atomic active lead"
    incidents ||--o{ incident_department_states : "dept inbox"
    incidents ||--o{ supporting_department_assignments : "co-alerts"

    incidents ||--o{ urgency_assessment_records : "scores"
    incidents ||--o{ incident_resource_requirements : "demands"
    resources ||--o{ resource_capabilities : "capacities"
    allocation_plans ||--o{ allocation_assignments : "solves"
    allocation_assignments ||--o| rescue_missions : "dispatches"
    rescue_teams ||--o{ rescue_missions : "executes"
    rescue_missions ||--o{ mission_updates : "FSM logs"
    rescue_missions ||--o{ location_updates : "GPS tracks"

    communication_channels ||--o{ channel_memberships : "members"
    communication_channels ||--o{ messages : "chat logs"
    departments ||--o{ notifications : "alert inbox"
```

### 5.2 Complete SQL Migration Registry (`infrastructure/supabase/migrations/0001`–`0023`)

| Migration | Scope & Objects Created / Updated |
| :--- | :--- |
| `0001_extensions_and_types.sql` | Enables `pgcrypto`, `postgis`; adds `set_updated_at()` trigger and domain PostgreSQL enums. |
| `0002_identity_and_organization.sql` | `roles`, `departments`, `profiles` (`uq_profiles_email_nonnull`), `rescue_teams` (`uq_rescue_teams_dept_code`), `rescue_personnel` (`profile_id UNIQUE`, `uq_rescue_personnel_dept_badge`). |
| `0003_incident_intelligence.sql` | `civilian_reports`, `incidents`, `incident_report_associations`, `incident_classifications`, `incident_claims` (`uq_active_incident_claim`), `supporting_department_assignments`. |
| `0004_resource_management.sql` | `resources`, `resource_capabilities`, `incident_resource_requirements`, `resource_availability_records`, `resource_requests`, `external_resource_requests`. |
| `0005_optimization_and_deployment.sql` | `urgency_configurations`, `urgency_assessment_records`, `allocation_plans`, `allocation_assignments`, `rescue_missions`, `mission_updates`, `location_updates`. |
| `0006_coordination_and_monitoring.sql` | `communication_channels`, `channel_memberships`, `messages`, `notifications`, `audit_records`. |
| `0007_seed_reference_data.sql` | Reference roles, core Visakhapatnam agencies, and initial urgency template. |
| `0008_amendment_schema_and_enums.sql` | SOS fields, optional photo/text, location accuracy/correction columns, LLM metadata, `alert_scope`. |
| `0009_amendment_departments_and_deactivation.sql` | Standardizes the 5 finalized Visakhapatnam departments cleanly. |
| `0010_supabase_auth_profiles_and_rls.sql` | `auth.users` signup sync (`civilian` default), self-escalation guard, RLS policies across domain tables. |
| `0011_storage_and_realtime_setup.sql` | Private storage buckets (`pravah-incident-media`, `pravah-incident-documents`) & `supabase_realtime` publication. |
| `0012_seed_simulated_operational_data.sql` | `is_simulated` flags + representative simulated teams, inventory, hazards, and demands. |
| `0013_fix_rls_recursion_and_realtime.sql` | Non-recursive `SECURITY DEFINER` RLS helpers + `REPLICA IDENTITY FULL` on realtime tables. |
| `0014_fix_profile_guard_trigger.sql` | `SECURITY INVOKER` profile privilege guard blocking client role/department tampering. |
| `0015_phase1_consolidated_amendments.sql` | A01/A02 routing provenance + `uq_notifications_dedup_key` + A03 hardened GIS/telemetry RLS policies. |
| `0016_refine_mission_and_team_dept_rls.sql` | `department_has_operational_incident_link` tightening external department mission/team visibility. |
| `0017_phase2_incident_intelligence.sql` | Extends enums (`laboratory_industrial_fire`, `explosion`, `public_safety`); adds `incident_department_states`, `incident_processing_events`, `intelligence_policies`. |
| `0018_phase2_seed_policies_and_scenarios.sql` | Visakhapatnam boundary GeoJSON & category-adaptive ST-DBSCAN tolerances seed. |
| `0019_phase3_urgency_osrm_allocation.sql` | Adds `hazard_demand_templates`, `route_travel_estimates`, `allocation_human_reviews`, `simulation_scenarios`. |
| `0020_phase3_seed_scorable_demo.sql` | Activates MCDA v2 WSM config, capability templates & Phase 3 demo scenarios. |
| `0021_phase4_operational_workflows.sql` | Phase 4 mission route geometry, plan linkage, transfer tracking, incident closure columns & channel RLS. |
| `0022_dynamic_departments_teams.sql` | Dynamic department `assigned_hazard_categories[]`, `is_emergency_response_eligible`, employee/team CP-SAT linkage & RLS. |
| `0023_developer_department_management_rls.sql` | Aligns `public.departments` RLS with `developer_analyst`, `developer_monitor`, and `system_admin`. |

### 5.3 Server-Authoritative RBAC Matrix ([`backend/app/auth/types.py`](backend/app/auth/types.py))

| Role | Scope | Exclusive Permissions Highlights |
| :--- | :--- | :--- |
| `civilian` | `civilian` | `report:submit`, `report:read_own`, `location:submit_report`, `storage:upload_own` |
| `rescue_personnel` | `rescue` | `rescue_team:read_own`, `mission:read_assigned`, `mission:update_assigned`, `map:view_rescue`, `location:stream_own`, `channel:participate_assigned` |
| `department_officer` / `dispatcher` / `operator` | `department` | `incident:*`, `urgency:assess`, `resource:manage_department`, `department:manage_teams`, `allocation:generate/review`, `mission:dispatch_department`, `map:view_departmental`, `channel:participate` |
| `department_admin` | `department` | All responder capabilities **+** `department:manage_employees`, `allocation:approve_department`, `audit:read_department` (own dept only) |
| `developer_analyst` / `developer_monitor` | `developer` | `admin:manage_departments`, `incident:read_analytical`, `allocation:read_analytical`, `simulation:run`, `analytics:read_geospatial_aggregates`, `audit:read_analytical` |
| `system_admin` | `system` | All cross-department administrative, allocation approval, org, employee, team, and audit capabilities |

---

## 6. Consolidated Component Guides

*(Merged from `backend/README.md`, `frontend/*/README.md`, `frontend/shared/README.md`, `frontend/shared/branding/README.md`, and `infrastructure/supabase/README.md`.)*

### 6.1 Centralized FastAPI Backend ([`backend/`](backend/))
- **Stack:** Python `3.12+` (`python:3.12-slim`), FastAPI `0.168.4`, Pydantic v2 `2.14.4`, SQLAlchemy `2.1.10`, `psycopg 3.3.10`, OR-Tools `9.15.6755`, GeoPandas `1.2.1`, Shapely `2.2.0`, Pillow `13.0.0`, PyJWT `2.15.1`, Supabase SDK `2.34.3`, `uvicorn 0.58.0`, `pytest 9.2.0`.
- **Groq AI Multimodal Pipeline:** Primary engine uses Groq `qwen/qwen3.8-27b` (rotating sequentially through all configured `GROQ_API_KEYS` on `401/403/429/5xx`, auto-upscaling `<32px` images), falls back to `openai/gpt-oss-120b` on text-only reports, optional secondary Gemini (`gemini-2.5-flash`), and Section 6.4 deterministic routing fallback.
- **Package Map:** `app/main.py` -> `api/v1/*` (`15` routers) -> `services/*` (`17` domain services) -> `models/*`, `schemas/*`, `auth/*`, `core/*`, `db/*`.

### 6.2 Departmental Command Web Portal ([`frontend/departmental-portal/`](frontend/departmental-portal/))
- **Stack:** React `18.3.1`, TypeScript `5.7.2`, Vite `6.0.7`, Tailwind CSS `3.4.17`, React Router `6.28.0`, TanStack Query `5.62.0`, Axios `1.7.9`, MapLibre GL `6.23.1`, Supabase JS `2.49.1`, Vitest `2.1.8`.
- **Workspaces (`12` views in 1 multi-tenant codebase):**
  - Core defaults (`police`, `fire_rescue`, `medical_health`, `transport`, `power_epdcl`) **plus** any dynamic department created in the Developer Portal (`/workspace/{dept_code}/*`). URL tampering across departments returns `403 Workspace Authorization Rejected`.
  - **Views:** Overview · Incident Management · Geospatial Monitoring (MapLibre) · Resource Management · Allocation Centre (CP-SAT + Direct Team Dispatch) · Employee Management (Own-Dept Roster + Auth Provisioning) · Rescue Team Management (Builder + CP-SAT Capacity Sync) · Rescue Team Tracking · Interdepartmental Communication (`dept-{code}`, Direct DMs, War Rooms, Realtime + unread counts) · Notifications · Incident History · Settings.

### 6.3 Developer Monitoring Web Portal ([`frontend/developer-portal/`](frontend/developer-portal/))
- **Stack:** React `18.3.1`, TypeScript `5.7.2`, Vite `6.0.7`, Tailwind CSS, TanStack Query, MapLibre GL `6.23.1`, Recharts `3.11.3`, Supabase JS `2.49.1`, Vitest `2.1.8`.
- **Access Model:** Restricted strictly to `developer_analyst`, `developer_monitor`, and `system_admin` (`403 Developer Portal Access Denied` otherwise). Read-only analytical telemetry without citizen PII or tactical dispatch controls.
- **Views (`12` Live Consoles):** Global Overview · Incident Intelligence · Geospatial Analytics (Cross-Department Citywide MapLibre Operations Map) · Clustering Analysis · Urgency Analysis & Weight Simulator · Resource Analytics · Allocation Analysis · Dynamic Reallocation · Scenario Simulation (Isolated CP-SAT Sandbox) · Department Monitoring (Dynamic Department & Admin Provisioning) · System Health · Audit Logs.

### 6.4 Universal Rescue Team App ([`frontend/rescue-app/`](frontend/rescue-app/))
- **Stack:** Flutter (Dart `^3.12.2`), Material 3, `flutter_riverpod`, `go_router`, `dio`, `supabase_flutter`, `geolocator`, `maplibre_gl ^0.28.1`, `sqflite`, `connectivity_plus`, `flutter_secure_storage`.
- **Universal Multi-Department Flow:** Binds team identity, assigned missions, and department dispatch access dynamically from `/api/v1/auth/me` (works across all default and dynamically created departments). Includes interactive MapLibre + OSRM turn-by-turn routing, foreground GPS tracking, offline action synchronization, one-tap lifecycle state transitions, backup resource requests, and real-time `Dept Comms` (`dept-{code}` dispatch channel + active `MIS-TAC-{id}` tactical radio with Supabase Realtime updates).

### 6.5 Civilian Mobile App ([`frontend/civilian-app/`](frontend/civilian-app/))
- **Stack:** Flutter (Dart `^3.12.2`), Material 3, `flutter_riverpod`, `go_router`, `dio`, `supabase_flutter`, `geolocator`, `image_picker`, `sqflite`, `connectivity_plus`, `flutter_secure_storage`.
- **Design:** Supports authenticated users and guest sessions (`/api/v1/auth/guest-session`), camera evidence capture, GPS/manual location draft validation, One-Tap SOS, offline `sqflite` outbox queue, and privacy-safe incident lifecycle stage tracking — **strictly zero maps**.

### 6.6 Shared Contracts & Replaceable Branding (`frontend/shared/` & `frontend/shared/branding/`)
- **API Contracts (`frontend/shared/contracts/pravah-contracts.ts`):** Canonical TypeScript interfaces matching `backend/app/schemas/*` and `docs/api-contracts.md`, plus shared Axios error parsers and Tailwind design tokens.
- **Replacing PRAVAH Logo Assets (Never hardcode raster/base64 blobs):**
  1. **Web Portals:** Swap [`frontend/shared/branding/pravah-logo-mark.svg`](frontend/shared/branding/pravah-logo-mark.svg) and `pravah-wordmark.svg` (or update `BrandLogo.tsx` imports).
  2. **Flutter Apps:** Replace `assets/branding/pravah_logo_mark.svg` in [`frontend/civilian-app/`](frontend/civilian-app/) and [`frontend/rescue-app/`](frontend/rescue-app/), then run `flutter clean && flutter pub get`.

---

## 7. Repository Structure

```text
Raghu/
├── .editorconfig / .gitattributes / .gitignore
├── CONTRIBUTING.md
├── README.md                              # Unified documentation hub (this file)
├── backend/
│   ├── Dockerfile                         # Python 3.12-slim + libpq5 + libgomp1 container
│   ├── .env.example                       # Safe configuration template (Groq/Supabase/OSRM)
│   ├── requirements.txt                   # Pinned Python 3.12 dependencies
│   ├── app/
│   │   ├── main.py                        # FastAPI app factory, CORS, request-ID middleware, /health
│   │   ├── api/v1/                        # 15 routers -> 76 OpenAPI endpoints
│   │   ├── auth/                          # JWT verification, DB profile hydration, ROLE_CAPABILITIES
│   │   ├── core/                          # Settings (SecretStr masking), exceptions, JSON logging
│   │   ├── db/                            # SQLAlchemy 2.1 engine & PostGIS session management
│   │   ├── models/                        # Declarative ORM models mirroring migrations 0001-0023
│   │   ├── schemas/                       # Pydantic v2 validation & DTO contracts
│   │   └── services/                      # AI, ST-DBSCAN, Geo, MCDA, OSRM, OR-Tools, Org, Phase 4 Ops
│   └── tests/                             # Unit & integration pytest suite
├── docs/                                  # Phase 1-3 completion reports & architecture specifications
├── frontend/
│   ├── civilian-app/                      # Flutter citizen & SOS mobile app (Zero Maps)
│   ├── rescue-app/                        # Flutter universal field responder app
│   ├── departmental-portal/               # React + Vite + Vercel multi-tenant command workspace
│   ├── developer-portal/                  # React + Vite + Vercel developer observability console
│   └── shared/                            # Shared TypeScript DTOs, utils & replaceable SVG branding
└── infrastructure/supabase/
    ├── apply_migrations.py                # Transactional idempotent migration runner
    ├── config.toml
    └── migrations/                        # Sequential SQL migrations 0001 through 0023
```

---

## 8. API Endpoints & Setup

### 8.1 FastAPI Interactive Documentation (`76` Paths)

| Environment | Swagger UI | ReDoc | OpenAPI JSON |
| :--- | :--- | :--- | :--- |
| **Deployed (Render)** | https://raghu-6jz4.onrender.com/docs | https://raghu-6jz4.onrender.com/redoc | https://raghu-6jz4.onrender.com/api/v1/openapi.json |
| **Local Development** | `http://127.0.0.1:8000/docs` | `http://127.0.0.1:8000/redoc` | `http://127.0.0.1:8000/api/v1/openapi.json` |

### 8.2 Key Endpoint Groups (`/api/v1`)
- **Health & Identity:** `GET /health`, `GET /api/v1/health/database`, `GET/PATCH /api/v1/auth/me`, `POST /api/v1/auth/guest-session`
- **Organization & Teams:** `GET/POST /api/v1/departments`, `GET /api/v1/departments/admin/all`, `PATCH /api/v1/departments/{id}`, `GET/POST /api/v1/departments/employees`, `PATCH /api/v1/departments/employees/{profile_id}`, `GET/POST /api/v1/departments/rescue-teams`, `PATCH /api/v1/departments/rescue-teams/{team_id}`
- **Reporting & Triage:** `POST /api/v1/reports`, `POST /api/v1/reports/validate-location-payload`, `GET /api/v1/reports/mine`, `GET /api/v1/reports/{id}`, `POST /api/v1/routing/evaluate`
- **Incidents:** `GET /api/v1/incidents/inbox`, `GET /api/v1/incidents/{id}`, `POST .../claim`, `.../acknowledge`, `.../verify`, `.../supporting-departments`, `.../merge`, `.../split`, `.../close`, `PATCH .../location`, `.../classification`
- **Urgency & Resources:** `GET /api/v1/urgency/config`, `/rankings`, `/incidents/{id}/history`, `POST /api/v1/urgency/assess`, `/simulate`, `GET/POST/PATCH /api/v1/resources*`
- **Optimization & Dispatch:** `POST /api/v1/allocations/travel-matrix`, `/optimize`, `/sandbox/run`, `/plans/{id}/review`, `GET /api/v1/allocations/plans*`, `POST /api/v1/missions/authorize-plan/{plan_id}`, `/missions/assign-team`, `/missions/{id}/status`, `/missions/{id}/telemetry`, `/missions/{id}/verify-complete`
- **GIS, Comms & Storage:** `GET /api/v1/map/departmental/{context,layers}`, `/map/rescue/{context,missions/{id}}`, `/map/developer/layers`, `/api/v1/coordination/channels*`, `/resource-requests*`, `/external-requests*`, `/api/v1/notifications*`, `/api/v1/analytics/*`, `/api/v1/storage/objects*`

### 8.3 Local Quickstart (Windows PowerShell)

#### Step 1: Database Migrations & FastAPI Core (`backend/`)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
Copy-Item .env.example .env
# Populate DATABASE_URL, SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, SUPABASE_SECRET_KEY / SERVICE_ROLE_KEY,
# SUPABASE_JWT_SECRET, GROQ_API_KEY / GROQ_API_KEYS (qwen/qwen3.8-27b). Never commit .env!

# Apply SQL migrations 0001 through 0023 transactionally:
.\.venv\Scripts\python.exe ..\infrastructure\supabase\apply_migrations.py
# (Pass `--baseline-through 0009` once if 0001-0009 were applied manually before tracker setup)

# Start server (use --host 0.0.0.0 for physical Android LAN testing):
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

#### Step 2: Web Portals (`departmental-portal` & `developer-portal`)
```powershell
# Departmental Portal -> http://localhost:3000
cd frontend\departmental-portal
Copy-Item .env.example .env
npm install
npm run dev -- --host 0.0.0.0 --port 3000

# Developer Monitoring Portal -> http://localhost:5174
cd ..\developer-portal
Copy-Item .env.example .env
npm install
npm run dev -- --host 0.0.0.0 --port 5174
```

#### Step 3: Flutter Mobile Apps (`civilian-app` & `rescue-app`)
```powershell
# Civilian App (http://<LAN_IP>:8000 in .env for physical device)
cd frontend\civilian-app
Copy-Item .env.example .env
flutter pub get
flutter run -d chrome --dart-define-from-file=.env
flutter build apk --release --dart-define-from-file=.env   # -> build\app\outputs\flutter-apk\pravah_civilian.apk

# Universal Rescue Team App
cd ..\rescue-app
Copy-Item .env.example .env
flutter pub get
flutter run -d chrome --dart-define-from-file=.env
flutter build apk --release --dart-define-from-file=.env   # -> build\app\outputs\flutter-apk\pravah_rescue.apk
```

### 8.4 Cloud Production Configuration
- **Vercel (Frontends):** Both [`frontend/departmental-portal/vercel.json`](frontend/departmental-portal/vercel.json) and [`frontend/developer-portal/vercel.json`](frontend/developer-portal/vercel.json) deploy Vite SPAs cleanly from `main`. Set `VITE_API_BASE_URL`, `VITE_SUPABASE_URL`, and `VITE_SUPABASE_PUBLISHABLE_KEY` in Vercel project settings.
- **Render (Backend):** Deploy [`backend/Dockerfile`](backend/Dockerfile) from branch **`main`** with **Root Directory** `backend`. Set `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, `CORS_ALLOW_ORIGIN_REGEX=^https://.*\.vercel\.app$`, `LLM_PROVIDER=auto`, `GROQ_MODEL=qwen/qwen3.8-27b`, and `GROQ_API_KEYS` (comma-separated keys; note `supabase_vault` is also enabled on PostgreSQL if centralizing secrets later).

---

## 9. Testing & Verification Commands

| Target | Command | What It Checks |
| :--- | :--- | :--- |
| **Backend (`pytest`)** | `cd backend && .\.venv\Scripts\python.exe -m pytest -v` | Config masking, FastAPI startup & CORS, RBAC, A01/A02 policy rules, Groq/Gemini/fallback AI + prompt hardening, ST-DBSCAN + dHash, MCDA WSM, OR-Tools 3-pass CP-SAT, OSRM fallback, dynamic org & Phase 4 ops. |
| **Departmental Portal** | `cd frontend/departmental-portal && npm run build && npm test` | TypeScript compilation (`tsc -b`), production Vite bundle, Vitest component & workflow specs. |
| **Developer Portal** | `cd frontend/developer-portal && npm run build && npm test` | TypeScript compilation, production Vite bundle, Recharts/MapLibre/sandbox Vitest specs. |
| **Rescue & Civilian Apps** | `flutter analyze --no-fatal-infos && flutter test` | Dart/Flutter lint & type analysis plus widget/contract unit specs (`widget_test.dart`). |

---

## 10. Project Documentation Index

- [Backend & Platform Architecture](docs/architecture.md) · [Frontend Architecture & Design System](docs/frontend-architecture.md)
- [Database Schema & Migrations](docs/database-schema.md) · [Shared API Contracts](docs/api-contracts.md)
- [Subphase 1.1 Report](docs/subphase-1.1-report.md) · [Amendment Report](docs/subphase-1.1-amendment-report.md) · [Subphase 1.2 Report](docs/subphase-1.2-report.md) · [Subphase 1.3 Report](docs/subphase-1.3-report.md)
- [Phase 1 Report](docs/phase-1-completion-report.md) · [Phase 1 Amendments](docs/phase-1-amendments-report.md) · [Phase 2 Report](docs/phase-2-completion-report.md) · [Phase 3 Report](docs/phase-3-completion-report.md)
- [Parallel Development Guide](CONTRIBUTING.md) · [Shared Contracts Guide](frontend/shared/README.md) · [Branding Guide](frontend/shared/branding/README.md)
