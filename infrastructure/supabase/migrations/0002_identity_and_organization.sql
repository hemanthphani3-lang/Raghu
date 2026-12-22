-- ============================================================================
-- PRAVAH Migration 0002: Identity and Organization
-- Entities: roles, departments, profiles, rescue_teams, rescue_personnel
-- ============================================================================

CREATE TABLE public.roles (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code        TEXT NOT NULL UNIQUE,
    name        TEXT NOT NULL,
    description TEXT,
    scope       public.role_scope NOT NULL,
    is_system   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_roles_code_format CHECK (code ~ '^[a-z][a-z0-9_]{1,63}$')
);

CREATE TRIGGER trg_roles_updated_at
    BEFORE UPDATE ON public.roles
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------

CREATE TABLE public.departments (
    id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code                  TEXT NOT NULL UNIQUE,
    name                  TEXT NOT NULL,
    short_name            TEXT NOT NULL,
    category              public.department_category NOT NULL,
    description           TEXT,
    contact_phone         TEXT,
    contact_email         TEXT,
    headquarters_address  TEXT,
    headquarters_location GEOGRAPHY(Point, 4326),
    jurisdiction_area     GEOGRAPHY(MultiPolygon, 4326),
    is_active             BOOLEAN NOT NULL DEFAULT TRUE,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_departments_code_format CHECK (code ~ '^[a-z][a-z0-9_]{1,63}$')
);

CREATE INDEX idx_departments_category ON public.departments (category);
CREATE INDEX idx_departments_active ON public.departments (is_active);
CREATE INDEX idx_departments_hq_loc ON public.departments USING GIST (headquarters_location);
CREATE INDEX idx_departments_jurisdiction ON public.departments USING GIST (jurisdiction_area);

CREATE TRIGGER trg_departments_updated_at
    BEFORE UPDATE ON public.departments
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- Note: On Supabase (Subphase 1.2), profiles.id aligns 1:1 with auth.users(id).
-- The explicit FK to auth.users is deferred to Subphase 1.2 so these migrations
-- remain portable across plain PostgreSQL + PostGIS verification instances.
-- ----------------------------------------------------------------------------

CREATE TABLE public.profiles (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    role_id            UUID NOT NULL REFERENCES public.roles(id) ON DELETE RESTRICT,
    department_id      UUID NULL REFERENCES public.departments(id) ON DELETE SET NULL,
    full_name          TEXT NOT NULL,
    phone              TEXT,
    email              TEXT,
    avatar_url         TEXT,
    preferred_language TEXT NOT NULL DEFAULT 'en',
    is_active          BOOLEAN NOT NULL DEFAULT TRUE,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_profiles_full_name_nonempty CHECK (LENGTH(TRIM(full_name)) > 0)
);

CREATE UNIQUE INDEX uq_profiles_email_nonnull ON public.profiles (LOWER(email)) WHERE email IS NOT NULL;
CREATE INDEX idx_profiles_role_id ON public.profiles (role_id);
CREATE INDEX idx_profiles_department_id ON public.profiles (department_id);
CREATE INDEX idx_profiles_active ON public.profiles (is_active);

CREATE TRIGGER trg_profiles_updated_at
    BEFORE UPDATE ON public.profiles
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------

CREATE TABLE public.rescue_teams (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    department_id    UUID NOT NULL REFERENCES public.departments(id) ON DELETE RESTRICT,
    team_code        TEXT NOT NULL,
    name             TEXT NOT NULL,
    status           public.team_status NOT NULL DEFAULT 'standby',
    base_location    GEOGRAPHY(Point, 4326),
    current_location GEOGRAPHY(Point, 4326),
    capacity         INTEGER NOT NULL DEFAULT 6 CHECK (capacity > 0),
    is_active        BOOLEAN NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT uq_rescue_teams_dept_code UNIQUE (department_id, team_code)
);

CREATE INDEX idx_rescue_teams_department ON public.rescue_teams (department_id, status);
CREATE INDEX idx_rescue_teams_current_loc ON public.rescue_teams USING GIST (current_location);
CREATE INDEX idx_rescue_teams_base_loc ON public.rescue_teams USING GIST (base_location);

CREATE TRIGGER trg_rescue_teams_updated_at
    BEFORE UPDATE ON public.rescue_teams
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------

CREATE TABLE public.rescue_personnel (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    profile_id      UUID NOT NULL UNIQUE REFERENCES public.profiles(id) ON DELETE CASCADE,
    department_id   UUID NOT NULL REFERENCES public.departments(id) ON DELETE RESTRICT,
    team_id         UUID NULL REFERENCES public.rescue_teams(id) ON DELETE SET NULL,
    badge_number    TEXT NOT NULL,
    rank_title      TEXT,
    specializations TEXT[] NOT NULL DEFAULT '{}',
    duty_status     public.duty_status NOT NULL DEFAULT 'standby',
    is_team_lead    BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT uq_rescue_personnel_dept_badge UNIQUE (department_id, badge_number)
);

CREATE INDEX idx_rescue_personnel_dept ON public.rescue_personnel (department_id, duty_status);
CREATE INDEX idx_rescue_personnel_team ON public.rescue_personnel (team_id);

CREATE TRIGGER trg_rescue_personnel_updated_at
    BEFORE UPDATE ON public.rescue_personnel
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
