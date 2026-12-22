# PRAVAH Shared API Contracts (`/api/v1`)

All **PRAVAH** (**Priority-based Resource Allocation through Visual Analysis of Hazards**) clients (`civilian-app`, `rescue-app`, `departmental-portal`, `developer-portal`) and the FastAPI backend adhere to these shared contracts.

## Conventions

- **Base API Prefix:** `/api/v1` (except root liveness `/health`).
- **Identifiers:** RFC 4122 UUID strings (`xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`).
- **Timestamps:** UTC ISO-8601 strings ending in `Z` (e.g., `2026-12-22T13:30:00Z`).
- **Geographic Coordinates:** WGS84 (`SRID 4326`) object `{"latitude": <float>, "longitude": <float>}`.
- **Naming:** `snake_case` JSON field names across all requests and responses.
- **Correlation Header:** Every request accepts and returns `X-Request-ID`.
- **Standard Error Envelope:**

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "One or more request parameters failed validation.",
    "details": [
      {
        "field": "query.limit",
        "message": "Input should be greater than or equal to 1",
        "issue_type": "greater_than_equal"
      }
    ]
  },
  "request_id": "6f7b0f30-7c4a-4f3b-b3d8-30a93a668a01",
  "timestamp": "2026-12-22T13:30:00Z"
}
```

---

## Implemented Foundation Endpoints (Subphase 1.1 & 1.2)

### 0a. Application Health (`GET /health`)
**Response (`200 OK`):**
```json
{
  "status": "ok",
  "service": "pravah-api",
  "version": "0.1.0",
  "environment": "development",
  "database_configured": true,
  "timestamp": "2026-12-22T13:30:00Z"
}
```

### 0b. Database Health (`GET /api/v1/health/database`)
**Response when connected (`200 OK`):**
```json
{
  "status": "healthy",
  "configured": true,
  "reachable": true,
  "backend": "postgresql+psycopg",
  "message": "Database connectivity verified.",
  "timestamp": "2026-12-22T13:30:00Z"
}
```

**Response when unconfigured (`200 OK`):**
```json
{
  "status": "unconfigured",
  "configured": false,
  "reachable": false,
  "backend": "postgresql+psycopg",
  "message": "Database is unconfigured. Supabase PostgreSQL connectivity has not been configured yet.",
  "timestamp": "2026-12-22T13:30:00Z"
}
```

---

## Shared Contracts (Subphase 1.2 Live Foundation & Future Subphase 1.3+ Workflows)

> **Scope Note:** Health, Database Health, Authentication (`/api/v1/auth/...`), Department Records (`GET /api/v1/departments`), and Protected Storage (`/api/v1/storage/...`) are implemented live in Subphase 1.2. Areas 3–11 define contracts in `backend/app/schemas/` and `frontend/shared/contracts/pravah-contracts.ts` without implementing LLM classification, ST-DBSCAN, MCDA, CP-SAT, OSRM, messaging, or deployment operational logic yet.

### 1. Authentication, Profile Information, & Guest Reporting (Implemented in Subphase 1.2)
- **Live Endpoints:**
  - `GET /api/v1/auth/me` — Validates Supabase Auth Bearer JWT (`ES256`/`RS256`/`EdDSA` via JWKS or `HS256` secret), resolves backend-authoritative profile, role, department, and rescue team from PostgreSQL, and returns `AuthContextResponse`.
  - `PATCH /api/v1/auth/me` — Updates allowed non-privileged personal fields (`full_name`, `phone`, `avatar_url`, `preferred_language`). Any attempt to submit `role_id`, `department_id`, or `is_active` is rejected (`422` via Pydantic `extra="forbid"` + database trigger `42501`).
  - `POST /api/v1/auth/guest-session` — Issues a restricted, short-lived Bearer token (`scope="guest"`, capability `report:submit_restricted`) for future Subphase 1.3+ civilian hazard submission. Rejected (`401`) on `/api/v1/auth/me` and all protected departmental/rescue/storage routes.
- **Role Scopes:** `civilian | rescue | department | developer | system`

**Example Response (`200 OK` on `GET /api/v1/auth/me` for Rescue Personnel):**
```json
{
  "authenticated": true,
  "user_id": "4a1d2d9c-0c4a-40fa-92c0-112233445566",
  "full_name": "K. Srinivas Rao",
  "role": {
    "id": "22222222-2222-4222-8222-000000000002",
    "code": "rescue_personnel",
    "name": "Rescue Personnel",
    "scope": "rescue"
  },
  "department_id": "11111111-1111-4111-8111-000000000002",
  "department_name": "Fire and Emergency Services",
  "assigned_rescue_team": {
    "id": "91000000-0000-4000-8000-000000000002",
    "team_code": "SIM-FIRE-TEAM-01",
    "name": "Marripalem Fire & Rescue Squad Alpha (Simulated)",
    "status": "standby"
  },
  "account_status": "active",
  "authorized_capabilities": [
    "profile:read_own",
    "profile:update_own",
    "rescue_team:read_own",
    "mission:read_assigned",
    "mission:update_assigned",
    "location:stream_own",
    "channel:participate_assigned",
    "storage:upload_own"
  ],
  "profile": {
    "id": "4a1d2d9c-0c4a-40fa-92c0-112233445566",
    "role": {
      "id": "22222222-2222-4222-8222-000000000002",
      "code": "rescue_personnel",
      "name": "Rescue Personnel",
      "scope": "rescue"
    },
    "department": {
      "id": "11111111-1111-4111-8111-000000000002",
      "code": "fire_rescue",
      "name": "Fire and Emergency Services",
      "short_name": "Fire & Emergency",
      "category": "fire_rescue",
      "is_active": true
    },
    "assigned_rescue_team": {
      "id": "91000000-0000-4000-8000-000000000002",
      "team_code": "SIM-FIRE-TEAM-01",
      "name": "Marripalem Fire & Rescue Squad Alpha (Simulated)",
      "status": "standby"
    },
    "full_name": "K. Srinivas Rao",
    "phone": "+91-9000000001",
    "email": "rescuer.fire@visakhapatnam.example",
    "avatar_url": null,
    "preferred_language": "en",
    "is_active": true,
    "created_at": "2026-12-22T10:00:00Z",
    "updated_at": "2026-12-22T10:00:00Z"
  },
  "permissions": [
    "profile:read_own",
    "profile:update_own",
    "rescue_team:read_own",
    "mission:read_assigned",
    "mission:update_assigned",
    "location:stream_own",
    "channel:participate_assigned",
    "storage:upload_own"
  ],
  "workspace_scope": "rescue",
  "issued_at": "2026-12-22T13:00:00Z",
  "expires_at": "2026-12-22T14:00:00Z"
}
```

**Example Response (`200 OK` on `POST /api/v1/auth/guest-session`):**
```json
{
  "guest_session_id": "5b2c3d4e-1111-4222-8333-445566778899",
  "token_type": "Bearer",
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "scope": "guest",
  "authorized_capabilities": ["report:submit_restricted"],
  "expires_at": "2026-12-22T14:00:00Z"
}
```

### 2. Department Records (Implemented: `GET /api/v1/departments`)
- **Query Params:** `active_only` (`bool`, default `true`), `category` (`DepartmentCategory`, optional), `limit` (`1..100`, default `20`), `offset` (`>=0`, default `0`).
- **Active Categories (Five Finalized Departments):** `law_enforcement | fire_rescue | medical_health | transport | power_utility` *(availability is queried live from PostgreSQL `departments.is_active`, returning `"source": "database"`; falls back to `"reference_catalog"` only when `DATABASE_URL` is unconfigured)*.

**Example Response (`200 OK`):**
```json
{
  "source": "database",
  "items": [
    {
      "id": "11111111-1111-4111-8111-000000000001",
      "code": "police",
      "name": "Police Department",
      "short_name": "Police",
      "category": "law_enforcement",
      "description": "Law and order, traffic corridor clearance, perimeter security, and crowd evacuation coordination in Visakhapatnam.",
      "contact_phone": null,
      "contact_email": null,
      "headquarters_address": "Police Commissionerate, Suryabagh, Visakhapatnam",
      "headquarters_location": { "latitude": 17.7118, "longitude": 83.3025 },
      "is_active": true,
      "created_at": "2026-12-22T00:00:00Z",
      "updated_at": "2026-12-22T00:00:00Z"
    }
  ],
  "pagination": {
    "total": 5,
    "limit": 20,
    "offset": 0
  }
}
```

### 3. Civilian Incident Reports & Location Correction (Contract Only)
- **Planned Endpoints:** `POST /api/v1/reports`, `GET /api/v1/reports/{report_id}`, `PATCH /api/v1/incidents/{incident_id}/location`
- **Supported Fields:**
  - `id` (unique server report UUID) & `client_submission_id` (client idempotency UUID)
  - `is_sos` (`bool`, supports **One-Tap SOS** with coordinates only — no text or photo required)
  - `incident_category` / `reported_hazard_hint` (optional `HazardType`)
  - `photo_url` / `media_urls` (optional static photograph)
  - `raw_description` (optional text description)
  - `location` (automatically acquired GPS `latitude` / `longitude`), `location_accuracy_m`, `location_captured_at`
  - Reporter coordinates initialize `incidents.initial_location` and allow subsequent authorized correction via `IncidentLocationCorrectionRequest`.

**Example Request A — Standard Report (`POST /api/v1/reports`):**
```json
{
  "client_submission_id": "9f6490e1-a6e7-44a9-a776-5e534793c111",
  "is_sos": false,
  "incident_category": "power_outage",
  "raw_title": "Sparking transformer near Beach Road",
  "raw_description": "Fallen overhead feeder cable sparking across traffic lane near junction.",
  "photo_url": "https://storage.example/reports/beach-road-feeder.jpg",
  "media_urls": ["https://storage.example/reports/beach-road-feeder.jpg"],
  "location": { "latitude": 17.7166, "longitude": 83.3235 },
  "location_accuracy_m": 12.5,
  "location_captured_at": "2026-12-22T13:19:58Z",
  "address_text": "Beach Road, Pandurangapuram, Visakhapatnam",
  "ward_or_zone": "Beach Road Corridor",
  "reported_at": "2026-12-22T13:20:00Z"
}
```

**Example Request B — One-Tap SOS (`POST /api/v1/reports`):**
```json
{
  "client_submission_id": "8a4120c3-9d01-4a7e-9c11-1234567890ab",
  "is_sos": true,
  "location": { "latitude": 17.7211, "longitude": 83.3099 },
  "location_accuracy_m": 7.5,
  "location_captured_at": "2026-12-22T13:20:10Z"
}
```

**Example Response (`201 Created`):**
```json
{
  "id": "a7717b91-598c-44a3-9b8d-010203040506",
  "reporter_profile_id": "4a1d2d9c-0c4a-40fa-92c0-112233445566",
  "client_submission_id": "9f6490e1-a6e7-44a9-a776-5e534793c111",
  "is_sos": false,
  "incident_category": "power_outage",
  "reported_hazard_hint": "power_outage",
  "raw_title": "Sparking transformer near Beach Road",
  "raw_description": "Fallen overhead feeder cable sparking across traffic lane near junction.",
  "photo_url": "https://storage.example/reports/beach-road-feeder.jpg",
  "media_urls": ["https://storage.example/reports/beach-road-feeder.jpg"],
  "location": { "latitude": 17.7166, "longitude": 83.3235 },
  "location_accuracy_m": 12.5,
  "location_captured_at": "2026-12-22T13:19:58Z",
  "address_text": "Beach Road, Pandurangapuram, Visakhapatnam",
  "ward_or_zone": "Beach Road Corridor",
  "ingestion_status": "received",
  "linked_incident_id": null,
  "reported_at": "2026-12-22T13:20:00Z",
  "created_at": "2026-12-22T13:20:02Z",
  "updated_at": "2026-12-22T13:20:02Z"
}
```

**Example Request — Authorized Location Correction (`PATCH /api/v1/incidents/{incident_id}/location`):**
```json
{
  "corrected_location": { "latitude": 17.7171, "longitude": 83.3239 },
  "correction_reason": "Verified exact transformer pole coordinates by Police patrol on scene."
}
```

### 4. Incident Classification Results — Multimodal LLM Schema (Contract Only)
- **Planned Endpoints:** `POST /api/v1/incidents/{incident_id}/classifications`, `GET /api/v1/incidents/{incident_id}/classifications`
- **Modalities:** `text | image | multimodal | human_override`
- **Review Statuses:** `auto_accepted | uncertain_needs_review | human_verified | human_overridden`
- **Severity Levels:** `low | moderate | high | critical | extreme`

**Example Request:**
```json
{
  "incident_id": "b1925c42-2f2e-4f88-a140-778899001122",
  "primary_category": "power_outage",
  "secondary_categories": ["fire", "traffic_accident"],
  "severity_level": "high",
  "modality": "multimodal",
  "confidence_score": 0.89,
  "model_name": "multimodal-llm",
  "model_version": "contract-placeholder-v1",
  "supporting_evidence": {
    "visual_cues": ["downed high-voltage line", "visible arcing near road median"],
    "text_cues": ["sparking across traffic lane"]
  },
  "recommended_departments": ["power_epdcl", "police", "fire_rescue"],
  "review_status": "auto_accepted",
  "requires_human_review": false,
  "uncertainty_reason": null,
  "raw_labels": { "live_wire_detected": true, "road_obstructed": true }
}
```

**Example Response (`201 Created`):**
```json
{
  "id": "c450d341-b1bd-4cb2-89b9-334455667788",
  "incident_id": "b1925c42-2f2e-4f88-a140-778899001122",
  "civilian_report_id": null,
  "primary_category": "power_outage",
  "hazard_type": "power_outage",
  "secondary_categories": ["fire", "traffic_accident"],
  "severity_level": "high",
  "modality": "multimodal",
  "confidence_score": 0.89,
  "model_name": "multimodal-llm",
  "model_version": "contract-placeholder-v1",
  "supporting_evidence": {
    "visual_cues": ["downed high-voltage line", "visible arcing near road median"],
    "text_cues": ["sparking across traffic lane"]
  },
  "recommended_departments": ["power_epdcl", "police", "fire_rescue"],
  "review_status": "auto_accepted",
  "requires_human_review": false,
  "uncertainty_reason": null,
  "raw_labels": { "live_wire_detected": true, "road_obstructed": true },
  "is_current": true,
  "classified_by_profile_id": null,
  "classified_at": "2026-12-22T13:21:00Z"
}
```

### 5. Resource Records & Availability (Contract Only)
- **Planned Endpoints:** `GET /api/v1/resources`, `POST /api/v1/resources`, `POST /api/v1/resources/{resource_id}/availability`
- **Resource Statuses:** `available | reserved | deployed | maintenance | offline | decommissioned`
- **Availability States:** `available | soft_reserved | committed_reserved | deployed | maintenance | unavailable`

**Example Request (`POST /api/v1/resources`):**
```json
{
  "owner_department_id": "11111111-1111-4111-8111-000000000002",
  "resource_code": "FIRE-TANKER-004",
  "name": "Rapid Intervention Fire Tender",
  "resource_type": "fire_tender",
  "total_quantity": 2,
  "available_quantity": 2,
  "unit_label": "vehicle",
  "home_station_name": "Marripalem Fire Station",
  "home_location": { "latitude": 17.7385, "longitude": 83.2584 },
  "current_location": { "latitude": 17.7385, "longitude": 83.2584 },
  "metadata": { "water_capacity_liters": 4500, "foam_equipped": true }
}
```

**Example Response (`201 Created`):**
```json
{
  "id": "d3210b84-8f30-45ec-b39d-998877665544",
  "owner_department_id": "11111111-1111-4111-8111-000000000002",
  "resource_code": "FIRE-TANKER-004",
  "name": "Rapid Intervention Fire Tender",
  "resource_type": "fire_tender",
  "status": "available",
  "total_quantity": 2,
  "available_quantity": 2,
  "unit_label": "vehicle",
  "home_station_name": "Marripalem Fire Station",
  "home_location": { "latitude": 17.7385, "longitude": 83.2584 },
  "current_location": { "latitude": 17.7385, "longitude": 83.2584 },
  "capabilities": [],
  "version": 1,
  "created_at": "2026-12-22T13:22:00Z",
  "updated_at": "2026-12-22T13:22:00Z"
}
```

### 6. Urgency Scores (Contract Only)
- **Planned Endpoints:** `GET /api/v1/urgency/configurations/active`, `GET /api/v1/incidents/{incident_id}/urgency`

**Example Response (`200 OK`):**
```json
{
  "id": "e1827c93-4e2f-4919-8385-556677889900",
  "incident_id": "b1925c42-2f2e-4f88-a140-778899001122",
  "urgency_configuration_id": "33333333-3333-4333-8333-000000000001",
  "urgency_score": 78.45,
  "priority_tier": "critical",
  "factor_breakdown": {
    "severity": 31.5,
    "population_exposure": 21.0,
    "report_density": 12.2,
    "infrastructure_criticality": 9.75,
    "time_decay": 4.0
  },
  "is_current": true,
  "assessed_at": "2026-12-22T13:23:00Z"
}
```

### 7. Allocation Plans (Contract Only)
- **Planned Endpoints:** `POST /api/v1/allocation-plans`, `GET /api/v1/allocation-plans/{plan_id}`, `GET /api/v1/allocation-plans/{plan_id}/compare`
- **Plan Statuses:** `draft | proposed | approved | executing | superseded | rejected | completed`
- **Change Types:** `unchanged | added | modified | reassigned | removed`

**Example Request (`POST /api/v1/allocation-plans`):**
```json
{
  "plan_group_id": "f0112233-4455-4666-8777-889900112233",
  "parent_plan_id": null,
  "scope_type": "citywide",
  "constraints_snapshot": { "max_travel_minutes": 30, "reserve_buffer_pct": 10 }
}
```

**Example Response (`201 Created`):**
```json
{
  "id": "f9988776-6554-4332-8110-001122334455",
  "plan_group_id": "f0112233-4455-4666-8777-889900112233",
  "plan_version": 1,
  "parent_plan_id": null,
  "scope_type": "citywide",
  "incident_id": null,
  "department_id": null,
  "plan_status": "proposed",
  "solver_name": "cp_sat",
  "solver_status": "optimal",
  "objective_value": 1425.6,
  "baseline_metrics": { "covered_requirements": 4, "avg_eta_min": 24.5 },
  "projected_metrics": { "covered_requirements": 7, "avg_eta_min": 14.2 },
  "comparison_summary": { "coverage_gain_pct": 75.0, "eta_reduction_min": 10.3 },
  "assignments": [
    {
      "id": "a1234567-89ab-4cde-8123-456789abcdef",
      "allocation_plan_id": "f9988776-6554-4332-8110-001122334455",
      "incident_id": "b1925c42-2f2e-4f88-a140-778899001122",
      "resource_id": "d3210b84-8f30-45ec-b39d-998877665544",
      "requirement_id": null,
      "assigned_department_id": "11111111-1111-4111-8111-000000000002",
      "assigned_quantity": 1,
      "change_type": "added",
      "previous_incident_id": null,
      "previous_quantity": null,
      "estimated_travel_minutes": 11.5,
      "assignment_score": 92.4,
      "assignment_status": "planned",
      "rationale": { "nearest_available_unit": true }
    }
  ],
  "created_by_profile_id": "4a1d2d9c-0c4a-40fa-92c0-112233445566",
  "approved_by_profile_id": null,
  "approved_at": null,
  "created_at": "2026-12-22T13:24:00Z",
  "updated_at": "2026-12-22T13:24:00Z"
}
```

### 8. Rescue Missions (Contract Only)
- **Planned Endpoints:** `GET /api/v1/missions`, `POST /api/v1/missions/{mission_id}/updates`, `POST /api/v1/missions/{mission_id}/location`
- **Architecture Rule:** Served through **one universal rescue mobile app** where authenticated personnel are linked to their `department_id` and `rescue_team_id` via `rescue_personnel`.
- **Mission Statuses:** `assigned | acknowledged | en_route | on_scene | in_progress | completed | aborted | failed`

**Example Request (`POST /api/v1/missions/{mission_id}/updates`):**
```json
{
  "new_status": "on_scene",
  "summary": "Fire & Emergency unit arrived at Beach Road junction; securing perimeter.",
  "casualties_assisted": 1,
  "field_notes": { "feeder_isolated": false },
  "media_urls": []
}
```

**Example Response (`201 Created`):**
```json
{
  "id": "b7654321-1234-4567-89ab-fedcba987654",
  "mission_id": "c1112222-3333-4444-8555-666677778888",
  "updated_by_profile_id": "4a1d2d9c-0c4a-40fa-92c0-112233445566",
  "previous_status": "en_route",
  "new_status": "on_scene",
  "summary": "Fire & Emergency unit arrived at Beach Road junction; securing perimeter.",
  "casualties_assisted": 1,
  "field_notes": { "feeder_isolated": false },
  "media_urls": [],
  "recorded_at": "2026-12-22T13:27:00Z"
}
```

### 9. Interdepartmental Messages & Incident Claim Coordination (Contract Only)
- **Planned Endpoints:** `POST /api/v1/incidents/{incident_id}/claim`, `GET /api/v1/channels/{channel_id}/messages`, `POST /api/v1/messages`
- **Claim Atomicity & Notification Rule:** `POST /api/v1/incidents/{incident_id}/claim` guarantees only one active lead claim (`uq_active_incident_claim`) and emits `claim_notification` alerts to other active departments.

**Example Request (`POST /api/v1/incidents/{incident_id}/claim`):**
```json
{
  "department_id": "11111111-1111-4111-8111-000000000006",
  "claim_notes": "APEPDCL taking lead for downed 11kV feeder isolation."
}
```

**Example Request (`POST /api/v1/messages`):**
```json
{
  "channel_id": "77777777-8888-4999-8aaa-bbbbccccdddd",
  "reply_to_message_id": null,
  "message_type": "text",
  "body": "APEPDCL line crew dispatched; requesting Police Department traffic diversion and Transport Department bus reroute along Beach Road.",
  "metadata": { "incident_code": "VSP-2026-00014" }
}
```

**Example Response (`201 Created`):**
```json
{
  "id": "88888888-9999-4aaa-8bbb-ccccddddeeee",
  "channel_id": "77777777-8888-4999-8aaa-bbbbccccdddd",
  "sender_profile_id": "4a1d2d9c-0c4a-40fa-92c0-112233445566",
  "sender_department_id": "11111111-1111-4111-8111-000000000006",
  "reply_to_message_id": null,
  "message_type": "text",
  "body": "APEPDCL line crew dispatched; requesting Police Department traffic diversion and Transport Department bus reroute along Beach Road.",
  "metadata": { "incident_code": "VSP-2026-00014" },
  "sent_at": "2026-12-22T13:28:00Z",
  "edited_at": null
}
```

### 10. Additional Resource, Assistance, & External Resource Requests (Contract Only)
- **Planned Endpoints:** `POST /api/v1/resource-requests`, `PATCH /api/v1/resource-requests/{request_id}`, `POST /api/v1/incidents/{incident_id}/supporting-departments`, `POST /api/v1/external-resource-requests`

**Example Request — Interdepartmental Resource Request (`POST /api/v1/resource-requests`):**
```json
{
  "incident_id": "b1925c42-2f2e-4f88-a140-778899001122",
  "requesting_department_id": "11111111-1111-4111-8111-000000000002",
  "target_department_id": "11111111-1111-4111-8111-000000000006",
  "requested_capability_code": "feeder_isolation_crew",
  "requested_quantity": 1,
  "priority_level": "high",
  "justification": "Live overhead wire hazard blocking Fire and Emergency Services access."
}
```

**Example Response (`201 Created`):**
```json
{
  "id": "99999999-aaaa-4bbb-8ccc-ddddeeeeffff",
  "incident_id": "b1925c42-2f2e-4f88-a140-778899001122",
  "requesting_department_id": "11111111-1111-4111-8111-000000000002",
  "target_department_id": "11111111-1111-4111-8111-000000000006",
  "requested_by_profile_id": "4a1d2d9c-0c4a-40fa-92c0-112233445566",
  "reviewed_by_profile_id": null,
  "requested_capability_code": "feeder_isolation_crew",
  "requested_quantity": 1,
  "priority_level": "high",
  "request_status": "pending",
  "justification": "Live overhead wire hazard blocking Fire and Emergency Services access.",
  "response_notes": null,
  "requested_at": "2026-12-22T13:29:00Z",
  "responded_at": null
}
```

**Example Request — Supporting Assistance Assignment (`POST /api/v1/incidents/{incident_id}/supporting-departments`):**
```json
{
  "department_id": "11111111-1111-4111-8111-000000000009",
  "support_role": "evacuation_bus_corridor",
  "notes": "Requesting Transport Department buses to evacuate stranded commuters."
}
```

**Example Request — External Resource Request when Internal Resources Are Insufficient (`POST /api/v1/external-resource-requests`):**
```json
{
  "incident_id": "b1925c42-2f2e-4f88-a140-778899001122",
  "requesting_department_id": "11111111-1111-4111-8111-000000000003",
  "external_agency_name": "Regional Trauma Hospital Network",
  "external_agency_type": "state_agency",
  "requested_capability_code": "mobile_icu_unit",
  "requested_quantity": 2,
  "contact_details": { "desk": "State Emergency Medical Desk" },
  "notes": "Internal Visakhapatnam ALS fleet committed to active incidents."
}
```

### 11. Notifications — Targeted, Fallback Broadcast, & Post-Claim Alerts (Contract Only)
- **Planned Endpoints:** `GET /api/v1/notifications`, `POST /api/v1/notifications/read`, `POST /api/v1/alerts/dispatch`
- **Alert Scopes:** `targeted | broadcast | claim_notification | resource_request | system`
- **Behavior:**
  - Identifiable incidents emit `targeted` notifications to concerned departments.
  - When multimodal interpretation fails or uncertainty requires human triage, `broadcast` alerts dispatch to all active authorized departments.
  - After a successful claim, `claim_notification` alerts inform other departments to prevent duplicate response.

**Example Request — Fallback Broadcast Alert (`POST /api/v1/alerts/dispatch`):**
```json
{
  "alert_scope": "broadcast",
  "target_department_ids": [],
  "notification_type": "incident.interpretation_failed",
  "severity": "high",
  "title": "Unclassified SOS Alert Requires Review",
  "body": "One-Tap SOS received near Harbour Road without clear category; broadcasting to all active departments.",
  "entity_type": "incident",
  "entity_id": "b1925c42-2f2e-4f88-a140-778899001122",
  "delivery_channel": "realtime"
}
```

**Example Response (`200 OK` on `GET /api/v1/notifications`):**
```json
{
  "items": [
    {
      "id": "00001111-2222-4333-8444-555566667777",
      "recipient_profile_id": null,
      "recipient_department_id": "11111111-1111-4111-8111-000000000006",
      "alert_scope": "targeted",
      "notification_type": "resource_request.created",
      "severity": "high",
      "title": "New Interdepartmental Resource Request",
      "body": "Fire and Emergency Services requested 1 feeder_isolation_crew for incident VSP-2026-00014.",
      "entity_type": "resource_request",
      "entity_id": "99999999-aaaa-4bbb-8ccc-ddddeeeeffff",
      "delivery_channel": "realtime",
      "is_read": false,
      "read_at": null,
      "created_at": "2026-12-22T13:29:02Z"
    },
    {
      "id": "00001111-2222-4333-8444-555566668888",
      "recipient_profile_id": null,
      "recipient_department_id": "11111111-1111-4111-8111-000000000001",
      "alert_scope": "claim_notification",
      "notification_type": "incident.claimed",
      "severity": "info",
      "title": "Incident Claimed by APEPDCL",
      "body": "APEPDCL claimed lead responsibility for incident VSP-2026-00014.",
      "entity_type": "incident",
      "entity_id": "b1925c42-2f2e-4f88-a140-778899001122",
      "delivery_channel": "realtime",
      "is_read": false,
      "read_at": null,
      "created_at": "2026-12-22T13:29:15Z"
    }
  ],
  "pagination": { "total": 2, "limit": 20, "offset": 0 }
}
```

---

### 12. Protected Supabase Storage (Implemented in Subphase 1.2)
- **Live Endpoints:**
  - `POST /api/v1/storage/objects` (`multipart/form-data`, requires capability `storage:upload_own`; guest tokens and unauthenticated callers receive `401`/`403`)
  - `GET /api/v1/storage/objects/{bucket}/{object_path}/signed-url` (requires authenticated owner, departmental responder scope, or `system_admin`; unrelated civilians and `developer_analyst` receive `403`)
- **Buckets:** `pravah-incident-media` (`image/jpeg`, `image/png`, `image/webp`) and `pravah-incident-documents` (`application/pdf`, `text/plain`, `application/json`) — both private (`public = FALSE`, `10 MiB` max size, server-verified magic bytes).

**Example Response (`201 Created` on `POST /api/v1/storage/objects`):**
```json
{
  "object_id": "c7f192b0-42a0-4a8e-8a3b-1234567890ef",
  "bucket": "pravah-incident-media",
  "object_path": "4a1d2d9c-0c4a-40fa-92c0-112233445566/c7f192b0-42a0-4a8e-8a3b-1234567890ef.png",
  "original_filename": "hazard.png",
  "content_type": "image/png",
  "size_bytes": 67,
  "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
  "uploaded_by_profile_id": "4a1d2d9c-0c4a-40fa-92c0-112233445566",
  "uploaded_at": "2026-12-22T13:31:00Z",
  "is_private": true
}
```

**Example Response (`200 OK` on `GET /api/v1/storage/objects/{bucket}/{object_path}/signed-url`):**
```json
{
  "bucket": "pravah-incident-media",
  "object_path": "4a1d2d9c-0c4a-40fa-92c0-112233445566/c7f192b0-42a0-4a8e-8a3b-1234567890ef.png",
  "signed_url": "https://<project-ref>.supabase.co/storage/v1/object/sign/pravah-incident-media/...?token=...",
  "expires_in_seconds": 300,
  "expires_at": "2026-12-22T13:36:00Z"
}
```

---

### 13. Supabase Realtime Channels, Simulated Records, & Dev Test Accounts
- **Realtime Published Tables (`supabase_realtime` with `REPLICA IDENTITY FULL`):** `incidents`, `incident_claims`, `supporting_department_assignments`, `notifications`, `messages`, `resources`, `resource_availability_records`, `resource_requests`, `rescue_missions`, `mission_updates`, `location_updates`, `allocation_plans`.
- **Recommended Filtered Subscription Patterns (RLS-enforced after `client.realtime.setAuth(jwt)`):**
  - Department alerts: table `notifications`, filter `recipient_department_id=eq.<department_id>`
  - User notifications: table `notifications`, filter `recipient_profile_id=eq.<profile_id>`
  - Channel messages: table `messages`, filter `channel_id=eq.<channel_id>`
- **Simulated Data Flag (`is_simulated`):** Seeded development inventories, teams, incidents, and requirements carry `is_simulated = TRUE` so later Subphase 1.3+ / PS-5 pipelines can isolate test runs from real operations.
- **Creating Development Test Accounts Securely:** Do not commit passwords. Provision temporary Auth users via Supabase Dashboard (`Authentication -> Users`) or server-side Admin API (`SUPABASE_SECRET_KEY` / `SUPABASE_SERVICE_ROLE_KEY`), assign their authoritative `role_id` / `department_id` in `public.profiles` (and link `public.rescue_personnel` when testing the rescue app), and supply passwords via local secrets/environment variables only.

---

### 14. Subphase 1.3 Frontend Integration & Compatibility Notes
- **Shared Frontend TypeScript Contracts:** [pravah-contracts.ts](file:///y:/Raghu/frontend/shared/contracts/pravah-contracts.ts) exports typed interfaces mirroring backend schemas, including `AppHealthResponse`, `DatabaseHealthResponse`, `AuthContextResponse`, `GuestSessionResponse`, and `DepartmentSummaryResponse`.
- **Database Health Capability Alignment (`health:read`):** `system_admin` in [types.py](file:///y:/Raghu/backend/app/auth/types.py) explicitly includes `"health:read"` alongside `developer_analyst` and `developer_monitor` so all authorized monitoring accounts can inspect `GET /api/v1/health/database`. [developer-portal](file:///y:/Raghu/frontend/developer-portal) gates database-health queries on `canReadDatabaseHealth(profile)` and displays only public `GET /health` when unauthorized.
- **Frontend Local Development CORS Origins:** [config.py](file:///y:/Raghu/backend/app/core/config.py) and [`.env.example`](file:///y:/Raghu/backend/.env.example) include Vite origins `http://localhost:5173`, `http://127.0.0.1:5173` (Departmental Portal) and `http://localhost:5174`, `http://127.0.0.1:5174` (Developer Portal).
- **Subphase 1.3 Endpoint Consumption Scope:**
  - `departmental-portal`: `GET /health`, `GET /api/v1/auth/me`, `GET /api/v1/departments`, `GET /api/v1/map/departmental/context`
  - `developer-portal`: `GET /health`, `GET /api/v1/health/database` (capability-gated), `GET /api/v1/auth/me`, `GET /api/v1/departments`, `GET /api/v1/analytics/geospatial/summary`
  - `civilian-app`: `GET /health`, `POST /api/v1/auth/guest-session`, `GET /api/v1/auth/me`, `POST /api/v1/reports/validate-location-payload`
  - `rescue-app`: `GET /health`, `GET /api/v1/auth/me`, `GET /api/v1/departments`, `GET /api/v1/map/rescue/context`

---

### 15. Phase 1 Consolidated Amendments (A01, A02, A03) Contracts & Endpoints

#### Role & Capability Additions ([`types.py`](file:///y:/Raghu/backend/app/auth/types.py))
- `civilian`: Added `location:submit_report` (independent GPS submission without map viewing). Zero `map:*` capabilities.
- `department_officer`, `department_dispatcher`, `department_operator`, `department_admin`: Added `map:view_departmental`, `map:view_incidents`, `map:view_clusters`, `map:view_resources`, `map:view_rescue_teams`, `map:view_routes`, `routing:evaluate`.
- `rescue_personnel`: Added `map:view_rescue`, `map:view_assigned_mission`, `map:view_routes`, `map:view_supporting_teams`.
- `developer_analyst`, `developer_monitor`, `system_admin`: Added `analytics:read_geospatial_aggregates`, `routing:evaluate` (strictly zero `map:view_*` permissions).

#### Live Deterministic Routing Policy Endpoint (`POST /api/v1/routing/evaluate`)
- **Capability:** `routing:evaluate` (`department_*`, `developer_*`, `system_admin`; `403` for `civilian`/`rescue_personnel`, `401` for `guest`).
- **Behavior:** Evaluates deterministic rules A01 (`fire_rescue` -> auto supporting `police`), A02 (`transport` -> auto supporting `police`), combined deduplicated `fire_rescue + transport -> fire_rescue + transport + police`, targeted non-Fire/Transport routes (`medical_health`, `power_epdcl`, `police`), interdepartmental assistance escalation, and all-department broadcast fallbacks with `auto_deploy_triggered: false` and explicit `audit_records`.

#### Live Role-Based GIS Boundaries (Amendment A03)
- `GET /api/v1/map/departmental/context` (optional `?department_id=`): Requires `map:view_departmental` and `scope=department`. Returns `403` for cross-department URL manipulation, `civilian`, `rescue_personnel`, `developer_*`, `system_admin`.
- `GET /api/v1/map/rescue/context`: Requires `map:view_rescue`, `scope=rescue`, and an assigned rescue team. Returns mission-restricted layers including `authorized_supporting_team_locations`; rejects `403` for all non-rescue callers.
- `GET /api/v1/analytics/geospatial/summary`: Requires `analytics:read_geospatial_aggregates`. Returns aggregate non-PII PostGIS metrics (`interactive_map_permitted: false`, `live_location_records_exposed: false`).
- `POST /api/v1/reports/validate-location-payload`: Requires `get_guest_or_authenticated_reporter` (`civilian` or `guest`). Validates `CivilianReportCreateRequest` GPS (`latitude`, `longitude`, `location_accuracy_m`, `location_captured_at`) with `has_map_access: false` independently of map permissions.

---

### 16. Phase 2 Live Incident Intelligence, Clustering, Notification & Phase 3 Contract Endpoints

#### Civilian & Guest Reporting (`backend/app/api/v1/reports.py`)
- `POST /api/v1/reports` (`201 Created`): Accepts `application/json` or `multipart/form-data` (`payload_json` + optional single `image`), enforces idempotency on `client_submission_id`, uploads image privately to `pravah-incident-media`, persists `civilian_reports` before AI triage, evaluates approximate Visakhapatnam boundary & Haversine proximity, runs PII-stripped Gemini or labeled Mock LLM fallback classification, executes ST-DBSCAN incremental clustering (`pg_advisory_xact_lock`), applies deterministic A01/A02 or all-5 broadcast routing, and returns `ReportSubmissionOutcomeResponse`.
- `GET /api/v1/reports/mine` and `GET /api/v1/reports/{report_id}`: Strictly caller-scoped report history (`reporter_profile_id` or `guest_session_id` match; `403` otherwise).

#### Departmental Incident Inbox & Operations (`backend/app/api/v1/incidents.py`)
- `GET /api/v1/incidents/inbox`: Scoped strictly to incidents assigned/broadcast to the caller's department. Supports `?status_filter=` and `?unclaimed_only=true`.
- `GET /api/v1/incidents/{incident_id}`: Full incident provenance, current classification, department responsibility states, processing events, and short-lived private signed photo URLs (`403` for uninvolved departments or restricted callers).
- `POST /api/v1/incidents/{incident_id}/claim`: Atomic lead ownership acquisition (`uq_active_incident_claim`, `409 Conflict` on concurrent race) plus claim update notifications to participating departments.
- `POST /api/v1/incidents/{incident_id}/acknowledge` & `POST /api/v1/incidents/{incident_id}/verify`
- `PATCH /api/v1/incidents/{incident_id}/location` & `PATCH /api/v1/incidents/{incident_id}/classification`
- `POST /api/v1/incidents/{incident_id}/supporting-departments` (routes via A01/A02 deterministic policy)
- `POST /api/v1/incidents/{target_incident_id}/merge`, `POST /api/v1/incidents/{source_incident_id}/split`, `POST /api/v1/incidents/reassociate-report`

#### Persistent Notifications & Reconnect Recovery (`backend/app/api/v1/notifications.py`)
- `GET /api/v1/notifications?since=<UTC>&unread_only=false`: Returns caller/department notifications, unread/unacknowledged counts, and `external_push_configured` status (`in_app_realtime_only` when external push credentials are absent).
- `POST /api/v1/notifications/read` & `POST /api/v1/notifications/{notification_id}/acknowledge`

#### Developer Analytics & Phase 3 Handoff Contract (`backend/app/api/v1/analytics.py`, `incidents.py`)
- `GET /api/v1/analytics/phase2/summary`: Aggregate report counts, duplicate reduction %, LLM latency/mock counts, uncertainty breakdown, and notification counts (excludes PII, raw photos, citizen addresses, and fabricated Precision/Recall/F1 metrics).
- `GET /api/v1/analytics/audit-records`: Scrubbed operational audit trail (`actor_profile_id` hidden for `developer_*`).
- `GET /api/v1/incidents/{incident_id}/phase3-contract`: Returns `Phase3IncidentContractResponse` with classification state, uncertainty/boundary metadata, report references, lead/supporting departments, verification state, reviewed severity, and `lifecycle_events` (omits precise `incident_location` for developer callers; performs zero Phase 3 urgency scoring or CP-SAT allocation).

---

### 17. Phase 3 Live Decision-Support, MCDA Urgency, Resource Inventory, OSRM & CP-SAT Endpoints

#### Engine 2 — MCDA Weighted Sum Urgency & Weight Simulator (`backend/app/api/v1/urgency.py`)
- `GET /api/v1/urgency/config`: Returns active WSM configuration (`config_version=2`, weights `0.35S + 0.30L + 0.15P + 0.10E + 0.10W`, prototype bands `low < 25`, `moderate < 50`, `high < 75`, `critical <= 100`, waiting reference window, and prototype disclaimer).
- `GET /api/v1/urgency/rankings?include_simulated=true&include_operational=true`: Returns incidents ranked descending by computed WSM score $U \in [0, 100]$ with normalized factor breakdowns, waiting time elapsed, verification status (`verified | provisional | incomplete`), and explicit `unknown_factors` list (unknowns are never silently zeroed).
- `POST /api/v1/urgency/assess`: Requires capability `urgency:assess`. Evaluates $U = 100(0.35S + 0.30L + 0.15P + 0.10E + 0.10W)$, blocks `is_verified=true` (`422`) when any 0–5 factor is missing, archives immutable previous snapshot (`urgency_assessment_records`), and optionally triggers dynamic CP-SAT reoptimization (`trigger_reoptimization=true`).
- `GET /api/v1/urgency/incidents/{incident_id}/history`: Returns chronological urgency score calculations for authorized callers.
- `POST /api/v1/urgency/simulate`: Interactive sensitivity sandbox normalizing weights $w_k = q_k / \sum q_j$ (rejects all-zero via `422`), optionally executing an isolated CP-SAT reallocation preview (`run_simulated_allocation=true`) with `operational_state_modified: false`.

#### Resource Inventory & Incident Capability Demand (`backend/app/api/v1/resources.py`)
- `GET /api/v1/resources`: Lists authorized departmental assets and cross-department available capacities (`capacity_per_unit`, `travel_constraints`, `operational_eligible`, `active_commitments_count`).
- `POST /api/v1/resources`: Creates department-owned resource with capability specifications (`403` on cross-department creation).
- `PATCH /api/v1/resources/{resource_id}`: Updates status (`available | reserved | deployed | maintenance | offline | decommissioned`), quantities, or GPS coordinates for planning; triggers coalesced reoptimization when `trigger_reoptimization=true`.
- `GET /api/v1/resources/incidents/{incident_id}/requirements` & `PUT /api/v1/resources/incidents/{incident_id}/requirements`: Reads provisional template demands ($d_{ik}, p_k$) from `hazard_demand_templates` and allows departments to confirm/override requirements cleanly.

#### Engine 3 — OSRM Travel Matrix, Joint CP-SAT Optimizer, Plan Diff & Developer Sandbox (`backend/app/api/v1/allocations.py`)
- `POST /api/v1/allocations/travel-matrix`: Computes/caches road travel duration $t_{ij}$ (seconds) and feasibility $F_{ij}$ via configured OSRM `/table/v1/driving` API or labeled Haversine urban fallback (`travel_source: "osrm_live" | "fallback_haversine_estimate"`, enforcing `>= 60s` non-zero cost).
- `POST /api/v1/allocations/optimize`: Requires `allocation:generate`. Runs Google OR-Tools CP-SAT strict 3-pass lexicographic optimization ($Z_1$ unmet weighted urgency $\to$ $Z_2$ road travel seconds $\to$ $Z_3$ plan churn), enforces indivisible availability, shared multi-capability unit bounds (zero double-counting), existing commitment protection, route feasibility, honest unmet demand escalation (`cross_department_suggestions` & `external_escalation_recommended`), constraint-grounded `explanation` per assignment, authentic `OPTIMAL` vs `FEASIBLE` status, and `creates_rescue_mission: false`.
- `GET /api/v1/allocations/plans` & `GET /api/v1/allocations/plans/{plan_id}` & `GET /api/v1/allocations/plans/{plan_id}/compare`: Retrieves versioned allocation plans and assignment diffs (`added | modified | reassigned | unchanged`, $\Delta Z_1, \Delta Z_2$).
- `POST /api/v1/allocations/plans/{plan_id}/review`: Requires `allocation:review`. Records `accepted_for_planning | rejected | revision_requested` with `creates_rescue_mission: false` guaranteed at both schema and database constraint levels.
- `POST /api/v1/allocations/sandbox/run`: Requires `simulation:run`. Runs isolated developer CP-SAT sandbox allowing synthetic incident injection, unit unavailability toggles, and custom weights without modifying live operational state (`operational_state_modified: false`, `creates_rescue_mission: false`).
- `GET /api/v1/allocations/analytics/phase3`: Returns solver telemetry, OSRM vs fallback route stats, resource utilization per department, plan version history, and human review records (no fabricated F1/accuracy metrics).


