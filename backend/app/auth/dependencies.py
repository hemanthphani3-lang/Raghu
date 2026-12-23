"""Authentication and least-privilege RBAC FastAPI dependencies."""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.guest import verify_guest_token
from app.auth.jwt import verify_supabase_jwt
from app.auth.types import (
    ROLE_CAPABILITIES,
    AssignedRescueTeam,
    AuthenticatedPrincipal,
    GuestPrincipal,
)
from app.core.config import Settings, get_settings
from app.core.exceptions import ForbiddenError, ServiceUnavailableError, UnauthorizedError
from app.db.session import get_session_factory
from app.models.identity import Department, Profile, RescuePersonnel, RescueTeam, Role

_bearer_scheme = HTTPBearer(auto_error=False)


def _resolve_request_settings(request: Request) -> Settings:
    """Resolve app-scoped settings from FastAPI Request state."""
    app_settings = getattr(request.app.state, "settings", None)
    if isinstance(app_settings, Settings):
        return app_settings
    return get_settings()


def _resolve_settings(request: Request | None, settings: object) -> Settings:
    if isinstance(settings, Settings):
        return settings
    if request is not None:
        app_settings = getattr(request.app.state, "settings", None)
        if isinstance(app_settings, Settings):
            return app_settings
    return get_settings()


def load_principal_from_db(
    session: Session,
    user_id: UUID,
    *,
    token_issued_at=None,
    token_expires_at=None,
) -> AuthenticatedPrincipal:
    """Resolve authoritative user role, department, and rescue team from PostgreSQL."""
    row = session.execute(
        select(
            Profile,
            Role,
            Department,
            RescueTeam,
            RescuePersonnel,
        )
        .join(Role, Profile.role_id == Role.id)
        .outerjoin(Department, Profile.department_id == Department.id)
        .outerjoin(RescuePersonnel, RescuePersonnel.profile_id == Profile.id)
        .outerjoin(RescueTeam, RescuePersonnel.team_id == RescueTeam.id)
        .where(Profile.id == user_id)
    ).first()

    if row is None:
        raise UnauthorizedError("Authenticated user profile record does not exist.")

    profile: Profile = row[0]
    role: Role = row[1]
    department: Department | None = row[2]
    rescue_team: RescueTeam | None = row[3]
    rescue_personnel: RescuePersonnel | None = row[4]

    if not profile.is_active:
        raise ForbiddenError("User account is inactive or suspended.")

    if department is not None and not department.is_active:
        raise ForbiddenError("Assigned department is inactive.")

    team_summary = (
        AssignedRescueTeam(
            id=rescue_team.id,
            team_code=rescue_team.team_code,
            name=rescue_team.name,
            status=rescue_team.status,
        )
        if rescue_team is not None
        and rescue_team.is_active
        and (rescue_personnel is None or getattr(rescue_personnel, "is_active", True))
        else None
    )

    capabilities = ROLE_CAPABILITIES.get(role.code, ())

    return AuthenticatedPrincipal(
        profile_id=profile.id,
        full_name=profile.full_name,
        role_id=role.id,
        role_code=role.code,
        role_name=role.name,
        scope=role.scope,
        is_active=profile.is_active,
        email=profile.email,
        phone=profile.phone,
        avatar_url=profile.avatar_url,
        preferred_language=profile.preferred_language,
        department_id=department.id if department else None,
        department_code=department.code if department else None,
        department_name=department.name if department else None,
        department_short_name=department.short_name if department else None,
        department_category=department.category if department else None,
        department_is_active=department.is_active if department else True,
        assigned_rescue_team=team_summary,
        permissions=capabilities,
        token_issued_at=token_issued_at,
        token_expires_at=token_expires_at,
        created_at=profile.created_at,
        updated_at=profile.updated_at,
    )


def get_optional_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    request: Request = None,  # type: ignore[assignment]
    settings: Settings = Depends(_resolve_request_settings),
) -> AuthenticatedPrincipal | None:
    """Validate Bearer JWT if provided and resolve authoritative principal from DB."""
    if credentials is None:
        return None

    cfg = _resolve_settings(request, settings)
    if not cfg.is_supabase_configured or not cfg.is_database_configured:
        raise ServiceUnavailableError(
            "Supabase authentication or database connectivity is not configured."
        )

    claims = verify_supabase_jwt(credentials.credentials, cfg)
    factory = get_session_factory(cfg)
    if factory is None:
        raise ServiceUnavailableError("Database connectivity is not configured.")

    with factory() as session:
        return load_principal_from_db(
            session,
            claims.user_id,
            token_issued_at=claims.issued_at,
            token_expires_at=claims.expires_at,
        )


def require_authenticated_principal(
    principal: AuthenticatedPrincipal | None = Depends(get_optional_principal),
) -> AuthenticatedPrincipal:
    """Require a valid authenticated Supabase user (rejects anonymous & guest tokens)."""
    if principal is None:
        raise UnauthorizedError("Bearer authentication token is required.")
    return principal


def require_roles(*allowed_roles: str) -> Callable[[AuthenticatedPrincipal], AuthenticatedPrincipal]:
    """Dependency factory enforcing that the authenticated user holds an allowed role code."""
    allowed = frozenset(allowed_roles)

    def _checker(
        principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
    ) -> AuthenticatedPrincipal:
        if principal.role_code not in allowed:
            raise ForbiddenError("Your role is not authorized to perform this operation.")
        return principal

    return _checker


def require_scopes(*allowed_scopes) -> Callable[[AuthenticatedPrincipal], AuthenticatedPrincipal]:
    """Dependency factory enforcing role scope boundaries (e.g. department, rescue, system)."""
    allowed = frozenset(allowed_scopes)

    def _checker(
        principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
    ) -> AuthenticatedPrincipal:
        if principal.scope not in allowed:
            raise ForbiddenError("Your workspace scope is not authorized for this resource.")
        return principal

    return _checker


def require_department_member(
    principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
) -> AuthenticatedPrincipal:
    """Ensure caller belongs to an active department workspace."""
    if principal.scope.value != "department" or principal.department_id is None:
        raise ForbiddenError("Department workspace membership is required.")
    return principal


def require_capability(
    capability: str,
) -> Callable[[AuthenticatedPrincipal], AuthenticatedPrincipal]:
    """Enforce a server-authoritative capability grant."""

    def _checker(
        principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
    ) -> AuthenticatedPrincipal:
        if capability not in principal.permissions:
            raise ForbiddenError(f"Missing required capability: {capability}")
        return principal

    return _checker


def require_any_capability(
    *capabilities: str,
) -> Callable[[AuthenticatedPrincipal], AuthenticatedPrincipal]:
    """Enforce that the caller holds at least one of the specified capability grants."""
    allowed = frozenset(capabilities)

    def _checker(
        principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
    ) -> AuthenticatedPrincipal:
        if not (allowed & frozenset(principal.permissions)):
            raise ForbiddenError(f"Missing any required capability from: {', '.join(sorted(allowed))}")
        return principal

    return _checker


def get_guest_or_authenticated_reporter(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    request: Request = None,  # type: ignore[assignment]
    settings: Settings = Depends(_resolve_request_settings),
) -> AuthenticatedPrincipal | GuestPrincipal:
    """Allow either an authenticated Supabase user or a restricted guest reporting token."""
    if credentials is None:
        raise UnauthorizedError("Bearer user token or restricted guest reporting token is required.")

    cfg = _resolve_settings(request, settings)
    try:
        return verify_guest_token(credentials.credentials, cfg)
    except UnauthorizedError:
        principal = get_optional_principal(credentials=credentials, request=request, settings=cfg)
        if principal is None:
            raise UnauthorizedError("Authentication token is required.")
        return principal
