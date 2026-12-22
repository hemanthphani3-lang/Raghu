"""Tests for application and database health endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.main import create_application


def test_root_health_returns_ok_without_sensitive_info(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "ok"
    assert data["service"] == "pravah-api"
    assert data["environment"] == "test"
    assert data["database_configured"] is False
    assert data["timestamp"].endswith("Z")
    assert set(data.keys()) == {
        "status",
        "service",
        "version",
        "environment",
        "database_configured",
        "timestamp",
    }


def test_database_health_reports_unconfigured_by_default(client: TestClient) -> None:
    response = client.get("/api/v1/health/database")
    assert response.status_code == 200

    data = response.json()
    assert data["status"] == "unconfigured"
    assert data["configured"] is False
    assert data["reachable"] is False
    assert data["backend"] == "postgresql+psycopg"
    assert "unconfigured" in data["message"].lower()
    assert "postgresql://" not in data["message"]


def test_database_health_masks_connection_secrets_when_unreachable(monkeypatch) -> None:
    secret_dsn = "postgresql+psycopg://secret_user:super_secret_pw@db.example.internal:5432/postgres"
    configured_settings = Settings(
        environment="test",
        database_url=secret_dsn,
    )

    class _FailingEngine:
        def connect(self):
            raise OperationalError("SELECT 1", {}, Exception("FATAL password auth failed for super_secret_pw"))

    monkeypatch.setattr("app.db.session.get_engine", lambda cfg=None: _FailingEngine())

    app = create_application(settings_override=configured_settings)
    with TestClient(app) as client:
        response = client.get("/api/v1/health/database")

    assert response.status_code == 503
    data = response.json()
    assert data["status"] == "unhealthy"
    assert data["configured"] is True
    assert data["reachable"] is False
    serialized = response.text
    assert "super_secret_pw" not in serialized
    assert "secret_user" not in serialized
    assert "db.example.internal" not in serialized
