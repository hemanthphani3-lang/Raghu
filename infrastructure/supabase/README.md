# PRAVAH Supabase Infrastructure (`infrastructure/supabase`)

This directory houses PostgreSQL + PostGIS SQL migrations, an idempotent Python migration runner, and Supabase local configuration templates for PRAVAH.

## Security Notice

- Real credentials belong **only** in gitignored `backend/.env` (never commit secrets into Git).
- `config.toml` remains a safe non-secret local template.

## Applying Migrations Once `DATABASE_URL` Is Configured

Since neither `supabase` CLI nor `psql` is required when using the backend virtual environment, run the included `psycopg` migration runner from `backend/`:

```powershell
cd backend
.\.venv\Scripts\python.exe ..\infrastructure\supabase\apply_migrations.py
```

The script creates `public._pravah_schema_migrations` and applies `0001` through `0014` transactionally in order, skipping any already-applied files.

## Migration Order

1. `0001_extensions_and_types.sql` — Extensions (`pgcrypto`, `postgis`), `set_updated_at()` trigger function, and shared domain enums.
2. `0002_identity_and_organization.sql` — `roles`, `departments`, `profiles`, `rescue_teams`, `rescue_personnel`.
3. `0003_incident_intelligence.sql` — `civilian_reports`, `incidents`, `incident_report_associations`, `incident_classifications`, `incident_claims`, `supporting_department_assignments`.
4. `0004_resource_management.sql` — `resources`, `resource_capabilities`, `incident_resource_requirements`, `resource_availability_records`, `resource_requests`, `external_resource_requests`.
5. `0005_optimization_and_deployment.sql` — `urgency_configurations`, `urgency_assessment_records`, `allocation_plans`, `allocation_assignments`, `rescue_missions`, `mission_updates`, `location_updates`, plus deferred FK from `resource_availability_records` to `allocation_plans`.
6. `0006_coordination_and_monitoring.sql` — `communication_channels`, `channel_memberships`, `messages`, `notifications`, `audit_records`.
7. `0007_seed_reference_data.sql` — Reference roles, the 5 finalized active Visakhapatnam departments, and baseline draft urgency configuration schema placeholder.
8. `0008_amendment_schema_and_enums.sql` — Incremental enum & column additions for One-Tap SOS, optional photo/text, location timestamp/correction, multimodal LLM classification fields, and `alert_scope`.
9. `0009_amendment_departments_and_deactivation.sql` — Idempotent upsert of the 5 finalized departments and non-destructive deactivation (`is_active = FALSE`) of excluded departments.
10. `0010_supabase_auth_profiles_and_rls.sql` — Additional Subphase 1.2 roles (`department_officer`, `department_dispatcher`, `developer_analyst`), Supabase `auth.users` signup sync trigger (`civilian` default), self-escalation guard trigger, `SECURITY DEFINER` helpers, and RLS across all 29 domain tables.
11. `0011_storage_and_realtime_setup.sql` — Private Supabase Storage buckets (`pravah-incident-media`, `pravah-incident-documents`), `storage.objects` policies, and `supabase_realtime` publication registration (12 tables).
12. `0012_seed_simulated_operational_data.sql` — Adds `is_simulated` flags and idempotently seeds 5 simulated rescue teams, 8 simulated resources, 8 capability tags, 2 simulated Visakhapatnam incidents, and 4 demand requirements.
13. `0013_fix_rls_recursion_and_realtime.sql` — Non-recursive `SECURITY DEFINER` RLS helpers, explicit least-privilege table grants (`authenticated` + `service_role`; `anon` revoked), and `REPLICA IDENTITY FULL` on `supabase_realtime` tables.
14. `0014_fix_profile_guard_trigger.sql` — Switches `guard_profile_privileged_fields()` to `SECURITY INVOKER` so direct Supabase REST updates by authenticated users cannot modify `role_id`, `department_id`, or `is_active`.
