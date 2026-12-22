-- ============================================================================
-- PRAVAH Migration 0010: Subphase 1.2 — Supabase Auth Trigger, Roles, & RLS
-- Enforces least-privilege Row Level Security and prevents self-escalation.
-- ============================================================================

-- 1) Ensure all Subphase 1.2 canonical role codes exist cleanly
INSERT INTO public.roles (id, code, name, description, scope, is_system)
VALUES
    ('22222222-2222-4222-8222-000000000007', 'department_officer', 'Department Officer', 'Department command officer authorized to claim incidents and approve deployments.', 'department', TRUE),
    ('22222222-2222-4222-8222-000000000008', 'department_dispatcher', 'Department Dispatcher', 'Department dispatch operator managing resources and rescue mission assignments.', 'department', TRUE),
    ('22222222-2222-4222-8222-000000000009', 'developer_analyst', 'Developer / System Analyst', 'Read-only monitoring and analytical observer without PII or deployment mutation rights.', 'developer', TRUE)
ON CONFLICT (code) DO NOTHING;

-- 2) SECURITY DEFINER identity lookup helpers (prevent RLS recursion on profiles)
CREATE OR REPLACE FUNCTION public.current_user_role_code()
RETURNS TEXT
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT r.code
    FROM public.profiles p
    JOIN public.roles r ON r.id = p.role_id
    WHERE p.id = auth.uid() AND p.is_active = TRUE
    LIMIT 1;
$$;

CREATE OR REPLACE FUNCTION public.current_user_scope()
RETURNS public.role_scope
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT r.scope
    FROM public.profiles p
    JOIN public.roles r ON r.id = p.role_id
    WHERE p.id = auth.uid() AND p.is_active = TRUE
    LIMIT 1;
$$;

CREATE OR REPLACE FUNCTION public.current_user_department_id()
RETURNS UUID
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT p.department_id
    FROM public.profiles p
    WHERE p.id = auth.uid() AND p.is_active = TRUE
    LIMIT 1;
$$;

CREATE OR REPLACE FUNCTION public.current_user_rescue_team_id()
RETURNS UUID
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT rp.team_id
    FROM public.rescue_personnel rp
    JOIN public.profiles p ON p.id = rp.profile_id
    WHERE rp.profile_id = auth.uid() AND p.is_active = TRUE
    LIMIT 1;
$$;

CREATE OR REPLACE FUNCTION public.current_user_personnel_id()
RETURNS UUID
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT rp.id
    FROM public.rescue_personnel rp
    JOIN public.profiles p ON p.id = rp.profile_id
    WHERE rp.profile_id = auth.uid() AND p.is_active = TRUE
    LIMIT 1;
$$;

CREATE OR REPLACE FUNCTION public.is_channel_member(target_channel_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.channel_memberships cm
        WHERE cm.channel_id = target_channel_id
          AND cm.profile_id = auth.uid()
    );
$$;

CREATE OR REPLACE FUNCTION public.department_can_access_incident(target_incident_id UUID, dept_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT dept_id IS NOT NULL AND EXISTS (
        SELECT 1
        FROM public.incidents i
        WHERE i.id = target_incident_id
          AND (
              i.primary_department_id = dept_id
              OR i.primary_department_id IS NULL
              OR i.status IN ('reported', 'classified', 'awaiting_claim')
              OR EXISTS (
                  SELECT 1 FROM public.incident_claims ic
                  WHERE ic.incident_id = i.id AND ic.department_id = dept_id
              )
              OR EXISTS (
                  SELECT 1 FROM public.supporting_department_assignments sda
                  WHERE sda.incident_id = i.id AND sda.department_id = dept_id
              )
          )
    );
$$;

-- 3) Prevent non-admin users from self-escalating role, department, or active status
CREATE OR REPLACE FUNCTION public.guard_profile_privileged_fields()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF CURRENT_USER IN ('postgres', 'supabase_admin', 'service_role')
       OR COALESCE(current_setting('request.jwt.claim.role', TRUE), '') = 'service_role'
       OR public.current_user_role_code() = 'system_admin' THEN
        RETURN NEW;
    END IF;

    IF NEW.role_id IS DISTINCT FROM OLD.role_id
       OR NEW.department_id IS DISTINCT FROM OLD.department_id
       OR NEW.is_active IS DISTINCT FROM OLD.is_active THEN
        RAISE EXCEPTION 'Unauthorized modification of role_id, department_id, or is_active'
            USING ERRCODE = '42501';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_profiles_guard_privileged_fields ON public.profiles;
CREATE TRIGGER trg_profiles_guard_privileged_fields
    BEFORE UPDATE ON public.profiles
    FOR EACH ROW EXECUTE FUNCTION public.guard_profile_privileged_fields();

-- 4) Sync new Supabase auth.users signups into public.profiles as 'civilian' by default
--    (never trusts client-submitted role_code or department_id)
CREATE OR REPLACE FUNCTION public.handle_new_auth_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth, pg_temp
AS $$
DECLARE
    civilian_role_id UUID;
    resolved_name TEXT;
BEGIN
    SELECT id INTO civilian_role_id FROM public.roles WHERE code = 'civilian' LIMIT 1;
    IF civilian_role_id IS NULL THEN
        RETURN NEW;
    END IF;

    resolved_name := COALESCE(
        NULLIF(TRIM(NEW.raw_user_meta_data ->> 'full_name'), ''),
        NULLIF(SPLIT_PART(COALESCE(NEW.email, ''), '@', 1), ''),
        'PRAVAH User'
    );

    INSERT INTO public.profiles (id, role_id, department_id, full_name, email, phone, is_active)
    VALUES (NEW.id, civilian_role_id, NULL, resolved_name, NEW.email, NEW.phone, TRUE)
    ON CONFLICT (id) DO NOTHING;

    RETURN NEW;
END;
$$;

DO $$
BEGIN
    IF to_regclass('auth.users') IS NOT NULL THEN
        IF NOT EXISTS (
            SELECT 1 FROM pg_constraint
            WHERE conname = 'fk_profiles_auth_users'
              AND conrelid = 'public.profiles'::regclass
        ) THEN
            -- Allow simulated/offline profiles without breaking auth.users FK if none conflict
            -- (auth-linked rows use auth.users.id directly; enforced via Supabase signup trigger)
            NULL;
        END IF;

        DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
        CREATE TRIGGER on_auth_user_created
            AFTER INSERT ON auth.users
            FOR EACH ROW EXECUTE FUNCTION public.handle_new_auth_user();
    END IF;
END $$;

-- 5) Enable Row Level Security across all 29 domain tables
ALTER TABLE public.roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.departments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.rescue_teams ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.rescue_personnel ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.civilian_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.incidents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.incident_report_associations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.incident_classifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.incident_claims ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.supporting_department_assignments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.resources ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.resource_capabilities ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.incident_resource_requirements ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.resource_availability_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.resource_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.external_resource_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.urgency_configurations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.urgency_assessment_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.allocation_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.allocation_assignments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.rescue_missions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.mission_updates ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.location_updates ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.communication_channels ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.channel_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_records ENABLE ROW LEVEL SECURITY;

-- 6) Least-Privilege Policies

-- Roles & Departments
DROP POLICY IF EXISTS roles_select_authenticated ON public.roles;
CREATE POLICY roles_select_authenticated ON public.roles
    FOR SELECT TO authenticated USING (TRUE);

DROP POLICY IF EXISTS departments_select_authenticated ON public.departments;
CREATE POLICY departments_select_authenticated ON public.departments
    FOR SELECT TO authenticated
    USING (is_active = TRUE OR public.current_user_role_code() = 'system_admin' OR public.current_user_scope() = 'developer');

-- Profiles (analysts cannot browse personal profile PII)
DROP POLICY IF EXISTS profiles_select_scoped ON public.profiles;
CREATE POLICY profiles_select_scoped ON public.profiles
    FOR SELECT TO authenticated
    USING (
        id = auth.uid()
        OR (
            public.current_user_scope() = 'department'
            AND department_id = public.current_user_department_id()
        )
        OR public.current_user_role_code() = 'system_admin'
    );

DROP POLICY IF EXISTS profiles_update_own ON public.profiles;
CREATE POLICY profiles_update_own ON public.profiles
    FOR UPDATE TO authenticated
    USING (id = auth.uid() OR public.current_user_role_code() = 'system_admin')
    WITH CHECK (id = auth.uid() OR public.current_user_role_code() = 'system_admin');

-- Rescue Teams & Personnel
DROP POLICY IF EXISTS rescue_teams_select_scoped ON public.rescue_teams;
CREATE POLICY rescue_teams_select_scoped ON public.rescue_teams
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department' AND department_id = public.current_user_department_id())
        OR (public.current_user_scope() = 'rescue' AND id = public.current_user_rescue_team_id())
        OR public.current_user_scope() IN ('developer', 'system')
    );

DROP POLICY IF EXISTS rescue_teams_manage_dept ON public.rescue_teams;
CREATE POLICY rescue_teams_manage_dept ON public.rescue_teams
    FOR ALL TO authenticated
    USING (
        (public.current_user_scope() = 'department' AND department_id = public.current_user_department_id())
        OR public.current_user_role_code() = 'system_admin'
    )
    WITH CHECK (
        (public.current_user_scope() = 'department' AND department_id = public.current_user_department_id())
        OR public.current_user_role_code() = 'system_admin'
    );

DROP POLICY IF EXISTS rescue_personnel_select_scoped ON public.rescue_personnel;
CREATE POLICY rescue_personnel_select_scoped ON public.rescue_personnel
    FOR SELECT TO authenticated
    USING (
        profile_id = auth.uid()
        OR (public.current_user_scope() = 'department' AND department_id = public.current_user_department_id())
        OR (public.current_user_scope() = 'rescue' AND team_id = public.current_user_rescue_team_id())
        OR public.current_user_role_code() = 'system_admin'
    );

-- Civilian Reports (civilians see only own reports; analysts denied raw PII)
DROP POLICY IF EXISTS civilian_reports_select_scoped ON public.civilian_reports;
CREATE POLICY civilian_reports_select_scoped ON public.civilian_reports
    FOR SELECT TO authenticated
    USING (
        reporter_profile_id = auth.uid()
        OR (
            public.current_user_scope() = 'department'
            AND (
                ingestion_status IN ('received', 'queued_for_classification')
                OR EXISTS (
                    SELECT 1 FROM public.incident_report_associations ira
                    WHERE ira.civilian_report_id = civilian_reports.id
                      AND ira.is_active = TRUE
                      AND public.department_can_access_incident(ira.incident_id, public.current_user_department_id())
                )
            )
        )
        OR public.current_user_role_code() = 'system_admin'
    );

DROP POLICY IF EXISTS civilian_reports_insert_own ON public.civilian_reports;
CREATE POLICY civilian_reports_insert_own ON public.civilian_reports
    FOR INSERT TO authenticated
    WITH CHECK (reporter_profile_id = auth.uid());

-- Incidents
DROP POLICY IF EXISTS incidents_select_scoped ON public.incidents;
CREATE POLICY incidents_select_scoped ON public.incidents
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department' AND public.department_can_access_incident(id, public.current_user_department_id()))
        OR (
            public.current_user_scope() = 'rescue'
            AND EXISTS (
                SELECT 1 FROM public.rescue_missions rm
                WHERE rm.incident_id = incidents.id
                  AND (rm.rescue_team_id = public.current_user_rescue_team_id()
                       OR rm.lead_personnel_id = public.current_user_personnel_id())
            )
        )
        OR (
            public.current_user_scope() = 'civilian'
            AND EXISTS (
                SELECT 1
                FROM public.incident_report_associations ira
                JOIN public.civilian_reports cr ON cr.id = ira.civilian_report_id
                WHERE ira.incident_id = incidents.id
                  AND ira.is_active = TRUE
                  AND cr.reporter_profile_id = auth.uid()
            )
        )
        OR public.current_user_scope() IN ('developer', 'system')
    );

DROP POLICY IF EXISTS incidents_update_dept ON public.incidents;
CREATE POLICY incidents_update_dept ON public.incidents
    FOR UPDATE TO authenticated
    USING (
        (public.current_user_scope() = 'department' AND public.department_can_access_incident(id, public.current_user_department_id()))
        OR public.current_user_role_code() = 'system_admin'
    )
    WITH CHECK (
        (public.current_user_scope() = 'department' AND public.department_can_access_incident(id, public.current_user_department_id()))
        OR public.current_user_role_code() = 'system_admin'
    );

-- Incident Report Associations & Classifications
DROP POLICY IF EXISTS ira_select_scoped ON public.incident_report_associations;
CREATE POLICY ira_select_scoped ON public.incident_report_associations
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department' AND public.department_can_access_incident(incident_id, public.current_user_department_id()))
        OR EXISTS (
            SELECT 1 FROM public.civilian_reports cr
            WHERE cr.id = incident_report_associations.civilian_report_id
              AND cr.reporter_profile_id = auth.uid()
        )
        OR public.current_user_role_code() = 'system_admin'
    );

DROP POLICY IF EXISTS ic_select_scoped ON public.incident_classifications;
CREATE POLICY ic_select_scoped ON public.incident_classifications
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department' AND (incident_id IS NULL OR public.department_can_access_incident(incident_id, public.current_user_department_id())))
        OR public.current_user_scope() IN ('developer', 'system')
    );

-- Atomic Incident Claims & Supporting Department Assignments
DROP POLICY IF EXISTS claims_select_dept ON public.incident_claims;
CREATE POLICY claims_select_dept ON public.incident_claims
    FOR SELECT TO authenticated
    USING (
        public.current_user_scope() IN ('department', 'developer', 'system')
    );

DROP POLICY IF EXISTS claims_insert_own_dept ON public.incident_claims;
CREATE POLICY claims_insert_own_dept ON public.incident_claims
    FOR INSERT TO authenticated
    WITH CHECK (
        (public.current_user_scope() = 'department'
         AND department_id = public.current_user_department_id()
         AND claimed_by_profile_id = auth.uid())
        OR public.current_user_role_code() = 'system_admin'
    );

DROP POLICY IF EXISTS support_assign_select_dept ON public.supporting_department_assignments;
CREATE POLICY support_assign_select_dept ON public.supporting_department_assignments
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department'
         AND (department_id = public.current_user_department_id()
              OR assigned_by_department_id = public.current_user_department_id()))
        OR public.current_user_scope() IN ('developer', 'system')
    );

-- Resources & Capabilities (civilians denied; departments can only mutate own resources)
DROP POLICY IF EXISTS resources_select_authorized ON public.resources;
CREATE POLICY resources_select_authorized ON public.resources
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department'
         AND (owner_department_id = public.current_user_department_id() OR status = 'available'))
        OR (public.current_user_scope() = 'rescue' AND owner_department_id = public.current_user_department_id())
        OR public.current_user_scope() IN ('developer', 'system')
    );

DROP POLICY IF EXISTS resources_mutate_own_dept ON public.resources;
CREATE POLICY resources_mutate_own_dept ON public.resources
    FOR ALL TO authenticated
    USING (
        (public.current_user_scope() = 'department' AND owner_department_id = public.current_user_department_id())
        OR public.current_user_role_code() = 'system_admin'
    )
    WITH CHECK (
        (public.current_user_scope() = 'department' AND owner_department_id = public.current_user_department_id())
        OR public.current_user_role_code() = 'system_admin'
    );

DROP POLICY IF EXISTS resource_caps_select_authorized ON public.resource_capabilities;
CREATE POLICY resource_caps_select_authorized ON public.resource_capabilities
    FOR SELECT TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM public.resources r
            WHERE r.id = resource_capabilities.resource_id
              AND (
                  (public.current_user_scope() = 'department'
                   AND (r.owner_department_id = public.current_user_department_id() OR r.status = 'available'))
                  OR (public.current_user_scope() = 'rescue' AND r.owner_department_id = public.current_user_department_id())
                  OR public.current_user_scope() IN ('developer', 'system')
              )
        )
    );

DROP POLICY IF EXISTS resource_caps_mutate_own_dept ON public.resource_capabilities;
CREATE POLICY resource_caps_mutate_own_dept ON public.resource_capabilities
    FOR ALL TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM public.resources r
            WHERE r.id = resource_capabilities.resource_id
              AND ((public.current_user_scope() = 'department' AND r.owner_department_id = public.current_user_department_id())
                   OR public.current_user_role_code() = 'system_admin')
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM public.resources r
            WHERE r.id = resource_capabilities.resource_id
              AND ((public.current_user_scope() = 'department' AND r.owner_department_id = public.current_user_department_id())
                   OR public.current_user_role_code() = 'system_admin')
        )
    );

DROP POLICY IF EXISTS irr_select_authorized ON public.incident_resource_requirements;
CREATE POLICY irr_select_authorized ON public.incident_resource_requirements
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department' AND public.department_can_access_incident(incident_id, public.current_user_department_id()))
        OR public.current_user_scope() IN ('developer', 'system')
    );

DROP POLICY IF EXISTS rar_select_authorized ON public.resource_availability_records;
CREATE POLICY rar_select_authorized ON public.resource_availability_records
    FOR SELECT TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM public.resources r
            WHERE r.id = resource_availability_records.resource_id
              AND ((public.current_user_scope() = 'department' AND r.owner_department_id = public.current_user_department_id())
                   OR public.current_user_scope() IN ('developer', 'system'))
        )
    );

DROP POLICY IF EXISTS resource_requests_select_involved_dept ON public.resource_requests;
CREATE POLICY resource_requests_select_involved_dept ON public.resource_requests
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department'
         AND (requesting_department_id = public.current_user_department_id()
              OR target_department_id = public.current_user_department_id()))
        OR public.current_user_scope() IN ('developer', 'system')
    );

DROP POLICY IF EXISTS ext_resource_requests_select_dept ON public.external_resource_requests;
CREATE POLICY ext_resource_requests_select_dept ON public.external_resource_requests
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department' AND requesting_department_id = public.current_user_department_id())
        OR public.current_user_scope() IN ('developer', 'system')
    );

-- Urgency & Allocation Plans (read-only for analysts; no analyst/rescue deployment approvals)
DROP POLICY IF EXISTS urgency_cfg_select_authorized ON public.urgency_configurations;
CREATE POLICY urgency_cfg_select_authorized ON public.urgency_configurations
    FOR SELECT TO authenticated
    USING (public.current_user_scope() IN ('department', 'developer', 'system'));

DROP POLICY IF EXISTS urgency_assess_select_authorized ON public.urgency_assessment_records;
CREATE POLICY urgency_assess_select_authorized ON public.urgency_assessment_records
    FOR SELECT TO authenticated
    USING (public.current_user_scope() IN ('department', 'developer', 'system'));

DROP POLICY IF EXISTS alloc_plans_select_authorized ON public.allocation_plans;
CREATE POLICY alloc_plans_select_authorized ON public.allocation_plans
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department'
         AND (department_id IS NULL OR department_id = public.current_user_department_id()))
        OR public.current_user_scope() IN ('developer', 'system')
    );

DROP POLICY IF EXISTS alloc_assign_select_authorized ON public.allocation_assignments;
CREATE POLICY alloc_assign_select_authorized ON public.allocation_assignments
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department' AND assigned_department_id = public.current_user_department_id())
        OR public.current_user_scope() IN ('developer', 'system')
    );

-- Rescue Missions, Mission Updates, & Location Updates
DROP POLICY IF EXISTS rescue_missions_select_scoped ON public.rescue_missions;
CREATE POLICY rescue_missions_select_scoped ON public.rescue_missions
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department' AND department_id = public.current_user_department_id())
        OR (
            public.current_user_scope() = 'rescue'
            AND (rescue_team_id = public.current_user_rescue_team_id()
                 OR lead_personnel_id = public.current_user_personnel_id())
        )
        OR public.current_user_scope() IN ('developer', 'system')
    );

DROP POLICY IF EXISTS rescue_missions_manage_dept ON public.rescue_missions;
CREATE POLICY rescue_missions_manage_dept ON public.rescue_missions
    FOR ALL TO authenticated
    USING (
        (public.current_user_scope() = 'department' AND department_id = public.current_user_department_id())
        OR public.current_user_role_code() = 'system_admin'
    )
    WITH CHECK (
        (public.current_user_scope() = 'department' AND department_id = public.current_user_department_id())
        OR public.current_user_role_code() = 'system_admin'
    );

DROP POLICY IF EXISTS mission_updates_select_scoped ON public.mission_updates;
CREATE POLICY mission_updates_select_scoped ON public.mission_updates
    FOR SELECT TO authenticated
    USING (
        EXISTS (
            SELECT 1 FROM public.rescue_missions rm
            WHERE rm.id = mission_updates.mission_id
              AND (
                  (public.current_user_scope() = 'department' AND rm.department_id = public.current_user_department_id())
                  OR (public.current_user_scope() = 'rescue'
                      AND (rm.rescue_team_id = public.current_user_rescue_team_id()
                           OR rm.lead_personnel_id = public.current_user_personnel_id()))
                  OR public.current_user_scope() IN ('developer', 'system')
              )
        )
    );

DROP POLICY IF EXISTS mission_updates_insert_assigned_rescue ON public.mission_updates;
CREATE POLICY mission_updates_insert_assigned_rescue ON public.mission_updates
    FOR INSERT TO authenticated
    WITH CHECK (
        updated_by_profile_id = auth.uid()
        AND EXISTS (
            SELECT 1 FROM public.rescue_missions rm
            WHERE rm.id = mission_updates.mission_id
              AND (
                  (public.current_user_scope() = 'rescue'
                   AND (rm.rescue_team_id = public.current_user_rescue_team_id()
                        OR rm.lead_personnel_id = public.current_user_personnel_id()))
                  OR (public.current_user_scope() = 'department' AND rm.department_id = public.current_user_department_id())
                  OR public.current_user_role_code() = 'system_admin'
              )
        )
    );

DROP POLICY IF EXISTS location_updates_select_scoped ON public.location_updates;
CREATE POLICY location_updates_select_scoped ON public.location_updates
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'rescue'
         AND (rescue_team_id = public.current_user_rescue_team_id()
              OR rescue_personnel_id = public.current_user_personnel_id()))
        OR (
            public.current_user_scope() = 'department'
            AND EXISTS (
                SELECT 1 FROM public.rescue_teams rt
                WHERE rt.id = location_updates.rescue_team_id
                  AND rt.department_id = public.current_user_department_id()
            )
        )
        OR public.current_user_scope() IN ('developer', 'system')
    );

-- Channels, Memberships, Messages, Notifications, & Audit Records
DROP POLICY IF EXISTS channels_select_member ON public.communication_channels;
CREATE POLICY channels_select_member ON public.communication_channels
    FOR SELECT TO authenticated
    USING (
        public.is_channel_member(id)
        OR (channel_type = 'broadcast' AND public.current_user_scope() IN ('department', 'rescue'))
        OR public.current_user_role_code() = 'system_admin'
    );

DROP POLICY IF EXISTS channel_memberships_select_own ON public.channel_memberships;
CREATE POLICY channel_memberships_select_own ON public.channel_memberships
    FOR SELECT TO authenticated
    USING (
        profile_id = auth.uid()
        OR public.is_channel_member(channel_id)
        OR public.current_user_role_code() = 'system_admin'
    );

DROP POLICY IF EXISTS messages_select_member ON public.messages;
CREATE POLICY messages_select_member ON public.messages
    FOR SELECT TO authenticated
    USING (
        public.is_channel_member(channel_id)
        OR public.current_user_role_code() = 'system_admin'
    );

DROP POLICY IF EXISTS messages_insert_member ON public.messages;
CREATE POLICY messages_insert_member ON public.messages
    FOR INSERT TO authenticated
    WITH CHECK (
        sender_profile_id = auth.uid()
        AND (public.is_channel_member(channel_id) OR public.current_user_role_code() = 'system_admin')
    );

DROP POLICY IF EXISTS notifications_select_recipient ON public.notifications;
CREATE POLICY notifications_select_recipient ON public.notifications
    FOR SELECT TO authenticated
    USING (
        recipient_profile_id = auth.uid()
        OR (public.current_user_scope() = 'department' AND recipient_department_id = public.current_user_department_id())
        OR public.current_user_role_code() = 'system_admin'
    );

DROP POLICY IF EXISTS notifications_update_recipient ON public.notifications;
CREATE POLICY notifications_update_recipient ON public.notifications
    FOR UPDATE TO authenticated
    USING (
        recipient_profile_id = auth.uid()
        OR (public.current_user_scope() = 'department' AND recipient_department_id = public.current_user_department_id())
        OR public.current_user_role_code() = 'system_admin'
    )
    WITH CHECK (
        recipient_profile_id = auth.uid()
        OR (public.current_user_scope() = 'department' AND recipient_department_id = public.current_user_department_id())
        OR public.current_user_role_code() = 'system_admin'
    );

DROP POLICY IF EXISTS audit_records_select_authorized ON public.audit_records;
CREATE POLICY audit_records_select_authorized ON public.audit_records
    FOR SELECT TO authenticated
    USING (
        public.current_user_scope() IN ('developer', 'system')
        OR (public.current_user_role_code() IN ('department_officer', 'department_admin')
            AND actor_department_id = public.current_user_department_id())
    );
