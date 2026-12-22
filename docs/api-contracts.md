# PRAVAH Shared API Contracts (`/api/v1`)

All PRAVAH clients (`civilian-app`, `rescue-app`, `departmental-portal`, `developer-portal`) and the FastAPI backend adhere to these shared contracts.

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

## Implemented Subphase 1.1 Endpoints

### 0a. Application Health (`GET /health`)
**Response (`200 OK`):**
```json
{
  "status": "ok",
  "service": "pravah-api",
  "version": "0.1.0",
  "environment": "development",
  "database_configured": false,
  "timestamp": "2026-12-22T13:30:00Z"
}
```

### 0b. Database Health (`GET /api/v1/health/database`)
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

## Shared Contracts (Subphase 1.1 Implemented & Future Subphase 1.2+ Endpoints)

> **Scope Note:** Areas 2 is implemented as a live endpoint (`GET /api/v1/departments`). Areas 1 and 3–11 define contracts in `backend/app/schemas/` and `frontend/shared/contracts/pravah-contracts.ts` without operational business logic in Subphase 1.1.

### 1. Authentication & Profile Information (Contract Only)
- **Planned Endpoints:** `POST /api/v1/auth/verify`, `GET /api/v1/profiles/me`, `PATCH /api/v1/profiles/me`
- **Role Scopes:** `civilian | rescue | department | developer | system`

**Example Request (`POST /api/v1/auth/verify`):**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
```

**Example Response (`200 OK`):**
```json
{
  "authenticated": true,
  "profile": {
    "id": "4a1d2d9c-0c4a-40fa-92c0-112233445566",
    "role": {
      "id": "22222222-2222-4222-8222-000000000003",
      "code": "department_operator",
      "name": "Department Operator",
      "scope": "department"
    },
    "department": {
      "id": "11111111-1111-4111-8111-000000000002",
      "code": "fire_rescue",
      "name": "AP State Disaster Response & Fire Services (Visakhapatnam)",
      "short_name": "Fire & Rescue",
      "category": "fire_rescue",
      "is_active": true
    },
    "full_name": "K. Srinivas Rao",
    "phone": "+91-9000000001",
    "email": "ops.fire@visakhapatnam.example",
    "avatar_url": null,
    "preferred_language": "en",
    "is_active": true,
    "created_at": "2026-12-22T10:00:00Z",
    "updated_at": "2026-12-22T10:00:00Z"
  },
  "permissions": ["incident:claim", "resource:read", "mission:dispatch"],
  "workspace_scope": "department",
  "issued_at": "2026-12-22T13:00:00Z",
  "expires_at": "2026-12-22T14:00:00Z"
}
```

### 2. Department Records (Implemented: `GET /api/v1/departments`)
- **Query Params:** `active_only` (`bool`, default `true`), `category` (`DepartmentCategory`, optional), `limit` (`1..100`, default `20`), `offset` (`>=0`, default `0`).
- **Categories:** `law_enforcement | fire_rescue | medical_health | municipal | disaster_force | power_utility | civil_administration | coastal_industrial`

**Example Response (`200 OK`):**
```json
{
  "source": "reference_catalog",
  "items": [
    {
      "id": "11111111-1111-4111-8111-000000000001",
      "code": "police",
      "name": "Visakhapatnam City Police",
      "short_name": "VSP Police",
      "category": "law_enforcement",
      "description": "Law and order, traffic corridor clearance, perimeter security, and crowd evacuation coordination.",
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
    "total": 8,
    "limit": 20,
    "offset": 0
  }
}
```

### 3. Civilian Incident Reports (Contract Only)
- **Planned Endpoints:** `POST /api/v1/reports`, `GET /api/v1/reports/{report_id}`
- **Ingestion Statuses:** `received | queued_for_classification | clustered | rejected | archived`

**Example Request (`POST /api/v1/reports`):**
```json
{
  "client_submission_id": "9f6490e1-a6e7-44a9-a776-5e534793c111",
  "raw_title": "Severe waterlogging near RK Beach Road",
  "raw_description": "Floodwater reached waist height near coastal junction, two vehicles stalled.",
  "reported_hazard_hint": "flood",
  "media_urls": ["https://storage.example/reports/rk-beach-01.jpg"],
  "location": { "latitude": 17.7166, "longitude": 83.3235 },
  "location_accuracy_m": 12.5,
  "address_text": "Beach Road, Pandurangapuram, Visakhapatnam",
  "ward_or_zone": "Zone-III",
  "reported_at": "2026-12-22T13:20:00Z"
}
```

**Example Response (`201 Created`):**
```json
{
  "id": "a7717b91-598c-44a3-9b8d-010203040506",
  "reporter_profile_id": "4a1d2d9c-0c4a-40fa-92c0-112233445566",
  "client_submission_id": "9f6490e1-a6e7-44a9-a776-5e534793c111",
  "raw_title": "Severe waterlogging near RK Beach Road",
  "raw_description": "Floodwater reached waist height near coastal junction, two vehicles stalled.",
  "reported_hazard_hint": "flood",
  "media_urls": ["https://storage.example/reports/rk-beach-01.jpg"],
  "location": { "latitude": 17.7166, "longitude": 83.3235 },
  "location_accuracy_m": 12.5,
  "address_text": "Beach Road, Pandurangapuram, Visakhapatnam",
  "ward_or_zone": "Zone-III",
  "ingestion_status": "received",
  "linked_incident_id": null,
  "reported_at": "2026-12-22T13:20:00Z",
  "created_at": "2026-12-22T13:20:02Z",
  "updated_at": "2026-12-22T13:20:02Z"
}
```

### 4. Incident Classification Results (Contract Only)
- **Planned Endpoints:** `POST /api/v1/incidents/{incident_id}/classifications`, `GET /api/v1/incidents/{incident_id}/classifications`
- **Modalities:** `text | image | multimodal | human_override`
- **Severity Levels:** `low | moderate | high | critical | extreme`

**Example Request:**
```json
{
  "incident_id": "b1925c42-2f2e-4f88-a140-778899001122",
  "hazard_type": "flood",
  "severity_level": "high",
  "modality": "multimodal",
  "confidence_score": 0.9125,
  "model_name": "pravah-hazard-fusion",
  "model_version": "0.1.0",
  "raw_labels": { "water_depth_class": "waist_high", "road_blocked": true }
}
```

**Example Response (`201 Created`):**
```json
{
  "id": "c450d341-b1bd-4cb2-89b9-334455667788",
  "incident_id": "b1925c42-2f2e-4f88-a140-778899001122",
  "civilian_report_id": null,
  "hazard_type": "flood",
  "severity_level": "high",
  "modality": "multimodal",
  "confidence_score": 0.9125,
  "model_name": "pravah-hazard-fusion",
  "model_version": "0.1.0",
  "raw_labels": { "water_depth_class": "waist_high", "road_blocked": true },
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
  "owner_department_id": "11111111-1111-4111-8111-000000000004",
  "resource_code": "GVMC-PUMP-014",
  "name": "High-Capacity Trailer Dewatering Pump",
  "resource_type": "dewatering_pump",
  "total_quantity": 2,
  "available_quantity": 2,
  "unit_label": "pump",
  "home_station_name": "GVMC Asilmetta Depot",
  "home_location": { "latitude": 17.7267, "longitude": 83.3105 },
  "current_location": { "latitude": 17.7267, "longitude": 83.3105 },
  "metadata": { "flow_rate_lpm": 4500 }
}
```

**Example Response (`201 Created`):**
```json
{
  "id": "d3210b84-8f30-45ec-b39d-998877665544",
  "owner_department_id": "11111111-1111-4111-8111-000000000004",
  "resource_code": "GVMC-PUMP-014",
  "name": "High-Capacity Trailer Dewatering Pump",
  "resource_type": "dewatering_pump",
  "status": "available",
  "total_quantity": 2,
  "available_quantity": 2,
  "unit_label": "pump",
  "home_station_name": "GVMC Asilmetta Depot",
  "home_location": { "latitude": 17.7267, "longitude": 83.3105 },
  "current_location": { "latitude": 17.7267, "longitude": 83.3105 },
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
      "assigned_department_id": "11111111-1111-4111-8111-000000000004",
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
- **Mission Statuses:** `assigned | acknowledged | en_route | on_scene | in_progress | completed | aborted | failed`

**Example Request (`POST /api/v1/missions/{mission_id}/updates`):**
```json
{
  "new_status": "on_scene",
  "summary": "Rescue team arrived at RK Beach junction; setting perimeter and starting pumping.",
  "casualties_assisted": 2,
  "field_notes": { "water_depth_cm": 75 },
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
  "summary": "Rescue team arrived at RK Beach junction; setting perimeter and starting pumping.",
  "casualties_assisted": 2,
  "field_notes": { "water_depth_cm": 75 },
  "media_urls": [],
  "recorded_at": "2026-12-22T13:27:00Z"
}
```

### 9. Interdepartmental Messages (Contract Only)
- **Planned Endpoints:** `GET /api/v1/channels/{channel_id}/messages`, `POST /api/v1/messages`
- **Channel Types:** `incident_war_room | interdepartmental | department_internal | mission_tactical | broadcast`
- **Message Types:** `text | system_event | resource_alert | location_pin | attachment`

**Example Request (`POST /api/v1/messages`):**
```json
{
  "channel_id": "77777777-8888-4999-8aaa-bbbbccccdddd",
  "reply_to_message_id": null,
  "message_type": "text",
  "body": "Requesting APEPDCL feeder isolation along Beach Road stretch before deploying dewatering crew.",
  "metadata": { "incident_code": "VSP-2026-00014" }
}
```

**Example Response (`201 Created`):**
```json
{
  "id": "88888888-9999-4aaa-8bbb-ccccddddeeee",
  "channel_id": "77777777-8888-4999-8aaa-bbbbccccdddd",
  "sender_profile_id": "4a1d2d9c-0c4a-40fa-92c0-112233445566",
  "sender_department_id": "11111111-1111-4111-8111-000000000004",
  "reply_to_message_id": null,
  "message_type": "text",
  "body": "Requesting APEPDCL feeder isolation along Beach Road stretch before deploying dewatering crew.",
  "metadata": { "incident_code": "VSP-2026-00014" },
  "sent_at": "2026-12-22T13:28:00Z",
  "edited_at": null
}
```

### 10. Resource Requests (Contract Only)
- **Planned Endpoints:** `POST /api/v1/resource-requests`, `PATCH /api/v1/resource-requests/{request_id}`
- **Statuses:** `pending | approved | partially_approved | rejected | fulfilled | cancelled`

**Example Request (`POST /api/v1/resource-requests`):**
```json
{
  "incident_id": "b1925c42-2f2e-4f88-a140-778899001122",
  "requesting_department_id": "11111111-1111-4111-8111-000000000004",
  "target_department_id": "11111111-1111-4111-8111-000000000006",
  "requested_capability_code": "feeder_isolation_crew",
  "requested_quantity": 1,
  "priority_level": "high",
  "justification": "Submerged transformer hazard blocking GVMC flood pump deployment."
}
```

**Example Response (`201 Created`):**
```json
{
  "id": "99999999-aaaa-4bbb-8ccc-ddddeeeeffff",
  "incident_id": "b1925c42-2f2e-4f88-a140-778899001122",
  "requesting_department_id": "11111111-1111-4111-8111-000000000004",
  "target_department_id": "11111111-1111-4111-8111-000000000006",
  "requested_by_profile_id": "4a1d2d9c-0c4a-40fa-92c0-112233445566",
  "reviewed_by_profile_id": null,
  "requested_capability_code": "feeder_isolation_crew",
  "requested_quantity": 1,
  "priority_level": "high",
  "request_status": "pending",
  "justification": "Submerged transformer hazard blocking GVMC flood pump deployment.",
  "response_notes": null,
  "requested_at": "2026-12-22T13:29:00Z",
  "responded_at": null
}
```

### 11. Notifications (Contract Only)
- **Planned Endpoints:** `GET /api/v1/notifications`, `POST /api/v1/notifications/read`
- **Severities:** `info | warning | high | critical`
- **Delivery Channels:** `in_app | push | sms | email | realtime`

**Example Request (`POST /api/v1/notifications/read`):**
```json
{
  "notification_ids": ["00001111-2222-4333-8444-555566667777"]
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
      "notification_type": "resource_request.created",
      "severity": "high",
      "title": "New Interdepartmental Resource Request",
      "body": "GVMC requested 1 feeder_isolation_crew for incident VSP-2026-00014.",
      "entity_type": "resource_request",
      "entity_id": "99999999-aaaa-4bbb-8ccc-ddddeeeeffff",
      "delivery_channel": "realtime",
      "is_read": false,
      "read_at": null,
      "created_at": "2026-12-22T13:29:02Z"
    }
  ],
  "pagination": { "total": 1, "limit": 20, "offset": 0 }
}
```
