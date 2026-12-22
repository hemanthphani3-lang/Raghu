# Parallel Development Workflow (Two-Developer Setup)

PRAVAH is structured as a modular monorepo so two developers can work concurrently with minimal merge conflicts.

## Recommended Ownership Split

| Track | Primary Directories | Focus Areas |
| :--- | :--- | :--- |
| **Developer 1 (Backend, Intelligence & Infrastructure)** | `backend/`, `infrastructure/supabase/`, `docs/database-schema.md`, `docs/api-contracts.md` | FastAPI services, Supabase PostgreSQL/PostGIS schema, auth verification, future clustering/MCDA/CP-SAT pipelines |
| **Developer 2 (Frontends & Shared Contracts)** | `frontend/civilian-app/`, `frontend/rescue-app/`, `frontend/departmental-portal/`, `frontend/developer-portal/`, `frontend/shared/` | Flutter mobile apps, shared departmental web portal, developer monitoring portal, consuming `frontend/shared/` API contracts |

## Branching Convention

- `main`: Protected integration branch; always passes `pytest` and schema checks.
- `feat/backend-<topic>`: Backend services, endpoints, migrations.
- `feat/frontend-<app>-<topic>`: Frontend application work.
- `chore/docs-<topic>` or `chore/contracts-<topic>`: Shared schemas and documentation updates.

## Contract-First Rule

1. Changes to API payloads or enums start in `backend/app/schemas/` and `docs/api-contracts.md`.
2. Update matching contract mirrors under `frontend/shared/contracts/` in the same PR.
3. Never commit `.env` files, Supabase service role keys, or database passwords. Only `.env.example` belongs in Git.
