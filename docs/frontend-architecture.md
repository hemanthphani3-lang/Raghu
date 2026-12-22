# PRAVAH Frontend Architecture (`frontend/`)

**Project:** PRAVAH — *Priority-based Resource Allocation through Visual Analysis of Hazards* (Visakhapatnam)  
**Scope:** Four decoupled frontend foundations integrated with the centralized FastAPI backend (`backend/`) and shared Supabase project.

---

## 1. Monorepo Directory Organization

```text
frontend/
├── shared/
│   ├── branding/                    # Replaceable PRAVAH logo SVGs & swap guide
│   ├── contracts/pravah-contracts.ts# Canonical TS contracts matching backend/app/schemas/*.py
│   ├── design-system/tokens.css     # Shared semantic palette & typography CSS tokens
│   └── utils/error-parser.ts        # Normalized ErrorResponse + RBAC helper functions
├── civilian-app/                    # Flutter Mobile App (Citizen Hazard & SOS Foundation)
├── rescue-app/                      # Flutter Mobile App (One Universal App for All 5 Departments)
├── departmental-portal/             # React + TS + Vite (One Codebase for 5 Department Workspaces)
└── developer-portal/                # React + TS + Vite (Read-Only Monitoring & System Health)
```

---

## 2. Common Design System & Semantic Color Language

All four applications apply the PRAVAH emergency semantic palette defined in [`tokens.css`](file:///y:/Raghu/frontend/shared/design-system/tokens.css), [`pravah_theme.dart`](file:///y:/Raghu/frontend/civilian-app/lib/core/theme/pravah_theme.dart), and [`pravah_theme.dart`](file:///y:/Raghu/frontend/rescue-app/lib/core/theme/pravah_theme.dart):

| Semantic Role | Hex | Application |
| :--- | :--- | :--- |
| **Emergency Red** | `#DC2626` | One-Tap SOS, critical incidents, unauthorized rejection alerts |
| **High Orange** | `#EA580C` | High urgency incidents, APEPDCL accent, deployed field units |
| **Moderate Amber** | `#D97706` | Moderate urgency, pending Phase 2 notices, Transport accent |
| **Operational Blue** | `#2563EB` / `#1D4ED8` | Primary navigation, operational actions, Police accent |
| **Operational Green** | `#16A34A` / `#15803D` | Verified online connectivity, active status, available resources, Medical accent |
| **Neutral Slate** | `#0F172A` – `#F8FAFC` | High-contrast command surfaces, secondary metadata, inactive state |

### Replaceable Brand Assets
- Web portals import [`pravah-logo-mark.svg`](file:///y:/Raghu/frontend/shared/branding/pravah-logo-mark.svg) via `BrandLogo.tsx`.
- Flutter apps load `assets/branding/pravah_logo_mark.svg` via `PravahBrandLogo`.
- See [`frontend/shared/branding/README.md`](file:///y:/Raghu/frontend/shared/branding/README.md) to replace the placeholder asset with the finalized logo in one step.

---

## 3. Application Architectures & Ports

### A. Unified Five-Department Web Portal (`frontend/departmental-portal/`)
- **Dev Port:** `http://localhost:5173` (`vite --port 5173`)
- **Stack:** React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui primitives, React Router, TanStack Query, Axios, Supabase JS SDK, Lucide React.
- **Workspaces Covered via One Codebase:** `police`, `fire_rescue`, `medical_health`, `transport`, `power_epdcl` (configured dynamically from `GET /api/v1/departments` + `GET /api/v1/auth/me`).
- **Phase 2 Incident Operations:** Live `IncidentManagementSection` & `NotificationsSection` integrating `GET /api/v1/incidents/inbox`, incident provenance/AI triage detail with short-lived signed private media URLs, atomic claiming, verification, classification/location correction, supporting-department routing (`A01`/`A02`), and persistent notification sync + acknowledgement.
- **GIS Foundation (Amendment A03):** Authorized `map:view_departmental` context (`GET /api/v1/map/departmental/context`) prepared for operational MapLibre GL JS layers in Phase 4.
- **Navigation Sections (10):** Overview, Incident Management (live), Geospatial Monitoring, Resource Management, Allocation Centre, Rescue Team Tracking, Interdepartmental Communication, Notifications (live), Incident History, Settings.

### B. Developer Monitoring Web Portal (`frontend/developer-portal/`)
- **Dev Port:** `http://localhost:5174` (`vite --port 5174`)
- **Stack:** React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui primitives, React Router, TanStack Query, Axios, Recharts, Supabase JS SDK, Lucide React.
- **Security Controls & Amendment A03 Restriction:** Restricted strictly to `developer_analyst`, `developer_monitor`, and `system_admin`. Operates in analytical read-only mode with zero deployment authority or citizen PII/photograph access. Contains **no interactive GIS map (`MapLibre GL JS` excluded)** and is barred by both FastAPI (`403`) and PostgreSQL RLS from raw live unit/civilian GPS telemetry.
- **Phase 2 Telemetry:** `GlobalOverviewSection`, `IncidentIntelligenceSection`, `ClusteringAnalysisSection`, `GeospatialAnalyticsSection` (non-map boundary/uncertainty aggregates), and `AuditLogsSection` consume live `GET /api/v1/analytics/phase2/summary` & `GET /api/v1/analytics/audit-records` via Recharts and tables without fabricating Precision/Recall/F1 metrics.

### C. Civilian Mobile Application (`frontend/civilian-app/`)
- **Stack:** Flutter 3.44 / Dart 3.12, Material 3, Riverpod, Dio, Supabase Flutter (`publishableKey`), GoRouter, `flutter_secure_storage`, `connectivity_plus`, `geolocator`, `image_picker`, `sqflite`, `path`, `path_provider`, `flutter_svg`, `flutter_localizations`.
- **Architecture Layers:** `core/`, `models/`, `networking/`, `services/`, `auth/`, `state/`, `widgets/`, `screens/`, `navigation/`.
- **Phase 2 Live Features & Amendment A03 Restriction:** Supabase Auth + restricted guest session (`POST /api/v1/auth/guest-session`), live One-Tap SOS and Standard Reporting across 15 hazard categories (`GeolocatorLocationService` GPS + last-known/unavailable fallback, single optional photo via `ImagePickerMediaService`, multipart/JSON `POST /api/v1/reports`), persistent `SqfliteOfflineReportStore` queue (`queued | sending | received | failed`) with automatic reconnect synchronization and client UUID deduplication (`client_submission_id`), plus `GET /api/v1/reports/mine`. Contains **zero** interactive maps, MapLibre dependencies, rescue locations, or resource inventories.

### D. Universal Rescue Team Application (`frontend/rescue-app/`)
- **Stack:** Same modular Flutter stack tuned for high-contrast outdoor legibility.
- **Universal Architecture:** One single app across all 5 active departments. After Supabase Auth login, `GET /api/v1/auth/me` authoritatively sets responder `departmentName`, `departmentId`, `assignedRescueTeam`, and capabilities (`isAuthorizedRescueUser`). Manual department switching is disallowed.
- **GIS Foundation (Amendment A03):** Authorized `map:view_rescue` context (`GET /api/v1/map/rescue/context`) prepared for operational MapLibre mission navigation in Phase 4.

---

## 4. Security Boundaries Across Frontends

1. **Public Credentials Only:** Frontends use only `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`/`SUPABASE_ANON_KEY`, and `API_BASE_URL` via gitignored `.env` files. Zero `service_role`, secret keys, LLM keys, or PostgreSQL passwords appear in source or build outputs.
2. **Backend-Authoritative RBAC + RLS:** Authorization decisions rely on FastAPI JWT/JWKS validation backed by PostgreSQL Row Level Security — never trusting client URLs or metadata alone.
3. **Strict Map & GPS Separation (A03):** Civilian location submission (`location:submit_report`) functions completely independently of interactive map viewing (`map:view_departmental` / `map:view_rescue`), and developer portals remain strictly aggregate-only without interactive maps.
4. **Honest Phase 2 Scope Boundary:** Civilian offline sync never reports delivery without server acknowledgement (`received`), Developer analytics omit unverified Precision/Recall/F1 metrics, and Phase 3/4 modules (MCDA urgency scoring, OR-Tools CP-SAT, OSRM routing, full chat/dispatch) remain clearly labeled pending their scheduled phases.

