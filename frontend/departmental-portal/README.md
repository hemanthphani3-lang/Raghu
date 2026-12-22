# PRAVAH Unified Departmental Web Portal (`frontend/departmental-portal`)

**Target Stack:** Web (React / TypeScript or Next.js — reusable single codebase)  
**Subphase 1.1 Status:** Architecture placeholder only (full UI deferred to subsequent phases).

## Single-Codebase Multi-Department Design

All **eight** Visakhapatnam emergency response departments share this single reusable frontend codebase, dynamically scoped at runtime by the authenticated operator's `department_id` and `role`:

1. `police` — Visakhapatnam City Police
2. `fire_rescue` — AP State Disaster Response & Fire Services
3. `medical_health` — District Medical & Health / 108 EMS
4. `municipal_gvmc` — Greater Visakhapatnam Municipal Corporation (GVMC)
5. `ndr_sdrf` — NDRF / SDRF Disaster Response Force
6. `power_epdcl` — APEPDCL Power & Electrical Utility Response
7. `revenue_civil` — District Collectorate / Revenue & Civil Supplies
8. `coastal_industrial` — Coastal Security, Port & Industrial Hazmat Response

## Department-Specific Authentication & Access

- Operators sign in via Supabase Auth and receive claims/profile bindings (`department_id`, `role_code`).
- Navigation, incident claim queues, resource inventories, allocation approvals, and war-room channels filter strictly by department authorization and RLS policies.
- Environment variables (to be populated in later phases via local `.env.local`, never committed):
  - `NEXT_PUBLIC_API_BASE_URL` / `VITE_API_BASE_URL`
  - `NEXT_PUBLIC_SUPABASE_URL` / `VITE_SUPABASE_URL`
  - `NEXT_PUBLIC_SUPABASE_ANON_KEY` / `VITE_SUPABASE_ANON_KEY`
