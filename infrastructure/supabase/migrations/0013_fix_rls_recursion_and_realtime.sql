-- ============================================================================
-- PRAVAH Migration 0013: Subphase 1.2 — Fix RLS Recursion, Role Table Grants,
-- and Realtime Replica Identity
-- Fixes:
--   1. Infinite RLS recursion (42P17) between civilian_reports,
--      incident_report_associations, and incidents via SECURITY DEFINER helpers.
--   2. Explicit least-privilege table GRANTs for authenticated & service_role
--      (required by PostgREST and realtime.subscription_check_filters) while
--      keeping anon revoked from domain tables.
--   3. REPLICA IDENTITY FULL on supabase_realtime tables for WAL filter checks.
-- ============================================================================

-- 1) Non-recursive SECURITY DEFINER helpers for cross-table RLS checks
CREATE OR REPLACE FUNCTION public.is_report_owner(target_report_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT auth.uid() IS NOT NULL AND EXISTS (
        SELECT 1
        FROM public.civilian_reports cr
        WHERE cr.id = target_report_id
          AND cr.reporter_profile_id = auth.uid()
    );
$$;

CREATE OR REPLACE FUNCTION public.department_can_access_report(target_report_id UUID, dept_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT dept_id IS NOT NULL AND EXISTS (
        SELECT 1
        FROM public.incident_report_associations ira
        WHERE ira.civilian_report_id = target_report_id
          AND ira.is_active = TRUE
          AND public.department_can_access_incident(ira.incident_id, dept_id)
    );
$$;

CREATE OR REPLACE FUNCTION public.is_incident_reporter(target_incident_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT auth.uid() IS NOT NULL AND EXISTS (
        SELECT 1
        FROM public.incident_report_associations ira
        JOIN public.civilian_reports cr ON cr.id = ira.civilian_report_id
        WHERE ira.incident_id = target_incident_id
          AND ira.is_active = TRUE
          AND cr.reporter_profile_id = auth.uid()
    );
$$;

-- Replace mutually recursive policies
DROP POLICY IF EXISTS civilian_reports_select_scoped ON public.civilian_reports;
CREATE POLICY civilian_reports_select_scoped ON public.civilian_reports
    FOR SELECT TO authenticated
    USING (
        reporter_profile_id = auth.uid()
        OR (
            public.current_user_scope() = 'department'
            AND (
                ingestion_status IN ('received', 'queued_for_classification')
                OR public.department_can_access_report(civilian_reports.id, public.current_user_department_id())
            )
        )
        OR public.current_user_role_code() = 'system_admin'
    );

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
            AND public.is_incident_reporter(incidents.id)
        )
        OR public.current_user_scope() IN ('developer', 'system')
    );

DROP POLICY IF EXISTS ira_select_scoped ON public.incident_report_associations;
CREATE POLICY ira_select_scoped ON public.incident_report_associations
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department' AND public.department_can_access_incident(incident_id, public.current_user_department_id()))
        OR public.is_report_owner(incident_report_associations.civilian_report_id)
        OR public.current_user_role_code() = 'system_admin'
    );

-- 2) Explicit least-privilege table grants (PostgREST + Realtime enforce RLS on top)
GRANT USAGE ON SCHEMA public TO authenticated, service_role;

-- Ensure anon has zero direct DML access to PRAVAH domain tables & migration table
REVOKE ALL PRIVILEGES ON
    public._pravah_schema_migrations,
    public.roles,
    public.departments,
    public.profiles,
    public.rescue_teams,
    public.rescue_personnel,
    public.civilian_reports,
    public.incidents,
    public.incident_report_associations,
    public.incident_classifications,
    public.incident_claims,
    public.supporting_department_assignments,
    public.resources,
    public.resource_capabilities,
    public.incident_resource_requirements,
    public.resource_availability_records,
    public.resource_requests,
    public.external_resource_requests,
    public.urgency_configurations,
    public.urgency_assessment_records,
    public.allocation_plans,
    public.allocation_assignments,
    public.rescue_missions,
    public.mission_updates,
    public.location_updates,
    public.communication_channels,
    public.channel_memberships,
    public.messages,
    public.notifications,
    public.audit_records
FROM anon;

REVOKE ALL PRIVILEGES ON public._pravah_schema_migrations FROM authenticated;

-- Service role requires full server-side CRUD on all 29 domain tables
GRANT SELECT, INSERT, UPDATE, DELETE ON
    public.roles,
    public.departments,
    public.profiles,
    public.rescue_teams,
    public.rescue_personnel,
    public.civilian_reports,
    public.incidents,
    public.incident_report_associations,
    public.incident_classifications,
    public.incident_claims,
    public.supporting_department_assignments,
    public.resources,
    public.resource_capabilities,
    public.incident_resource_requirements,
    public.resource_availability_records,
    public.resource_requests,
    public.external_resource_requests,
    public.urgency_configurations,
    public.urgency_assessment_records,
    public.allocation_plans,
    public.allocation_assignments,
    public.rescue_missions,
    public.mission_updates,
    public.location_updates,
    public.communication_channels,
    public.channel_memberships,
    public.messages,
    public.notifications,
    public.audit_records
TO service_role;

-- Authenticated role receives SELECT across all 29 RLS-guarded domain tables
-- (required by PostgREST and realtime.subscription_check_filters) plus minimal writes
GRANT SELECT ON
    public.roles,
    public.departments,
    public.profiles,
    public.rescue_teams,
    public.rescue_personnel,
    public.civilian_reports,
    public.incidents,
    public.incident_report_associations,
    public.incident_classifications,
    public.incident_claims,
    public.supporting_department_assignments,
    public.resources,
    public.resource_capabilities,
    public.incident_resource_requirements,
    public.resource_availability_records,
    public.resource_requests,
    public.external_resource_requests,
    public.urgency_configurations,
    public.urgency_assessment_records,
    public.allocation_plans,
    public.allocation_assignments,
    public.rescue_missions,
    public.mission_updates,
    public.location_updates,
    public.communication_channels,
    public.channel_memberships,
    public.messages,
    public.notifications,
    public.audit_records
TO authenticated;

GRANT UPDATE ON public.profiles, public.incidents, public.notifications TO authenticated;
GRANT INSERT ON public.civilian_reports, public.incident_claims, public.mission_updates, public.messages TO authenticated;
GRANT INSERT, UPDATE, DELETE ON
    public.rescue_teams,
    public.resources,
    public.resource_capabilities,
    public.rescue_missions
TO authenticated;

-- 3) Set REPLICA IDENTITY FULL on all Realtime-published tables
ALTER TABLE public.incidents REPLICA IDENTITY FULL;
ALTER TABLE public.incident_claims REPLICA IDENTITY FULL;
ALTER TABLE public.supporting_department_assignments REPLICA IDENTITY FULL;
ALTER TABLE public.notifications REPLICA IDENTITY FULL;
ALTER TABLE public.messages REPLICA IDENTITY FULL;
ALTER TABLE public.resources REPLICA IDENTITY FULL;
ALTER TABLE public.resource_availability_records REPLICA IDENTITY FULL;
ALTER TABLE public.resource_requests REPLICA IDENTITY FULL;
ALTER TABLE public.rescue_missions REPLICA IDENTITY FULL;
ALTER TABLE public.mission_updates REPLICA IDENTITY FULL;
ALTER TABLE public.location_updates REPLICA IDENTITY FULL;
ALTER TABLE public.allocation_plans REPLICA IDENTITY FULL;
