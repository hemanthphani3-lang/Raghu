# PRAVAH — Phase 3 Completion Report (`Integration, MCDA Urgency & CP-SAT Resource Optimization`)

**Project:** PRAVAH — *Priority-based Resource Allocation through Visual Analysis of Hazards* (Visakhapatnam)  
**Git Branch:** `feat/phase-3-integration-optimization` (`main` untouched at `8556203`)  
**Phase Status:** Implemented, built, and verified across backend, Supabase, web portals, and Android APKs (not merged or pushed to `main`; Phase 4 not started)

---

## 1. Executive Summary of Deliverables

Phase 3 connected the civilian-to-department emergency pipeline, delivered early Android development builds (`pravah_civilian.apk`, `pravah_rescue.apk`) and web development servers, and implemented the remaining analytical decision-making engines required for the hackathon MVP:

- **Connected Civilian-to-Department Pipeline:** Non-blocking device GPS acquisition (with `4s` urgent timeout for One-Tap SOS and medium/low accuracy + last-known fallbacks), persistent `sqflite` offline queuing (`queued -> sending -> received -> failed`), Section 4.3 fast-path manual/SOS provisional routing with asynchronous background LLM enrichment, and automatic Supabase Realtime query cache invalidation in the five-department web console.
- **Engine 1 (Incident Intelligence — Preserved & Connected):** Phase 2 multimodal triage, Haversine + Visakhapatnam boundary evaluation, Adaptive ST-DBSCAN consolidation, A01/A02 Police auto-alert deduplication, and atomic incident claiming remain active without regression.
- **Engine 2 (MCDA Urgency Assessment & Weight Simulator):** Weighted Sum Model ($U = 100 \times (0.35S + 0.30L + 0.15P + 0.10E + 0.10W)$) with `[0, 1]` factor normalization, strict preservation of unknown factors (never coerced to `0`, blocking `is_verified = true` when incomplete), prototype tier bands (`<25 low`, `<50 moderate`, `<75 high`, `<=100 critical`), persisted scoring history, and an isolated weight sensitivity simulator ($w_k = q_k / \sum q_j$, rejecting all-zero weights).
- **Engine 3 (OSRM Routing + Google OR-Tools CP-SAT Lexicographic Optimizer):** Live road-network `/table/v1/driving` travel matrix integration with labeled `fallback_haversine_estimate` (`>= 60s`), strict 3-pass lexicographic CP-SAT optimization ($Z_1$ urgency-weighted unmet demand $\to$ $Z_2$ road travel seconds $\to$ $Z_3$ plan churn), indivisible availability, shared multi-capability unit constraints (no double-counting), existing commitment protection, route feasibility bounds ($F_{ij}$), honest shortage & cross-department/external escalation reporting, constraint-grounded assignment explanations, coalesced dynamic reoptimization, versioned plan diffs, human planning review (`creates_rescue_mission = FALSE`), and an isolated Developer Simulation Sandbox.

---

## 2. Files Created & Modified in Phase 3

### Database Migrations (`infrastructure/supabase/migrations/`)
- `0019_phase3_urgency_osrm_allocation.sql` — Extended `resources`, `resource_capabilities`, `incident_resource_requirements`, `urgency_assessment_records`, `allocation_plans`, and `allocation_assignments`; added `hazard_demand_templates`, `route_travel_estimates`, `allocation_human_reviews` (`CHECK (creates_rescue_mission = FALSE)`), and `simulation_scenarios`; added RLS policies and Realtime publication entries (36 domain tables total; 18 Realtime-enabled).
- `0020_phase3_seed_scorable_demo.sql` — Activated WSM v2 configuration (`pravah_phase3_wsm_v2`), seeded 17 `hazard_demand_templates`, expanded multi-station simulated inventory (`SIM-FIRE-ENG-02`, `SIM-POL-PATROL-02`, dual-capability `SIM-FIRE-RESCUE-TEAM-01`), added scorable incident `SIM-VSP-2026-003`, and backfilled Scenario D demands/urgency.

### Backend (`backend/`)
- Dependencies & Config: `backend/requirements.txt` (`ortools==9.15.6755`, `absl-py==2.5.1`, `immutabledict==4.3.1`, `protobuf==6.33.6`), `backend/app/core/config.py`, `backend/.env.example`, `backend/.env` (`OSRM_*`, `MCDA_DEFAULT_WAITING_REF_MINUTES`, `ALLOCATION_SOLVER_TIME_LIMIT_SECONDS`).
- Auth & Models: `backend/app/auth/types.py` (`urgency:assess`, `allocation:generate`, `allocation:review`, `simulation:run`), `backend/app/models/{resource.py,optimization.py,__init__.py}`.
- Schemas & Routers: `backend/app/schemas/phase3.py`, `backend/app/api/deps.py`, `backend/app/api/v1/{urgency.py,resources.py,allocations.py,router.py,reports.py}`.
- Services: `backend/app/services/{osrm_service.py,urgency_service.py,resource_service.py,allocation_service.py,incident_pipeline.py}`.
- Tests: `backend/tests/{test_phase3_unit.py,test_phase3_integration.py,test_validation_and_errors.py,test_supabase_integration.py}`.

### Shared Contracts & Web Portals (`frontend/`)
- Shared TypeScript Contracts: `frontend/shared/contracts/pravah-contracts.ts` (Phase 3 urgency, resource, demand, OSRM, CP-SAT plan/diff/review, and sandbox interfaces).
- Departmental Portal (`frontend/departmental-portal/`): `src/components/layout/CommandLayout.tsx` (Realtime cache invalidation across Phase 2/3 queries), `src/services/pravahApi.ts`, `src/config/navigation.ts`, `src/App.tsx`, `src/features/sections/PhaseThreeSections.tsx` (`ResourceManagementSection`, `AllocationCentreSection`), `src/__tests__/DepartmentalPortal.test.tsx`.
- Developer Monitoring Portal (`frontend/developer-portal/`): `src/services/developerApi.ts`, `src/config/navigation.ts`, `src/App.tsx`, `src/features/sections/PhaseThreeAnalyticsSections.tsx` (`UrgencyAnalysisSection`, `ResourceAnalyticsSection`, `AllocationAnalysisSection`, `DynamicReallocationSection`, `ScenarioSimulationSection`), `src/__tests__/DeveloperPortal.test.tsx`.

### Mobile Applications (`frontend/civilian-app/`, `frontend/rescue-app/`)
- Civilian App: `android/app/src/main/AndroidManifest.xml` (`INTERNET`, `ACCESS_NETWORK_STATE`, `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION`, dev `usesCleartextTraffic`), `android/gradle.properties` (`kotlin.incremental=false`), `.env` (`API_BASE_URL=http://172.16.9.250:8000`), `lib/services/location_service.dart`, `lib/state/report_sync_controller.dart`, `lib/networking/api_client.dart`, `lib/screens/other/other_screens.dart`, `test/widget_test.dart`.
- Rescue App: `android/app/src/main/AndroidManifest.xml` (`INTERNET`, `ACCESS_NETWORK_STATE`, dev `usesCleartextTraffic`), `android/gradle.properties` (`kotlin.incremental=false`), `.env` (`API_BASE_URL=http://172.16.9.250:8000`), `lib/networking/api_client.dart`, `lib/screens/missions/rescue_foundation_screens.dart`.

### Documentation (`README.md`, `docs/`)
- Updated `README.md`, `docs/architecture.md`, `docs/database-schema.md`, `docs/api-contracts.md`, and created `docs/phase-3-completion-report.md`.

---

## 3. Android APK Builds & Local Server Accessibility

| Artifact / Service | Location / Live URL | Observed Status & Notes |
| :--- | :--- | :--- |
| **Civilian Android APK** | `frontend/civilian-app/build/app/outputs/flutter-apk/pravah_civilian.apk` | Built cleanly (`57,304,095` bytes / `54.6 MB`); configured with `API_BASE_URL=http://172.16.9.250:8000` + runtime Base URL override in Settings. |
| **Rescue Team Android APK** | `frontend/rescue-app/build/app/outputs/flutter-apk/pravah_rescue.apk` | Built cleanly (`55,716,329` bytes / `53.1 MB`); configured with `API_BASE_URL=http://172.16.9.250:8000` + runtime Base URL override in Profile/Settings. |
| **FastAPI Backend (LAN + Localhost)** | `http://127.0.0.1:8000` & `http://172.16.9.250:8000` | Verified live (`HTTP 200` on `/health` and `/api/v1/departments`) bound via `--host 0.0.0.0 --port 8000`. |
| **Departmental Portal (5 Workspaces)** | `http://localhost:3000` | Verified live (`HTTP 200`). Launched on port `3000` (already whitelisted in `CORS_ALLOWED_ORIGINS`) because host port `5173` was occupied by an unrelated process. |
| **Developer Monitoring Portal** | `http://localhost:5174` | Verified live (`HTTP 200`). |

---

## 4. External API & Provider Status

1. **OSRM (`OSRM_BASE_URL=https://router.project-osrm.org`):** Configured and verified reachable live during Phase 3 integration testing (`travel_source = "osrm_live"`). Timeouts, HTTP `429`, invalid coordinates, or unreachable hosts degrade transparently to clearly labeled `fallback_haversine_estimate` (`35 km/h * 1.35` tortuosity, minimum `60s`, never `0s`).
2. **Multimodal LLM (`GEMINI_API_KEY`):** Currently unset in `backend/.env`. FastAPI preserves `GeminiMultimodalProvider` while executing `MockMultimodalLLMProvider` explicitly labeled `is_mock_provider = true`.
3. **External Push (`PUSH_NOTIFICATIONS_ENABLED=false`):** FCM/APNs credentials are unconfigured; notifications deliver reliably via persistent PostgreSQL records + Supabase Realtime (`in_app_realtime_only`).

---

## 5. Verification, Builds & Automated Test Results

All checks below ran after the final edits to their respective components:

| Suite / Check | Exact Command | Observed Outcome |
| :--- | :--- | :--- |
| **Backend Unit Tests (No Integration)** | `.\.venv\Scripts\python.exe -m pytest -m "not integration" -v` | **57 passed, 11 deselected, 0 failed** (`3.23s`). Covers Phase 1–3 unit suites including 10 tests in `test_phase3_unit.py` (WSM math, unknown-factor safety, weight normalization & zero-rejection, OSRM matrix & 429/null fallback, strict CP-SAT $Z_1 \to Z_2 \to Z_3$ priority, dual-capability non-double-counting, commitment protection, route infeasibility). |
| **Phase 3 Live Integration Suite** | `.\.venv\Scripts\python.exe -m pytest tests/test_phase3_integration.py -v` | **1 passed, 0 failed** (`532.14s`). Verified end-to-end against live Supabase PostgreSQL/PostGIS/Auth + live OSRM + CP-SAT: negative RBAC (`401`/`403`), guest report prioritized delivery + duplicate consolidation, broadcast + `409` claim race, resource CRUD, hazard demand templates, `422` verification guard, OSRM matrix, OR-Tools `OPTIMAL` solution + honest unmet shortage & escalation, urgency escalation + resource offline dynamic reoptimization, plan comparison diff, human review (`creates_rescue_mission=False`), developer weight simulator (`422` on all-zero), and isolated sandbox (`operational_state_modified=False`). |
| **Full Backend Regression Run** | `.\.venv\Scripts\python.exe -m pytest -v` | **67 passed, 1 failed** (`838.38s`). All 67 tests across Phase 1, Phase 2 (`test_phase2_integration.py`), and Phase 3 (`test_phase3_unit.py`, `test_phase3_integration.py`) passed cleanly; `test_live_supabase_realtime_authorized_event_and_isolation` timed out waiting at its `10.0s` `asyncio.wait_for` ceiling on remote Supabase WAL delivery. |
| **Supabase Integration Re-verification** | `.\.venv\Scripts\python.exe -m pytest tests/test_supabase_integration.py -v` | **7 passed, 0 failed** (`117.25s`, run immediately following the full suite without code changes, verifying `test_live_supabase_realtime_authorized_event_and_isolation` passes cleanly). |
| **Departmental Portal (Web)** | `npm test -- --run; npm run build` (`frontend/departmental-portal`) | **7/7 Vitest tests passed** (`3.34s`); `tsc -b && vite build` **succeeded** (`5.40s`). |
| **Developer Portal (Web)** | `npm test -- --run; npm run build` (`frontend/developer-portal`) | **5/5 Vitest tests passed** (`4.29s`); `tsc -b && vite build` **succeeded** (`12.92s`). |
| **Civilian App (Flutter + Android)** | `flutter analyze; flutter test` & `flutter build apk --release --dart-define-from-file=.env` | **0 analyzer issues; 1/1 widget test passed**; `app-release.apk` -> `pravah_civilian.apk` **built (`54.6 MB` / `57,304,095` bytes)** in `129.3s`. |
| **Rescue App (Flutter + Android)** | `flutter analyze; flutter test` & `flutter build apk --release --dart-define-from-file=.env` | **0 analyzer issues; 2/2 widget tests passed**; `app-release.apk` -> `pravah_rescue.apk` **built (`53.1 MB` / `55,716,329` bytes)** in `63.8s`. |
| **Secret & Map-Exclusion Scans** | `Select-String` across `frontend/**/*.{ts,tsx,dart,yaml,json}` | **0 leaked secrets** (`GEMINI_API_KEY`, `SUPABASE_SECRET_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `SUPABASE_JWT_SECRET`, `postgres:` URIs); **0 interactive map packages/components** in `civilian-app` or `developer-portal`. |

---

## 6. Security & Boundary Guarantees Verified

- **Human-In-The-Loop Optimization Guard:** `allocation_plans.creates_rescue_mission` and `allocation_human_reviews.creates_rescue_mission` enforce `FALSE` at Pydantic contract, service logic, and PostgreSQL `CHECK` constraint levels; approving a plan strictly sets `accepted_for_planning` without launching rescue missions.
- **Role-Based Access Control (RBAC):** Guest/civilian/rescue roles receive `401`/`403` on resource mutations, urgency scoring, and CP-SAT optimization; departments cannot mutate or view unrelated departmental resources/incidents; developer accounts are blocked (`403`) from mutating operational urgency scores, resource inventories, or allocation plans while running isolated sandboxes (`operational_state_modified = False`).
- **Amendments A01–A03 Preserved:** Fire and Transport alerts automatically route deduplicated alerts to Police without auto-dispatch; civilian mobile and developer web applications exclude all interactive GIS map views.

---

## 7. Known Limitations & Unverified Hardware Items

- **Physical Android Device Field Test Pending Manual Install:** Release APKs (`pravah_civilian.apk` and `pravah_rescue.apk`) were compiled, verified on disk, and pointed at the verified LAN API endpoint (`http://172.16.9.250:8000`), but live on-device GPS acquisition and hardware camera capture on a physical Android phone require manual USB/ADB installation (`adb install`).
- **Mock LLM & Prototype Urgency Calibration:** Until `GEMINI_API_KEY` is added to `backend/.env`, AI classification relies on `MockMultimodalLLMProvider`. WSM weights, reference waiting durations, and hazard demand templates remain explicitly documented prototype baseline parameters rather than validated emergency-service standards.
- **Scope Preserved for Phase 4:** Full interactive MapLibre GL maps, turn-by-turn rescue routing, live rescue background GPS tracking, interdepartmental chat, and operational mission execution are intentionally left unimplemented until Phase 4.

---

## 8. Readiness for Phase 4

**Ready.** PRAVAH Phase 3 delivers a working end-to-end hackathon MVP on branch `feat/phase-3-integration-optimization` with live Supabase integration, OSRM road travel times, strict lexicographic CP-SAT recommendations, departmental and developer web consoles, and installable civilian and rescue APKs. Next step in Phase 4 is connecting accepted plans (`accepted_for_planning`) into interactive MapLibre workspaces, live rescue team navigation, and operational dispatch execution.
