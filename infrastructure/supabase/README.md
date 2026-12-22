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

The script creates `public._pravah_schema_migrations` and applies `0001` through `0007` transactionally in order, skipping any already-applied files.

## Migration Order

1. `0001_extensions_and_types.sql` — Extensions (`pgcrypto`, `postgis`), `set_updated_at()` trigger function, and shared domain enums.
2. `0002_identity_and_organization.sql` — `roles`, `departments`, `profiles`, `rescue_teams`, `rescue_personnel`.
3. `0003_incident_intelligence.sql` — `civilian_reports`, `incidents`, `incident_report_associations`, `incident_classifications`, `incident_claims`, `supporting_department_assignments`.
4. `0004_resource_management.sql` — `resources`, `resource_capabilities`, `incident_resource_requirements`, `resource_availability_records`, `resource_requests`, `external_resource_requests`.
5. `0005_optimization_and_deployment.sql` — `urgency_configurations`, `urgency_assessment_records`, `allocation_plans`, `allocation_assignments`, `rescue_missions`, `mission_updates`, `location_updates`, plus deferred FK from `resource_availability_records` to `allocation_plans`.
6. `0006_coordination_and_monitoring.sql` — `communication_channels`, `channel_memberships`, `messages`, `notifications`, `audit_records`.
7. `0007_seed_reference_data.sql` — Reference roles, the 8 Visakhapatnam departments, and baseline draft urgency configuration schema placeholder.
