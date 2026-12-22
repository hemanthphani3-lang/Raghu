-- ============================================================================
-- PRAVAH Migration 0014: Subphase 1.2 — Fix Profile Guard Trigger Security Mode
-- Switches guard_profile_privileged_fields() from SECURITY DEFINER to
-- SECURITY INVOKER so CURRENT_USER reflects the caller role ('authenticated' vs
-- 'service_role'/'postgres') and blocks client-side role/department escalation.
-- ============================================================================

CREATE OR REPLACE FUNCTION public.guard_profile_privileged_fields()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public, pg_temp
AS $$
BEGIN
    IF CURRENT_USER IN ('postgres', 'supabase_admin', 'service_role')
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
