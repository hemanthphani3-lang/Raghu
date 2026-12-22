"""Tests for auth dependencies, guest token isolation, and unconfigured DB session handling."""

from __future__ import annotations

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
import pytest

from app.auth.dependencies import (
    get_guest_or_authenticated_reporter,
    get_optional_principal,
    require_authenticated_principal,
)
from app.auth.guest import issue_guest_token
from app.auth.types import AuthenticatedPrincipal, GuestPrincipal
from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError, UnauthorizedError
from app.db.session import get_db_session
from app.main import create_application


def test_auth_dependency_stubs_enforce_unauthorized_and_unconfigured_states(
    test_settings: Settings,
) -> None:
    app = create_application(settings_override=test_settings)

    @app.get("/_test/protected")
    def _protected(
        principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
    ) -> dict:
        return {"profile_id": str(principal.profile_id)}

    with TestClient(app, raise_server_exceptions=False) as client:
        missing_auth = client.get("/_test/protected")
        assert missing_auth.status_code == 401
        assert missing_auth.json()["error"]["code"] == "UNAUTHORIZED"

        stub_token = client.get(
            "/_test/protected",
            headers={"Authorization": "Bearer dummy.jwt.token"},
        )
        assert stub_token.status_code == 503
        assert stub_token.json()["error"]["code"] == "SERVICE_UNAVAILABLE"

    assert get_optional_principal(None, settings=test_settings) is None
    with pytest.raises(ServiceUnavailableError):
        get_optional_principal(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials="dummy.jwt.token"),
            settings=test_settings,
        )


def test_guest_session_is_allowed_for_reporting_only_and_barred_from_protected_routes(
    test_settings: Settings,
) -> None:
    app = create_application(settings_override=test_settings)

    @app.get("/_test/guest-report-check")
    def _guest_report_check(
        reporter: AuthenticatedPrincipal | GuestPrincipal = Depends(
            get_guest_or_authenticated_reporter
        ),
    ) -> dict:
        return {"is_guest": isinstance(reporter, GuestPrincipal)}

    with TestClient(app, raise_server_exceptions=False) as client:
        guest_resp = client.post("/api/v1/auth/guest-session")
        assert guest_resp.status_code == 200
        guest_data = guest_resp.json()
        assert guest_data["scope"] == "guest"
        assert guest_data["authorized_capabilities"] == ["report:submit_restricted"]
        token = guest_data["access_token"]

        # Guest token works on guest-capable reporting dependency
        report_ok = client.get(
            "/_test/guest-report-check",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert report_ok.status_code == 200
        assert report_ok.json() == {"is_guest": True}

        # Guest token is rejected on protected /auth/me (even if configured, it is not a user JWT)
        _, _, _ = issue_guest_token(test_settings)
        me_denied = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert me_denied.status_code in (401, 503)

    configured_dummy = Settings(
        _env_file=None,
        environment="test",
        supabase_url="https://example.supabase.co",
        supabase_publishable_key="sb_publishable_test",
        supabase_jwt_secret="test-secret-012345678901234567890123456789",
        database_url="postgresql+psycopg://postgres:pw@localhost:5432/postgres",
    )
    with pytest.raises(UnauthorizedError):
        get_optional_principal(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials="not.a.valid.jwt"),
            settings=configured_dummy,
        )


def test_get_db_session_raises_service_unavailable_when_unconfigured(monkeypatch) -> None:
    monkeypatch.setattr("app.db.session.get_session_factory", lambda settings=None: None)
    gen = get_db_session()
    with pytest.raises(ServiceUnavailableError):
        next(gen)
