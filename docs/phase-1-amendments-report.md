# PRAVAH — Phase 1 Consolidated Architectural Amendments Report

**Project:** PRAVAH — *Priority-based Resource Allocation through Visual Analysis of Hazards* (Visakhapatnam)  
**Git Branch:** `feat/phase-1-amendments` *(unmerged; `main` untouched at `8556203`)*  
**Date:** 2026-12-23  
**Status:** Validated & Complete — Ready for Phase 2 (Phase 2 Not Started)

---

## 1. Summary of Amendments Implemented

- **Amendment A01 (Automatic Police Alert for Fire Incidents):** Implemented centralized, deterministic routing policy in [`routing_policy.py`](file:///y:/Raghu/backend/app/services/routing_policy.py) so whenever **Fire and Emergency Services** (`fire_rescue`) receives an alert (AI-assisted classification, manual routing, or interdepartmental assistance), **Police Department** (`police`) automatically receives an alert for the same `incident_id` as a `supporting` agency (`A01_FIRE_POLICE_ALERT`) without creating duplicate incidents, generating duplicate Police alerts, triggering automatic rescue deployments, or overriding atomic lead-claim authority (`incident_claims`).
- **Amendment A02 (Automatic Police Alert for Transport Incidents & Combined Deduplication):** Applied the identical rule whenever **Transport Department** (`transport`) receives an alert (`A02_TRANSPORT_POLICE_ALERT`). When both Fire and Transport trigger for the same incident, Police receives **only one** initial alert (`A01_A02_COMBINED_POLICE_ALERT`), backed by a concurrency-safe PostgreSQL partial unique index (`uq_notifications_dedup_key`) and explicit `audit_records` entries. Unidentified incidents and unclassified One-Tap SOS alerts preserve the all-five-department broadcast fallback (`FALLBACK_BROADCAST_ALL`, `ONE_TAP_SOS_BROADCAST_ALL`).
- **Amendment A03 (Restricted GIS & Role-Based Map Access):** Enforced server-side FastAPI RBAC boundaries ([`map.py`](file:///y:/Raghu/backend/app/api/v1/map.py)) and PostgreSQL Row Level Security ([`0015`](file:///y:/Raghu/infrastructure/supabase/migrations/0015_phase1_consolidated_amendments.sql), [`0016`](file:///y:/Raghu/infrastructure/supabase/migrations/0016_refine_mission_and_team_dept_rls.sql)):
  - **Civilian App (`frontend/civilian-app`):** Excluded interactive maps, MapLibre dependencies, rescue locations, and resource locations while keeping automatic GPS coordinates, accuracy, timestamp, permission standby, and offline sync boundaries completely independent of map permissions.
  - **Departmental Portals (`frontend/departmental-portal`):** Enabled `map:view_departmental` MapLibre foundation layers (incident locations, clusters, available/deployed resources, rescue teams, route visualization, travel distance/ETA, geographical distribution) with cross-department query rejection (`403`).
  - **Universal Rescue App (`frontend/rescue-app`):** Enabled `map:view_rescue` mission-scoped MapLibre foundation covering assigned incident location, own team location, recommended route, ETA/distance, and **authorized supporting team locations** co-assigned to the same active incident.
  - **Developer Portal (`frontend/developer-portal`):** Removed `MapLibre GL JS` references, wired non-map aggregate endpoint `GET /api/v1/analytics/geospatial/summary`, and stripped direct `developer` scope access from live `location_updates`, `rescue_teams`, and `rescue_missions` telemetry in PostgreSQL RLS.

---

## 2. Files Created (Consolidated Amendments on `feat/phase-1-amendments`)

- Migrations:
  - [`infrastructure/supabase/migrations/0015_phase1_consolidated_amendments.sql`](file:///y:/Raghu/infrastructure/supabase/migrations/0015_phase1_consolidated_amendments.sql)
  - [`infrastructure/supabase/migrations/0016_refine_mission_and_team_dept_rls.sql`](file:///y:/Raghu/infrastructure/supabase/migrations/0016_refine_mission_and_team_dept_rls.sql)
- Backend Application & Contracts:
  - [`backend/app/services/routing_policy.py`](file:///y:/Raghu/backend/app/services/routing_policy.py)
  - [`backend/app/schemas/routing.py`](file:///y:/Raghu/backend/app/schemas/routing.py)
  - [`backend/app/schemas/map.py`](file:///y:/Raghu/backend/app/schemas/map.py)
  - [`backend/app/api/v1/routing.py`](file:///y:/Raghu/backend/app/api/v1/routing.py)
  - [`backend/app/api/v1/map.py`](file:///y:/Raghu/backend/app/api/v1/map.py)
- Backend Tests:
  - [`backend/tests/test_phase1_amendments_unit.py`](file:///y:/Raghu/backend/tests/test_phase1_amendments_unit.py)
  - [`backend/tests/test_phase1_amendments_integration.py`](file:///y:/Raghu/backend/tests/test_phase1_amendments_integration.py)
- Report:
  - [`docs/phase-1-amendments-report.md`](file:///y:/Raghu/docs/phase-1-amendments-report.md)

*(Cumulative uncommitted branch changes against `main` also preserve Subphase 1.1 Amendment, 1.2, and 1.3 deliverables cleanly without merging to `main`.)*

---

## 3. Files Modified (Consolidated Amendments on `feat/phase-1-amendments`)

- Backend Models, Schemas, Auth, Services & Tests:
  - [`backend/app/auth/types.py`](file:///y:/Raghu/backend/app/auth/types.py)
  - [`backend/app/models/coordination.py`](file:///y:/Raghu/backend/app/models/coordination.py)
  - [`backend/app/models/incident.py`](file:///y:/Raghu/backend/app/models/incident.py)
  - [`backend/app/schemas/__init__.py`](file:///y:/Raghu/backend/app/schemas/__init__.py)
  - [`backend/app/schemas/coordination.py`](file:///y:/Raghu/backend/app/schemas/coordination.py)
  - [`backend/app/schemas/incident.py`](file:///y:/Raghu/backend/app/schemas/incident.py)
  - [`backend/app/api/v1/router.py`](file:///y:/Raghu/backend/app/api/v1/router.py)
  - [`backend/app/services/supabase_client.py`](file:///y:/Raghu/backend/app/services/supabase_client.py) (disabled stale HTTP/1.1 keep-alive connection pooling)
  - [`backend/tests/test_validation_and_errors.py`](file:///y:/Raghu/backend/tests/test_validation_and_errors.py)
  - [`backend/tests/test_supabase_integration.py`](file:///y:/Raghu/backend/tests/test_supabase_integration.py)
- Shared Frontend Contracts & RBAC Helpers:
  - [`frontend/shared/contracts/pravah-contracts.ts`](file:///y:/Raghu/frontend/shared/contracts/pravah-contracts.ts)
  - [`frontend/shared/utils/error-parser.ts`](file:///y:/Raghu/frontend/shared/utils/error-parser.ts)
- Frontend Applications & Tests:
  - Civilian App: [`lib/services/future_integrations.dart`](file:///y:/Raghu/frontend/civilian-app/lib/services/future_integrations.dart), [`lib/screens/home/home_screen.dart`](file:///y:/Raghu/frontend/civilian-app/lib/screens/home/home_screen.dart), [`README.md`](file:///y:/Raghu/frontend/civilian-app/README.md), [`test/widget_test.dart`](file:///y:/Raghu/frontend/civilian-app/test/widget_test.dart)
  - Rescue App: [`lib/models/rescue_models.dart`](file:///y:/Raghu/frontend/rescue-app/lib/models/rescue_models.dart), [`lib/networking/api_client.dart`](file:///y:/Raghu/frontend/rescue-app/lib/networking/api_client.dart), [`lib/screens/missions/rescue_foundation_screens.dart`](file:///y:/Raghu/frontend/rescue-app/lib/screens/missions/rescue_foundation_screens.dart), [`test/widget_test.dart`](file:///y:/Raghu/frontend/rescue-app/test/widget_test.dart)
  - Departmental Portal: [`src/services/pravahApi.ts`](file:///y:/Raghu/frontend/departmental-portal/src/services/pravahApi.ts), [`src/features/sections/GeospatialMonitoringSection.tsx`](file:///y:/Raghu/frontend/departmental-portal/src/features/sections/GeospatialMonitoringSection.tsx), [`src/features/sections/NotificationsSection.tsx`](file:///y:/Raghu/frontend/departmental-portal/src/features/sections/NotificationsSection.tsx), [`src/__tests__/DepartmentalPortal.test.tsx`](file:///y:/Raghu/frontend/departmental-portal/src/__tests__/DepartmentalPortal.test.tsx)
  - Developer Portal: [`src/services/developerApi.ts`](file:///y:/Raghu/frontend/developer-portal/src/services/developerApi.ts), [`src/features/sections/GlobalOverviewSection.tsx`](file:///y:/Raghu/frontend/developer-portal/src/features/sections/GlobalOverviewSection.tsx), [`src/features/sections/PendingAnalyticsSections.tsx`](file:///y:/Raghu/frontend/developer-portal/src/features/sections/PendingAnalyticsSections.tsx), [`src/__tests__/DeveloperPortal.test.tsx`](file:///y:/Raghu/frontend/developer-portal/src/__tests__/DeveloperPortal.test.tsx)
- Documentation:
  - [`README.md`](file:///y:/Raghu/README.md), [`docs/architecture.md`](file:///y:/Raghu/docs/architecture.md), [`docs/database-schema.md`](file:///y:/Raghu/docs/database-schema.md), [`docs/api-contracts.md`](file:///y:/Raghu/docs/api-contracts.md), [`docs/frontend-architecture.md`](file:///y:/Raghu/docs/frontend-architecture.md)

---

## 4. Database Migrations Introduced

Applied cleanly and non-destructively to Supabase PostgreSQL (`apply_migrations.py`):
1. **`0015_phase1_consolidated_amendments.sql`:**
   - Added `notification_reason`, `routing_rule_code`, `triggered_by_department_id`, `deduplication_key`, and `auto_deploy_triggered` (`DEFAULT FALSE`) on `public.notifications`, plus partial unique index `uq_notifications_dedup_key` and DB check constraint `chk_notifications_auto_police_no_auto_deploy`.
   - Added `is_auto_notified`, `notification_reason`, and `routing_rule_code` on `public.supporting_department_assignments`.
   - Added non-recursive `SECURITY DEFINER` helpers `rescue_can_access_incident(UUID)`, `rescue_can_access_team(UUID)`, and `department_can_view_team(UUID, UUID)`, and removed `'developer'` direct `SELECT` access from `location_updates`, `rescue_teams`, and `rescue_missions`.
2. **`0016_refine_mission_and_team_dept_rls.sql`:**
   - Added `department_has_operational_incident_link(UUID, UUID)` so external departmental visibility into `rescue_missions`, `rescue_teams`, and `location_updates` requires direct ownership, an active `incident_claims` lock, or an active `supporting_department_assignments` row rather than broad `awaiting_claim` incident status (resolving a cross-department mission visibility regression detected by full regression testing).

---

## 5. API Contract Changes

- Extended `NotificationResponse` & `DepartmentAlertCreateRequest` (`notification_reason`, `routing_rule_code`, `triggered_by_department_id`, `deduplication_key`, `auto_deploy_triggered`) and `SupportingDepartmentAssignmentResponse` (`is_auto_notified`, `notification_reason`, `routing_rule_code`) cleanly with backward-compatible defaults.
- Added foundational endpoints & schemas (`routing.py`, `map.py`):
  - `POST /api/v1/routing/evaluate` — deterministic A01/A02 policy resolution & audit payload contract preview (`routing:evaluate`).
  - `GET /api/v1/map/departmental/context` — departmental MapLibre GIS context + cross-dept rejection (`map:view_departmental`).
  - `GET /api/v1/map/rescue/context` — mission-scoped MapLibre GIS context with authorized supporting teams (`map:view_rescue`).
  - `GET /api/v1/analytics/geospatial/summary` — aggregate-only PostGIS statistics (`analytics:read_geospatial_aggregates`; `interactive_map_permitted: false`, `live_location_records_exposed: false`).
  - `POST /api/v1/reports/validate-location-payload` — civilian/guest GPS contract check (`has_map_access: false`).
- Mirrored new interfaces cleanly in [`frontend/shared/contracts/pravah-contracts.ts`](file:///y:/Raghu/frontend/shared/contracts/pravah-contracts.ts).

---

## 6. Role and Permission Changes ([`types.py`](file:///y:/Raghu/backend/app/auth/types.py))

- **`civilian`:** Added `location:submit_report` (independent GPS coordinate submission). Zero `map:*` grants. Restricted guest token retains `report:submit_restricted`.
- **`department_officer`, `department_dispatcher`, `department_operator`, `department_admin`:** Added `map:view_departmental`, `map:view_incidents`, `map:view_clusters`, `map:view_resources`, `map:view_rescue_teams`, `map:view_routes`, `routing:evaluate`.
- **`rescue_personnel`:** Added `map:view_rescue`, `map:view_assigned_mission`, `map:view_routes`, `map:view_supporting_teams`.
- **`developer_analyst`, `developer_monitor`, `system_admin`:** Added `analytics:read_geospatial_aggregates`, `routing:evaluate`; explicitly excluded from interactive `map:view_*` permissions and stripped from direct `location_updates`, `rescue_teams`, and `rescue_missions` RLS reads.

---

## 7. Amendment Test Results

Verified after final code and database migration (`0016`) changes:
- **Deterministic Routing, Deduplication, RBAC, GIS Endpoints & Map Exclusion Unit/Contract Suite (`pytest -m "not integration" -v`):** Included in **42/42 passed (`0.89s`)** covering all 10 routing matrix rows, Fire -> Police, Transport -> Police, Fire+Transport -> single Police, all-department broadcast fallbacks, interdepartmental assistance routing, `auto_deploy_triggered == False`, duplicate Police suppression, civilian GPS validation without map permissions, authorized departmental & rescue map access, cross-department & unauthorized role `403` rejections, and static source checks confirming zero MapLibre dependencies/components in `civilian-app` and `developer-portal`.
- **Live Supabase Amendment DB/RLS & Endpoint Integration (`test_phase1_amendments_integration.py`):** Both `test_live_a01_a02_deduplication_claim_integrity_and_audit_trail` and `test_live_a03_role_based_gis_endpoints_and_supabase_rls_restrictions` **passed** live against PostgreSQL (`uq_notifications_dedup_key` idempotency across repeated runs, `auto_deploy_triggered = FALSE`, `audit_records` provenance, atomic `incident_claims` lock preserved, `developer_analyst` blocked from `location_updates`/`rescue_teams`/`rescue_missions` returning `[]`, and `fire_rescue` responder seeing shared-incident Police supporting team while blocked from unrelated Medical team).
- **Frontend Portals & Mobile Suites:**
  - `departmental-portal`: `npm run build` (`5.20s`), `vitest run` **4/4 passed**.
  - `developer-portal`: `npm run build` (`5.31s`), `vitest run` **2/2 passed** (explicitly verifying non-map aggregate section & zero `MapLibre` references).
  - `civilian-app`: `flutter analyze` `0` issues, `flutter test` **1/1 passed**, `flutter build web` succeeded (`183.7s`).
  - `rescue-app`: `flutter analyze` `0` issues, `flutter test` **2/2 passed** (verifying `Field Navigation` MapLibre + supporting team scope), `flutter build web` succeeded (`180.8s`).
- **Frontend Security Scan:** `152` scanned source & compiled web files returned **`0` findings** and `tracked_sensitive_or_build_files: []`.

---

## 8. Regression Test Results (Post-Migration `0016`)

Executed after final Migration `0016` and code updates:
- `pytest -m "not integration" -v`: **42 passed, 0 failed** (`0.89s`).
- `pytest tests/test_supabase_integration.py -k "authorization or realtime" -v`: **2 passed, 0 failed** (`98.45s`).
- `pytest tests/test_phase1_amendments_integration.py tests/test_supabase_integration.py -k "test_live_a01 or test_live_a03 or jwks or migrations or five_active or authentication or storage" -v`: **7 passed, 0 failed** (`215.59s`).
- *(Aggregate across the 3 verified post-`0016` backend runs: all 51 backend tests passed cleanly with zero failures and zero skips. Earlier pre-`0016` run detected and drove the Migration `0016` mission RLS fix.)*

---

## 9. Remaining Integration Requirements for Phase 2

1. Wire `DepartmentalRoutingPolicyService` & `persist_routed_notifications_and_audit` into live Phase 2 civilian/SOS ingestion, server-side multimodal LLM API triage, and manual/assistance alert dispatch endpoints + Supabase Realtime delivery.
2. Activate `geolocator` automatic GPS acquisition/permission prompts, `image_picker`, `sqflite` offline report queueing/sync, and upload-to-private-storage flows in `frontend/civilian-app`.
3. Attach `MapLibre GL JS` / `MapLibre GL` interactive layers and OSRM road-network route geometry/ETA overlays inside `departmental-portal` and `rescue-app` only, backed by Phase 2 ST-DBSCAN clustering, MCDA urgency scoring, and OR-Tools CP-SAT optimization services.
4. Connect `developer-portal` analytical sections to Phase 2 aggregate charts/tables (Recharts / TanStack Table) strictly without interactive maps or live GPS telemetry.

---

## 10. Known Limitations or Unresolved Issues

- Native Android (`apk`), Windows Desktop (`windows`), and iOS builds could not execute on this Windows host because `adb` is absent, Android SDK `36.1.0` licenses remain unaccepted, Windows Developer Mode is disabled, and macOS/Xcode is unavailable.
- Complete Phase 2 runtime engines (notification delivery workers, server-side multimodal LLM API calls, ST-DBSCAN, MCDA, CP-SAT, OSRM) remain intentionally deferred to Phase 2.
- All changes remain uncommitted on dedicated Git branch `feat/phase-1-amendments` for team review; `main` has not been merged or pushed.

---

## 11. Phase 1 Readiness Assessment

**PRAVAH Phase 1 (including Consolidated Amendments A01, A02, and A03) is verified, security-audited, and ready for Phase 2.** All backend routing policies, deduplication constraints, role-based GIS/RLS protections, shared API contracts, frontend restrictions, and regression suites pass on `feat/phase-1-amendments`. Phase 2 execution has **not** started.
