-- ============================================================================
-- PRAVAH Migration 0019: Phase 3 Decision Support, OSRM Travel Matrix & CP-SAT
-- Reuses existing Phase 1/2 resource, urgency, and allocation_plan tables,
-- extending them non-destructively and adding demand templates, route cache,
-- human review logs, and isolated developer simulation scenarios.
-- ============================================================================

-- 1) Extend resources & capabilities for capacity units, travel limits & eligibility
ALTER TABLE public.resources
    ADD COLUMN IF NOT EXISTS travel_constraints JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS operational_eligible BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS location_updated_at TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW());

ALTER TABLE public.resource_capabilities
    ADD COLUMN IF NOT EXISTS capacity_per_unit INTEGER NOT NULL DEFAULT 1 CHECK (capacity_per_unit >= 1),
    ADD COLUMN IF NOT EXISTS capacity_unit TEXT NOT NULL DEFAULT 'unit';

-- 2) Extend incident_resource_requirements with demand source & capability weight p_k
ALTER TABLE public.incident_resource_requirements
    ADD COLUMN IF NOT EXISTS source TEXT NOT NULL DEFAULT 'template_provisional',
    ADD COLUMN IF NOT EXISTS capability_weight NUMERIC(6, 2) NOT NULL DEFAULT 1.0 CHECK (capability_weight > 0);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'uq_irr_incident_cap'
          AND conrelid = 'public.incident_resource_requirements'::regclass
    ) THEN
        ALTER TABLE public.incident_resource_requirements
            ADD CONSTRAINT uq_irr_incident_cap UNIQUE (incident_id, required_capability_code);
    END IF;
END $$;

-- 3) Extend urgency_assessment_records for transparent WSM breakdowns & unknown safety
ALTER TABLE public.urgency_assessment_records
    ADD COLUMN IF NOT EXISTS raw_factors JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS normalized_factors JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS factor_weights JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS weighted_contributions JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS assessment_source TEXT NOT NULL DEFAULT 'provisional',
    ADD COLUMN IF NOT EXISTS is_complete BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS unknown_factors JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS verification_status TEXT NOT NULL DEFAULT 'provisional',
    ADD COLUMN IF NOT EXISTS ranking_position INTEGER NULL,
    ADD COLUMN IF NOT EXISTS assessed_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS notes TEXT NULL,
    ADD COLUMN IF NOT EXISTS is_simulated BOOLEAN NOT NULL DEFAULT FALSE;

-- 4) Extend allocation_plans & allocation_assignments for lexicographic CP-SAT & human review
ALTER TABLE public.allocation_plans
    ADD COLUMN IF NOT EXISTS trigger_event TEXT NULL,
    ADD COLUMN IF NOT EXISTS incident_state_version INTEGER NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS resource_state_version INTEGER NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS urgency_config_version INTEGER NULL,
    ADD COLUMN IF NOT EXISTS z1_unmet_demand DOUBLE PRECISION NULL,
    ADD COLUMN IF NOT EXISTS z2_travel_cost_seconds DOUBLE PRECISION NULL,
    ADD COLUMN IF NOT EXISTS z3_churn_count INTEGER NULL,
    ADD COLUMN IF NOT EXISTS solver_duration_ms DOUBLE PRECISION NULL,
    ADD COLUMN IF NOT EXISTS optimality_proven BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS time_limit_seconds DOUBLE PRECISION NULL,
    ADD COLUMN IF NOT EXISTS unmet_demands JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS explanation_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS review_status TEXT NOT NULL DEFAULT 'pending_review',
    ADD COLUMN IF NOT EXISTS review_notes TEXT NULL,
    ADD COLUMN IF NOT EXISTS reviewed_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS is_simulation BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS idx_allocation_plans_sim_created
    ON public.allocation_plans (is_simulation, created_at DESC);

ALTER TABLE public.allocation_assignments
    ADD COLUMN IF NOT EXISTS served_capabilities JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS estimated_travel_seconds INTEGER NULL CHECK (estimated_travel_seconds >= 0),
    ADD COLUMN IF NOT EXISTS travel_distance_m DOUBLE PRECISION NULL CHECK (travel_distance_m >= 0),
    ADD COLUMN IF NOT EXISTS travel_source TEXT NOT NULL DEFAULT 'fallback_haversine_estimate',
    ADD COLUMN IF NOT EXISTS explanation JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS review_status TEXT NOT NULL DEFAULT 'pending_review';

-- 5) Configurable Hazard-to-Capability Demand Templates (provisional baselines)
CREATE TABLE IF NOT EXISTS public.hazard_demand_templates (
    id                       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    hazard_type              public.hazard_type NOT NULL,
    required_capability_code TEXT NOT NULL,
    preferred_department_id  UUID NULL REFERENCES public.departments(id) ON DELETE SET NULL,
    default_quantity         INTEGER NOT NULL DEFAULT 1 CHECK (default_quantity > 0),
    priority_rank            INTEGER NOT NULL DEFAULT 1 CHECK (priority_rank >= 1),
    capability_weight        NUMERIC(6, 2) NOT NULL DEFAULT 1.0 CHECK (capability_weight > 0),
    notes                    TEXT NULL,
    is_active                BOOLEAN NOT NULL DEFAULT TRUE,
    created_at               TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT uq_hazard_template_cap UNIQUE (hazard_type, required_capability_code)
);

CREATE TRIGGER trg_hazard_demand_templates_updated_at
    BEFORE UPDATE ON public.hazard_demand_templates
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 6) Cached / Verified OSRM and Labeled Fallback Travel-Cost Matrix Records
CREATE TABLE IF NOT EXISTS public.route_travel_estimates (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id         UUID NOT NULL REFERENCES public.incidents(id) ON DELETE CASCADE,
    resource_id         UUID NOT NULL REFERENCES public.resources(id) ON DELETE CASCADE,
    origin_lat          DOUBLE PRECISION NOT NULL,
    origin_lon          DOUBLE PRECISION NOT NULL,
    dest_lat            DOUBLE PRECISION NOT NULL,
    dest_lon            DOUBLE PRECISION NOT NULL,
    travel_source       TEXT NOT NULL CHECK (travel_source IN ('osrm_live', 'fallback_haversine_estimate')),
    provider_name       TEXT NOT NULL,
    osrm_profile        TEXT NOT NULL DEFAULT 'driving',
    travel_distance_m   DOUBLE PRECISION NULL CHECK (travel_distance_m >= 0),
    travel_duration_s   INTEGER NULL CHECK (travel_duration_s >= 0),
    is_feasible         BOOLEAN NOT NULL DEFAULT TRUE,
    infeasibility_reason TEXT NULL,
    route_geometry      JSONB NULL,
    is_stale            BOOLEAN NOT NULL DEFAULT FALSE,
    estimated_at        TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT uq_rte_incident_resource UNIQUE (incident_id, resource_id)
);

CREATE INDEX IF NOT EXISTS idx_rte_incident_feasible ON public.route_travel_estimates (incident_id, is_feasible, is_stale);

CREATE TRIGGER trg_route_travel_estimates_updated_at
    BEFORE UPDATE ON public.route_travel_estimates
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 7) Human Review Decisions on Allocation Recommendations (never auto-dispatches)
CREATE TABLE IF NOT EXISTS public.allocation_human_reviews (
    id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    allocation_plan_id    UUID NOT NULL REFERENCES public.allocation_plans(id) ON DELETE CASCADE,
    incident_id           UUID NULL REFERENCES public.incidents(id) ON DELETE SET NULL,
    reviewer_profile_id   UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    reviewer_department_id UUID NULL REFERENCES public.departments(id) ON DELETE SET NULL,
    decision              TEXT NOT NULL CHECK (decision IN ('accepted_for_planning', 'rejected', 'revision_requested')),
    reason                TEXT NOT NULL,
    creates_rescue_mission BOOLEAN NOT NULL DEFAULT FALSE CHECK (creates_rescue_mission = FALSE),
    reviewed_at           TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    created_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW())
);

CREATE INDEX IF NOT EXISTS idx_ahr_plan ON public.allocation_human_reviews (allocation_plan_id, reviewed_at DESC);

CREATE TRIGGER trg_allocation_human_reviews_updated_at
    BEFORE UPDATE ON public.allocation_human_reviews
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 8) Developer Sandbox Simulation Scenarios (completely isolated from operational state)
CREATE TABLE IF NOT EXISTS public.simulation_scenarios (
    id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scenario_code         TEXT NOT NULL UNIQUE,
    title                 TEXT NOT NULL,
    description           TEXT NULL,
    created_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    scenario_payload      JSONB NOT NULL DEFAULT '{}'::jsonb,
    last_run_result       JSONB NULL,
    last_run_at           TIMESTAMPTZ NULL,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW())
);

CREATE TRIGGER trg_simulation_scenarios_updated_at
    BEFORE UPDATE ON public.simulation_scenarios
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 9) Enable RLS & Least-Privilege Access Policies
ALTER TABLE public.hazard_demand_templates ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.route_travel_estimates ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.allocation_human_reviews ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.simulation_scenarios ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS hdt_select_authorized ON public.hazard_demand_templates;
CREATE POLICY hdt_select_authorized ON public.hazard_demand_templates
    FOR SELECT TO authenticated
    USING (public.current_user_scope() IN ('department', 'developer', 'system'));

DROP POLICY IF EXISTS rte_select_authorized ON public.route_travel_estimates;
CREATE POLICY rte_select_authorized ON public.route_travel_estimates
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department'
         AND public.department_can_access_incident(incident_id, public.current_user_department_id()))
        OR public.current_user_scope() IN ('developer', 'system')
    );

DROP POLICY IF EXISTS ahr_select_authorized ON public.allocation_human_reviews;
CREATE POLICY ahr_select_authorized ON public.allocation_human_reviews
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department'
         AND (reviewer_department_id = public.current_user_department_id()
              OR (incident_id IS NOT NULL AND public.department_can_access_incident(incident_id, public.current_user_department_id()))))
        OR public.current_user_scope() IN ('developer', 'system')
    );

DROP POLICY IF EXISTS sim_scenarios_dev_only ON public.simulation_scenarios;
CREATE POLICY sim_scenarios_dev_only ON public.simulation_scenarios
    FOR SELECT TO authenticated
    USING (public.current_user_scope() IN ('developer', 'system'));

-- Allow departments to view assignments for incidents their department handles (in addition to own assets)
DROP POLICY IF EXISTS alloc_assign_select_authorized ON public.allocation_assignments;
CREATE POLICY alloc_assign_select_authorized ON public.allocation_assignments
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department'
         AND (assigned_department_id = public.current_user_department_id()
              OR public.department_can_access_incident(incident_id, public.current_user_department_id())))
        OR public.current_user_scope() IN ('developer', 'system')
    );

-- 10) Add Phase 3 real-time tables to supabase_realtime publication safely
DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'urgency_assessment_records',
        'allocation_plans',
        'resources',
        'incident_resource_requirements'
    ]
    LOOP
        BEGIN
            EXECUTE format('ALTER PUBLICATION supabase_realtime ADD TABLE public.%I', tbl);
        EXCEPTION
            WHEN duplicate_object THEN NULL;
            WHEN undefined_object THEN NULL;
        END;
    END LOOP;
END $$;
