-- ============================================================================
-- PRAVAH Migration 0001: Extensions, Trigger Functions, and Domain Enumerations
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS postgis;

-- Automatically keep updated_at synchronized in UTC
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = TIMEZONE('UTC', NOW());
    RETURN NEW;
END;
$$;

-- ----------------------------------------------------------------------------
-- Domain Enumerations (aligned with backend/app/schemas/common.py)
-- ----------------------------------------------------------------------------

CREATE TYPE public.role_scope AS ENUM (
    'civilian',
    'rescue',
    'department',
    'developer',
    'system'
);

CREATE TYPE public.department_category AS ENUM (
    'law_enforcement',
    'fire_rescue',
    'medical_health',
    'transport',
    'power_utility',
    'municipal',
    'disaster_force',
    'civil_administration',
    'coastal_industrial'
);

CREATE TYPE public.team_status AS ENUM (
    'standby',
    'mobilizing',
    'deployed',
    'returning',
    'off_duty',
    'unavailable'
);

CREATE TYPE public.duty_status AS ENUM (
    'available',
    'on_mission',
    'standby',
    'off_duty',
    'unavailable'
);

CREATE TYPE public.report_ingestion_status AS ENUM (
    'received',
    'queued_for_classification',
    'clustered',
    'rejected',
    'archived'
);

CREATE TYPE public.hazard_type AS ENUM (
    'flood',
    'cyclone',
    'fire',
    'chemical_hazmat',
    'structural_collapse',
    'medical_emergency',
    'power_outage',
    'landslide',
    'marine_coastal',
    'traffic_accident',
    'other'
);

CREATE TYPE public.severity_level AS ENUM (
    'low',
    'moderate',
    'high',
    'critical',
    'extreme'
);

CREATE TYPE public.incident_status AS ENUM (
    'reported',
    'classified',
    'awaiting_claim',
    'claimed',
    'dispatching',
    'active',
    'resolved',
    'closed',
    'duplicate_merged'
);

CREATE TYPE public.report_link_method AS ENUM (
    'manual',
    'st_dbscan',
    'spatial_temporal_rule',
    'incident_merge'
);

CREATE TYPE public.classification_modality AS ENUM (
    'text',
    'image',
    'multimodal',
    'human_override'
);

CREATE TYPE public.claim_status AS ENUM (
    'active',
    'released',
    'transferred',
    'completed'
);

CREATE TYPE public.support_assignment_status AS ENUM (
    'requested',
    'accepted',
    'active',
    'declined',
    'completed'
);

CREATE TYPE public.resource_status AS ENUM (
    'available',
    'reserved',
    'deployed',
    'maintenance',
    'offline',
    'decommissioned'
);

CREATE TYPE public.availability_state AS ENUM (
    'available',
    'soft_reserved',
    'committed_reserved',
    'deployed',
    'maintenance',
    'unavailable'
);

CREATE TYPE public.requirement_status AS ENUM (
    'open',
    'partially_fulfilled',
    'fulfilled',
    'cancelled'
);

CREATE TYPE public.priority_level AS ENUM (
    'low',
    'normal',
    'high',
    'critical'
);

CREATE TYPE public.resource_request_status AS ENUM (
    'pending',
    'approved',
    'partially_approved',
    'rejected',
    'fulfilled',
    'cancelled'
);

CREATE TYPE public.external_agency_type AS ENUM (
    'state_agency',
    'central_force',
    'port_authority',
    'private_contractor',
    'ngo',
    'neighboring_district'
);

CREATE TYPE public.external_request_status AS ENUM (
    'draft',
    'submitted',
    'acknowledged',
    'approved',
    'en_route',
    'fulfilled',
    'rejected',
    'cancelled'
);

CREATE TYPE public.allocation_scope_type AS ENUM (
    'citywide',
    'incident_scoped',
    'department_scoped'
);

CREATE TYPE public.allocation_plan_status AS ENUM (
    'draft',
    'proposed',
    'approved',
    'executing',
    'superseded',
    'rejected',
    'completed'
);

CREATE TYPE public.assignment_change_type AS ENUM (
    'unchanged',
    'added',
    'modified',
    'reassigned',
    'removed'
);

CREATE TYPE public.assignment_status AS ENUM (
    'planned',
    'reserved',
    'dispatched',
    'completed',
    'cancelled'
);

CREATE TYPE public.mission_status AS ENUM (
    'assigned',
    'acknowledged',
    'en_route',
    'on_scene',
    'in_progress',
    'completed',
    'aborted',
    'failed'
);

CREATE TYPE public.channel_type AS ENUM (
    'incident_war_room',
    'interdepartmental',
    'department_internal',
    'mission_tactical',
    'broadcast'
);

CREATE TYPE public.channel_member_role AS ENUM (
    'owner',
    'moderator',
    'member',
    'observer'
);

CREATE TYPE public.message_type AS ENUM (
    'text',
    'system_event',
    'resource_alert',
    'location_pin',
    'attachment'
);

CREATE TYPE public.notification_severity AS ENUM (
    'info',
    'warning',
    'high',
    'critical'
);

CREATE TYPE public.delivery_channel AS ENUM (
    'in_app',
    'push',
    'sms',
    'email',
    'realtime'
);
