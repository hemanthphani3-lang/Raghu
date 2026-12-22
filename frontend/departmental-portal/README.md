# PRAVAH Unified Departmental Web Portal (`frontend/departmental-portal`)

**Stack:** React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui, React Router, TanStack Query, Axios, Supabase JS SDK, Lucide React  
**Subphase 1.3 Status:** Foundation implemented & integrated with FastAPI (`/health`, `/api/v1/auth/me`, `/api/v1/departments`) and Supabase Auth + Realtime notifications.

## Five Back-End Authorized Workspaces (One Reusable Codebase)

1. `police` — Police Department (`/workspace/police/*`)
2. `fire_rescue` — Fire and Emergency Services (`/workspace/fire_rescue/*`)
3. `medical_health` — Medical and Health Services (`/workspace/medical_health/*`)
4. `transport` — Transport Department (`/workspace/transport/*`)
5. `power_epdcl` — APEPDCL (`/workspace/power_epdcl/*`)

Users cannot switch workspaces manually via browser URL tampering (`403 Workspace Authorization Rejected`); workspace membership derives solely from `GET /api/v1/auth/me` and Supabase PostgreSQL RLS.

## Setup & Commands

```powershell
cd frontend/departmental-portal
Copy-Item .env.example .env
# Populate VITE_API_BASE_URL=http://127.0.0.1:8000, VITE_SUPABASE_URL, and VITE_SUPABASE_PUBLISHABLE_KEY
npm install
npm run dev      # http://localhost:5173
npm run build    # TypeScript + Vite production bundle
npm test         # Vitest + React Testing Library
```
