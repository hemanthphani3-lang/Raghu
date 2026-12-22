-- ============================================================================
-- PRAVAH Migration 0016: Refine Departmental Mission & Team RLS Scope
-- Fixes regression from 0015 where broad awaiting_claim incident access exposed
-- another department's isolated rescue_missions before claim/support linkage.
-- Departments see external missions/teams ONLY when directly owning, actively
-- claiming, or assigned as supporting department on the incident.
-- ============================================================================

CREATE OR REPLACE FUNCTION public.department_has_operational_incident_link(
    target_incident_id UUID,
    dept_id UUID
)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT target_incident_id IS NOT NULL
       AND dept_id IS NOT NULL
       AND EXISTS (
           SELECT 1
           FROM public.incidents i
           WHERE i.id = target_incident_id
             AND (
                 i.primary_department_id = dept_id
                 OR EXISTS (
                     SELECT 1
                     FROM public.incident_claims ic
                     WHERE ic.incident_id = i.id
                       AND ic.department_id = dept_id
                       AND ic.claim_status = 'active'
                 )
                 OR EXISTS (
                     SELECT 1
                     FROM public.supporting_department_assignments sda
                     WHERE sda.incident_id = i.id
                       AND sda.department_id = dept_id
                       AND sda.assignment_status IN ('requested', 'accepted', 'active')
                 )
             )
       );
$$;

CREATE OR REPLACE FUNCTION public.department_can_view_team(target_team_id UUID, dept_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT target_team_id IS NOT NULL
       AND dept_id IS NOT NULL
       AND EXISTS (
           SELECT 1
           FROM public.rescue_teams rt
           WHERE rt.id = target_team_id
             AND (
                 rt.department_id = dept_id
                 OR EXISTS (
                     SELECT 1
                     FROM public.rescue_missions rm
                     WHERE rm.rescue_team_id = rt.id
                       AND rm.mission_status IN ('assigned', 'acknowledged', 'en_route', 'on_scene', 'in_progress')
                       AND public.department_has_operational_incident_link(rm.incident_id, dept_id)
                 )
             )
       );
$$;

DROP POLICY IF EXISTS rescue_missions_select_scoped ON public.rescue_missions;
CREATE POLICY rescue_missions_select_scoped ON public.rescue_missions
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department'
         AND (
             department_id = public.current_user_department_id()
             OR public.department_has_operational_incident_link(
                 rescue_missions.incident_id,
                 public.current_user_department_id()
             )
         ))
        OR (
            public.current_user_scope() = 'rescue'
            AND (
                rescue_team_id = public.current_user_rescue_team_id()
                OR lead_personnel_id = public.current_user_personnel_id()
                OR public.rescue_can_access_incident(rescue_missions.incident_id)
            )
        )
        OR public.current_user_role_code() = 'system_admin'
    );

DROP POLICY IF EXISTS location_updates_select_scoped ON public.location_updates;
CREATE POLICY location_updates_select_scoped ON public.location_updates
    FOR SELECT TO authenticated
    USING (
        (
            public.current_user_scope() = 'rescue'
            AND (
                rescue_personnel_id = public.current_user_personnel_id()
                OR public.rescue_can_access_team(location_updates.rescue_team_id)
            )
        )
        OR (
            public.current_user_scope() = 'department'
            AND (
                public.department_can_view_team(location_updates.rescue_team_id, public.current_user_department_id())
                OR (
                    location_updates.mission_id IS NOT NULL
                    AND EXISTS (
                        SELECT 1
                        FROM public.rescue_missions rm
                        WHERE rm.id = location_updates.mission_id
                          AND public.department_has_operational_incident_link(
                              rm.incident_id,
                              public.current_user_department_id()
                          )
                    )
                )
            )
        )
        OR public.current_user_role_code() = 'system_admin'
    );
