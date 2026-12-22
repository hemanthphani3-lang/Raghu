-- ============================================================================
-- PRAVAH Migration 0009: Subphase 1.1 Amendment — Five Finalized Departments
-- Safely updates active departments and non-destructively deactivates excluded
-- departments if 0001-0007 were previously applied, preserving all historical FKs.
-- ============================================================================

-- 1) Update role copy to remove outdated eight-department reference
UPDATE public.roles
SET description = 'Departmental dispatch operator inside the unified departmental web workspace.'
WHERE code = 'department_operator';

-- 2) Non-destructively deactivate departments removed from current implementation scope
UPDATE public.departments
SET is_active = FALSE
WHERE code IN (
    'municipal_gvmc',
    'ndr_sdrf',
    'revenue_civil',
    'coastal_industrial'
);

-- 3) Ensure the five finalized active departments exist with retained UUIDs
INSERT INTO public.departments (
    id, code, name, short_name, category, description,
    headquarters_address, headquarters_location, is_active
)
VALUES
    (
        '11111111-1111-4111-8111-000000000001',
        'police',
        'Police Department',
        'Police',
        'law_enforcement',
        'Law and order, traffic corridor clearance, perimeter security, and crowd evacuation coordination in Visakhapatnam.',
        'Police Commissionerate, Suryabagh, Visakhapatnam',
        ST_SetSRID(ST_MakePoint(83.3025, 17.7118), 4326)::geography,
        TRUE
    ),
    (
        '11111111-1111-4111-8111-000000000002',
        'fire_rescue',
        'Fire and Emergency Services',
        'Fire & Emergency',
        'fire_rescue',
        'Fire suppression, structural/urban search and rescue, and rapid emergency extrication.',
        'District Fire Office, Marripalem, Visakhapatnam',
        ST_SetSRID(ST_MakePoint(83.2584, 17.7385), 4326)::geography,
        TRUE
    ),
    (
        '11111111-1111-4111-8111-000000000003',
        'medical_health',
        'Medical and Health Services',
        'Medical & Health',
        'medical_health',
        'Pre-hospital triage, emergency ambulance dispatch, casualty staging, and hospital bed routing.',
        'King George Hospital Campus, Maharanipeta, Visakhapatnam',
        ST_SetSRID(ST_MakePoint(83.3069, 17.7077), 4326)::geography,
        TRUE
    ),
    (
        '11111111-1111-4111-8111-000000000009',
        'transport',
        'Transport Department',
        'Transport',
        'transport',
        'Emergency evacuation fleet mobilization, transit corridor rerouting, and heavy transport vehicle logistics.',
        'District Transport Office, Madhavadhara, Visakhapatnam',
        ST_SetSRID(ST_MakePoint(83.2681, 17.7445), 4326)::geography,
        TRUE
    ),
    (
        '11111111-1111-4111-8111-000000000006',
        'power_epdcl',
        'APEPDCL',
        'APEPDCL',
        'power_utility',
        'Emergency feeder isolation, downed high-voltage line safety, and critical facility backup power restoration.',
        'APEPDCL Corporate Office, Seethammadhara, Visakhapatnam',
        ST_SetSRID(ST_MakePoint(83.3137, 17.7413), 4326)::geography,
        TRUE
    )
ON CONFLICT (code) DO UPDATE SET
    name = EXCLUDED.name,
    short_name = EXCLUDED.short_name,
    category = EXCLUDED.category,
    description = EXCLUDED.description,
    headquarters_address = EXCLUDED.headquarters_address,
    headquarters_location = EXCLUDED.headquarters_location,
    is_active = TRUE;
