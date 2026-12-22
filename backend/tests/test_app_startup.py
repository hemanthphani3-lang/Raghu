"""Tests for FastAPI application startup, OpenAPI schema, CORS, and correlation headers."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_application


def test_create_application_initializes_openapi_and_routes(test_settings: Settings) -> None:
    app = create_application(settings_override=test_settings)
    assert isinstance(app, FastAPI)
    assert app.title == "PRAVAH API"
    assert app.version == "0.1.0"

    schema = app.openapi()
    paths = schema["paths"]
    assert "/health" in paths
    assert "/api/v1/health/database" in paths
    assert "/api/v1/departments" in paths
    assert "/api/v1/auth/me" in paths
    assert "/api/v1/auth/guest-session" in paths
    assert "/api/v1/storage/objects" in paths


def test_request_id_generated_and_propagated(client: TestClient) -> None:
    resp_auto = client.get("/health")
    assert resp_auto.status_code == 200
    assert resp_auto.headers.get("X-Request-ID")

    custom_id = "test-corr-id-1234"
    resp_echo = client.get("/health", headers={"X-Request-ID": custom_id})
    assert resp_echo.status_code == 200
    assert resp_echo.headers.get("X-Request-ID") == custom_id


def test_cors_allows_configured_origin_and_blocks_unknown_origin(
    client: TestClient,
    test_settings: Settings,
) -> None:
    allowed = client.options(
        "/api/v1/departments",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"

    disallowed = client.options(
        "/api/v1/departments",
        headers={
            "Origin": "https://untrusted.example.com",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in disallowed.headers

    vercel_settings = test_settings.model_copy(
        update={"cors_allow_origin_regex": r"^https://.*\.vercel\.app$"}
    )
    vercel_client = TestClient(create_application(settings_override=vercel_settings))
    vercel_ok = vercel_client.options(
        "/api/v1/departments",
        headers={
            "Origin": "https://pravah-departmental.vercel.app",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert vercel_ok.status_code == 200
    assert (
        vercel_ok.headers.get("access-control-allow-origin")
        == "https://pravah-departmental.vercel.app"
    )
