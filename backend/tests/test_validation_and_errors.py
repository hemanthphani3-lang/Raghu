"""Tests for request validation, standard error structure, ORM metadata, and logging."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql

import app.models  # noqa: F401
from app.core.config import Settings
from app.core.exceptions import ConflictError
from app.core.logging import StructuredJsonFormatter, request_id_ctx_var
from app.db.base import Base
from app.main import create_application
from app.schemas import (
    CivilianReportCreateRequest,
    GeoPoint,
    HazardType,
    LocationUpdateCreateRequest,
    ResourceAvailabilityCreateRequest,
    ResourceCreateRequest,
    ResourceRequestCreate,
)


def _assert_standard_error_envelope(payload: dict, expected_code: str) -> None:
    assert set(payload.keys()) == {"error", "request_id", "timestamp"}
    assert payload["request_id"]
    assert payload["timestamp"].endswith("Z")
    error = payload["error"]
    assert error["code"] == expected_code
    assert isinstance(error["message"], str) and error["message"]
    assert isinstance(error["details"], list)


def test_query_parameter_validation_returns_standard_422_error(client: TestClient) -> None:
    bad_limit = client.get("/api/v1/departments", params={"limit": 0})
    assert bad_limit.status_code == 422
    _assert_standard_error_envelope(bad_limit.json(), "VALIDATION_ERROR")
    assert len(bad_limit.json()["error"]["details"]) >= 1

    bad_category = client.get("/api/v1/departments", params={"category": "unknown_category"})
    assert bad_category.status_code == 422
    _assert_standard_error_envelope(bad_category.json(), "VALIDATION_ERROR")

    bad_offset = client.get("/api/v1/departments", params={"offset": -5})
    assert bad_offset.status_code == 422
    _assert_standard_error_envelope(bad_offset.json(), "VALIDATION_ERROR")


def test_404_and_405_return_standard_error_structure(client: TestClient) -> None:
    not_found = client.get("/api/v1/does-not-exist")
    assert not_found.status_code == 404
    _assert_standard_error_envelope(not_found.json(), "NOT_FOUND")

    method_not_allowed = client.post("/health")
    assert method_not_allowed.status_code == 405
    _assert_standard_error_envelope(method_not_allowed.json(), "METHOD_NOT_ALLOWED")


def test_app_exception_and_unhandled_500_are_sanitized(test_settings: Settings) -> None:
    app = create_application(settings_override=test_settings)

    @app.get("/_test/conflict")
    def _raise_conflict() -> None:
        raise ConflictError("Incident is already claimed by another department.")

    @app.get("/_test/crash")
    def _raise_crash() -> None:
        raise RuntimeError("postgresql://admin:leak_secret@db.internal:5432/pravah")

    with TestClient(app, raise_server_exceptions=False) as local_client:
        conflict_resp = local_client.get("/_test/conflict")
        assert conflict_resp.status_code == 409
        _assert_standard_error_envelope(conflict_resp.json(), "CONFLICT")
        assert "already claimed" in conflict_resp.json()["error"]["message"]

        crash_resp = local_client.get("/_test/crash")
        assert crash_resp.status_code == 500
        _assert_standard_error_envelope(crash_resp.json(), "INTERNAL_SERVER_ERROR")
        assert "leak_secret" not in crash_resp.text
        assert "db.internal" not in crash_resp.text
        assert "RuntimeError" not in crash_resp.text


def test_shared_contract_schemas_enforce_constraints_and_utc_normalization() -> None:
    naive_dt = datetime(2026, 12, 22, 12, 30, 0)
    report = CivilianReportCreateRequest(
        client_submission_id=uuid4(),
        raw_title="Waterlogging near Beach Road",
        raw_description="Knee-deep floodwater blocking two lanes near coastal junction.",
        reported_hazard_hint=HazardType.FLOOD,
        location=GeoPoint(latitude=17.7166, longitude=83.3235),
        reported_at=naive_dt,
    )
    assert report.reported_at is not None
    assert report.reported_at.tzinfo == timezone.utc

    with pytest.raises(ValidationError):
        GeoPoint(latitude=91.0, longitude=83.3)

    with pytest.raises(ValidationError):
        ResourceCreateRequest(
            owner_department_id=uuid4(),
            resource_code="VSP-PUMP-01",
            name="Flood Pump",
            resource_type="dewatering_pump",
            total_quantity=2,
            available_quantity=3,
        )

    same_dept = uuid4()
    with pytest.raises(ValidationError):
        ResourceRequestCreate(
            incident_id=uuid4(),
            requesting_department_id=same_dept,
            target_department_id=same_dept,
            requested_capability_code="dewatering",
            requested_quantity=1,
        )

    now = datetime.now(timezone.utc)
    with pytest.raises(ValidationError):
        ResourceAvailabilityCreateRequest(
            resource_id=uuid4(),
            availability_state="soft_reserved",
            quantity=1,
            valid_from=now,
            valid_until=now - timedelta(minutes=5),
        )

    with pytest.raises(ValidationError):
        LocationUpdateCreateRequest(location=GeoPoint(latitude=17.7, longitude=83.3))


def test_sqlalchemy_orm_metadata_defines_all_29_tables_and_postgis_types() -> None:
    expected_tables = {
        "roles",
        "departments",
        "profiles",
        "rescue_teams",
        "rescue_personnel",
        "civilian_reports",
        "incidents",
        "incident_report_associations",
        "incident_classifications",
        "incident_claims",
        "supporting_department_assignments",
        "resources",
        "resource_capabilities",
        "incident_resource_requirements",
        "resource_availability_records",
        "resource_requests",
        "external_resource_requests",
        "urgency_configurations",
        "urgency_assessment_records",
        "allocation_plans",
        "allocation_assignments",
        "rescue_missions",
        "mission_updates",
        "location_updates",
        "communication_channels",
        "channel_memberships",
        "messages",
        "notifications",
        "audit_records",
    }
    assert set(Base.metadata.tables.keys()) == expected_tables

    dialect = postgresql.dialect()
    incidents_table = Base.metadata.tables["incidents"]
    centroid_col_sql = incidents_table.c.centroid_location.type.compile(dialect=dialect)
    assert centroid_col_sql == "GEOGRAPHY(Point, 4326)"


def test_structured_json_formatter_outputs_valid_json_with_request_id() -> None:
    formatter = StructuredJsonFormatter()
    token = request_id_ctx_var.set("req-abc-999")
    try:
        record = logging.LogRecord(
            name="pravah.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="Structured log test",
            args=(),
            exc_info=None,
        )
        record.method = "GET"
        record.status_code = 200
        rendered = formatter.format(record)
    finally:
        request_id_ctx_var.reset(token)

    parsed = json.loads(rendered)
    assert parsed["level"] == "INFO"
    assert parsed["logger"] == "pravah.test"
    assert parsed["message"] == "Structured log test"
    assert parsed["request_id"] == "req-abc-999"
    assert parsed["method"] == "GET"
    assert parsed["status_code"] == 200
    assert parsed["timestamp"].endswith("Z")
