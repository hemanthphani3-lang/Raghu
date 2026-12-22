"""Restricted guest reporting session token helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
from jwt import InvalidTokenError

from app.auth.types import GuestPrincipal
from app.core.config import Settings
from app.core.exceptions import UnauthorizedError

_GUEST_TOKEN_AUDIENCE = "pravah-guest-reporter"
_GUEST_TOKEN_ISSUER = "pravah-api"


def _guest_signing_key(settings: Settings) -> str:
    if settings.supabase_jwt_secret and settings.supabase_jwt_secret.get_secret_value().strip():
        return settings.supabase_jwt_secret.get_secret_value()
    if settings.effective_supabase_secret_key:
        return settings.effective_supabase_secret_key
    # Non-privileged fallback for local dev/test without live DB secrets
    return f"pravah-dev-guest-key-{settings.app_name}-{settings.environment}"


def issue_guest_token(settings: Settings, *, ttl_minutes: int = 30) -> tuple[UUID, str, datetime]:
    """Issue a restricted short-lived JWT strictly scoped to civilian guest reporting."""
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=ttl_minutes)
    guest_id = uuid4()
    payload = {
        "sub": str(guest_id),
        "scope": "guest",
        "capabilities": ["report:submit_restricted"],
        "iss": _GUEST_TOKEN_ISSUER,
        "aud": _GUEST_TOKEN_AUDIENCE,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, _guest_signing_key(settings), algorithm="HS256")
    return guest_id, token, expires_at


def verify_guest_token(token: str, settings: Settings) -> GuestPrincipal:
    """Verify a restricted guest reporter token."""
    try:
        payload = jwt.decode(
            token,
            _guest_signing_key(settings),
            algorithms=["HS256"],
            audience=_GUEST_TOKEN_AUDIENCE,
            issuer=_GUEST_TOKEN_ISSUER,
        )
    except InvalidTokenError as exc:
        raise UnauthorizedError("Invalid or expired guest reporting token.") from exc

    if payload.get("scope") != "guest":
        raise UnauthorizedError("Token is not a valid restricted guest session.")

    try:
        guest_id = UUID(str(payload["sub"]))
    except (KeyError, ValueError) as exc:
        raise UnauthorizedError("Invalid guest session identifier.") from exc

    expires_at = datetime.fromtimestamp(int(payload["exp"]), tz=timezone.utc)
    return GuestPrincipal(guest_session_id=guest_id, expires_at=expires_at)
