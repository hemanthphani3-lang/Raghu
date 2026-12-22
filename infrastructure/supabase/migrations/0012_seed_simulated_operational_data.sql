-- ============================================================================
-- PRAVAH Migration 0012: Subphase 1.2 — Simulated Operational Data (Idempotent)
-- Adds explicit is_simulated flags and seeds representative Visakhapatnam
-- resources, capabilities, rescue teams, incidents, and requirements for future
-- PS-5 optimization testing.
-- ============================================================================

-- 1) Clearly distinguish simulated data from real operational records
ALTER TABLE public.profiles
    ADD COLUMN IF NOT EXISTS is_simulated BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE public.rescue_teams
    ADD COLUMN IF NOT EXISTS is_simulated BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE public.resources
    ADD COLUMN IF NOT EXISTS is_simulated BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE public.incidents
    ADD COLUMN IF NOT EXISTS is_simulated BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE public.incident_resource_requirements
    ADD COLUMN IF NOT EXISTS is_simulated BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS idx_resources_simulated ON public.resources (is_simulated, owner_department_id);
CREATE INDEX IF NOT EXISTS idx_incidents_simulated ON public.incidents (is_simulated, status);

-- 2) Representative Simulated Rescue Teams across the 5 active departments
INSERT INTO public.rescue_teams (
    id, department_id, team_code, name, status, base_location, current_location, capacity, is_active, is_simulated
)
VALUES
    (
        '91000000-0000-4000-8000-000000000001',
        '11111111-1111-4111-8111-000000000001',
        'SIM-POL-TEAM-01',
        'Visakhapatnam Rapid Traffic & Perimeter Unit (Simulated)',
        'standby',
        ST_SetSRID(ST_MakePoint(83.3025, 17.7118), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.3040, 17.7130), 4326)::geography,
        6, TRUE, TRUE
    ),
    (
        '91000000-0000-4000-8000-000000000002',
        '11111111-1111-4111-8111-000000000002',
        'SIM-FIRE-TEAM-01',
        'Marripalem Fire & Rescue Squad Alpha (Simulated)',
        'standby',
        ST_SetSRID(ST_MakePoint(83.2584, 17.7385), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.2602, 17.7372), 4326)::geography,
        8, TRUE, TRUE
    ),
    (
        '91000000-0000-4000-8000-000000000003',
        '11111111-1111-4111-8111-000000000003',
        'SIM-MED-TEAM-01',
        'KGH Trauma & Triage Response Team (Simulated)',
        'standby',
        ST_SetSRID(ST_MakePoint(83.3069, 17.7077), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.3075, 17.7082), 4326)::geography,
        4, TRUE, TRUE
    ),
    (
        '91000000-0000-4000-8000-000000000004',
        '11111111-1111-4111-8111-000000000009',
        'SIM-TRN-TEAM-01',
        'Madhavadhara Evacuation & Recovery Crew (Simulated)',
        'standby',
        ST_SetSRID(ST_MakePoint(83.2681, 17.7445), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.2695, 17.7438), 4326)::geography,
        5, TRUE, TRUE
    ),
    (
        '91000000-0000-4000-8000-000000000005',
        '11111111-1111-4111-8111-000000000006',
        'SIM-EPDCL-TEAM-01',
        'APEPDCL Live-Line & Feeder Isolation Crew (Simulated)',
        'standby',
        ST_SetSRID(ST_MakePoint(83.3137, 17.7413), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.3145, 17.7402), 4326)::geography,
        4, TRUE, TRUE
    )
ON CONFLICT (department_id, team_code) DO NOTHING;

-- 3) Representative Simulated Resources covering all required asset classes
INSERT INTO public.resources (
    id, owner_department_id, resource_code, name, resource_type, status,
    total_quantity, available_quantity, unit_label, home_station_name,
    home_location, current_location, metadata, is_simulated
)
VALUES
    (
        '92000000-0000-4000-8000-000000000001',
        '11111111-1111-4111-8111-000000000001',
        'SIM-POL-PATROL-01',
        'Police Highway Interceptor SUV #1',
        'police_response_vehicle',
        'available',
        2, 2, 'vehicle', 'Suryabagh Police Commissionerate',
        ST_SetSRID(ST_MakePoint(83.3025, 17.7118), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.3052, 17.7165), 4326)::geography,
        '{"is_simulated": true, "crew_capacity": 4, "radio_band": "VHF-VSP"}'::jsonb,
        TRUE
    ),
    (
        '92000000-0000-4000-8000-000000000002',
        '11111111-1111-4111-8111-000000000002',
        'SIM-FIRE-ENG-01',
        'Heavy Water Tender Fire Engine #1',
        'fire_engine',
        'available',
        2, 2, 'engine', 'Marripalem Fire Station',
        ST_SetSRID(ST_MakePoint(83.2584, 17.7385), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.2584, 17.7385), 4326)::geography,
        '{"is_simulated": true, "water_liters": 4500, "foam_liters": 500}'::jsonb,
        TRUE
    ),
    (
        '92000000-0000-4000-8000-000000000003',
        '11111111-1111-4111-8111-000000000002',
        'SIM-FIRE-RESCUE-TEAM-01',
        'Fire Urban Search & Extrication Team Unit',
        'fire_rescue_team',
        'available',
        1, 1, 'team', 'Gajuwaka Fire Sub-Station',
        ST_SetSRID(ST_MakePoint(83.2108, 17.6904), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.2120, 17.6915), 4326)::geography,
        '{"is_simulated": true, "personnel_count": 8, "hydraulic_cutters": 2}'::jsonb,
        TRUE
    ),
    (
        '92000000-0000-4000-8000-000000000004',
        '11111111-1111-4111-8111-000000000003',
        'SIM-MED-AMB-01',
        'Advanced Life Support (ALS) Ambulance #1',
        'ambulance',
        'available',
        3, 3, 'ambulance', 'King George Hospital EMS Hub',
        ST_SetSRID(ST_MakePoint(83.3069, 17.7077), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.3100, 17.7215), 4326)::geography,
        '{"is_simulated": true, "patient_capacity": 2, "ventilator_equipped": true}'::jsonb,
        TRUE
    ),
    (
        '92000000-0000-4000-8000-000000000005',
        '11111111-1111-4111-8111-000000000003',
        'SIM-MED-TEAM-01',
        'Mobile Trauma Stabilization Medical Team',
        'medical_response_team',
        'available',
        1, 1, 'team', 'MVP Colony CHC Staging',
        ST_SetSRID(ST_MakePoint(83.3340, 17.7420), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.3340, 17.7420), 4326)::geography,
        '{"is_simulated": true, "doctors": 1, "paramedics": 3}'::jsonb,
        TRUE
    ),
    (
        '92000000-0000-4000-8000-000000000006',
        '11111111-1111-4111-8111-000000000009',
        'SIM-TRN-BUS-01',
        'Evacuation Shuttle Bus Fleet',
        'transport_vehicle',
        'available',
        4, 4, 'bus', 'Madhavadhara Transport Depot',
        ST_SetSRID(ST_MakePoint(83.2681, 17.7445), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.2750, 17.7410), 4326)::geography,
        '{"is_simulated": true, "passenger_capacity": 45}'::jsonb,
        TRUE
    ),
    (
        '92000000-0000-4000-8000-000000000007',
        '11111111-1111-4111-8111-000000000009',
        'SIM-TRN-REC-01',
        'Heavy Wrecker & Road Recovery Vehicle',
        'recovery_vehicle',
        'available',
        2, 2, 'vehicle', 'Gopalapatnam Transport Yard',
        ST_SetSRID(ST_MakePoint(83.2254, 17.7495), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.2300, 17.7460), 4326)::geography,
        '{"is_simulated": true, "towing_capacity_tons": 25}'::jsonb,
        TRUE
    ),
    (
        '92000000-0000-4000-8000-000000000008',
        '11111111-1111-4111-8111-000000000006',
        'SIM-EPDCL-CREW-01',
        'APEPDCL 33kV Emergency Line Maintenance Crew',
        'electrical_maintenance_team',
        'available',
        2, 2, 'crew', 'Seethammadhara APEPDCL Hub',
        ST_SetSRID(ST_MakePoint(83.3137, 17.7413), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.3150, 17.7360), 4326)::geography,
        '{"is_simulated": true, "bucket_truck": true, "crew_size": 4}'::jsonb,
        TRUE
    )
ON CONFLICT (resource_code) DO NOTHING;

-- 4) Capabilities mapped to simulated resources
INSERT INTO public.resource_capabilities (resource_id, capability_code, capability_name, proficiency_level, specifications)
VALUES
    ('92000000-0000-4000-8000-000000000001', 'traffic_perimeter', 'Traffic Diversion & Perimeter Control', 5, '{"is_simulated": true}'::jsonb),
    ('92000000-0000-4000-8000-000000000002', 'fire_suppression', 'High-Pressure Fire & Foam Suppression', 5, '{"is_simulated": true}'::jsonb),
    ('92000000-0000-4000-8000-000000000003', 'structural_extrication', 'Collapsed Structure & Vehicle Extrication', 5, '{"is_simulated": true}'::jsonb),
    ('92000000-0000-4000-8000-000000000004', 'ambulance_als', 'Advanced Life Support Ambulance Transport', 5, '{"is_simulated": true}'::jsonb),
    ('92000000-0000-4000-8000-000000000005', 'field_trauma_triage', 'Mass-Casualty Pre-Hospital Stabilization', 5, '{"is_simulated": true}'::jsonb),
    ('92000000-0000-4000-8000-000000000006', 'mass_evacuation_bus', 'Bulk Civilian Evacuation Transport', 4, '{"is_simulated": true}'::jsonb),
    ('92000000-0000-4000-8000-000000000007', 'heavy_road_recovery', 'Blocked Highway Heavy Wreckage Clearance', 5, '{"is_simulated": true}'::jsonb),
    ('92000000-0000-4000-8000-000000000008', 'feeder_isolation_crew', 'High-Voltage Feeder Isolation & Line Repair', 5, '{"is_simulated": true}'::jsonb)
ON CONFLICT (resource_id, capability_code) DO NOTHING;

-- 5) Small set of simulated incidents & resource demand records for future PS-5 testing
INSERT INTO public.incidents (
    id, incident_code, primary_department_id, title, summary, hazard_type,
    severity_level, status, initial_location, centroid_location, affected_radius_m,
    report_count, estimated_affected_people, is_simulated
)
VALUES
    (
        '93000000-0000-4000-8000-000000000001',
        'SIM-VSP-2026-001',
        '11111111-1111-4111-8111-000000000002',
        'Simulated Commercial Warehouse Fire — Autonagar',
        'Simulated multi-agency incident for future PS-5 optimization validation.',
        'fire',
        'high',
        'awaiting_claim',
        ST_SetSRID(ST_MakePoint(83.2045, 17.6948), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.2045, 17.6948), 4326)::geography,
        150.0, 2, 35, TRUE
    ),
    (
        '93000000-0000-4000-8000-000000000002',
        'SIM-VSP-2026-002',
        '11111111-1111-4111-8111-000000000006',
        'Simulated Downed 33kV Feeder & Road Collision — NAD Junction',
        'Simulated multi-department incident requiring feeder isolation, traffic control, and ambulance dispatch.',
        'power_outage',
        'critical',
        'awaiting_claim',
        ST_SetSRID(ST_MakePoint(83.2314, 17.7440), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.2314, 17.7440), 4326)::geography,
        120.0, 3, 20, TRUE
    )
ON CONFLICT (incident_code) DO NOTHING;

INSERT INTO public.incident_resource_requirements (
    id, incident_id, required_capability_code, preferred_department_id,
    required_quantity, fulfilled_quantity, priority_rank, requirement_status, notes, is_simulated
)
VALUES
    (
        '94000000-0000-4000-8000-000000000001',
        '93000000-0000-4000-8000-000000000001',
        'fire_suppression',
        '11111111-1111-4111-8111-000000000002',
        1, 0, 1, 'open', 'Simulated demand for PS-5 optimization testing.', TRUE
    ),
    (
        '94000000-0000-4000-8000-000000000002',
        '93000000-0000-4000-8000-000000000001',
        'ambulance_als',
        '11111111-1111-4111-8111-000000000003',
        1, 0, 2, 'open', 'Simulated medical standby demand.', TRUE
    ),
    (
        '94000000-0000-4000-8000-000000000003',
        '93000000-0000-4000-8000-000000000002',
        'feeder_isolation_crew',
        '11111111-1111-4111-8111-000000000006',
        1, 0, 1, 'open', 'Simulated feeder isolation demand.', TRUE
    ),
    (
        '94000000-0000-4000-8000-000000000004',
        '93000000-0000-4000-8000-000000000002',
        'heavy_road_recovery',
        '11111111-1111-4111-8111-000000000009',
        1, 0, 2, 'open', 'Simulated recovery vehicle demand.', TRUE
    )
ON CONFLICT (id) DO NOTHING;
