-- ============================================================================
-- PRAVAH Migration 0022: Dynamic Departments, Employees & Rescue Teams
-- Adds configurable hazard routing responsibilities, emergency-response eligibility,
-- employee management controls, team-to-resource CP-SAT linking, and strict RLS.
-- ============================================================================

-- 1) Dynamic department routing configuration & emergency response eligibility
ALTER TABLE public.departments
    ADD COLUMN IF NOT EXISTS assigned_hazard_categories public.hazard_type[] NOT NULL DEFAULT '{}'::public.hazard_type[],
    ADD COLUMN IF NOT EXISTS is_emergency_response_eligible BOOLEAN NOT NULL DEFAULT TRUE;

UPDATE public.departments
SET assigned_hazard_categories = CASE code
    WHEN 'police' THEN ARRAY['public_safety','explosion','chemical_hazmat','structural_collapse','flood','cyclone','landslide','marine_coastal']::public.hazard_type[]
    WHEN 'fire_rescue' THEN ARRAY['fire','laboratory_industrial_fire','explosion','chemical_hazmat','structural_collapse','flood','cyclone','landslide','marine_coastal']::public.hazard_type[]
    WHEN 'medical_health' THEN ARRAY['medical_emergency','explosion','chemical_hazmat','structural_collapse']::public.hazard_type[]
    WHEN 'transport' THEN ARRAY['traffic_accident','transport_emergency','flood','cyclone','landslide']::public.hazard_type[]
    WHEN 'power_epdcl' THEN ARRAY['power_outage','cyclone']::public.hazard_type[]
    ELSE assigned_hazard_categories
END,
is_emergency_response_eligible = CASE
    WHEN code IN ('police', 'fire_rescue', 'medical_health', 'transport', 'power_epdcl') THEN TRUE
    ELSE is_emergency_response_eligible
END
WHERE code IN ('police', 'fire_rescue', 'medical_health', 'transport', 'power_epdcl');

-- 2) Rescue personnel activation lifecycle flag
ALTER TABLE public.rescue_personnel
    ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;

CREATE INDEX IF NOT EXISTS idx_rescue_personnel_active
    ON public.rescue_personnel (department_id, is_active, duty_status);

-- 3) Rescue teams leader + capabilities + linked CP-SAT resource pointer
ALTER TABLE public.rescue_teams
    ADD COLUMN IF NOT EXISTS leader_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS capabilities TEXT[] NOT NULL DEFAULT '{}'::TEXT[];

ALTER TABLE public.resources
    ADD COLUMN IF NOT EXISTS rescue_team_id UUID NULL UNIQUE REFERENCES public.rescue_teams(id) ON DELETE SET NULL;

-- Backfill team linkage for existing seeded rescue teams when matching department resources exist cleanly
DO $$
DECLARE
    t RECORD;
    r_id UUID;
BEGIN
    FOR t IN SELECT id, department_id, team_code, name, base_location FROM public.rescue_teams WHERE is_active = TRUE LOOP
        IF NOT EXISTS (SELECT 1 FROM public.resources WHERE rescue_team_id = t.id) THEN
            -- Associate first unlinked operational resource if desired or create dedicated team resource cleanly
            SELECT id INTO r_id
            FROM public.resources
            WHERE owner_department_id = t.department_id
              AND rescue_team_id IS NULL
              AND resource_type = 'rescue_team'
            LIMIT 1;
            IF r_id IS NOT NULL THEN
                UPDATE public.resources SET rescue_team_id = t.id WHERE id = r_id;
            END IF;
        END IF;
    END LOOP;
END $$;

-- 4) Promote the five primary departmental command demo accounts to department_admin
UPDATE public.profiles p
SET role_id = admin_role.id
FROM public.roles admin_role
WHERE admin_role.code = 'department_admin'
  AND LOWER(p.email) IN (
      'police@pravah.local',
      'fire@pravah.local',
      'medical@pravah.local',
      'transport@pravah.local',
      'apepdcl@pravah.local'
  );

-- 5) Strict Row-Level Security policies for dynamic department & own-department employee/team admin
DROP POLICY IF EXISTS departments_manage_system_admin ON public.departments;
CREATE POLICY departments_manage_system_admin ON public.departments
    FOR ALL
    TO authenticated
    USING (public.current_user_role_code() = 'system_admin')
    WITH CHECK (public.current_user_role_code() = 'system_admin');

DROP POLICY IF EXISTS rescue_personnel_manage_own_dept_admin ON public.rescue_personnel;
CREATE POLICY rescue_personnel_manage_own_dept_admin ON public.rescue_personnel
    FOR ALL
    TO authenticated
    USING (
        (public.current_user_role_code() = 'department_admin' AND department_id = public.current_user_department_id())
        OR public.current_user_role_code() = 'system_admin'
    )
    WITH CHECK (
        (public.current_user_role_code() = 'department_admin' AND department_id = public.current_user_department_id())
        OR public.current_user_role_code() = 'system_admin'
    );

DROP POLICY IF EXISTS rescue_teams_manage_dept ON public.rescue_teams;
CREATE POLICY rescue_teams_manage_dept ON public.rescue_teams
    FOR ALL
    TO authenticated
    USING (
        (
            public.current_user_role_code() IN ('department_admin', 'department_officer', 'department_dispatcher')
            AND department_id = public.current_user_department_id()
        )
        OR public.current_user_role_code() = 'system_admin'
    )
    WITH CHECK (
        (
            public.current_user_role_code() IN ('department_admin', 'department_officer', 'department_dispatcher')
            AND department_id = public.current_user_department_id()
        )
        OR public.current_user_role_code() = 'system_admin'
    );
