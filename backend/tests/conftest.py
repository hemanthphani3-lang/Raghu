"""Shared test fixtures for PRAVAH backend test suite."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_application


@pytest.fixture()
def test_settings() -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        debug=False,
        log_level="INFO",
        log_format="json",
        database_url=None,
        supabase_url=None,
        supabase_anon_key=None,
        supabase_publishable_key=None,
        cors_allowed_origins=["http://localhost:3000", "http://localhost:5173"],
    )


@pytest.fixture()
def client(test_settings: Settings) -> TestClient:
    app = create_application(settings_override=test_settings)
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
