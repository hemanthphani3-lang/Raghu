-- ============================================================================
-- PRAVAH Migration 0007: Reference Seed Data (Visakhapatnam Baseline)
-- Note: Department codes, rosters, and urgency configuration weights are
--       initial Visakhapatnam baseline placeholders pending stakeholder review.
-- ============================================================================

INSERT INTO public.roles (id, code, name, description, scope, is_system)
VALUES
    ('22222222-2222-4222-8222-000000000001', 'civilian', 'Civilian Reporter', 'Public citizen submitting hazard reports and viewing personal report updates.', 'civilian', TRUE),
    ('22222222-2222-4222-8222-000000000002', 'rescue_personnel', 'Rescue Personnel', 'Field responder operating the universal rescue team mobile application.', 'rescue', TRUE),
    ('22222222-2222-4222-8222-000000000003', 'department_operator', 'Department Operator', 'Departmental dispatch operator inside the unified eight-department web workspace.', 'department', TRUE),
    ('22222222-2222-4222-8222-000000000004', 'department_admin', 'Department Administrator', 'Department commander approving claims, resource shares, and allocation plans.', 'department', TRUE),
    ('22222222-2222-4222-8222-000000000005', 'developer_monitor', 'Developer Monitor', 'Read-only engineering telemetry observer in the developer monitoring portal.', 'developer', TRUE),
    ('22222222-2222-4222-8222-000000000006', 'system_admin', 'System Administrator', 'Platform administrator managing configurations and emergency overrides.', 'system', TRUE)
ON CONFLICT (code) DO NOTHING;

-- ----------------------------------------------------------------------------
-- Eight Visakhapatnam Emergency Response Departments
-- Deterministic UUIDs match backend/app/services/department_service.py
-- ----------------------------------------------------------------------------

INSERT INTO public.departments (
    id, code, name, short_name, category, description,
    headquarters_address, headquarters_location, is_active
)
VALUES
    (
        '11111111-1111-4111-8111-000000000001',
        'police',
        'Visakhapatnam City Police',
        'VSP Police',
        'law_enforcement',
        'Law and order, traffic corridor clearance, perimeter security, and crowd evacuation coordination.',
        'Police Commissionerate, Suryabagh, Visakhapatnam',
        ST_SetSRID(ST_MakePoint(83.3025, 17.7118), 4326)::geography,
        TRUE
    ),
    (
        '11111111-1111-4111-8111-000000000002',
        'fire_rescue',
        'AP State Disaster Response & Fire Services (Visakhapatnam)',
        'Fire & Rescue',
        'fire_rescue',
        'Fire suppression, industrial/structural search and rescue, and rapid extrication.',
        'District Fire Office, Marripalem, Visakhapatnam',
        ST_SetSRID(ST_MakePoint(83.2584, 17.7385), 4326)::geography,
        TRUE
    ),
    (
        '11111111-1111-4111-8111-000000000003',
        'medical_health',
        'District Medical & Health / 108 EMS',
        'Medical & 108',
        'medical_health',
        'Pre-hospital triage, 108 ambulance dispatch, mass casualty staging, and hospital bed routing.',
        'King George Hospital Campus, Maharanipeta, Visakhapatnam',
        ST_SetSRID(ST_MakePoint(83.3069, 17.7077), 4326)::geography,
        TRUE
    ),
    (
        '11111111-1111-4111-8111-000000000004',
        'municipal_gvmc',
        'Greater Visakhapatnam Municipal Corporation (GVMC) Engineering',
        'GVMC',
        'municipal',
        'Urban flood pumping, storm-drain de-silting, fallen tree and debris clearance, and civic shelters.',
        'GVMC Main Office, Tenneti Bhavan, Asilmetta, Visakhapatnam',
        ST_SetSRID(ST_MakePoint(83.3105, 17.7267), 4326)::geography,
        TRUE
    ),
    (
        '11111111-1111-4111-8111-000000000005',
        'ndr_sdrf',
        'NDRF / SDRF Disaster Response Force',
        'NDRF / SDRF',
        'disaster_force',
        'Specialized cyclone, flood boat rescue, collapsed structure urban search and rescue (USAR).',
        'Disaster Response Staging Base, Madhurawada, Visakhapatnam',
        ST_SetSRID(ST_MakePoint(83.3568, 17.8122), 4326)::geography,
        TRUE
    ),
    (
        '11111111-1111-4111-8111-000000000006',
        'power_epdcl',
        'APEPDCL Power & Electrical Utility Response',
        'APEPDCL',
        'power_utility',
        'Emergency feeder isolation, downed high-voltage line safety, and hospital/shelter backup power.',
        'APEPDCL Corporate Office, Seethammadhara, Visakhapatnam',
        ST_SetSRID(ST_MakePoint(83.3137, 17.7413), 4326)::geography,
        TRUE
    ),
    (
        '11111111-1111-4111-8111-000000000007',
        'revenue_civil',
        'District Collectorate, Revenue & Civil Supplies',
        'Revenue & Relief',
        'civil_administration',
        'Evacuation directives, relief camp administration, food/water logistics, and inter-agency escalation.',
        'District Collectorate, Maharanipeta, Visakhapatnam',
        ST_SetSRID(ST_MakePoint(83.3092, 17.7058), 4326)::geography,
        TRUE
    ),
    (
        '11111111-1111-4111-8111-000000000008',
        'coastal_industrial',
        'Coastal Security, Port & Industrial Hazmat Response',
        'Coastal & Hazmat',
        'coastal_industrial',
        'Coastal/marine distress, port perimeter response, and industrial chemical/hazmat containment.',
        'Visakhapatnam Port & Coastal Response Hub, Harbour Area',
        ST_SetSRID(ST_MakePoint(83.2856, 17.6941), 4326)::geography,
        TRUE
    )
ON CONFLICT (code) DO NOTHING;

-- ----------------------------------------------------------------------------
-- Placeholder schema configuration record for future MCDA Urgency Scoring
-- (inactive until calibrated and enabled in Subphase 1.2+)
-- ----------------------------------------------------------------------------

INSERT INTO public.urgency_configurations (
    id, config_version, name, description, weights, thresholds, is_active
)
VALUES (
    '33333333-3333-4333-8333-000000000001',
    1,
    'Visakhapatnam Baseline Schema Placeholder v1',
    'Unactivated structural placeholder for future MCDA urgency factor weights.',
    '{"severity": 0.35, "population_exposure": 0.25, "report_density": 0.15, "infrastructure_criticality": 0.15, "time_decay": 0.10}'::jsonb,
    '{"low": 0, "moderate": 25, "high": 50, "critical": 75, "extreme": 90}'::jsonb,
    FALSE
)
ON CONFLICT (config_version) DO NOTHING;
