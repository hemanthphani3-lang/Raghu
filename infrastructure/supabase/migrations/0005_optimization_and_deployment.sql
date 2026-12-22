-- ============================================================================
-- PRAVAH Migration 0005: Optimization and Deployment
-- Entities: urgency_configurations, urgency_assessment_records,
--           allocation_plans, allocation_assignments, rescue_missions,
--           mission_updates, location_updates
-- ============================================================================

CREATE TABLE public.urgency_configurations (
    id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    config_version        INTEGER NOT NULL UNIQUE CHECK (config_version >= 1),
    name                  TEXT NOT NULL,
    description           TEXT,
    weights               JSONB NOT NULL,
    thresholds            JSONB NOT NULL,
    is_active             BOOLEAN NOT NULL DEFAULT FALSE,
    created_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_uc_weights_object CHECK (jsonb_typeof(weights) = 'object'),
    CONSTRAINT chk_uc_thresholds_object CHECK (jsonb_typeof(thresholds) = 'object')
);

-- Enforce a single active urgency configuration at any point in time
CREATE UNIQUE INDEX uq_active_urgency_config
    ON public.urgency_configurations (is_active)
    WHERE is_active = TRUE;

CREATE TRIGGER trg_urgency_configurations_updated_at
    BEFORE UPDATE ON public.urgency_configurations
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------

CREATE TABLE public.urgency_assessment_records (
    id                       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id              UUID NOT NULL REFERENCES public.incidents(id) ON DELETE CASCADE,
    urgency_configuration_id UUID NOT NULL REFERENCES public.urgency_configurations(id) ON DELETE RESTRICT,
    urgency_score            NUMERIC(6, 4) NOT NULL CHECK (urgency_score >= 0 AND urgency_score <= 100),
    priority_tier            public.severity_level NOT NULL,
    factor_breakdown         JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_current               BOOLEAN NOT NULL DEFAULT TRUE,
    assessed_at              TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    created_at               TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW())
);

CREATE UNIQUE INDEX uq_current_incident_urgency
    ON public.urgency_assessment_records (incident_id)
    WHERE is_current = TRUE;

CREATE INDEX idx_uar_score_desc ON public.urgency_assessment_records (urgency_score DESC) WHERE is_current = TRUE;

CREATE TRIGGER trg_urgency_assessment_records_updated_at
    BEFORE UPDATE ON public.urgency_assessment_records
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- Versioned allocation plans supporting before-vs-after comparisons
-- ----------------------------------------------------------------------------

CREATE TABLE public.allocation_plans (
    id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    plan_group_id         UUID NOT NULL DEFAULT gen_random_uuid(),
    plan_version          INTEGER NOT NULL CHECK (plan_version >= 1),
    parent_plan_id        UUID NULL REFERENCES public.allocation_plans(id) ON DELETE SET NULL,
    scope_type            public.allocation_scope_type NOT NULL DEFAULT 'citywide',
    incident_id           UUID NULL REFERENCES public.incidents(id) ON DELETE SET NULL,
    department_id         UUID NULL REFERENCES public.departments(id) ON DELETE SET NULL,
    plan_status           public.allocation_plan_status NOT NULL DEFAULT 'draft',
    solver_name           TEXT NOT NULL DEFAULT 'cp_sat_placeholder',
    solver_status         TEXT NOT NULL DEFAULT 'not_executed',
    objective_value       DOUBLE PRECISION NULL,
    baseline_metrics      JSONB NOT NULL DEFAULT '{}'::jsonb,
    projected_metrics     JSONB NOT NULL DEFAULT '{}'::jsonb,
    comparison_summary    JSONB NOT NULL DEFAULT '{}'::jsonb,
    constraints_snapshot  JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    approved_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    approved_at           TIMESTAMPTZ NULL,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT uq_allocation_plan_group_version UNIQUE (plan_group_id, plan_version),
    CONSTRAINT chk_ap_parent_not_self CHECK (parent_plan_id IS NULL OR parent_plan_id <> id)
);

CREATE INDEX idx_allocation_plans_status ON public.allocation_plans (plan_status, created_at DESC);
CREATE INDEX idx_allocation_plans_incident ON public.allocation_plans (incident_id);
CREATE INDEX idx_allocation_plans_parent ON public.allocation_plans (parent_plan_id);

CREATE TRIGGER trg_allocation_plans_updated_at
    BEFORE UPDATE ON public.allocation_plans
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Link deferred FK from resource_availability_records -> allocation_plans
ALTER TABLE public.resource_availability_records
    ADD CONSTRAINT fk_rar_allocation_plan
    FOREIGN KEY (allocation_plan_id) REFERENCES public.allocation_plans(id) ON DELETE SET NULL;

-- ----------------------------------------------------------------------------

CREATE TABLE public.allocation_assignments (
    id                       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    allocation_plan_id       UUID NOT NULL REFERENCES public.allocation_plans(id) ON DELETE CASCADE,
    incident_id              UUID NOT NULL REFERENCES public.incidents(id) ON DELETE CASCADE,
    resource_id              UUID NOT NULL REFERENCES public.resources(id) ON DELETE RESTRICT,
    requirement_id           UUID NULL REFERENCES public.incident_resource_requirements(id) ON DELETE SET NULL,
    assigned_department_id   UUID NOT NULL REFERENCES public.departments(id) ON DELETE RESTRICT,
    assigned_quantity        INTEGER NOT NULL CHECK (assigned_quantity > 0),
    change_type              public.assignment_change_type NOT NULL DEFAULT 'added',
    previous_incident_id     UUID NULL REFERENCES public.incidents(id) ON DELETE SET NULL,
    previous_quantity        INTEGER NULL CHECK (previous_quantity >= 0),
    estimated_travel_minutes NUMERIC(8, 2) NULL CHECK (estimated_travel_minutes >= 0),
    assignment_score         NUMERIC(8, 4) NULL,
    assignment_status        public.assignment_status NOT NULL DEFAULT 'planned',
    rationale                JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at               TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT uq_plan_incident_resource UNIQUE (allocation_plan_id, incident_id, resource_id)
);

CREATE INDEX idx_aa_plan ON public.allocation_assignments (allocation_plan_id, change_type);
CREATE INDEX idx_aa_incident ON public.allocation_assignments (incident_id);
CREATE INDEX idx_aa_resource ON public.allocation_assignments (resource_id, assignment_status);

CREATE TRIGGER trg_allocation_assignments_updated_at
    BEFORE UPDATE ON public.allocation_assignments
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------

CREATE TABLE public.rescue_missions (
    id                       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    mission_code             TEXT NOT NULL UNIQUE,
    incident_id              UUID NOT NULL REFERENCES public.incidents(id) ON DELETE CASCADE,
    allocation_assignment_id UUID NULL REFERENCES public.allocation_assignments(id) ON DELETE SET NULL,
    department_id            UUID NOT NULL REFERENCES public.departments(id) ON DELETE RESTRICT,
    rescue_team_id           UUID NULL REFERENCES public.rescue_teams(id) ON DELETE SET NULL,
    lead_personnel_id        UUID NULL REFERENCES public.rescue_personnel(id) ON DELETE SET NULL,
    mission_status           public.mission_status NOT NULL DEFAULT 'assigned',
    priority_level           public.priority_level NOT NULL DEFAULT 'normal',
    target_location          GEOGRAPHY(Point, 4326) NOT NULL,
    instructions             TEXT,
    dispatched_at            TIMESTAMPTZ NULL,
    arrived_at               TIMESTAMPTZ NULL,
    completed_at             TIMESTAMPTZ NULL,
    created_at               TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW())
);

CREATE INDEX idx_rescue_missions_incident ON public.rescue_missions (incident_id, mission_status);
CREATE INDEX idx_rescue_missions_team_status ON public.rescue_missions (rescue_team_id, mission_status);
CREATE INDEX idx_rescue_missions_dept_status ON public.rescue_missions (department_id, mission_status);
CREATE INDEX idx_rescue_missions_target_loc ON public.rescue_missions USING GIST (target_location);

CREATE TRIGGER trg_rescue_missions_updated_at
    BEFORE UPDATE ON public.rescue_missions
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------

CREATE TABLE public.mission_updates (
    id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    mission_id            UUID NOT NULL REFERENCES public.rescue_missions(id) ON DELETE CASCADE,
    updated_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    previous_status       public.mission_status NULL,
    new_status            public.mission_status NOT NULL,
    summary               TEXT NOT NULL,
    casualties_assisted   INTEGER NULL CHECK (casualties_assisted >= 0),
    field_notes           JSONB NOT NULL DEFAULT '{}'::jsonb,
    media_urls            JSONB NOT NULL DEFAULT '[]'::jsonb,
    recorded_at           TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    created_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_mission_updates_summary_nonempty CHECK (LENGTH(TRIM(summary)) > 0)
);

CREATE INDEX idx_mission_updates_mission_time ON public.mission_updates (mission_id, recorded_at DESC);

CREATE TRIGGER trg_mission_updates_updated_at
    BEFORE UPDATE ON public.mission_updates
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------

CREATE TABLE public.location_updates (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rescue_team_id      UUID NULL REFERENCES public.rescue_teams(id) ON DELETE CASCADE,
    rescue_personnel_id UUID NULL REFERENCES public.rescue_personnel(id) ON DELETE CASCADE,
    mission_id          UUID NULL REFERENCES public.rescue_missions(id) ON DELETE SET NULL,
    resource_id         UUID NULL REFERENCES public.resources(id) ON DELETE SET NULL,
    location            GEOGRAPHY(Point, 4326) NOT NULL,
    heading_deg         DOUBLE PRECISION NULL CHECK (heading_deg >= 0 AND heading_deg <= 360),
    speed_mps           DOUBLE PRECISION NULL CHECK (speed_mps >= 0),
    accuracy_m          DOUBLE PRECISION NULL CHECK (accuracy_m >= 0),
    recorded_at         TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_location_subject_present CHECK (
        rescue_team_id IS NOT NULL OR rescue_personnel_id IS NOT NULL OR resource_id IS NOT NULL
    )
);

CREATE INDEX idx_location_updates_team_time ON public.location_updates (rescue_team_id, recorded_at DESC);
CREATE INDEX idx_location_updates_mission_time ON public.location_updates (mission_id, recorded_at DESC);
CREATE INDEX idx_location_updates_geo ON public.location_updates USING GIST (location);

CREATE TRIGGER trg_location_updates_updated_at
    BEFORE UPDATE ON public.location_updates
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
