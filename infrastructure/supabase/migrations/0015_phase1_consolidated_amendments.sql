-- ============================================================================
-- PRAVAH Migration 0015: Phase 1 Consolidated Architectural Amendments
-- Covers:
--   A01 & A02: Notification routing rule provenance, concurrency-safe notification
--              deduplication, and explicit Police auto-alert supporting tracking
--              without automatic rescue team deployment.
--   A03:       Hardened role-based GIS & live location telemetry RLS policies:
--              - Removes developer scope access from sensitive live location
--                telemetry (`location_updates`, `rescue_teams`, `rescue_missions`).
--              - Grants universal rescue personnel read access to authorized
--                supporting teams co-assigned to the same active incident.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1) Notifications: routing rule reason, trigger department, no-auto-deploy
--    guard, and concurrency-safe partial unique deduplication key.
-- ----------------------------------------------------------------------------

ALTER TABLE public.notifications
    ADD COLUMN IF NOT EXISTS notification_reason TEXT NULL,
    ADD COLUMN IF NOT EXISTS routing_rule_code TEXT NULL,
    ADD COLUMN IF NOT EXISTS triggered_by_department_id UUID NULL REFERENCES public.departments(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS deduplication_key TEXT NULL,
    ADD COLUMN IF NOT EXISTS auto_deploy_triggered BOOLEAN NOT NULL DEFAULT FALSE;

CREATE UNIQUE INDEX IF NOT EXISTS uq_notifications_dedup_key
    ON public.notifications (deduplication_key)
    WHERE deduplication_key IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_notifications_entity
    ON public.notifications (entity_type, entity_id);

CREATE INDEX IF NOT EXISTS idx_notifications_rule_code
    ON public.notifications (routing_rule_code);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'chk_notifications_auto_police_no_auto_deploy'
    ) THEN
        ALTER TABLE public.notifications
            ADD CONSTRAINT chk_notifications_auto_police_no_auto_deploy CHECK (
                NOT (
                    auto_deploy_triggered = TRUE
                    AND routing_rule_code IN (
                        'A01_FIRE_POLICE_ALERT',
                        'A02_TRANSPORT_POLICE_ALERT',
                        'A01_A02_COMBINED_POLICE_ALERT'
                    )
                )
            );
    END IF;
END $$;

-- ----------------------------------------------------------------------------
-- 2) Supporting department assignments: mark automatic Police notifications
--    while keeping lead claim & manual deployment human-controlled.
-- ----------------------------------------------------------------------------

ALTER TABLE public.supporting_department_assignments
    ADD COLUMN IF NOT EXISTS is_auto_notified BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS notification_reason TEXT NULL,
    ADD COLUMN IF NOT EXISTS routing_rule_code TEXT NULL;

CREATE INDEX IF NOT EXISTS idx_support_assign_incident_dept
    ON public.supporting_department_assignments (incident_id, department_id);

-- ----------------------------------------------------------------------------
-- 3) Amendment A03: Role-Based GIS & Supporting Team RLS Helpers (No Recursion)
-- ----------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION public.rescue_can_access_incident(target_incident_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT target_incident_id IS NOT NULL
       AND auth.uid() IS NOT NULL
       AND EXISTS (
           SELECT 1
           FROM public.rescue_missions rm
           WHERE rm.incident_id = target_incident_id
             AND rm.mission_status IN ('assigned', 'acknowledged', 'en_route', 'on_scene', 'in_progress')
             AND (
                 (public.current_user_rescue_team_id() IS NOT NULL AND rm.rescue_team_id = public.current_user_rescue_team_id())
                 OR (public.current_user_personnel_id() IS NOT NULL AND rm.lead_personnel_id = public.current_user_personnel_id())
             )
       );
$$;

CREATE OR REPLACE FUNCTION public.rescue_can_access_team(target_team_id UUID)
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
    SELECT target_team_id IS NOT NULL
       AND auth.uid() IS NOT NULL
       AND (
           target_team_id = public.current_user_rescue_team_id()
           OR EXISTS (
               SELECT 1
               FROM public.rescue_missions supporter_rm
               WHERE supporter_rm.rescue_team_id = target_team_id
                 AND supporter_rm.mission_status IN ('assigned', 'acknowledged', 'en_route', 'on_scene', 'in_progress')
                 AND public.rescue_can_access_incident(supporter_rm.incident_id)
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
                       AND public.department_can_access_incident(rm.incident_id, dept_id)
                 )
             )
       );
$$;

-- Tighten rescue_teams SELECT: departments (own + supporting on shared incident),
-- rescue personnel (own team + authorized supporting teams on same incident),
-- system_admin ONLY. Developer monitoring roles use aggregates, NOT live team coordinates.
DROP POLICY IF EXISTS rescue_teams_select_scoped ON public.rescue_teams;
CREATE POLICY rescue_teams_select_scoped ON public.rescue_teams
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department'
         AND public.department_can_view_team(rescue_teams.id, public.current_user_department_id()))
        OR (public.current_user_scope() = 'rescue'
            AND public.rescue_can_access_team(rescue_teams.id))
        OR public.current_user_role_code() = 'system_admin'
    );

-- Tighten rescue_missions SELECT: scoped to involved department, assigned/supporting
-- rescue teams sharing the same active incident, and system_admin ONLY.
DROP POLICY IF EXISTS rescue_missions_select_scoped ON public.rescue_missions;
CREATE POLICY rescue_missions_select_scoped ON public.rescue_missions
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department'
         AND (department_id = public.current_user_department_id()
              OR public.department_can_access_incident(rescue_missions.incident_id, public.current_user_department_id())))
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

-- Tighten location_updates SELECT: removes developer scope from sensitive live
-- unit GPS telemetry; restricts rescue users strictly to own + authorized
-- supporting teams on same active incident, and departments to operational need.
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
                          AND public.department_can_access_incident(rm.incident_id, public.current_user_department_id())
                    )
                )
            )
        )
        OR public.current_user_role_code() = 'system_admin'
    );
