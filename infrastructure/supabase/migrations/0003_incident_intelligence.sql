-- ============================================================================
-- PRAVAH Migration 0003: Incident Intelligence
-- Entities: civilian_reports, incidents, incident_report_associations,
--           incident_classifications, incident_claims,
--           supporting_department_assignments
-- ============================================================================

-- Raw civilian submissions (never destructively overwritten on clustering)
CREATE TABLE public.civilian_reports (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reporter_profile_id  UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    client_submission_id UUID NULL UNIQUE,
    raw_title            TEXT,
    raw_description      TEXT NOT NULL,
    reported_hazard_hint public.hazard_type NULL,
    media_urls           JSONB NOT NULL DEFAULT '[]'::jsonb,
    location             GEOGRAPHY(Point, 4326) NOT NULL,
    location_accuracy_m  DOUBLE PRECISION NULL CHECK (location_accuracy_m >= 0),
    address_text         TEXT,
    ward_or_zone         TEXT,
    ingestion_status     public.report_ingestion_status NOT NULL DEFAULT 'received',
    reported_at          TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    created_at           TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_civilian_reports_desc_nonempty CHECK (LENGTH(TRIM(raw_description)) > 0),
    CONSTRAINT chk_civilian_reports_media_array CHECK (jsonb_typeof(media_urls) = 'array')
);

CREATE INDEX idx_civilian_reports_reporter ON public.civilian_reports (reporter_profile_id);
CREATE INDEX idx_civilian_reports_status_time ON public.civilian_reports (ingestion_status, reported_at DESC);
CREATE INDEX idx_civilian_reports_location ON public.civilian_reports USING GIST (location);

CREATE TRIGGER trg_civilian_reports_updated_at
    BEFORE UPDATE ON public.civilian_reports
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- Deduplicated / consolidated real-world hazard incidents
-- ----------------------------------------------------------------------------

CREATE TABLE public.incidents (
    id                        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_code             TEXT NOT NULL UNIQUE,
    primary_department_id     UUID NULL REFERENCES public.departments(id) ON DELETE SET NULL,
    title                     TEXT NOT NULL,
    summary                   TEXT,
    hazard_type               public.hazard_type NOT NULL DEFAULT 'other',
    severity_level            public.severity_level NOT NULL DEFAULT 'moderate',
    status                    public.incident_status NOT NULL DEFAULT 'reported',
    centroid_location         GEOGRAPHY(Point, 4326) NOT NULL,
    affected_radius_m         DOUBLE PRECISION NOT NULL DEFAULT 100.0 CHECK (affected_radius_m > 0),
    affected_area             GEOGRAPHY(Polygon, 4326) NULL,
    report_count              INTEGER NOT NULL DEFAULT 1 CHECK (report_count >= 0),
    estimated_affected_people INTEGER NULL CHECK (estimated_affected_people >= 0),
    first_reported_at         TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    last_reported_at          TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    resolved_at               TIMESTAMPTZ NULL,
    version                   INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
    created_at                TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at                TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_incidents_title_nonempty CHECK (LENGTH(TRIM(title)) > 0),
    CONSTRAINT chk_incidents_time_order CHECK (last_reported_at >= first_reported_at)
);

CREATE INDEX idx_incidents_status_severity ON public.incidents (status, severity_level);
CREATE INDEX idx_incidents_primary_dept ON public.incidents (primary_department_id, status);
CREATE INDEX idx_incidents_hazard_type ON public.incidents (hazard_type);
CREATE INDEX idx_incidents_first_reported ON public.incidents (first_reported_at DESC);
CREATE INDEX idx_incidents_centroid ON public.incidents USING GIST (centroid_location);
CREATE INDEX idx_incidents_affected_area ON public.incidents USING GIST (affected_area);

CREATE TRIGGER trg_incidents_updated_at
    BEFORE UPDATE ON public.incidents
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- Provenance-preserving link between civilian_reports and incidents
-- Retains merged_from_incident_id and is_active history on re-clustering/merge
-- ----------------------------------------------------------------------------

CREATE TABLE public.incident_report_associations (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id             UUID NOT NULL REFERENCES public.incidents(id) ON DELETE CASCADE,
    civilian_report_id      UUID NOT NULL REFERENCES public.civilian_reports(id) ON DELETE CASCADE,
    merged_from_incident_id UUID NULL REFERENCES public.incidents(id) ON DELETE SET NULL,
    link_method             public.report_link_method NOT NULL DEFAULT 'spatial_temporal_rule',
    is_primary_report       BOOLEAN NOT NULL DEFAULT FALSE,
    is_active               BOOLEAN NOT NULL DEFAULT TRUE,
    confidence_score        NUMERIC(5, 4) NULL CHECK (confidence_score >= 0 AND confidence_score <= 1),
    provenance_metadata     JSONB NOT NULL DEFAULT '{}'::jsonb,
    linked_by_profile_id    UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    linked_at               TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    unlinked_at             TIMESTAMPTZ NULL,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_ira_merged_not_self CHECK (
        merged_from_incident_id IS NULL OR merged_from_incident_id <> incident_id
    )
);

-- Guarantees each civilian report has at most one active canonical incident
CREATE UNIQUE INDEX uq_active_report_incident
    ON public.incident_report_associations (civilian_report_id)
    WHERE is_active = TRUE;

CREATE INDEX idx_ira_incident_active ON public.incident_report_associations (incident_id, is_active);
CREATE INDEX idx_ira_merged_from ON public.incident_report_associations (merged_from_incident_id);

CREATE TRIGGER trg_incident_report_associations_updated_at
    BEFORE UPDATE ON public.incident_report_associations
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------

CREATE TABLE public.incident_classifications (
    id                       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id              UUID NULL REFERENCES public.incidents(id) ON DELETE CASCADE,
    civilian_report_id       UUID NULL REFERENCES public.civilian_reports(id) ON DELETE CASCADE,
    hazard_type              public.hazard_type NOT NULL,
    severity_level           public.severity_level NOT NULL,
    modality                 public.classification_modality NOT NULL,
    confidence_score         NUMERIC(5, 4) NOT NULL CHECK (confidence_score >= 0 AND confidence_score <= 1),
    model_name               TEXT NOT NULL,
    model_version            TEXT NOT NULL,
    raw_labels               JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_current               BOOLEAN NOT NULL DEFAULT TRUE,
    classified_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    classified_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    created_at               TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_classification_target_present CHECK (
        incident_id IS NOT NULL OR civilian_report_id IS NOT NULL
    )
);

CREATE INDEX idx_classifications_incident_current
    ON public.incident_classifications (incident_id, is_current, classified_at DESC);
CREATE INDEX idx_classifications_report
    ON public.incident_classifications (civilian_report_id, classified_at DESC);

CREATE TRIGGER trg_incident_classifications_updated_at
    BEFORE UPDATE ON public.incident_classifications
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- Atomic incident lead claim tracking
-- Partial unique index prevents concurrent double-claims across departments
-- ----------------------------------------------------------------------------

CREATE TABLE public.incident_claims (
    id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id           UUID NOT NULL REFERENCES public.incidents(id) ON DELETE CASCADE,
    department_id         UUID NOT NULL REFERENCES public.departments(id) ON DELETE RESTRICT,
    claimed_by_profile_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    claim_status          public.claim_status NOT NULL DEFAULT 'active',
    claim_notes           TEXT,
    claimed_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    released_at           TIMESTAMPTZ NULL,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_incident_claims_release_time CHECK (
        released_at IS NULL OR released_at >= claimed_at
    )
);

CREATE UNIQUE INDEX uq_active_incident_claim
    ON public.incident_claims (incident_id)
    WHERE claim_status = 'active';

CREATE INDEX idx_incident_claims_dept_status ON public.incident_claims (department_id, claim_status);

CREATE TRIGGER trg_incident_claims_updated_at
    BEFORE UPDATE ON public.incident_claims
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------

CREATE TABLE public.supporting_department_assignments (
    id                        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    incident_id               UUID NOT NULL REFERENCES public.incidents(id) ON DELETE CASCADE,
    department_id             UUID NOT NULL REFERENCES public.departments(id) ON DELETE RESTRICT,
    assigned_by_department_id UUID NULL REFERENCES public.departments(id) ON DELETE SET NULL,
    assigned_by_profile_id    UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    support_role              TEXT NOT NULL,
    assignment_status         public.support_assignment_status NOT NULL DEFAULT 'requested',
    notes                     TEXT,
    assigned_at               TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    responded_at              TIMESTAMPTZ NULL,
    completed_at              TIMESTAMPTZ NULL,
    created_at                TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at                TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW())
);

CREATE UNIQUE INDEX uq_active_support_assignment
    ON public.supporting_department_assignments (incident_id, department_id, support_role)
    WHERE assignment_status IN ('requested', 'accepted', 'active');

CREATE INDEX idx_support_assign_dept_status
    ON public.supporting_department_assignments (department_id, assignment_status);

CREATE TRIGGER trg_supporting_dept_assignments_updated_at
    BEFORE UPDATE ON public.supporting_department_assignments
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();
