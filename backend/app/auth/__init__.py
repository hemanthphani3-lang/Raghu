"""Authentication, JWT verification, guest session, and RBAC dependencies for PRAVAH."""

from app.auth.dependencies import (
    get_guest_or_authenticated_reporter,
    get_optional_principal,
    load_principal_from_db,
    require_authenticated_principal,
    require_capability,
    require_department_member,
    require_roles,
    require_scopes,
)
from app.auth.guest import issue_guest_token, verify_guest_token
from app.auth.jwt import VerifiedJwtClaims, verify_supabase_jwt
from app.auth.types import (
    ROLE_CAPABILITIES,
    AssignedRescueTeam,
    AuthenticatedPrincipal,
    GuestPrincipal,
)

__all__ = [
    "AssignedRescueTeam",
    "AuthenticatedPrincipal",
    "GuestPrincipal",
    "ROLE_CAPABILITIES",
    "VerifiedJwtClaims",
    "get_guest_or_authenticated_reporter",
    "get_optional_principal",
    "issue_guest_token",
    "load_principal_from_db",
    "require_authenticated_principal",
    "require_capability",
    "require_department_member",
    "require_roles",
    "require_scopes",
    "verify_guest_token",
    "verify_supabase_jwt",
]
