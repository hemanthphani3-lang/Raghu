-- ============================================================================
-- PRAVAH Migration 0020: Phase 3 Seed Data (MCDA v2, Demand Templates & Demo)
-- Idempotent seed initializing:
-- 1) Active Visakhapatnam Phase 3 WSM configuration (0.35S+0.30L+0.15P+0.10E+0.10W)
-- 2) Configurable provisional hazard-to-capability demand templates
-- 3) Expanded representative simulated Visakhapatnam inventory across 5 departments
-- 4) Three active simulated incidents (Scenario D) with distinct urgency & demands
-- ============================================================================

-- 1) Activate Phase 3 Weighted Sum Model configuration (0007 placeholder v1 remains FALSE)
INSERT INTO public.urgency_configurations (
    id, config_version, name, description, weights, thresholds, is_active
)
VALUES (
    '33333333-3333-4333-8333-000000000002',
    2,
    'Visakhapatnam Phase 3 MCDA Weighted Sum Baseline v2',
    'Weighted Sum Model prototype: U = 100 * (0.35S + 0.30L + 0.15P + 0.10E + 0.10W). Prototype bands are not validated triage standards.',
    '{"severity": 0.35, "threat_to_life": 0.30, "affected_population": 0.15, "escalation_potential": 0.10, "waiting_time": 0.10}'::jsonb,
    '{"low_max": 25, "moderate_max": 50, "high_max": 75, "critical_max": 100, "waiting_reference_minutes": 60, "prototype_disclaimer": "Project-specific prototype assumptions; not validated emergency-service or clinical triage standards."}'::jsonb,
    TRUE
)
ON CONFLICT (config_version) DO UPDATE
SET name = EXCLUDED.name,
    description = EXCLUDED.description,
    weights = EXCLUDED.weights,
    thresholds = EXCLUDED.thresholds,
    is_active = TRUE;

-- 2) Configurable provisional hazard demand templates (reviewed/overridden per incident by departments)
INSERT INTO public.hazard_demand_templates (
    id, hazard_type, required_capability_code, preferred_department_id,
    default_quantity, priority_rank, capability_weight, notes
)
VALUES
    ('95000000-0000-4000-8000-000000000001', 'fire', 'fire_suppression', '11111111-1111-4111-8111-000000000002', 1, 1, 1.5, 'Provisional fire tender requirement'),
    ('95000000-0000-4000-8000-000000000002', 'fire', 'traffic_perimeter', '11111111-1111-4111-8111-000000000001', 1, 2, 1.0, 'Provisional Police perimeter support (A01)'),
    ('95000000-0000-4000-8000-000000000003', 'laboratory_industrial_fire', 'fire_suppression', '11111111-1111-4111-8111-000000000002', 2, 1, 2.0, 'Industrial fire heavy suppression'),
    ('95000000-0000-4000-8000-000000000004', 'laboratory_industrial_fire', 'structural_extrication', '11111111-1111-4111-8111-000000000002', 1, 2, 1.4, 'Search and rescue crew'),
    ('95000000-0000-4000-8000-000000000005', 'laboratory_industrial_fire', 'traffic_perimeter', '11111111-1111-4111-8111-000000000001', 1, 3, 1.0, 'Corridor containment (A01)'),
    ('95000000-0000-4000-8000-000000000006', 'explosion', 'fire_suppression', '11111111-1111-4111-8111-000000000002', 2, 1, 2.0, 'Explosion fire & blast mitigation'),
    ('95000000-0000-4000-8000-000000000007', 'explosion', 'ambulance_als', '11111111-1111-4111-8111-000000000003', 1, 2, 1.8, 'ALS casualty support'),
    ('95000000-0000-4000-8000-000000000008', 'explosion', 'traffic_perimeter', '11111111-1111-4111-8111-000000000001', 1, 3, 1.2, 'Blast cordon'),
    ('95000000-0000-4000-8000-000000000009', 'traffic_accident', 'heavy_road_recovery', '11111111-1111-4111-8111-000000000009', 1, 1, 1.4, 'Highway wreckage clearance'),
    ('95000000-0000-4000-8000-000000000010', 'traffic_accident', 'traffic_perimeter', '11111111-1111-4111-8111-000000000001', 1, 2, 1.2, 'Traffic corridor management (A02)'),
    ('95000000-0000-4000-8000-000000000011', 'transport_emergency', 'mass_evacuation_bus', '11111111-1111-4111-8111-000000000009', 1, 1, 1.3, 'Transit evacuation support'),
    ('95000000-0000-4000-8000-000000000012', 'transport_emergency', 'traffic_perimeter', '11111111-1111-4111-8111-000000000001', 1, 2, 1.0, 'Police traffic escorts (A02)'),
    ('95000000-0000-4000-8000-000000000013', 'medical_emergency', 'ambulance_als', '11111111-1111-4111-8111-000000000003', 1, 1, 1.8, 'ALS emergency transport'),
    ('95000000-0000-4000-8000-000000000014', 'power_outage', 'feeder_isolation_crew', '11111111-1111-4111-8111-000000000006', 1, 1, 1.5, 'APEPDCL high-voltage isolation'),
    ('95000000-0000-4000-8000-000000000015', 'structural_collapse', 'structural_extrication', '11111111-1111-4111-8111-000000000002', 1, 1, 1.8, 'Collapsed structure rescue'),
    ('95000000-0000-4000-8000-000000000016', 'structural_collapse', 'ambulance_als', '11111111-1111-4111-8111-000000000003', 1, 2, 1.5, 'Extricated casualty medical care'),
    ('95000000-0000-4000-8000-000000000017', 'public_safety', 'traffic_perimeter', '11111111-1111-4111-8111-000000000001', 1, 1, 1.5, 'Public safety rapid patrol')
ON CONFLICT (hazard_type, required_capability_code) DO NOTHING;

-- 3) Enrich simulated capabilities & add realistic multi-station simulated units across Visakhapatnam
UPDATE public.resource_capabilities
SET capacity_per_unit = 1, capacity_unit = 'unit'
WHERE capacity_per_unit IS NULL;

INSERT INTO public.resources (
    id, owner_department_id, resource_code, name, resource_type, status,
    total_quantity, available_quantity, unit_label, home_station_name,
    home_location, current_location, metadata, travel_constraints, operational_eligible, is_simulated
)
VALUES
    (
        '92000000-0000-4000-8000-000000000009',
        '11111111-1111-4111-8111-000000000002',
        'SIM-FIRE-ENG-02',
        'Industrial Foam Tender Fire Engine #2 (Simulated)',
        'fire_engine',
        'available',
        1, 1, 'engine', 'Autonagar Industrial Fire Bay',
        ST_SetSRID(ST_MakePoint(83.2080, 17.6975), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.2080, 17.6975), 4326)::geography,
        '{"is_simulated": true, "foam_liters": 2000}'::jsonb,
        '{"max_travel_seconds": 3600}'::jsonb,
        TRUE, TRUE
    ),
    (
        '92000000-0000-4000-8000-000000000010',
        '11111111-1111-4111-8111-000000000001',
        'SIM-POL-PATROL-02',
        'MVP Colony Quick-Reaction Police PCR #2 (Simulated)',
        'police_response_vehicle',
        'available',
        1, 1, 'vehicle', 'MVP Police Station',
        ST_SetSRID(ST_MakePoint(83.3320, 17.7445), 4326)::geography,
        ST_SetSRID(ST_MakePoint(83.3320, 17.7445), 4326)::geography,
        '{"is_simulated": true, "crew_capacity": 4}'::jsonb,
        '{"max_travel_seconds": 3600}'::jsonb,
        TRUE, TRUE
    )
ON CONFLICT (resource_code) DO NOTHING;

INSERT INTO public.resource_capabilities (
    resource_id, capability_code, capability_name, proficiency_level,
    capacity_per_unit, capacity_unit, specifications
)
VALUES
    ('92000000-0000-4000-8000-000000000009', 'fire_suppression', 'Industrial Chemical & Structural Fire Suppression', 5, 1, 'engine', '{"is_simulated": true}'::jsonb),
    ('92000000-0000-4000-8000-000000000010', 'traffic_perimeter', 'Traffic Diversion & Rapid Cordon', 5, 1, 'vehicle', '{"is_simulated": true}'::jsonb),
    -- Dual capability team sharing squad capacity: fire extrication + medical first-aid triage
    ('92000000-0000-4000-8000-000000000003', 'fire_suppression', 'Auxiliary Squad Fire Containment', 4, 1, 'team', '{"is_simulated": true, "shared_team_cap": true}'::jsonb)
ON CONFLICT (resource_id, capability_code) DO NOTHING;

-- 4) Ensure 3 simultaneous simulated incidents (Scenario D baseline) with distinct urgency factors
INSERT INTO public.incidents (
    id, incident_code, primary_department_id, title, summary, hazard_type,
    severity_level, status, initial_location, centroid_location, affected_radius_m,
    report_count, estimated_affected_people, requires_verification, is_simulated
)
VALUES (
    '93000000-0000-4000-8000-000000000003',
    'SIM-VSP-2026-003',
    '11111111-1111-4111-8111-000000000009',
    'Simulated Multi-Vehicle Highway Pileup — Jagadamba Junction',
    'Simulated road collision requiring heavy vehicle recovery, traffic perimeter control (A02), and ambulance response.',
    'traffic_accident',
    'moderate',
    'awaiting_claim',
    ST_SetSRID(ST_MakePoint(83.2980, 17.7115), 4326)::geography,
    ST_SetSRID(ST_MakePoint(83.2980, 17.7115), 4326)::geography,
    85.0, 2, 8, FALSE, TRUE
)
ON CONFLICT (incident_code) DO NOTHING;

-- Add traffic perimeter demands on the 3 simulated incidents for A01/A02 joint optimization demos
INSERT INTO public.incident_resource_requirements (
    id, incident_id, required_capability_code, preferred_department_id,
    required_quantity, fulfilled_quantity, priority_rank, requirement_status,
    source, capability_weight, notes, is_simulated
)
VALUES
    (
        '94000000-0000-4000-8000-000000000005',
        '93000000-0000-4000-8000-000000000001',
        'traffic_perimeter',
        '11111111-1111-4111-8111-000000000001',
        1, 0, 3, 'open', 'department_confirmed', 1.2, 'A01 Police corridor control for Autonagar Fire', TRUE
    ),
    (
        '94000000-0000-4000-8000-000000000006',
        '93000000-0000-4000-8000-000000000003',
        'heavy_road_recovery',
        '11111111-1111-4111-8111-000000000009',
        1, 0, 1, 'open', 'department_confirmed', 1.4, 'Heavy wrecker clearance at Jagadamba', TRUE
    ),
    (
        '94000000-0000-4000-8000-000000000007',
        '93000000-0000-4000-8000-000000000003',
        'traffic_perimeter',
        '11111111-1111-4111-8111-000000000001',
        1, 0, 2, 'open', 'department_confirmed', 1.2, 'A02 Police junction diversion', TRUE
    )
ON CONFLICT (id) DO NOTHING;

-- Seed initial WSM Urgency Assessment records on the 3 simulated incidents
-- SIM-VSP-2026-002 (Critical 33kV feeder + road accident): S=5, L=5, P=4, E=4, W~0.50 -> High/Critical score
-- SIM-VSP-2026-001 (Warehouse fire): S=4, L=4, P=4, E=5, W~0.40 -> High score
-- SIM-VSP-2026-003 (Jagadamba collision): S=3, L=2, P=2, E=2, W~0.25 -> Moderate score
INSERT INTO public.urgency_assessment_records (
    id, incident_id, urgency_configuration_id, urgency_score, priority_tier,
    factor_breakdown, raw_factors, normalized_factors, factor_weights, weighted_contributions,
    assessment_source, is_complete, unknown_factors, verification_status,
    ranking_position, notes, is_simulated, is_current
)
VALUES
    (
        '96000000-0000-4000-8000-000000000002',
        '93000000-0000-4000-8000-000000000002',
        '33333333-3333-4333-8333-000000000002',
        84.0000,
        'critical',
        '{"severity": 35.0, "threat_to_life": 30.0, "affected_population": 9.0, "escalation_potential": 6.0, "waiting_time": 4.0}'::jsonb,
        '{"severity": 5, "threat_to_life": 5, "affected_population": 3, "escalation_potential": 3, "waiting_minutes": 24}'::jsonb,
        '{"severity": 1.0, "threat_to_life": 1.0, "affected_population": 0.6, "escalation_potential": 0.6, "waiting_time": 0.4}'::jsonb,
        '{"severity": 0.35, "threat_to_life": 0.30, "affected_population": 0.15, "escalation_potential": 0.10, "waiting_time": 0.10}'::jsonb,
        '{"severity": 35.0, "threat_to_life": 30.0, "affected_population": 9.0, "escalation_potential": 6.0, "waiting_time": 4.0}'::jsonb,
        'department_verified', TRUE, '[]'::jsonb, 'verified', 1,
        'Seeded simulated critical multi-department benchmark scenario (NAD Junction 33kV feeder).', TRUE, TRUE
    ),
    (
        '96000000-0000-4000-8000-000000000001',
        '93000000-0000-4000-8000-000000000001',
        '33333333-3333-4333-8333-000000000002',
        76.0000,
        'critical',
        '{"severity": 28.0, "threat_to_life": 24.0, "affected_population": 12.0, "escalation_potential": 8.0, "waiting_time": 4.0}'::jsonb,
        '{"severity": 4, "threat_to_life": 4, "affected_population": 4, "escalation_potential": 4, "waiting_minutes": 24}'::jsonb,
        '{"severity": 0.8, "threat_to_life": 0.8, "affected_population": 0.8, "escalation_potential": 0.8, "waiting_time": 0.4}'::jsonb,
        '{"severity": 0.35, "threat_to_life": 0.30, "affected_population": 0.15, "escalation_potential": 0.10, "waiting_time": 0.10}'::jsonb,
        '{"severity": 28.0, "threat_to_life": 24.0, "affected_population": 12.0, "escalation_potential": 8.0, "waiting_time": 4.0}'::jsonb,
        'department_verified', TRUE, '[]'::jsonb, 'verified', 2,
        'Seeded simulated warehouse fire benchmark scenario (Autonagar).', TRUE, TRUE
    ),
    (
        '96000000-0000-4000-8000-000000000003',
        '93000000-0000-4000-8000-000000000003',
        '33333333-3333-4333-8333-000000000002',
        45.5000,
        'moderate',
        '{"severity": 21.0, "threat_to_life": 12.0, "affected_population": 6.0, "escalation_potential": 4.0, "waiting_time": 2.5}'::jsonb,
        '{"severity": 3, "threat_to_life": 2, "affected_population": 2, "escalation_potential": 2, "waiting_minutes": 15}'::jsonb,
        '{"severity": 0.6, "threat_to_life": 0.4, "affected_population": 0.4, "escalation_potential": 0.4, "waiting_time": 0.25}'::jsonb,
        '{"severity": 0.35, "threat_to_life": 0.30, "affected_population": 0.15, "escalation_potential": 0.10, "waiting_time": 0.10}'::jsonb,
        '{"severity": 21.0, "threat_to_life": 12.0, "affected_population": 6.0, "escalation_potential": 4.0, "waiting_time": 2.5}'::jsonb,
        'department_verified', TRUE, '[]'::jsonb, 'verified', 3,
        'Seeded simulated moderate road pileup scenario (Jagadamba Junction).', TRUE, TRUE
    )
ON CONFLICT (incident_id) WHERE is_current = TRUE DO NOTHING;

-- Backfill incident_department_states for SIM-VSP-2026-003 (Transport primary + A02 Police support)
INSERT INTO public.incident_department_states (
    incident_id, department_id, responsibility_role, is_lead, is_auto_notified, routing_rule_code, notification_reason
)
VALUES
    ('93000000-0000-4000-8000-000000000003', '11111111-1111-4111-8111-000000000009', 'primary', FALSE, FALSE, NULL, 'Primary transport emergency assignment (Simulated).'),
    ('93000000-0000-4000-8000-000000000003', '11111111-1111-4111-8111-000000000001', 'supporting', FALSE, TRUE, 'A02_TRANSPORT_AUTO_POLICE_ALERT', 'Automatic Police notification alongside Transport incident (Amendment A02).')
ON CONFLICT (incident_id, department_id) DO NOTHING;

