-- ============================================================================
-- PRAVAH Migration 0023: Developer Role Department Management RLS Alignment
-- Aligns public.departments RLS with backend capabilities so authenticated
-- developers (developer_analyst, developer_monitor) as well as system_admin
-- can create, update, activate/deactivate departments cleanly.
-- ============================================================================

DROP POLICY IF EXISTS departments_manage_system_admin ON public.departments;
CREATE POLICY departments_manage_system_admin ON public.departments
    FOR ALL
    TO authenticated
    USING (public.current_user_role_code() IN ('system_admin', 'developer_analyst', 'developer_monitor'))
    WITH CHECK (public.current_user_role_code() IN ('system_admin', 'developer_analyst', 'developer_monitor'));
