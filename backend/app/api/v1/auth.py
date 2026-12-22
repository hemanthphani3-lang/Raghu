"""Version 1 authentication profile and restricted guest session endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_app_settings, get_auth_service
from app.auth.dependencies import require_authenticated_principal
from app.auth.guest import issue_guest_token
from app.auth.types import AuthenticatedPrincipal
from app.core.config import Settings
from app.schemas.auth import AuthContextResponse, GuestSessionResponse, ProfileUpdateRequest
from app.schemas.common import ErrorResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.get(
    "/me",
    response_model=AuthContextResponse,
    summary="Retrieve authenticated user profile and authoritative RBAC context",
    description=(
        "Validates the Supabase Bearer JWT and returns the backend-authoritative profile, "
        "role, department assignment, rescue team association, account status, and authorized capabilities."
    ),
    responses={
        200: {"model": AuthContextResponse},
        401: {"model": ErrorResponse, "description": "Missing, invalid, or expired token."},
        403: {"model": ErrorResponse, "description": "Inactive account or restricted guest token."},
    },
)
def get_authenticated_me(
    principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthContextResponse:
    return auth_service.to_auth_context(principal)


@router.patch(
    "/me",
    response_model=AuthContextResponse,
    summary="Update allowed personal fields on own profile",
    description=(
        "Allows an authenticated user to update only non-privileged profile attributes "
        "(full_name, phone, avatar_url, preferred_language). Attempting to modify role, "
        "department, or operational authority is rejected."
    ),
    responses={
        200: {"model": AuthContextResponse},
        401: {"model": ErrorResponse, "description": "Missing, invalid, or expired token."},
        422: {"model": ErrorResponse, "description": "Invalid or forbidden privileged fields."},
    },
)
def update_authenticated_me(
    payload: ProfileUpdateRequest,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthContextResponse:
    return auth_service.update_own_profile(principal, payload)


@router.post(
    "/guest-session",
    response_model=GuestSessionResponse,
    summary="Issue a restricted guest reporting token for future civilian submissions",
    description=(
        "Issues a short-lived token scoped strictly to civilian guest incident reporting. "
        "Guest tokens are rejected by all protected departmental, rescue, storage, and profile endpoints."
    ),
)
def create_guest_reporting_session(
    settings: Settings = Depends(get_app_settings),
) -> GuestSessionResponse:
    guest_id, token, expires_at = issue_guest_token(settings)
    return GuestSessionResponse(
        guest_session_id=guest_id,
        access_token=token,
        authorized_capabilities=["report:submit_restricted"],
        expires_at=expires_at,
    )
