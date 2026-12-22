"""Authentication and RBAC scaffolding for PRAVAH."""

from app.auth.dependencies import get_optional_principal, require_authenticated_principal
from app.auth.types import AuthenticatedPrincipal

__all__ = [
    "AuthenticatedPrincipal",
    "get_optional_principal",
    "require_authenticated_principal",
]
