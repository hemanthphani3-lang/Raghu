"""Tests for auth dependency stubs and unconfigured DB session handling."""

from __future__ import annotations

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.testclient import TestClient
import pytest

from app.auth.dependencies import get_optional_principal, require_authenticated_principal
from app.auth.types import AuthenticatedPrincipal
from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError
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

    assert get_optional_principal(None) is None
    with pytest.raises(ServiceUnavailableError):
        get_optional_principal(
            HTTPAuthorizationCredentials(scheme="Bearer", credentials="dummy.jwt.token")
        )


def test_get_db_session_raises_service_unavailable_when_unconfigured(monkeypatch) -> None:
    monkeypatch.setattr("app.db.session.get_session_factory", lambda settings=None: None)
    gen = get_db_session()
    with pytest.raises(ServiceUnavailableError):
        next(gen)
