-- ============================================================================
-- PRAVAH Migration 0004: Resource Management
-- Entities: resources, resource_capabilities, incident_resource_requirements,
--           resource_availability_records, resource_requests,
--           external_resource_requests
-- ============================================================================

CREATE TABLE public.resources (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_department_id UUID NOT NULL REFERENCES public.departments(id) ON DELETE RESTRICT,
    resource_code       TEXT NOT NULL UNIQUE,
    name                TEXT NOT NULL,
    resource_type       TEXT NOT NULL,
    status              public.resource_status NOT NULL DEFAULT 'available',
    total_quantity      INTEGER NOT NULL DEFAULT 1 CHECK (total_quantity >= 0),
    available_quantity  INTEGER NOT NULL DEFAULT 1 CHECK (available_quantity >= 0 AND available_quantity <= total_quantity),
    unit_label          TEXT NOT NULL DEFAULT 'unit',
    home_station_name   TEXT,
    home_location       GEOGRAPHY(Point, 4326),
    current_location    GEOGRAPHY(Point, 4326),
    metadata            JSONB NOT NULL DEFAULT '{}'::jsonb,
    version             INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_resources_name_nonempty CHECK (LENGTH(TRIM(name)) > 0)
);

CREATE INDEX idx_resources_owner_status ON public.resources (owner_department_id, status);
CREATE INDEX idx_resources_type ON public.resources (resource_type);
CREATE INDEX idx_resources_current_loc ON public.resources USING GIST (current_location);
CREATE INDEX idx_resources_home_loc ON public.resources USING GIST (home_location);

CREATE TRIGGER trg_resources_updated_at
    BEFORE UPDATE ON public.resources
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------

CREATE TABLE public.resource_capabilities (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    resource_id       UUID NOT NULL REFERENCES public.resources(id) ON DELETE CASCADE,
    capability_code   TEXT NOT NULL,
    capability_name   TEXT NOT NULL,
    proficiency_level INTEGER NOT NULL DEFAULT 1 CHECK (proficiency_level BETWEEN 1 AND 5),
    specifications    JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT uq_resource_capability_code UNIQUE (resource_id, capability_code)
);

CREATE INDEX idx_resource_capabilities_code ON public.resource_capabilities (capability_code);

CREATE TRIGGER trg_resource_capabilities_updated_at
    BEFORE UPDATE ON public.resource_capabilities
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------

CREATE TABLE public.incident_resource_requirements (
    id                       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id              UUID NOT NULL REFERENCES public.incidents(id) ON DELETE CASCADE,
    required_capability_code TEXT NOT NULL,
    preferred_department_id  UUID NULL REFERENCES public.departments(id) ON DELETE SET NULL,
    required_quantity        INTEGER NOT NULL CHECK (required_quantity > 0),
    fulfilled_quantity       INTEGER NOT NULL DEFAULT 0 CHECK (fulfilled_quantity >= 0),
    priority_rank            INTEGER NOT NULL DEFAULT 1 CHECK (priority_rank >= 1),
    requirement_status       public.requirement_status NOT NULL DEFAULT 'open',
    notes                    TEXT,
    created_by_profile_id    UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    created_at               TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW())
);

CREATE INDEX idx_irr_incident_status ON public.incident_resource_requirements (incident_id, requirement_status);
CREATE INDEX idx_irr_capability ON public.incident_resource_requirements (required_capability_code);

CREATE TRIGGER trg_incident_resource_requirements_updated_at
    BEFORE UPDATE ON public.incident_resource_requirements
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- Supports future transactional resource reservations (FK to allocation_plans
-- is added in 0005_optimization_and_deployment.sql after allocation_plans exists)
-- ----------------------------------------------------------------------------

CREATE TABLE public.resource_availability_records (
    id                     UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    resource_id            UUID NOT NULL REFERENCES public.resources(id) ON DELETE CASCADE,
    allocation_plan_id     UUID NULL,
    incident_id            UUID NULL REFERENCES public.incidents(id) ON DELETE SET NULL,
    availability_state     public.availability_state NOT NULL,
    quantity               INTEGER NOT NULL CHECK (quantity > 0),
    valid_from             TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    valid_until            TIMESTAMPTZ NULL,
    reservation_token      UUID NULL UNIQUE,
    is_active              BOOLEAN NOT NULL DEFAULT TRUE,
    recorded_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    notes                  TEXT,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at             TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_availability_valid_window CHECK (
        valid_until IS NULL OR valid_until > valid_from
    )
);

CREATE INDEX idx_rar_resource_active ON public.resource_availability_records (resource_id, is_active, availability_state);
CREATE INDEX idx_rar_incident ON public.resource_availability_records (incident_id) WHERE is_active = TRUE;
CREATE INDEX idx_rar_plan ON public.resource_availability_records (allocation_plan_id);

CREATE TRIGGER trg_resource_availability_records_updated_at
    BEFORE UPDATE ON public.resource_availability_records
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------

CREATE TABLE public.resource_requests (
    id                        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id               UUID NOT NULL REFERENCES public.incidents(id) ON DELETE CASCADE,
    requesting_department_id  UUID NOT NULL REFERENCES public.departments(id) ON DELETE RESTRICT,
    target_department_id      UUID NOT NULL REFERENCES public.departments(id) ON DELETE RESTRICT,
    requested_by_profile_id   UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    reviewed_by_profile_id    UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    requested_capability_code TEXT NOT NULL,
    requested_quantity        INTEGER NOT NULL CHECK (requested_quantity > 0),
    priority_level            public.priority_level NOT NULL DEFAULT 'normal',
    request_status            public.resource_request_status NOT NULL DEFAULT 'pending',
    justification             TEXT,
    response_notes            TEXT,
    requested_at              TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    responded_at              TIMESTAMPTZ NULL,
    created_at                TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at                TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_rr_distinct_departments CHECK (requesting_department_id <> target_department_id),
    CONSTRAINT chk_rr_responded_time CHECK (responded_at IS NULL OR responded_at >= requested_at)
);

CREATE INDEX idx_rr_target_status ON public.resource_requests (target_department_id, request_status);
CREATE INDEX idx_rr_requesting_dept ON public.resource_requests (requesting_department_id, request_status);
CREATE INDEX idx_rr_incident ON public.resource_requests (incident_id);

CREATE TRIGGER trg_resource_requests_updated_at
    BEFORE UPDATE ON public.resource_requests
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------

CREATE TABLE public.external_resource_requests (
    id                        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id               UUID NOT NULL REFERENCES public.incidents(id) ON DELETE CASCADE,
    requesting_department_id  UUID NOT NULL REFERENCES public.departments(id) ON DELETE RESTRICT,
    requested_by_profile_id   UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    external_agency_name      TEXT NOT NULL,
    external_agency_type      public.external_agency_type NOT NULL,
    requested_capability_code TEXT NOT NULL,
    requested_quantity        INTEGER NOT NULL CHECK (requested_quantity > 0),
    request_status            public.external_request_status NOT NULL DEFAULT 'draft',
    external_reference_code   TEXT,
    contact_details           JSONB NOT NULL DEFAULT '{}'::jsonb,
    estimated_arrival_at      TIMESTAMPTZ NULL,
    notes                     TEXT,
    created_at                TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at                TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW())
);

CREATE INDEX idx_ext_rr_incident_status ON public.external_resource_requests (incident_id, request_status);
CREATE INDEX idx_ext_rr_dept ON public.external_resource_requests (requesting_department_id);

CREATE TRIGGER trg_external_resource_requests_updated_at
    BEFORE UPDATE ON public.external_resource_requests
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
