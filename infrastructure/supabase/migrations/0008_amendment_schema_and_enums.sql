-- ============================================================================
-- PRAVAH Migration 0008: Subphase 1.1 Amendment — Enums & Report/Classification/Alert Fields
-- Safe for both fresh databases and instances with 0001-0007 already applied.
-- ============================================================================

-- 1) Ensure 'transport' exists in department_category enum
ALTER TYPE public.department_category ADD VALUE IF NOT EXISTS 'transport';

-- 2) Create classification_review_status and alert_scope enums idempotently
DO $$
BEGIN
    CREATE TYPE public.classification_review_status AS ENUM (
        'auto_accepted',
        'uncertain_needs_review',
        'human_verified',
        'human_overridden'
    );
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

DO $$
BEGIN
    CREATE TYPE public.alert_scope AS ENUM (
        'targeted',
        'broadcast',
        'claim_notification',
        'resource_request',
        'system'
    );
EXCEPTION
    WHEN duplicate_object THEN NULL;
END $$;

-- 3) Civilian reports: support optional text, optional static photo, GPS timestamp, and One-Tap SOS
ALTER TABLE public.civilian_reports
    ALTER COLUMN raw_description DROP NOT NULL;

ALTER TABLE public.civilian_reports
    DROP CONSTRAINT IF EXISTS chk_civilian_reports_desc_nonempty;

ALTER TABLE public.civilian_reports
    ADD COLUMN IF NOT EXISTS photo_url TEXT NULL,
    ADD COLUMN IF NOT EXISTS location_captured_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS is_sos BOOLEAN NOT NULL DEFAULT FALSE;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'chk_civilian_reports_payload_present'
    ) THEN
        ALTER TABLE public.civilian_reports
            ADD CONSTRAINT chk_civilian_reports_payload_present CHECK (
                is_sos = TRUE
                OR (raw_description IS NOT NULL AND LENGTH(TRIM(raw_description)) > 0)
                OR (photo_url IS NOT NULL AND LENGTH(TRIM(photo_url)) > 0)
                OR jsonb_array_length(media_urls) > 0
                OR reported_hazard_hint IS NOT NULL
            );
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_civilian_reports_sos
    ON public.civilian_reports (is_sos, reported_at DESC);

-- 4) Incidents: preserve initial location and support authorized coordinate correction
ALTER TABLE public.incidents
    ADD COLUMN IF NOT EXISTS initial_location GEOGRAPHY(Point, 4326) NULL,
    ADD COLUMN IF NOT EXISTS location_corrected_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS location_corrected_at TIMESTAMPTZ NULL,
    ADD COLUMN IF NOT EXISTS location_correction_reason TEXT NULL;

UPDATE public.incidents
SET initial_location = centroid_location
WHERE initial_location IS NULL;

-- 5) Incident classifications: structured multimodal LLM fields (no LLM logic in 1.1)
ALTER TABLE public.incident_classifications
    ADD COLUMN IF NOT EXISTS primary_category public.hazard_type NULL,
    ADD COLUMN IF NOT EXISTS secondary_categories JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS supporting_evidence JSONB NOT NULL DEFAULT '{}'::jsonb,
    ADD COLUMN IF NOT EXISTS recommended_departments JSONB NOT NULL DEFAULT '[]'::jsonb,
    ADD COLUMN IF NOT EXISTS review_status public.classification_review_status NOT NULL DEFAULT 'auto_accepted',
    ADD COLUMN IF NOT EXISTS requires_human_review BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS uncertainty_reason TEXT NULL;

UPDATE public.incident_classifications
SET primary_category = hazard_type
WHERE primary_category IS NULL;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'chk_ic_secondary_categories_array'
    ) THEN
        ALTER TABLE public.incident_classifications
            ADD CONSTRAINT chk_ic_secondary_categories_array CHECK (jsonb_typeof(secondary_categories) = 'array'),
            ADD CONSTRAINT chk_ic_recommended_departments_array CHECK (jsonb_typeof(recommended_departments) = 'array');
    END IF;
END $$;

-- 6) Notifications: explicit targeted vs broadcast vs claim alert scope
ALTER TABLE public.notifications
    ADD COLUMN IF NOT EXISTS alert_scope public.alert_scope NOT NULL DEFAULT 'targeted';

CREATE INDEX IF NOT EXISTS idx_notifications_scope_created
    ON public.notifications (alert_scope, created_at DESC);
