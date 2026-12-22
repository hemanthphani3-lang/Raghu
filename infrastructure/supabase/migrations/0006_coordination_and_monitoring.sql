-- ============================================================================
-- PRAVAH Migration 0006: Coordination and Monitoring
-- Entities: communication_channels, channel_memberships, messages,
--           notifications, audit_records
-- ============================================================================

CREATE TABLE public.communication_channels (
    id                    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    channel_code          TEXT NOT NULL UNIQUE,
    name                  TEXT NOT NULL,
    channel_type          public.channel_type NOT NULL,
    incident_id           UUID NULL REFERENCES public.incidents(id) ON DELETE CASCADE,
    mission_id            UUID NULL REFERENCES public.rescue_missions(id) ON DELETE CASCADE,
    created_by_profile_id UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    is_archived           BOOLEAN NOT NULL DEFAULT FALSE,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW())
);

CREATE INDEX idx_comm_channels_incident ON public.communication_channels (incident_id);
CREATE INDEX idx_comm_channels_type_archived ON public.communication_channels (channel_type, is_archived);

CREATE TRIGGER trg_communication_channels_updated_at
    BEFORE UPDATE ON public.communication_channels
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------

CREATE TABLE public.channel_memberships (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    channel_id    UUID NOT NULL REFERENCES public.communication_channels(id) ON DELETE CASCADE,
    profile_id    UUID NOT NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    department_id UUID NULL REFERENCES public.departments(id) ON DELETE SET NULL,
    member_role   public.channel_member_role NOT NULL DEFAULT 'member',
    joined_at     TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    last_read_at  TIMESTAMPTZ NULL,
    is_muted      BOOLEAN NOT NULL DEFAULT FALSE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT uq_channel_membership UNIQUE (channel_id, profile_id)
);

CREATE INDEX idx_channel_memberships_profile ON public.channel_memberships (profile_id);
CREATE INDEX idx_channel_memberships_dept ON public.channel_memberships (department_id);

CREATE TRIGGER trg_channel_memberships_updated_at
    BEFORE UPDATE ON public.channel_memberships
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------

CREATE TABLE public.messages (
    id                   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    channel_id           UUID NOT NULL REFERENCES public.communication_channels(id) ON DELETE CASCADE,
    sender_profile_id    UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    sender_department_id UUID NULL REFERENCES public.departments(id) ON DELETE SET NULL,
    reply_to_message_id  UUID NULL REFERENCES public.messages(id) ON DELETE SET NULL,
    message_type         public.message_type NOT NULL DEFAULT 'text',
    body                 TEXT NOT NULL,
    metadata             JSONB NOT NULL DEFAULT '{}'::jsonb,
    sent_at              TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    edited_at            TIMESTAMPTZ NULL,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at           TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_messages_body_nonempty CHECK (LENGTH(TRIM(body)) > 0)
);

CREATE INDEX idx_messages_channel_sent ON public.messages (channel_id, sent_at DESC);
CREATE INDEX idx_messages_sender_dept ON public.messages (sender_department_id);

CREATE TRIGGER trg_messages_updated_at
    BEFORE UPDATE ON public.messages
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------

CREATE TABLE public.notifications (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    recipient_profile_id    UUID NULL REFERENCES public.profiles(id) ON DELETE CASCADE,
    recipient_department_id UUID NULL REFERENCES public.departments(id) ON DELETE CASCADE,
    notification_type       TEXT NOT NULL,
    severity                public.notification_severity NOT NULL DEFAULT 'info',
    title                   TEXT NOT NULL,
    body                    TEXT NOT NULL,
    entity_type             TEXT NULL,
    entity_id               UUID NULL,
    delivery_channel        public.delivery_channel NOT NULL DEFAULT 'in_app',
    is_read                 BOOLEAN NOT NULL DEFAULT FALSE,
    read_at                 TIMESTAMPTZ NULL,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    CONSTRAINT chk_notifications_target_present CHECK (
        recipient_profile_id IS NOT NULL OR recipient_department_id IS NOT NULL
    )
);

CREATE INDEX idx_notifications_profile_unread
    ON public.notifications (recipient_profile_id, is_read, created_at DESC);
CREATE INDEX idx_notifications_dept_unread
    ON public.notifications (recipient_department_id, is_read, created_at DESC);

CREATE TRIGGER trg_notifications_updated_at
    BEFORE UPDATE ON public.notifications
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- ----------------------------------------------------------------------------
-- Append-only audit trail
-- ----------------------------------------------------------------------------

CREATE TABLE public.audit_records (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_profile_id    UUID NULL REFERENCES public.profiles(id) ON DELETE SET NULL,
    actor_department_id UUID NULL REFERENCES public.departments(id) ON DELETE SET NULL,
    actor_role_code     TEXT NULL,
    action              TEXT NOT NULL,
    entity_type         TEXT NOT NULL,
    entity_id           UUID NULL,
    request_id          TEXT NULL,
    correlation_id      UUID NULL,
    before_state        JSONB NULL,
    after_state         JSONB NULL,
    metadata            JSONB NOT NULL DEFAULT '{}'::jsonb,
    occurred_at         TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW()),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT TIMEZONE('UTC', NOW())
);

CREATE INDEX idx_audit_records_entity ON public.audit_records (entity_type, entity_id, occurred_at DESC);
CREATE INDEX idx_audit_records_actor ON public.audit_records (actor_profile_id, occurred_at DESC);
CREATE INDEX idx_audit_records_dept ON public.audit_records (actor_department_id, occurred_at DESC);
CREATE INDEX idx_audit_records_occurred ON public.audit_records (occurred_at DESC);
