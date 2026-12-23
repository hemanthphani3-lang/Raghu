-- ============================================================================
-- PRAVAH Migration 0021: Phase 4 Operational Integration
-- Extends rescue_missions, resource_requests, external_resource_requests,
-- incidents, and Realtime publications idempotently without duplicating tables.
-- ============================================================================

-- 1) Rescue Missions: link plan/resource, OSRM route cache, authorization & completion verification
ALTER TABLE public.rescue_missions
    ADD COLUMN IF NOT EXISTS allocation_plan_id UUID NULL REFERENCES public.allocation_plans(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS resource_id UUID NULL REFERENCES public.resources(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS approved_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS approved_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS completion_verified_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS completion_verified_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS verification_notes TEXT NULL,
    ADD COLUMN IF NOT EXISTS route_geometry JSONB NULL,
    ADD COLUMN IF NOT EXISTS estimated_distance_m DOUBLE PRECISION NULL,
    ADD COLUMN IF NOT EXISTS estimated_duration_s INTEGER NULL,
    ADD COLUMN IF NOT EXISTS route_source TEXT NULL;

-- Prevent duplicate mission creation from repeated or concurrent plan approvals
CREATE UNIQUE INDEX IF NOT EXISTS uq_rescue_missions_assignment_id
    ON public.rescue_missions (allocation_assignment_id)
    WHERE allocation_assignment_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_rescue_missions_plan
    ON public.rescue_missions (allocation_plan_id)
    WHERE allocation_plan_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_rescue_missions_resource
    ON public.rescue_missions (resource_id)
    WHERE resource_id IS NOT NULL;

-- 2) Interdepartmental Resource Requests & Temporary Loan/Transfer State
ALTER TABLE public.resource_requests
    ADD COLUMN IF NOT EXISTS approved_quantity INTEGER NULL CHECK (approved_quantity >= 0),
    ADD COLUMN IF NOT EXISTS assigned_resource_id UUID NULL REFERENCES public.resources(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS is_temporary_transfer BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS transfer_status TEXT NOT NULL DEFAULT 'requested',
    ADD COLUMN IF NOT EXISTS released_at TIMESTAMPTZ NULL;

CREATE INDEX IF NOT EXISTS idx_resource_requests_incident_status
    ON public.resource_requests (incident_id, request_status);

-- 3) External Resource Assistance Confirmation Tracking
ALTER TABLE public.external_resource_requests
    ADD COLUMN IF NOT EXISTS confirmed_quantity INTEGER NOT NULL DEFAULT 0 CHECK (confirmed_quantity >= 0),
    ADD COLUMN IF NOT EXISTS confirmed_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS confirmed_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS added_resource_id UUID NULL REFERENCES public.resources(id) ON DELETE SET NULL;

-- 4) Incident Closure Metadata
ALTER TABLE public.incidents
    ADD COLUMN IF NOT EXISTS closed_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS closed_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS closure_notes TEXT NULL;

-- 5) Rescue personnel live GPS insert policy + department communication membership visibility
DROP POLICY IF EXISTS location_updates_insert_assigned_rescue ON public.location_updates;
CREATE POLICY location_updates_insert_assigned_rescue ON public.location_updates
    FOR INSERT TO authenticated
    WITH CHECK (
        (
            public.current_user_scope() = 'rescue'
            AND rescue_team_id = public.current_user_rescue_team_id()
        )
        OR public.current_user_scope() IN ('department', 'system')
    );

DROP POLICY IF EXISTS communication_channels_insert_dept_or_rescue ON public.communication_channels;
CREATE POLICY communication_channels_insert_dept_or_rescue ON public.communication_channels
    FOR INSERT TO authenticated
    WITH CHECK (
        public.current_user_scope() IN ('department', 'rescue', 'system')
    );

-- 6) Ensure all Phase 4 Realtime tables belong to supabase_realtime (idempotent)
DO $$
DECLARE
    target_table TEXT;
    realtime_tables TEXT[] := ARRAY[
        'communication_channels',
        'channel_memberships',
        'messages',
        'resource_requests',
        'external_resource_requests',
        'incident_resource_requirements',
        'rescue_missions',
        'mission_updates',
        'location_updates',
        'incidents',
        'notifications'
    ];
BEGIN
    IF EXISTS (SELECT 1 FROM pg_publication WHERE pubname = 'supabase_realtime') THEN
        FOREACH target_table IN ARRAY realtime_tables LOOP
            IF NOT EXISTS (
                SELECT 1
                FROM pg_publication_tables
                WHERE pubname = 'supabase_realtime'
                  AND schemaname = 'public'
                  AND tablename = target_table
            ) THEN
                EXECUTE format('ALTER PUBLICATION supabase_realtime ADD TABLE public.%I', target_table);
            END IF;
        END LOOP;
    END IF;
END $$;
