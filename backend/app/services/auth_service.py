"""Profile and auth context service."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import load_principal_from_db
from app.auth.types import AuthenticatedPrincipal
from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError
from app.db.session import get_session_factory
from app.models.identity import Profile
from app.schemas.auth import (
    AuthContextResponse,
    ProfileSummary,
    ProfileUpdateRequest,
    RescueTeamSummary,
    RoleSummary,
)
from app.schemas.department import DepartmentSummary


class AuthService:
    """Builds authoritative profile payloads and enforces safe profile updates."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    @staticmethod
    def to_auth_context(principal: AuthenticatedPrincipal) -> AuthContextResponse:
        now = datetime.now(timezone.utc)
        role_summary = RoleSummary(
            id=principal.role_id,
            code=principal.role_code,
            name=principal.role_name,
            scope=principal.scope,
        )
        dept_summary = (
            DepartmentSummary(
                id=principal.department_id,
                code=principal.department_code or "",
                name=principal.department_name or "",
                short_name=principal.department_short_name or "",
                category=principal.department_category,  # type: ignore[arg-type]
                is_active=principal.department_is_active,
            )
            if principal.department_id is not None and principal.department_category is not None
            else None
        )
        team_summary = (
            RescueTeamSummary(
                id=principal.assigned_rescue_team.id,
                team_code=principal.assigned_rescue_team.team_code,
                name=principal.assigned_rescue_team.name,
                status=principal.assigned_rescue_team.status,
            )
            if principal.assigned_rescue_team is not None
            else None
        )
        profile_summary = ProfileSummary(
            id=principal.profile_id,
            role=role_summary,
            department=dept_summary,
            assigned_rescue_team=team_summary,
            full_name=principal.full_name,
            phone=principal.phone,
            email=principal.email,
            avatar_url=principal.avatar_url,
            preferred_language=principal.preferred_language,
            is_active=principal.is_active,
            created_at=principal.created_at or now,
            updated_at=principal.updated_at or now,
        )
        return AuthContextResponse(
            authenticated=True,
            user_id=principal.profile_id,
            full_name=principal.full_name,
            role=role_summary,
            department_id=principal.department_id,
            department_name=principal.department_name,
            assigned_rescue_team=team_summary,
            account_status="active" if principal.is_active else "inactive",
            authorized_capabilities=list(principal.permissions),
            profile=profile_summary,
            permissions=list(principal.permissions),
            workspace_scope=principal.scope,
            issued_at=principal.token_issued_at or now,
            expires_at=principal.token_expires_at,
        )

    def update_own_profile(
        self,
        principal: AuthenticatedPrincipal,
        update_req: ProfileUpdateRequest,
    ) -> AuthContextResponse:
        factory = get_session_factory(self._settings)
        if factory is None:
            raise ServiceUnavailableError("Database connectivity is not configured.")

        with factory() as session:
            return self._apply_safe_profile_update(session, principal, update_req)

    @staticmethod
    def _apply_safe_profile_update(
        session: Session,
        principal: AuthenticatedPrincipal,
        update_req: ProfileUpdateRequest,
    ) -> AuthContextResponse:
        profile = session.execute(
            select(Profile).where(Profile.id == principal.profile_id)
        ).scalar_one()

        if update_req.full_name is not None:
            profile.full_name = update_req.full_name
        if update_req.phone is not None:
            profile.phone = update_req.phone
        if update_req.avatar_url is not None:
            profile.avatar_url = update_req.avatar_url
        if update_req.preferred_language is not None:
            profile.preferred_language = update_req.preferred_language

        session.commit()
        refreshed = load_principal_from_db(
            session,
            principal.profile_id,
            token_issued_at=principal.token_issued_at,
            token_expires_at=principal.token_expires_at,
        )
        return AuthService.to_auth_context(refreshed)
