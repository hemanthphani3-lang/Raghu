# PRAVAH Developer Monitoring Web Portal (`frontend/developer-portal`)

**Stack:** React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui, React Router, TanStack Query, Axios, Supabase JS SDK, Lucide React  
**Subphase 1.3 Status:** Read-only observability portal integrated with FastAPI (`/health`, authorized `/api/v1/health/database`, `/api/v1/departments`, `/api/v1/auth/me`) and Supabase Auth.

## Access & Security Model

- Strictly restricted to `developer_analyst`, `developer_monitor`, and `system_admin` profiles.
- Civilians, rescue personnel, and departmental officers are rejected cleanly (`403 Developer Portal Access Denied`) and blocked from probing `/api/v1/health/database`.
- Read-only analytical posture: no operational deployment controls, no private incident media, and no citizen PII.

## Setup & Commands

```powershell
cd frontend/developer-portal
Copy-Item .env.example .env
# Populate VITE_API_BASE_URL=http://127.0.0.1:8000, VITE_SUPABASE_URL, and VITE_SUPABASE_PUBLISHABLE_KEY
npm install
npm run dev      # http://localhost:5174
npm run build    # TypeScript + Vite production bundle
npm test         # Vitest + React Testing Library
```
