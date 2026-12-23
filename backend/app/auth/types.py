"""Authenticated principal, guest reporting context, and server-authoritative RBAC capabilities."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

from app.schemas.common import DepartmentCategory, RoleScope, TeamStatus

# Server-authoritative capability mapping by role code (never derived from client claims)
ROLE_CAPABILITIES: dict[str, tuple[str, ...]] = {
    "civilian": (
        "profile:read_own",
        "profile:update_own",
        "report:submit",
        "report:read_own",
        "location:submit_report",
        "storage:upload_own",
        "storage:read_own",
    ),
    "department_officer": (
        "profile:read_own",
        "profile:update_own",
        "department:read",
        "incident:read_department",
        "incident:claim",
        "incident:verify",
        "incident:manage_support",
        "incident:merge_split",
        "incident:correct_location",
        "urgency:assess",
        "resource:read_department",
        "resource:manage_department",
        "department:manage_teams",
        "resource_request:manage_department",
        "allocation:generate",
        "allocation:review",
        "mission:dispatch_department",
        "map:view_departmental",
        "map:view_incidents",
        "map:view_clusters",
        "map:view_resources",
        "map:view_rescue_teams",
        "map:view_routes",
        "routing:evaluate",
        "channel:participate",
        "storage:upload_own",
        "storage:read_department",
    ),
    "department_dispatcher": (
        "profile:read_own",
        "profile:update_own",
        "department:read",
        "incident:read_department",
        "incident:claim",
        "incident:verify",
        "incident:manage_support",
        "incident:merge_split",
        "incident:correct_location",
        "urgency:assess",
        "resource:read_department",
        "resource:manage_department",
        "department:manage_teams",
        "resource_request:manage_department",
        "allocation:generate",
        "allocation:review",
        "mission:dispatch_department",
        "map:view_departmental",
        "map:view_incidents",
        "map:view_clusters",
        "map:view_resources",
        "map:view_rescue_teams",
        "map:view_routes",
        "routing:evaluate",
        "channel:participate",
        "storage:upload_own",
        "storage:read_department",
    ),
    "department_operator": (
        "profile:read_own",
        "profile:update_own",
        "department:read",
        "incident:read_department",
        "incident:claim",
        "incident:verify",
        "incident:manage_support",
        "incident:merge_split",
        "incident:correct_location",
        "urgency:assess",
        "resource:read_department",
        "resource:manage_department",
        "resource_request:manage_department",
        "allocation:generate",
        "allocation:review",
        "mission:dispatch_department",
        "map:view_departmental",
        "map:view_incidents",
        "map:view_clusters",
        "map:view_resources",
        "map:view_rescue_teams",
        "map:view_routes",
        "routing:evaluate",
        "channel:participate",
        "storage:upload_own",
        "storage:read_department",
    ),
    "department_admin": (
        "profile:read_own",
        "profile:update_own",
        "department:read",
        "department:manage_employees",
        "department:manage_teams",
        "incident:read_department",
        "incident:claim",
        "incident:verify",
        "incident:manage_support",
        "incident:merge_split",
        "incident:correct_location",
        "urgency:assess",
        "resource:read_department",
        "resource:manage_department",
        "resource_request:manage_department",
        "allocation:generate",
        "allocation:review",
        "allocation:approve_department",
        "mission:dispatch_department",
        "map:view_departmental",
        "map:view_incidents",
        "map:view_clusters",
        "map:view_resources",
        "map:view_rescue_teams",
        "map:view_routes",
        "routing:evaluate",
        "channel:participate",
        "audit:read_department",
        "storage:upload_own",
        "storage:read_department",
    ),
    "rescue_personnel": (
        "profile:read_own",
        "profile:update_own",
        "rescue_team:read_own",
        "mission:read_assigned",
        "mission:update_assigned",
        "map:view_rescue",
        "map:view_assigned_mission",
        "map:view_routes",
        "map:view_supporting_teams",
        "location:stream_own",
        "channel:participate_assigned",
        "storage:upload_own",
    ),
    "developer_analyst": (
        "health:read",
        "admin:manage_departments",
        "department:read",
        "incident:read_analytical",
        "allocation:read_analytical",
        "simulation:run",
        "analytics:read_geospatial_aggregates",
        "routing:evaluate",
        "audit:read_analytical",
    ),
    "developer_monitor": (
        "health:read",
        "admin:manage_departments",
        "department:read",
        "incident:read_analytical",
        "allocation:read_analytical",
        "simulation:run",
        "analytics:read_geospatial_aggregates",
        "routing:evaluate",
        "audit:read_analytical",
    ),
    "system_admin": (
        "health:read",
        "profile:read_own",
        "profile:update_own",
        "admin:manage_roles",
        "admin:manage_departments",
        "department:read",
        "department:manage_employees",
        "department:manage_teams",
        "incident:read_all",
        "incident:verify",
        "incident:manage_support",
        "incident:merge_split",
        "incident:correct_location",
        "urgency:assess",
        "resource:read_all",
        "resource:manage_all",
        "allocation:generate",
        "allocation:review",
        "allocation:approve_all",
        "simulation:run",
        "analytics:read_geospatial_aggregates",
        "routing:evaluate",
        "audit:read_all",
        "storage:read_all",
        "storage:upload_own",
    ),
}


@dataclass(frozen=True)
class AssignedRescueTeam:
    id: UUID
    team_code: str
    name: str
    status: TeamStatus


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    """Authoritative identity resolved from validated Supabase JWT + PostgreSQL profile."""

    profile_id: UUID
    full_name: str
    role_id: UUID
    role_code: str
    role_name: str
    scope: RoleScope
    is_active: bool
    email: str | None = None
    phone: str | None = None
    avatar_url: str | None = None
    preferred_language: str = "en"
    department_id: UUID | None = None
    department_code: str | None = None
    department_name: str | None = None
    department_short_name: str | None = None
    department_category: DepartmentCategory | None = None
    department_is_active: bool = True
    assigned_rescue_team: AssignedRescueTeam | None = None
    permissions: tuple[str, ...] = field(default_factory=tuple)
    token_issued_at: datetime | None = None
    token_expires_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


@dataclass(frozen=True)
class GuestPrincipal:
    """Restricted guest reporting context; barred from all protected departmental endpoints."""

    guest_session_id: UUID
    expires_at: datetime
    capabilities: tuple[str, ...] = ("report:submit_restricted",)
