"""Authenticated principal and RBAC context types."""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from app.schemas.common import RoleScope


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    """Represents the resolved identity context for an incoming request."""

    profile_id: UUID
    role_code: str
    scope: RoleScope
    department_id: UUID | None = None
    department_code: str | None = None
    permissions: tuple[str, ...] = field(default_factory=tuple)
