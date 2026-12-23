"""Supabase Auth JWT signature & claims verifier (ES256/RS256 JWKS + HS256 secret)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from uuid import UUID

import jwt
from jwt import InvalidTokenError, PyJWKClient

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError, UnauthorizedError

_ASYMMETRIC_ALGS = {"ES256", "RS256", "EdDSA"}
_SUPPORTED_ALGS = _ASYMMETRIC_ALGS | {"HS256"}


@dataclass(frozen=True)
class VerifiedJwtClaims:
    user_id: UUID
    issued_at: datetime
    expires_at: datetime | None


@lru_cache(maxsize=4)
def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(jwks_url, cache_keys=True, lifespan=600, timeout=30)


def verify_supabase_jwt(token: str, settings: Settings) -> VerifiedJwtClaims:
    """Validate a Supabase access JWT and return verified subject UUID and timestamps."""
    if not settings.supabase_url:
        raise ServiceUnavailableError("Supabase authentication is not configured.")

    try:
        header = jwt.get_unverified_header(token)
    except InvalidTokenError as exc:
        raise UnauthorizedError("Invalid authentication token header.") from exc

    alg = str(header.get("alg", "")).upper()
    if alg not in _SUPPORTED_ALGS:
        raise UnauthorizedError("Unsupported or insecure authentication token algorithm.")

    expected_issuer = f"{settings.supabase_url}/auth/v1"
    payload: dict
    try:
        if alg in _ASYMMETRIC_ALGS:
            jwks_client = _get_jwks_client(f"{expected_issuer}/.well-known/jwks.json")
            signing_key = jwks_client.get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=[alg],
                audience="authenticated",
                issuer=expected_issuer,
                leeway=30,
            )
        else:
            if not settings.supabase_jwt_secret:
                raise UnauthorizedError("HS256 JWT verification secret is not configured.")
            payload = jwt.decode(
                token,
                settings.supabase_jwt_secret.get_secret_value(),
                algorithms=["HS256"],
                audience="authenticated",
                issuer=expected_issuer,
                leeway=30,
            )
    except UnauthorizedError:
        raise
    except InvalidTokenError as exc:
        raise UnauthorizedError("Invalid or expired authentication token.") from exc
    except Exception as exc:
        raise UnauthorizedError("Unable to verify authentication token.") from exc

    sub = payload.get("sub")
    if not sub:
        raise UnauthorizedError("Authentication token is missing subject identifier.")
    try:
        user_id = UUID(str(sub))
    except ValueError as exc:
        raise UnauthorizedError("Authentication token subject is not a valid UUID.") from exc

    iat_raw = payload.get("iat")
    exp_raw = payload.get("exp")
    issued_at = (
        datetime.fromtimestamp(int(iat_raw), tz=timezone.utc)
        if iat_raw is not None
        else datetime.now(timezone.utc)
    )
    expires_at = (
        datetime.fromtimestamp(int(exp_raw), tz=timezone.utc)
        if exp_raw is not None
        else None
    )
    return VerifiedJwtClaims(user_id=user_id, issued_at=issued_at, expires_at=expires_at)
