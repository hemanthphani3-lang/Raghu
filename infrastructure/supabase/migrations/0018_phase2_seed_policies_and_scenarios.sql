-- ============================================================================
-- PRAVAH Migration 0018: Phase 2 Intelligence Policies & Department State Backfill
-- Runs AFTER 0017 commits new enum values per PostgreSQL enum transaction rules.
-- Seeds configurable Visakhapatnam approximate demonstration boundary &
-- category-adaptive ST-DBSCAN thresholds (marked approximate / configurable).
-- ============================================================================

-- Ensure only this baseline Phase 2 policy is active if no custom policy exists
INSERT INTO public.intelligence_policies (
    id,
    policy_version,
    is_active,
    min_cluster_size,
    boundary_name,
    is_approximate_boundary,
    boundary_geojson,
    category_tolerances,
    notes
)
VALUES (
    '88000000-0000-4000-8000-000000000001',
    'phase2-visakhapatnam-v1',
    TRUE,
    2,
    'Visakhapatnam Greater Metropolitan Approximate Prototype Boundary',
    TRUE,
    '{
      "type": "Polygon",
      "coordinates": [[
        [83.1100, 17.5900],
        [83.2400, 17.5850],
        [83.3550, 17.6450],
        [83.4150, 17.7550],
        [83.4700, 17.8950],
        [83.4400, 17.9350],
        [83.2600, 17.9100],
        [83.1500, 17.8550],
        [83.1050, 17.7450],
        [83.1100, 17.5900]
      ]]
    }'::jsonb,
    '{
      "default": {"spatial_threshold_m": 250.0, "temporal_window_minutes": 45, "min_compatibility": 0.45, "allow_gps_uncertainty_expansion_m": 150.0},
      "fire": {"spatial_threshold_m": 350.0, "temporal_window_minutes": 60, "min_compatibility": 0.40, "allow_gps_uncertainty_expansion_m": 200.0},
      "laboratory_industrial_fire": {"spatial_threshold_m": 500.0, "temporal_window_minutes": 90, "min_compatibility": 0.40, "allow_gps_uncertainty_expansion_m": 250.0},
      "explosion": {"spatial_threshold_m": 500.0, "temporal_window_minutes": 90, "min_compatibility": 0.40, "allow_gps_uncertainty_expansion_m": 250.0},
      "chemical_hazmat": {"spatial_threshold_m": 450.0, "temporal_window_minutes": 90, "min_compatibility": 0.45, "allow_gps_uncertainty_expansion_m": 200.0},
      "flood": {"spatial_threshold_m": 450.0, "temporal_window_minutes": 120, "min_compatibility": 0.45, "allow_gps_uncertainty_expansion_m": 200.0},
      "cyclone": {"spatial_threshold_m": 600.0, "temporal_window_minutes": 180, "min_compatibility": 0.45, "allow_gps_uncertainty_expansion_m": 250.0},
      "traffic_accident": {"spatial_threshold_m": 150.0, "temporal_window_minutes": 30, "min_compatibility": 0.50, "allow_gps_uncertainty_expansion_m": 100.0},
      "transport_emergency": {"spatial_threshold_m": 180.0, "temporal_window_minutes": 35, "min_compatibility": 0.50, "allow_gps_uncertainty_expansion_m": 120.0},
      "medical_emergency": {"spatial_threshold_m": 120.0, "temporal_window_minutes": 30, "min_compatibility": 0.55, "allow_gps_uncertainty_expansion_m": 100.0},
      "power_outage": {"spatial_threshold_m": 300.0, "temporal_window_minutes": 60, "min_compatibility": 0.45, "allow_gps_uncertainty_expansion_m": 150.0},
      "structural_collapse": {"spatial_threshold_m": 250.0, "temporal_window_minutes": 90, "min_compatibility": 0.45, "allow_gps_uncertainty_expansion_m": 150.0},
      "landslide": {"spatial_threshold_m": 300.0, "temporal_window_minutes": 120, "min_compatibility": 0.45, "allow_gps_uncertainty_expansion_m": 150.0},
      "marine_coastal": {"spatial_threshold_m": 500.0, "temporal_window_minutes": 90, "min_compatibility": 0.45, "allow_gps_uncertainty_expansion_m": 200.0},
      "public_safety": {"spatial_threshold_m": 200.0, "temporal_window_minutes": 35, "min_compatibility": 0.50, "allow_gps_uncertainty_expansion_m": 100.0},
      "other": {"spatial_threshold_m": 200.0, "temporal_window_minutes": 30, "min_compatibility": 0.55, "allow_gps_uncertainty_expansion_m": 100.0}
    }'::jsonb,
    'Prototype configurable tolerances (non-normative) & approximate Visakhapatnam coastal/urban demonstration polygon.'
)
ON CONFLICT (policy_version) DO UPDATE SET
    boundary_name = EXCLUDED.boundary_name,
    is_approximate_boundary = EXCLUDED.is_approximate_boundary,
    boundary_geojson = EXCLUDED.boundary_geojson,
    category_tolerances = EXCLUDED.category_tolerances,
    notes = EXCLUDED.notes;

-- Backfill incident_department_states for any existing incidents (safe idempotent seed)
INSERT INTO public.incident_department_states (
    incident_id,
    department_id,
    responsibility_role,
    is_lead,
    is_auto_notified,
    notification_reason,
    routing_rule_code
)
SELECT
    i.id,
    i.primary_department_id,
    CASE
        WHEN EXISTS (
            SELECT 1 FROM public.incident_claims ic
            WHERE ic.incident_id = i.id
              AND ic.department_id = i.primary_department_id
              AND ic.claim_status = 'active'
        ) THEN 'claimed_lead'
        ELSE 'primary'
    END,
    EXISTS (
        SELECT 1 FROM public.incident_claims ic
        WHERE ic.incident_id = i.id
          AND ic.department_id = i.primary_department_id
          AND ic.claim_status = 'active'
    ),
    FALSE,
    'Primary department state backfilled from existing incident record.',
    'PRIMARY_DEPARTMENT_ROUTING'
FROM public.incidents i
WHERE i.primary_department_id IS NOT NULL
ON CONFLICT (incident_id, department_id) DO NOTHING;

INSERT INTO public.incident_department_states (
    incident_id,
    department_id,
    responsibility_role,
    is_lead,
    is_auto_notified,
    notification_reason,
    routing_rule_code
)
SELECT
    sda.incident_id,
    sda.department_id,
    'supporting',
    FALSE,
    sda.is_auto_notified,
    sda.notification_reason,
    sda.routing_rule_code
FROM public.supporting_department_assignments sda
ON CONFLICT (incident_id, department_id) DO NOTHING;
