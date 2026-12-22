-- ============================================================================
-- PRAVAH Migration 0017: Phase 2 Incident Intelligence & Geospatial Processing
-- Extends existing tables cleanly and adds incident_department_states,
-- incident_processing_events, and intelligence_policies with RLS and Realtime.
-- ============================================================================

-- 1) Extend hazard_type and report_ingestion_status enums idempotently
ALTER TYPE public.hazard_type ADD VALUE IF NOT EXISTS 'laboratory_industrial_fire';
ALTER TYPE public.hazard_type ADD VALUE IF NOT EXISTS 'explosion';
ALTER TYPE public.hazard_type ADD VALUE IF NOT EXISTS 'public_safety';
ALTER TYPE public.hazard_type ADD VALUE IF NOT EXISTS 'transport_emergency';

ALTER TYPE public.report_ingestion_status ADD VALUE IF NOT EXISTS 'processing';
ALTER TYPE public.report_ingestion_status ADD VALUE IF NOT EXISTS 'classified';
ALTER TYPE public.report_ingestion_status ADD VALUE IF NOT EXISTS 'associated_with_incident';
ALTER TYPE public.report_ingestion_status ADD VALUE IF NOT EXISTS 'routed';
ALTER TYPE public.report_ingestion_status ADD VALUE IF NOT EXISTS 'manual_review_required';
ALTER TYPE public.report_ingestion_status ADD VALUE IF NOT EXISTS 'processing_failed_recoverable';

-- 2) Civilian reports: support unavailable GPS fallback, GPS metadata, guest provenance & media metadata
ALTER TABLE public.civilian_reports
    ALTER COLUMN location DROP NOT NULL;

ALTER TABLE public.civilian_reports
    ADD COLUMN IF NOT EXISTS location_source TEXT NULL DEFAULT 'gps',
    ADD COLUMN IF NOT EXISTS is_last_known_location BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS location_unavailable BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS requires_location_assistance BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS location_uncertainty_note TEXT NULL,
    ADD COLUMN IF NOT EXISTS media_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS is_guest_submission BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS guest_session_id UUID NULL,
    ADD COLUMN IF NOT EXISTS processing_error TEXT NULL,
    ADD COLUMN IF NOT EXISTS last_processed_at TIMESTAMPTZ NULL;

CREATE INDEX IF NOT EXISTS idx_civilian_reports_guest_time
    ON public.civilian_reports (guest_session_id, created_at DESC)
    WHERE guest_session_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_civilian_reports_profile_time
    ON public.civilian_reports (reporter_profile_id, created_at DESC)
    WHERE reporter_profile_id IS NOT NULL;

-- 3) Incidents: support optional missing GPS review flags, verification state, boundary check, & broadcast isolation
ALTER TABLE public.incidents
    ALTER COLUMN centroid_location DROP NOT NULL;

ALTER TABLE public.incidents
    ADD COLUMN IF NOT EXISTS secondary_categories JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS supporting_evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS location_uncertain BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS location_uncertainty_m DOUBLE PRECISION NULL CHECK (location_uncertainty_m >= 0),
    ADD COLUMN IF NOT EXISTS location_assistance_required BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS outside_city_boundary BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS city_boundary_status TEXT NOT NULL DEFAULT 'inside_approximate_boundary',
    ADD COLUMN IF NOT EXISTS is_all_department_broadcast BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS requires_verification BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS verified_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS verified_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS verification_notes TEXT NULL,
    ADD COLUMN IF NOT EXISTS phase3_contract_version TEXT NOT NULL DEFAULT 'v1';

-- 4) Incident classifications: structured multimodal LLM metadata, evidence conflicts & latency telemetry
ALTER TABLE public.incident_classifications
    ADD COLUMN IF NOT EXISTS incident_summary TEXT NULL,
    ADD COLUMN IF NOT EXISTS evidence_conflicts JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS suggested_capabilities JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS classification_source TEXT NOT NULL DEFAULT 'multimodal_llm',
    ADD COLUMN IF NOT EXISTS provider_name TEXT NULL,
    ADD COLUMN IF NOT EXISTS is_mock_provider BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS latency_ms INTEGER NULL CHECK (latency_ms >= 0),
    ADD COLUMN IF NOT EXISTS fallback_used BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS error_detail TEXT NULL;

-- 5) Notifications: incident snapshot context, acknowledgement & external push status documentation
ALTER TABLE public.notifications
    ADD COLUMN IF NOT EXISTS incident_category TEXT NULL,
    ADD COLUMN IF NOT EXISTS incident_summary TEXT NULL,
    ADD COLUMN IF NOT EXISTS location_metadata JSONB NULL,
    ADD COLUMN IF NOT EXISTS acknowledged_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS acknowledged_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS push_delivery_status TEXT NOT NULL DEFAULT 'in_app_realtime_only';

-- 6) Per-department incident responsibility & acknowledgement tracking (preserves single shared incident row)
CREATE TABLE IF NOT EXISTS public.incident_department_states (
    id                         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id                UUID NOT NULL REFERENCES public.incidents(id) ON DELETE CASCADE,
    department_id              UUID NOT NULL REFERENCES public.departments(id) ON DELETE RESTRICT,
    responsibility_role        TEXT NOT NULL DEFAULT 'primary',
    is_lead                    BOOLEAN NOT NULL DEFAULT FALSE,
    is_auto_notified           BOOLEAN NOT NULL DEFAULT FALSE,
    notification_reason        TEXT NULL,
    routing_rule_code          TEXT NULL,
    acknowledged_at            TIMESTAMPTZ NULL,
    acknowledged_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    created_at                 TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at                 TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT uq_incident_department_state UNIQUE (incident_id, department_id),
    CONSTRAINT chk_ids_responsibility_role CHECK (
        responsibility_role IN ('primary', 'supporting', 'broadcast_candidate', 'claimed_lead')
    )
);

CREATE INDEX IF NOT EXISTS idx_ids_dept_ack
    ON public.incident_department_states (department_id, acknowledged_at);
CREATE INDEX IF NOT EXISTS idx_ids_incident
    ON public.incident_department_states (incident_id);

DROP TRIGGER IF EXISTS trg_incident_department_states_updated_at ON public.incident_department_states;
CREATE TRIGGER trg_incident_department_states_updated_at
    BEFORE UPDATE ON public.incident_department_states
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 7) Processing telemetry & Phase 3 lifecycle change events
CREATE TABLE IF NOT EXISTS public.incident_processing_events (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id        UUID NULL REFERENCES public.incidents(id) ON DELETE CASCADE,
    civilian_report_id UUID NULL REFERENCES public.civilian_reports(id) ON DELETE CASCADE,
    event_type         TEXT NOT NULL,
    actor_profile_id   UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    department_id      UUID NULL REFERENCES public.departments(id) ON DELETE SET NULL,
    provider_name      TEXT NULL,
    is_mock_provider   BOOLEAN NOT NULL DEFAULT FALSE,
    latency_ms         INTEGER NULL CHECK (latency_ms >= 0),
    processing_status  TEXT NOT NULL DEFAULT 'completed',
    error_detail       TEXT NULL,
    payload            JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_ipe_subject_present CHECK (incident_id IS NOT NULL OR civilian_report_id IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS idx_ipe_event_type_time
    ON public.incident_processing_events (event_type, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ipe_incident_time
    ON public.incident_processing_events (incident_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ipe_report_time
    ON public.incident_processing_events (civilian_report_id, created_at DESC);

-- 8) Configurable ST-DBSCAN clustering & approximate city boundary policies
CREATE TABLE IF NOT EXISTS public.intelligence_policies (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    policy_version          TEXT NOT NULL UNIQUE,
    is_active               BOOLEAN NOT NULL DEFAULT FALSE,
    min_cluster_size        INTEGER NOT NULL DEFAULT 2 CHECK (min_cluster_size >= 1),
    boundary_name           TEXT NOT NULL,
    is_approximate_boundary BOOLEAN NOT NULL DEFAULT TRUE,
    boundary_geojson        JSONB NOT NULL,
    category_tolerances     JSONB NOT NULL DEFAULT '{}'::jsonb,
    notes                   TEXT NULL,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW())
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_single_active_intelligence_policy
    ON public.intelligence_policies (is_active)
    WHERE is_active = TRUE;

DROP TRIGGER IF EXISTS trg_intelligence_policies_updated_at ON public.intelligence_policies;
CREATE TRIGGER trg_intelligence_policies_updated_at
    BEFORE UPDATE ON public.intelligence_policies
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- 9) Refine department_can_access_incident so targeted incidents never leak to uninvolved departments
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
              OR i.is_all_department_broadcast = TRUE
              OR (i.primary_department_id IS NULL AND i.status IN ('reported', 'classified', 'awaiting_claim'))
              OR EXISTS (
                  SELECT 1 FROM public.incident_department_states ids
                  WHERE ids.incident_id = i.id AND ids.department_id = dept_id
              )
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

-- 10) RLS, grants, & Realtime registration for new Phase 2 tables
ALTER TABLE public.incident_department_states ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.incident_processing_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.intelligence_policies ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS ids_select_scoped ON public.incident_department_states;
CREATE POLICY ids_select_scoped ON public.incident_department_states
    FOR SELECT TO authenticated
    USING (
        (public.current_user_scope() = 'department'
         AND public.department_can_access_incident(incident_department_states.incident_id, public.current_user_department_id()))
        OR public.current_user_scope() IN ('developer', 'system')
    );

DROP POLICY IF EXISTS ipe_select_authorized ON public.incident_processing_events;
CREATE POLICY ipe_select_authorized ON public.incident_processing_events
    FOR SELECT TO authenticated
    USING (
        public.current_user_scope() IN ('developer', 'system')
        OR (
            public.current_user_scope() = 'department'
            AND incident_id IS NOT NULL
            AND public.department_can_access_incident(incident_id, public.current_user_department_id())
        )
    );

DROP POLICY IF EXISTS intelligence_policies_select_authenticated ON public.intelligence_policies;
CREATE POLICY intelligence_policies_select_authenticated ON public.intelligence_policies
    FOR SELECT TO authenticated
    USING (
        public.current_user_scope() IN ('department', 'developer', 'system')
    );

REVOKE ALL ON public.incident_department_states, public.incident_processing_events, public.intelligence_policies FROM anon;
GRANT SELECT ON public.incident_department_states, public.incident_processing_events, public.intelligence_policies TO authenticated;
GRANT ALL ON public.incident_department_states, public.incident_processing_events, public.intelligence_policies TO service_role;

ALTER TABLE public.incident_department_states REPLICA IDENTITY FULL;
ALTER TABLE public.incident_processing_events REPLICA IDENTITY FULL;

DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY['incident_department_states', 'incident_processing_events']
    LOOP
        IF NOT EXISTS (
            SELECT 1 FROM pg_publication_tables
            WHERE pubname = 'supabase_realtime'
              AND schemaname = 'public'
              AND tablename = tbl
        ) THEN
            EXECUTE format('ALTER PUBLICATION supabase_realtime ADD TABLE public.%I', tbl);
        END IF;
    END LOOP;
END $$;
