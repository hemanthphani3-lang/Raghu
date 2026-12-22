"""Authentication dependency stubs for Subphase 1.1.

Full Supabase JWT verification and profile/department RBAC resolution will be
implemented in Subphase 1.2 once Supabase connectivity is configured.
"""

from __future__ import annotations

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth.types import AuthenticatedPrincipal
from app.core.exceptions import ServiceUnavailableError, UnauthorizedError

_bearer_scheme = HTTPBearer(auto_error=False)


def get_optional_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> AuthenticatedPrincipal | None:
    """Return None in Subphase 1.1 unless JWT validation is wired in Subphase 1.2."""
    if credentials is None:
        return None
    raise ServiceUnavailableError(
        "Bearer token verification is not enabled in Subphase 1.1 (pending Subphase 1.2 Supabase auth integration)."
    )


def require_authenticated_principal(
    principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
) -> AuthenticatedPrincipal:
    """Dependency interface for protected endpoints in Subphase 1.2+."""
    if principal is None:
        raise UnauthorizedError("Bearer authentication token is required.")
    return principal
