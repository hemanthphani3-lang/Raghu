# PRAVAH — Phase 2 Completion Report (`Incident Intelligence and Geospatial Processing`)

**Project:** PRAVAH — *Priority-based Resource Allocation through Visual Analysis of Hazards* (Visakhapatnam)  
**Git Branch:** `feat/phase-2-incident-intelligence` (`main` untouched at `8556203`)  
**Phase Status:** Completed and verified across backend, database, and frontends (not merged or pushed to `main`; Phase 3 not started)

---

## 1. Features Implemented

1. **Civilian Mobile Application Incident & Offline Workflow (`frontend/civilian-app/`)**
   - **Standard Reporting & One-Tap SOS (`home_screen.dart`, `report_incident_screen.dart`):** Extensible 15-category `HazardCategory` taxonomy (`fire`, `laboratory_industrial_fire`, `explosion`, `traffic_accident`, `medical_emergency`, `power_outage`, `structural_collapse`, `public_safety`, `transport_emergency`, `flood`, `cyclone`, `chemical_hazmat`, `landslide`, `marine_coastal`, `other`), optional static photo capture/gallery picker via `ImagePickerMediaService` (`image_picker`), optional description, and zero-friction One-Tap SOS dispatch alerting all five active departments.
   - **Automatic GPS & Fallback Handling (`location_service.dart`):** Acquires coordinates, horizontal accuracy, timestamp, and source via `geolocator`, falls back to last-known device location with uncertainty metadata (`is_last_known_location = true`, `requires_location_assistance = true`), and preserves reports when GPS is denied/unavailable (`location_unavailable = true`) without interactive map dependencies (`MapLibre` strictly absent).
   - **Persistent Offline Synchronization (`offline_queue_service.dart`, `report_sync_controller.dart`):** Local `sqflite` table (`offline_reports` on native platforms; in-memory fallback on Web/headless tests) tracks explicit `queued -> sending -> received -> failed` states, recovers interrupted `sending` items on app restart, deduplicates retries via client UUID (`client_submission_id`), and synchronizes automatically upon connectivity restoration (`connectivityStreamProvider`). Server delivery is never claimed without FastAPI acknowledgement (`received`).

2. **Durable Backend Ingestion & Security Hardening (`backend/app/api/v1/reports.py`, `incident_pipeline.py`, `core/exceptions.py`)**
   - Accepts `application/json` or `multipart/form-data` (`payload_json` + optional single `image`) from authenticated civilians (`report:submit`) or restricted guest sessions (`GuestPrincipal`).
   - Validates coordinates, timestamps, categories, MIME headers, and binary signatures via `StorageService` (`upload_private_object` / `upload_guest_incident_image`), storing citizen images strictly in the private `pravah-incident-media` Supabase Storage bucket.
   - Persists `public.civilian_reports` (`received`) before executing external classification so AI outages cannot drop accepted emergency reports.
   - Transitions reports through `processing`, `routed`, `manual_review_required`, or `processing_failed_recoverable`; enforces non-SOS sliding-window rate limits (`RateLimitExceededError` HTTP `429` configurable via `REPORT_RATE_LIMIT_*`) while letting One-Tap SOS bypass rate limiting.

3. **Multimodal LLM Intelligence Engine (`backend/app/services/llm_provider.py`)**
   - Provider-independent `MultimodalLLMProvider` interface implementing real `GeminiMultimodalProvider` (HTTPX REST `generateContent` for `gemini-2.5-flash` with configurable timeouts/retries) alongside a clearly labeled `MockMultimodalLLMProvider` (`is_mock_provider = True`) used only when `GEMINI_API_KEY` is unconfigured.
   - Strips citizen personal identifiers and precise GPS coordinates before calling external AI providers; wraps citizen text in `<untrusted_evidence>` delimiters and neutralizes prompt-injection patterns via `sanitize_untrusted_text`.
   - Enforces the Section 6.4 fallback matrix (One-Tap SOS broadcast, category-only deterministic skip, multimodal conflict detection, manual-category fallback on AI outage, and all-5 broadcast fallback when unclassifiable). Confidence/uncertainty is represented explicitly as a non-probabilistic heuristic (`uncertainty_indicator`).

4. **Geospatial Intelligence Engine (`backend/app/services/geospatial_service.py`)**
   - Validates finite WGS84 coordinates (`validate_coordinates`), computes exact great-circle screening distances using Earth radius `R = 6,371.0 km` (`haversine_distance_km` / `haversine_distance_m`), evaluates points against the configurable approximate Visakhapatnam prototype polygon (`Phase2-Visakhapatnam-V1`, explicitly labeled `is_approximate_boundary = True`) using `Shapely` and `GeoPandas` without rejecting out-of-boundary or location-unavailable emergencies, and executes GIST-indexed `ST_DWithin` / `ST_Distance` PostGIS queries (`find_nearby_candidate_incidents`).

5. **Adaptive Spatiotemporal Incident Clustering (`backend/app/services/clustering_service.py`)**
   - Incremental ST-DBSCAN-inspired association evaluating spatial proximity, temporal proximity, category compatibility (`_COMPATIBILITY_GROUPS`), description Jaccard similarity, optional 64-bit perceptual image dHash similarity (`compute_image_dhash_hex`, `compare_dhash_similarity` via `Pillow`), GPS uncertainty radius expansion, and incident status.
   - Configurable category-specific tolerances loaded from `public.intelligence_policies` (`min_cluster_size = 2` confirmation while isolated single reports immediately create actionable incidents).
   - Concurrency-safe `pg_advisory_xact_lock` cell locking (`acquire_spatial_clustering_lock`) prevents duplicate incident splits under simultaneous report arrivals.
   - Provenance-preserving `merge_incidents`, `split_incident`, and `reassociate_report` operations retain historical `incident_report_associations` and log `incident_merged` / `incident_split` events without treating report count as severity.

6. **Deterministic Departmental Routing & Persistent/Realtime Notifications (`routing_policy.py`, `notifications.py`, `incident_pipeline.py`)**
   - Centralized routing policy enforces Amendments **A01** (`fire_rescue` -> auto supporting `police`), **A02** (`transport` -> auto supporting `police`), combined single deduplicated `police` notification (`A01_A02_COMBINED_POLICE_ALERT`), targeted non-Fire/Transport routes (`medical_health`, `power_epdcl`, `police`), interdepartmental supporting requests, and all-5 broadcast fallback for unidentified / One-Tap SOS / uncertain reports without automatic deployment (`auto_deploy_triggered = False`).
   - Re-associated/clustered follow-up reports update incident report counts cleanly without re-sending duplicate initial alerts unless new departmental involvement arises.
   - `GET /api/v1/notifications?since=<UTC>` supports reconnect recovery alongside `acknowledged_at` tracking and explicit `push_delivery_status = 'in_app_realtime_only'` when external push credentials are absent.

7. **Operational Claiming & Departmental Web Workspaces (`incidents.py`, `frontend/departmental-portal/`)**
   - `POST /api/v1/incidents/{id}/claim` acquires exclusive atomic lead ownership via PostgreSQL `uq_active_incident_claim` (returning HTTP `409 Conflict` on concurrent claims) and emits `claim_notification` updates to participating departments.
   - Functional `IncidentManagementSection` & `NotificationsSection` (across all 5 workspaces sharing one codebase) render live inboxes, auto-notified Police rule badges, private citizen photos via 300s signed URLs, human verification (`POST /verify`), location correction (`PATCH /location`), category override & re-routing (`PATCH /classification`), supporting-department alerts (`POST /supporting-departments`), and notification acknowledgement.

8. **Developer Monitoring Analytics & Phase 3 Handoff Contract (`analytics.py`, `frontend/developer-portal/`, `phase2.py`)**
   - `GET /api/v1/analytics/phase2/summary` & `GET /api/v1/analytics/audit-records` compute live database aggregates (report totals, duplicate reduction percentage via `incident_report_associations`, broadcast/claim counts, average AI latency, real vs. mock counts, department notifications, and clustering events) while excluding interactive GIS maps, citizen photos/PII, raw GPS locations, and unverified Precision/Recall/F1 scores.
   - Upgraded `GlobalOverviewSection`, `IncidentIntelligenceSection`, `ClusteringAnalysisSection`, `GeospatialAnalyticsSection`, and `AuditLogsSection` with `recharts` bar charts and telemetry tables.
   - Exposed `GET /api/v1/incidents/{id}/phase3-contract` (`Phase3IncidentContractResponse`) and chronological `incident_processing_events` lifecycle triggers ready for Phase 3 MCDA urgency & OR-Tools CP-SAT optimization (with zero premature urgency scoring or optimization run in Phase 2).

---

## 2. Files Created and Modified

- **Database Migrations:**
  - `infrastructure/supabase/migrations/0017_phase2_incident_intelligence.sql` (enum extensions, nullable GPS columns & metadata, `incident_department_states`, `incident_processing_events`, `intelligence_policies`, refined `department_can_access_incident`, RLS & Realtime publication)
  - `infrastructure/supabase/migrations/0018_phase2_seed_policies_and_scenarios.sql` (approximate Visakhapatnam polygon + adaptive ST-DBSCAN tolerances policy seed and state backfill)
- **Backend (`backend/`):**
  - Config & Exceptions: `backend/.env.example`, `backend/requirements.txt`, `backend/app/core/config.py`, `backend/app/core/exceptions.py`
  - Auth & DI: `backend/app/auth/types.py`, `backend/app/auth/dependencies.py`, `backend/app/auth/jwt.py`, `backend/app/api/deps.py`
  - Models & Schemas: `backend/app/models/incident.py`, `backend/app/models/coordination.py`, `backend/app/models/__init__.py`, `backend/app/schemas/common.py`, `backend/app/schemas/incident.py`, `backend/app/schemas/coordination.py`, `backend/app/schemas/phase2.py`, `backend/app/schemas/__init__.py`
  - Services: `backend/app/services/geospatial_service.py`, `backend/app/services/llm_provider.py`, `backend/app/services/clustering_service.py`, `backend/app/services/incident_pipeline.py`, `backend/app/services/storage_service.py`, `backend/app/services/routing_policy.py`
  - API Routers: `backend/app/api/v1/reports.py`, `backend/app/api/v1/incidents.py`, `backend/app/api/v1/notifications.py`, `backend/app/api/v1/analytics.py`, `backend/app/api/v1/map.py`, `backend/app/api/v1/router.py`
  - Tests: `backend/tests/test_validation_and_errors.py`, `backend/tests/test_phase2_unit.py`, `backend/tests/test_phase2_integration.py`
- **Frontends (`frontend/`):**
  - Shared: `frontend/shared/contracts/pravah-contracts.ts`
  - Civilian App: `frontend/civilian-app/pubspec.yaml`, `pubspec.lock`, `lib/core/constants/hazard_categories.dart`, `lib/models/report_draft.dart`, `lib/services/location_service.dart`, `lib/services/media_picker_service.dart`, `lib/services/offline_queue_service.dart`, `lib/networking/api_client.dart`, `lib/state/report_sync_controller.dart`, `lib/state/providers.dart`, `lib/widgets/civilian_widgets.dart`, `lib/screens/home/home_screen.dart`, `lib/screens/report/report_incident_screen.dart`, `lib/screens/other/other_screens.dart`, `test/widget_test.dart`
  - Departmental Portal: `frontend/departmental-portal/src/services/pravahApi.ts`, `src/features/sections/PhaseTwoSections.tsx`, `src/features/sections/NotificationsSection.tsx`, `src/__tests__/DepartmentalPortal.test.tsx`
  - Developer Portal: `frontend/developer-portal/package.json`, `package-lock.json`, `src/test/setup.ts`, `src/services/developerApi.ts`, `src/features/sections/GlobalOverviewSection.tsx`, `src/features/sections/PendingAnalyticsSections.tsx`, `src/__tests__/DeveloperPortal.test.tsx`
- **Documentation:**
  - `README.md`, `docs/architecture.md`, `docs/database-schema.md`, `docs/api-contracts.md`, `docs/frontend-architecture.md`, `docs/phase-2-completion-report.md`

---

## 3. Database Migrations Status

All migrations (`0001` through `0018`) were applied cleanly to the configured Supabase PostgreSQL instance (`db.jbuwzxjdumptuiibeihz.supabase.co`) via `backend\.venv\Scripts\python.exe ..\infrastructure\supabase\apply_migrations.py` with **0 pending migrations**. PostgreSQL domain tables total **32** matching SQLAlchemy ORM metadata.

---

## 4. Essential Test & Verification Results

All automated suites passed after final edits:

| Suite / Application | Command | Observed Result | Scope Notes |
| :--- | :--- | :--- | :--- |
| **Backend Complete Suite** (Phase 1 Unit + Phase 1 Live Supabase + Phase 2 Unit + Phase 2 Live Scenarios A–H) | `.\.venv\Scripts\python.exe -m pytest -v` | **57 passed, 0 failed** (`518.16s`, 1 Starlette deprecation warning) | Live DB/Storage/Auth/RLS/Realtime & Scenarios A–H ran against Supabase (`MockMultimodalLLMProvider` active where `GEMINI_API_KEY` unset; `GeminiMultimodalProvider` verified via HTTPX `MockTransport` for live REST format & PII exclusion). |
| **Civilian App (`frontend/civilian-app/`)** | `flutter analyze; flutter test` & `flutter build web --release` | **No analyzer issues; 1/1 widget test passed; Web release build succeeded** | Covers One-Tap SOS server ack, offline queue -> synced delivery, category validation, settings connectivity, and zero MapLibre/maps. |
| **Departmental Portal (`frontend/departmental-portal/`)** | `npm test -- --run; npm run build` | **5/5 Vitest tests passed; TypeScript + Vite production build succeeded** | Covers all 5 departments, cross-dept URL 403 rejection, Phase 2 Incident Management Inbox + A01 badge + Claim button. |
| **Developer Portal (`frontend/developer-portal/`)** | `npm test -- --run; npm run build` | **3/3 Vitest tests passed; TypeScript + Vite production build succeeded** | Covers 12 nav sections, live health, Phase 2 Recharts analytics without fabricated F1 metrics, scrubbed audit log, and zero MapLibre. |
| **Rescue App (`frontend/rescue-app/`)** | `flutter analyze; flutter test; flutter build web --release` | **No analyzer issues; 2/2 widget tests passed; Web release build succeeded** | Regression verified untouched. |
| **Security & Map Checks** | `Select-String` secret & MapLibre scans | **0 matches** for privileged keys in all frontend source trees; **0 interactive map implementations** in `civilian-app` & `developer-portal` | Verified no `service_role`, `SUPABASE_SECRET_KEY`, `GEMINI_API_KEY`, or `postgresql://` leaked to client apps. |

---

## 5. Configuration Still Required (Optional / External Services)

1. **`GEMINI_API_KEY` (`backend/.env`):** Currently unset in local `.env` (`gemini_configured= False`), so runtime classification executes `MockMultimodalLLMProvider` (explicitly marked `is_mock_provider: true`). Set `GEMINI_API_KEY=<your-google-ai-studio-key>` and restart Uvicorn to switch seamlessly to live `GeminiMultimodalProvider` (`gemini-2.5-flash`).
2. **External Push Notifications (`PUSH_NOTIFICATIONS_ENABLED`):** Currently `false`; push credentials (FCM/APNs) are unconfigured, so persistent PostgreSQL notifications and Supabase Realtime deliver alerts with `push_delivery_status = 'in_app_realtime_only'`.
3. **City Boundary Calibration (`public.intelligence_policies`):** Uses the explicitly labeled approximate Visakhapatnam demonstration polygon (`phase2-visakhapatnam-v1`) until an official municipal GIS boundary shapefile/GeoJSON is imported.

---

## 6. Known Limitations

- **Mock LLM Visual Parsing:** Without `GEMINI_API_KEY`, `MockMultimodalLLMProvider` uses deterministic hazard keyword & category rules alongside uploaded image metadata/hashes (`dhash`) rather than true visual pixel comprehension, and appropriately flags photo-only uploads without text for human confirmation (`requires_human_review = True`).
- **Push Notifications:** In-app Supabase Realtime + PostgreSQL reconnect catch-up (`?since=`) are active; mobile OS background push notifications remain unconfigured until FCM/APNs credentials are supplied.
- **Unimplemented Phase 3 & Phase 4 Features (By Scope):** Final MCDA urgency calculation, OR-Tools CP-SAT allocation optimization, OSRM road-routing matrices, live rescue mission dispatch, and full threaded interdepartmental chat are intentionally excluded until Phase 3 / Phase 4.

---

## 7. Instructions to Run the Complete Phase 2 Workflow

1. **Start Backend (`backend/`):**
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
   ```
2. **Start Departmental Portal (`frontend/departmental-portal/`):**
   ```powershell
   npm run dev -- --port 5173
   ```
3. **Start Developer Portal (`frontend/developer-portal/`):**
   ```powershell
   npm run dev -- --port 5174
   ```
4. **Launch Civilian App (`frontend/civilian-app/`):**
   ```powershell
   flutter run -d chrome --dart-define-from-file=.env
   ```
5. **End-to-End Demo Verification:** Submit a Standard Report (or offline queued report) or One-Tap SOS in the Civilian App -> observe multimodal triage, clustering, and A01/A02 Police auto-notification inside Departmental Incident Management (`5173`) -> claim/verify/correct incident -> view non-PII consolidation charts and audit logs in Developer Portal (`5174`).

---

## 8. Readiness for Phase 3

**Ready.** Every consolidated incident exposes a versioned Phase 3 contract at `GET /api/v1/incidents/{id}/phase3-contract` alongside chronological `incident_processing_events` lifecycle triggers (`incident_created`, `incident_classification_changed`, `incident_location_changed`, `incident_verification_changed`, `incident_merged`, `incident_split`, `incident_responsibility_changed`), enabling Phase 3 MCDA urgency scoring and OR-Tools CP-SAT optimization to begin without modifying the Phase 2 pipeline.
