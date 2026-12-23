"""Civilian emergency & One-Tap SOS report ingestion and caller-scoped retrieval endpoints."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, status
from pydantic import ValidationError
from starlette.datastructures import UploadFile

from app.api.deps import get_incident_intelligence_service, get_phase4_operations_service
from app.auth.dependencies import get_guest_or_authenticated_reporter
from app.auth.types import AuthenticatedPrincipal, GuestPrincipal
from app.core.exceptions import ForbiddenError, ValidationFailedError
from app.core.logging import get_request_id
from app.schemas.common import ErrorDetail
from app.schemas.incident import CivilianReportCreateRequest, CivilianReportResponse
from app.schemas.phase2 import ReportSubmissionOutcomeResponse
from app.schemas.phase4 import CivilianReportLifecycleResponse
from app.services.incident_pipeline import IncidentIntelligenceService
from app.services.phase4_operations_service import Phase4OperationsService

router = APIRouter(prefix="/reports", tags=["civilian-reports"])


def _parse_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


async def _parse_submission_request(
    request: Request,
) -> tuple[CivilianReportCreateRequest, bytes | None, str | None, str | None]:
    content_type = request.headers.get("content-type", "").lower()
    uploaded_bytes: bytes | None = None
    uploaded_name: str | None = None
    uploaded_mime: str | None = None

    if "multipart/form-data" in content_type:
        form = await request.form()
        image_field = form.get("image") or form.get("file")
        if isinstance(image_field, UploadFile):
            uploaded_bytes = await image_field.read()
            uploaded_name = image_field.filename or "report.jpg"
            uploaded_mime = image_field.content_type or "application/octet-stream"
            if len(uploaded_bytes) == 0:
                uploaded_bytes = None

        raw_json = form.get("payload_json") or form.get("payload")
        if isinstance(raw_json, str) and raw_json.strip():
            try:
                raw_dict = json.loads(raw_json)
            except json.JSONDecodeError as exc:
                raise ValidationFailedError(
                    "Invalid JSON inside multipart payload_json field.",
                    details=[ErrorDetail(field="payload_json", message="Must be valid JSON.")],
                ) from exc
        else:
            raw_dict = {}
            for key in (
                "client_submission_id",
                "incident_category",
                "reported_hazard_hint",
                "raw_title",
                "raw_description",
                "photo_url",
                "location_source",
                "location_uncertainty_note",
                "address_text",
                "ward_or_zone",
                "location_captured_at",
                "reported_at",
            ):
                val = form.get(key)
                if isinstance(val, str) and val.strip():
                    raw_dict[key] = val.strip()

            raw_dict["is_sos"] = _parse_bool(form.get("is_sos"), False)
            raw_dict["is_last_known_location"] = _parse_bool(form.get("is_last_known_location"), False)
            raw_dict["location_unavailable"] = _parse_bool(form.get("location_unavailable"), False)
            raw_dict["requires_location_assistance"] = _parse_bool(
                form.get("requires_location_assistance"), False
            )

            acc_val = form.get("location_accuracy_m")
            if isinstance(acc_val, str) and acc_val.strip():
                try:
                    raw_dict["location_accuracy_m"] = float(acc_val)
                except ValueError as exc:
                    raise ValidationFailedError(
                        "Invalid numeric field location_accuracy_m.",
                        details=[ErrorDetail(field="location_accuracy_m", message="Must be numeric.")],
                    ) from exc

            lat_val = form.get("latitude")
            lon_val = form.get("longitude")
            if isinstance(lat_val, str) and lat_val.strip() and isinstance(lon_val, str) and lon_val.strip():
                try:
                    raw_dict["location"] = {
                        "latitude": float(lat_val),
                        "longitude": float(lon_val),
                    }
                except ValueError as exc:
                    raise ValidationFailedError(
                        "Invalid GPS latitude or longitude.",
                        details=[ErrorDetail(field="location", message="Latitude and longitude must be numbers.")],
                    ) from exc

        # Allow image-only submission even when form payload had no photo_url yet
        if uploaded_bytes is not None and not raw_dict.get("photo_url"):
            raw_dict["photo_url"] = f"pending-upload://{uploaded_name}"
    else:
        try:
            raw_dict = await request.json()
        except Exception as exc:
            raise ValidationFailedError(
                "Malformed JSON request body.",
                details=[ErrorDetail(field="body", message="Expected valid JSON object.")],
            ) from exc

    try:
        validated = CivilianReportCreateRequest.model_validate(raw_dict)
    except ValidationError as exc:
        details = [
            ErrorDetail(
                field=".".join(str(p) for p in err.get("loc", ())),
                message=str(err.get("msg", "Invalid value.")),
                issue_type=str(err.get("type", "validation_error")),
            )
            for err in exc.errors()
        ]
        raise ValidationFailedError("Civilian report payload validation failed.", details=details) from exc

    return validated, uploaded_bytes, uploaded_name, uploaded_mime


@router.post(
    "",
    response_model=ReportSubmissionOutcomeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit standard civilian hazard report or One-Tap SOS (JSON or multipart photo upload)",
)
async def submit_civilian_report(
    request: Request,
    background_tasks: BackgroundTasks,
    reporter: AuthenticatedPrincipal | GuestPrincipal = Depends(get_guest_or_authenticated_reporter),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> ReportSubmissionOutcomeResponse:
    if isinstance(reporter, AuthenticatedPrincipal):
        if "report:submit" not in reporter.permissions and reporter.role_code != "system_admin":
            raise ForbiddenError("Only civilian or authorized guest sessions may submit civilian reports.")

    payload, image_bytes, image_name, image_mime = await _parse_submission_request(request)
    return service.submit_and_process_report(
        payload=payload,
        reporter=reporter,
        uploaded_image_bytes=image_bytes,
        uploaded_image_filename=image_name,
        uploaded_image_mime_type=image_mime,
        request_id=get_request_id(),
        background_tasks=background_tasks,
    )


@router.get(
    "/mine",
    response_model=list[CivilianReportLifecycleResponse],
    summary="List caller reports enriched with civilian-safe lifecycle progress & sanitized ETA",
)
def list_my_reports(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    reporter: AuthenticatedPrincipal | GuestPrincipal = Depends(get_guest_or_authenticated_reporter),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
    phase4_service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> list[CivilianReportLifecycleResponse]:
    if isinstance(reporter, AuthenticatedPrincipal):
        if "report:read_own" not in reporter.permissions and reporter.role_code != "system_admin":
            raise ForbiddenError("Only civilian or restricted guest callers may read personal report history.")
    base_reports = service.list_my_reports(reporter=reporter, limit=limit, offset=offset)
    return phase4_service.list_civilian_reports_lifecycle(
        reporter=reporter,
        base_reports=base_reports,
    )


@router.get(
    "/{report_id}",
    response_model=CivilianReportResponse,
    summary="Retrieve caller's own submitted civilian report status",
)
def get_my_report(
    report_id: UUID,
    reporter: AuthenticatedPrincipal | GuestPrincipal = Depends(get_guest_or_authenticated_reporter),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> CivilianReportResponse:
    if isinstance(reporter, AuthenticatedPrincipal):
        if "report:read_own" not in reporter.permissions and reporter.role_code != "system_admin":
            raise ForbiddenError("Insufficient permissions to view this civilian report.")
    return service.get_my_report(report_id=report_id, reporter=reporter)
