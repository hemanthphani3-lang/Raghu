-- ============================================================================
-- PRAVAH Migration 0011: Subphase 1.2 — Private Storage Buckets & Realtime
-- Configures protected Supabase Storage buckets/policies and supabase_realtime
-- publication tables safely.
-- ============================================================================

-- 1) Private Storage Buckets & Policies (when storage schema exists)
DO $$
BEGIN
    IF to_regclass('storage.buckets') IS NOT NULL THEN
        INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
        VALUES
            (
                'pravah-incident-media',
                'pravah-incident-media',
                FALSE,
                10485760,
                ARRAY['image/jpeg', 'image/png', 'image/webp']
            ),
            (
                'pravah-incident-documents',
                'pravah-incident-documents',
                FALSE,
                10485760,
                ARRAY['application/pdf', 'text/plain', 'application/json']
            )
        ON CONFLICT (id) DO UPDATE SET
            public = FALSE,
            file_size_limit = EXCLUDED.file_size_limit,
            allowed_mime_types = EXCLUDED.allowed_mime_types;
    END IF;
END $$;

DO $$
BEGIN
    IF to_regclass('storage.objects') IS NOT NULL THEN
        -- Users may upload into their own folder (<uid>/...) inside private buckets
        DROP POLICY IF EXISTS pravah_storage_upload_own_prefix ON storage.objects;
        CREATE POLICY pravah_storage_upload_own_prefix ON storage.objects
            FOR INSERT TO authenticated
            WITH CHECK (
                bucket_id IN ('pravah-incident-media', 'pravah-incident-documents')
                AND (storage.foldername(name))[1] = auth.uid()::text
            );

        -- Owners, authorized department personnel, and system admins may read protected files
        -- (analysts and unrelated civilians cannot access raw private objects)
        DROP POLICY IF EXISTS pravah_storage_read_authorized ON storage.objects;
        CREATE POLICY pravah_storage_read_authorized ON storage.objects
            FOR SELECT TO authenticated
            USING (
                bucket_id IN ('pravah-incident-media', 'pravah-incident-documents')
                AND (
                    (storage.foldername(name))[1] = auth.uid()::text
                    OR public.current_user_scope() = 'department'
                    OR public.current_user_role_code() = 'system_admin'
                )
            );

        DROP POLICY IF EXISTS pravah_storage_delete_own_or_admin ON storage.objects;
        CREATE POLICY pravah_storage_delete_own_or_admin ON storage.objects
            FOR DELETE TO authenticated
            USING (
                bucket_id IN ('pravah-incident-media', 'pravah-incident-documents')
                AND (
                    (storage.foldername(name))[1] = auth.uid()::text
                    OR public.current_user_role_code() = 'system_admin'
                )
            );
    END IF;
END $$;

-- 2) Supabase Realtime Publication Registration (idempotent)
DO $$
DECLARE
    target_table TEXT;
    realtime_tables TEXT[] := ARRAY[
        'incidents',
        'incident_claims',
        'supporting_department_assignments',
        'notifications',
        'messages',
        'resources',
        'resource_availability_records',
        'resource_requests',
        'rescue_missions',
        'mission_updates',
        'location_updates',
        'allocation_plans'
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
