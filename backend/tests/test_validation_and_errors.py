"""Tests for request validation, standard error structure, amendment contracts, ORM metadata, and logging."""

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
    AlertScope,
    CivilianReportCreateRequest,
    ClassificationModality,
    ClassificationReviewStatus,
    DepartmentAlertCreateRequest,
    GeoPoint,
    HazardType,
    IncidentClassificationRequest,
    IncidentLocationCorrectionRequest,
    LocationUpdateCreateRequest,
    ResourceAvailabilityCreateRequest,
    ResourceCreateRequest,
    ResourceRequestCreate,
    SeverityLevel,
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


def test_report_contracts_support_one_tap_sos_optional_photo_and_optional_text() -> None:
    naive_dt = datetime(2026, 12, 22, 12, 30, 0)

    # One-Tap SOS: no text, no photo, GPS + accuracy + location timestamp
    sos_report = CivilianReportCreateRequest(
        client_submission_id=uuid4(),
        is_sos=True,
        location=GeoPoint(latitude=17.7166, longitude=83.3235),
        location_accuracy_m=8.0,
        location_captured_at=naive_dt,
        reported_at=naive_dt,
    )
    assert sos_report.is_sos is True
    assert sos_report.raw_description is None
    assert sos_report.photo_url is None
    assert sos_report.location_captured_at is not None
    assert sos_report.location_captured_at.tzinfo == timezone.utc

    # Photo-only report (no text description)
    photo_only = CivilianReportCreateRequest(
        photo_url="https://storage.example/reports/transformer-spark.jpg",
        incident_category=HazardType.POWER_OUTAGE,
        location=GeoPoint(latitude=17.7413, longitude=83.3137),
    )
    assert photo_only.raw_description is None
    assert photo_only.incident_category == HazardType.POWER_OUTAGE
    assert photo_only.reported_hazard_hint == HazardType.POWER_OUTAGE

    # Non-SOS empty report must be rejected
    with pytest.raises(ValidationError):
        CivilianReportCreateRequest(
            is_sos=False,
            raw_description="   ",
            location=GeoPoint(latitude=17.7166, longitude=83.3235),
        )

    # Location correction contract
    correction = IncidentLocationCorrectionRequest(
        corrected_location=GeoPoint(latitude=17.7172, longitude=83.3241),
        correction_reason="Refined pin to exact substation gate after field verification.",
    )
    assert correction.corrected_location.latitude == 17.7172


def test_multimodal_classification_and_alert_contracts() -> None:
    classification = IncidentClassificationRequest(
        incident_id=uuid4(),
        primary_category=HazardType.TRAFFIC_ACCIDENT,
        secondary_categories=[HazardType.FIRE, HazardType.POWER_OUTAGE],
        severity_level=SeverityLevel.CRITICAL,
        modality=ClassificationModality.MULTIMODAL,
        confidence_score=0.62,
        model_name="multimodal-llm-placeholder",
        model_version="contract-v1",
        supporting_evidence={
            "visual_cues": ["overturned bus", "downed utility pole"],
            "text_cues": ["sparks near junction"],
        },
        recommended_departments=["police", "fire_rescue", "medical_health", "transport", "power_epdcl"],
        review_status=ClassificationReviewStatus.UNCERTAIN_NEEDS_REVIEW,
        uncertainty_reason="Smoke visibility low; human review advised.",
    )
    assert classification.hazard_type == HazardType.TRAFFIC_ACCIDENT
    assert classification.requires_human_review is True
    assert len(classification.recommended_departments) == 5

    # Broadcast alert when interpretation fails (no target_department_ids needed)
    broadcast_alert = DepartmentAlertCreateRequest(
        alert_scope=AlertScope.BROADCAST,
        notification_type="incident.interpretation_failed",
        severity=SeverityLevel.HIGH,
        title="Unclassified Incident Alert",
        body="Multimodal interpretation uncertain; broadcasting to all active departments.",
        entity_id=uuid4(),
    )
    assert broadcast_alert.alert_scope == AlertScope.BROADCAST

    # Targeted alert must specify target_department_ids
    with pytest.raises(ValidationError):
        DepartmentAlertCreateRequest(
            alert_scope=AlertScope.TARGETED,
            target_department_ids=[],
            notification_type="incident.targeted",
            title="Targeted Alert",
            body="Missing target department IDs.",
        )


def test_shared_resource_and_location_contracts_enforce_constraints() -> None:
    with pytest.raises(ValidationError):
        GeoPoint(latitude=91.0, longitude=83.3)

    with pytest.raises(ValidationError):
        ResourceCreateRequest(
            owner_department_id=uuid4(),
            resource_code="FIRE-TANKER-01",
            name="Fire Tender",
            resource_type="fire_tender",
            total_quantity=2,
            available_quantity=3,
        )

    same_dept = uuid4()
    with pytest.raises(ValidationError):
        ResourceRequestCreate(
            incident_id=uuid4(),
            requesting_department_id=same_dept,
            target_department_id=same_dept,
            requested_capability_code="ambulance_als",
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


def test_sqlalchemy_orm_metadata_defines_all_29_tables_and_amended_columns() -> None:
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
        "incident_department_states",
        "incident_processing_events",
        "intelligence_policies",
        "resources",
        "resource_capabilities",
        "incident_resource_requirements",
        "hazard_demand_templates",
        "resource_availability_records",
        "resource_requests",
        "external_resource_requests",
        "urgency_configurations",
        "urgency_assessment_records",
        "route_travel_estimates",
        "allocation_plans",
        "allocation_assignments",
        "allocation_human_reviews",
        "simulation_scenarios",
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
    assert incidents_table.c.centroid_location.type.compile(dialect=dialect) == "GEOGRAPHY(Point, 4326)"
    assert incidents_table.c.initial_location.type.compile(dialect=dialect) == "GEOGRAPHY(Point, 4326)"

    reports_table = Base.metadata.tables["civilian_reports"]
    assert reports_table.c.raw_description.nullable is True
    assert {"is_sos", "photo_url", "location_captured_at"}.issubset(reports_table.c.keys())

    classifications_table = Base.metadata.tables["incident_classifications"]
    assert {
        "primary_category",
        "secondary_categories",
        "supporting_evidence",
        "recommended_departments",
        "review_status",
        "requires_human_review",
    }.issubset(classifications_table.c.keys())

    notifications_table = Base.metadata.tables["notifications"]
    assert {
        "alert_scope",
        "notification_reason",
        "routing_rule_code",
        "triggered_by_department_id",
        "deduplication_key",
        "auto_deploy_triggered",
    }.issubset(notifications_table.c.keys())

    support_table = Base.metadata.tables["supporting_department_assignments"]
    assert {
        "is_auto_notified",
        "notification_reason",
        "routing_rule_code",
    }.issubset(support_table.c.keys())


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
