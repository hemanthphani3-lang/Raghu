"""End-to-end Phase 2 incident intelligence orchestration, departmental workflow, notifications, and analytics."""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine

from app.auth.types import AuthenticatedPrincipal, GuestPrincipal
from app.core.config import Settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitExceededError,
    ServiceUnavailableError,
    ValidationFailedError,
)
from app.db.session import get_engine
from app.schemas.common import (
    AlertScope,
    ClassificationModality,
    ClassificationReviewStatus,
    DeliveryChannel,
    GeoPoint,
    HazardType,
    IncidentStatus,
    NotificationSeverity,
    ReportIngestionStatus,
    ReportLinkMethod,
    RoleScope,
    SeverityLevel,
)
from app.schemas.coordination import NotificationListResponse, NotificationResponse
from app.schemas.department import DepartmentResponse
from app.schemas.incident import (
    CivilianReportCreateRequest,
    CivilianReportResponse,
    IncidentClaimResponse,
    IncidentClassificationResponse,
    IncidentSummary,
    SupportingDepartmentAssignmentResponse,
)
from app.schemas.phase2 import (
    AssociatedReportDetail,
    AuditRecordResponse,
    CategoryMetricItem,
    DepartmentNotificationMetricItem,
    GeospatialValidationResult,
    IncidentClassificationOverrideRequest,
    IncidentDepartmentStateResponse,
    IncidentDetailResponse,
    IncidentInboxItem,
    IncidentInboxResponse,
    IncidentMergeRequest,
    IncidentProcessingEventResponse,
    IncidentReassociateRequest,
    IncidentSplitRequest,
    IncidentVerifyRequest,
    MultimodalClassificationResult,
    Phase2AnalyticsSummaryResponse,
    Phase3IncidentContractResponse,
    ReportSubmissionOutcomeResponse,
    SupportingDepartmentNotifyRequest,
)
from app.schemas.routing import DepartmentRoutingEvaluateRequest, RoutingTriggerSource
from app.services.clustering_service import ClusteringService, compute_image_dhash_hex
from app.services.department_service import DepartmentService
from app.services.geospatial_service import BoundaryPolicy, GeospatialService
from app.services.llm_provider import (
    CATEGORY_PRIMARY_DEPARTMENTS,
    LLMClassificationInput,
    MultimodalLLMProvider,
    classify_with_policy_fallback,
)
from fastapi import BackgroundTasks
from app.services.resource_service import ResourceInventoryService
from app.services.routing_policy import (
    DepartmentalRoutingPolicyService,
    build_notification_dedup_key,
    persist_routed_notifications_and_audit,
)
from app.services.storage_service import StorageService

logger = logging.getLogger("pravah.pipeline")


class IncidentIntelligenceService:
    """Orchestrates durable ingestion, LLM triage, ST-DBSCAN clustering, A01/A02 routing, and inbox ops."""

    def __init__(
        self,
        settings: Settings,
        *,
        engine: Engine | None = None,
        geospatial_service: GeospatialService | None = None,
        clustering_service: ClusteringService | None = None,
        routing_policy: DepartmentalRoutingPolicyService | None = None,
        department_service: DepartmentService | None = None,
        storage_service: StorageService | None = None,
        llm_provider: MultimodalLLMProvider | None = None,
    ) -> None:
        self._settings = settings
        self._engine = engine
        self._geo = geospatial_service or GeospatialService()
        self._clustering = clustering_service or ClusteringService(self._geo)
        self._routing = routing_policy or DepartmentalRoutingPolicyService()
        self._departments = department_service or DepartmentService(settings)
        self._storage = storage_service or StorageService(settings)
        self._llm_override = llm_provider

    def _require_engine(self) -> Engine:
        engine = self._engine or get_engine(self._settings)
        if engine is None:
            raise ServiceUnavailableError("Database connectivity is not configured.")
        return engine

    def _active_departments(self) -> list[DepartmentResponse]:
        return self._departments.list_departments(active_only=True, limit=100, offset=0).items

    # ------------------------------------------------------------------
    # Report Ingestion -> Geospatial -> LLM -> Clustering -> Routing
    # ------------------------------------------------------------------

    def submit_and_process_report(
        self,
        *,
        payload: CivilianReportCreateRequest,
        reporter: AuthenticatedPrincipal | GuestPrincipal,
        uploaded_image_bytes: bytes | None = None,
        uploaded_image_filename: str | None = None,
        uploaded_image_mime_type: str | None = None,
        request_id: str | None = None,
        background_tasks: BackgroundTasks | None = None,
    ) -> ReportSubmissionOutcomeResponse:
        engine = self._require_engine()
        reporter_profile_id = None if isinstance(reporter, GuestPrincipal) else reporter.profile_id
        guest_session_id = reporter.guest_session_id if isinstance(reporter, GuestPrincipal) else None
        is_guest = isinstance(reporter, GuestPrincipal)

        # Idempotent offline sync deduplication before media upload or insertion
        if payload.client_submission_id is not None:
            with engine.connect() as conn:
                existing = self._fetch_report_by_client_submission_id(conn, payload.client_submission_id)
                if existing is not None:
                    # Verify same caller owns this offline submission ID before returning it
                    self._assert_report_owner(existing, reporter=reporter)
                    existing.duplicate_submission = True
                    linked_inc = (
                        self._fetch_incident_summary(conn, existing.linked_incident_id)
                        if existing.linked_incident_id
                        else None
                    )
                    geo = self._geo.assess_point_against_boundary(
                        location=existing.location,
                        location_accuracy_m=existing.location_accuracy_m,
                        location_source=existing.location_source,
                        is_last_known_location=existing.is_last_known_location,
                        location_unavailable=existing.location_unavailable,
                        requires_location_assistance=existing.requires_location_assistance,
                        policy=self._geo.load_active_policy(conn),
                    )
                    return ReportSubmissionOutcomeResponse(
                        report=existing,
                        geospatial=geo,
                        classification=None,
                        incident=linked_inc,
                        clustering_decision="duplicate_client_submission_returned",
                        notifications_created_count=0,
                        processing_status=existing.ingestion_status,
                        auto_deploy_triggered=False,
                    )

        # Enforce abuse rate limit on non-SOS submissions while letting SOS bypass throttling
        with engine.connect() as conn:
            self._enforce_rate_limit(
                conn,
                reporter_profile_id=reporter_profile_id,
                guest_session_id=guest_session_id,
                is_sos=payload.is_sos,
            )

        # Optional private storage upload (must happen cleanly before persisting DB row)
        photo_url = payload.photo_url
        media_urls = list(payload.media_urls)
        media_metadata = dict(payload.media_metadata)
        if uploaded_image_bytes is not None:
            upload_res = (
                self._storage.upload_guest_incident_image(
                    guest_session_id=guest_session_id,  # type: ignore[arg-type]
                    filename=uploaded_image_filename or "report_image",
                    content_type=uploaded_image_mime_type or "image/jpeg",
                    data=uploaded_image_bytes,
                )
                if is_guest
                else self._storage.upload_private_object(
                    principal=reporter,  # type: ignore[arg-type]
                    bucket_kind="incident_media",
                    filename=uploaded_image_filename or "report_image",
                    content_type=uploaded_image_mime_type or "image/jpeg",
                    data=uploaded_image_bytes,
                )
            )
            photo_ref = f"supabase-storage://{upload_res.bucket}/{upload_res.object_path}"
            photo_url = photo_ref
            if photo_ref not in media_urls:
                media_urls.insert(0, photo_ref)
            dhash_hex = compute_image_dhash_hex(uploaded_image_bytes)
            media_metadata.update(
                {
                    "bucket": upload_res.bucket,
                    "object_path": upload_res.object_path,
                    "content_type": upload_res.content_type,
                    "size_bytes": upload_res.size_bytes,
                    "sha256": upload_res.sha256,
                    "dhash": dhash_hex,
                }
            )
        else:
            dhash_hex = media_metadata.get("dhash")

        now = datetime.now(timezone.utc)
        reported_at = payload.reported_at or now

        # Step 1: Durably persist civilian_reports row BEFORE external intelligence services
        with engine.begin() as conn:
            report_id = conn.execute(
                text(
                    """
                    INSERT INTO public.civilian_reports (
                        reporter_profile_id, client_submission_id, is_sos,
                        raw_title, raw_description, reported_hazard_hint,
                        photo_url, media_urls, media_metadata,
                        location, location_accuracy_m, location_captured_at,
                        location_source, is_last_known_location, location_unavailable,
                        requires_location_assistance, location_uncertainty_note,
                        address_text, ward_or_zone,
                        is_guest_submission, guest_session_id,
                        ingestion_status, reported_at
                    )
                    VALUES (
                        :reporter_profile_id, :client_submission_id, :is_sos,
                        :raw_title, :raw_description,
                        CAST(:hint AS public.hazard_type),
                        :photo_url, CAST(:media_urls AS jsonb), CAST(:media_metadata AS jsonb),
                        CASE WHEN CAST(:lat AS double precision) IS NULL OR CAST(:lon AS double precision) IS NULL THEN NULL
                             ELSE ST_SetSRID(ST_MakePoint(CAST(:lon AS double precision), CAST(:lat AS double precision)), 4326)::geography END,
                        :accuracy_m, :loc_captured_at,
                        :loc_source, :is_last_known, :loc_unavailable,
                        :req_loc_assist, :loc_note,
                        :address_text, :ward_or_zone,
                        :is_guest, :guest_session_id,
                        'received', :reported_at
                    )
                    RETURNING id
                    """
                ),
                {
                    "reporter_profile_id": reporter_profile_id,
                    "client_submission_id": payload.client_submission_id,
                    "is_sos": payload.is_sos,
                    "raw_title": payload.raw_title,
                    "raw_description": payload.raw_description,
                    "hint": payload.incident_category.value if payload.incident_category else None,
                    "photo_url": photo_url,
                    "media_urls": json.dumps(media_urls),
                    "media_metadata": json.dumps(media_metadata),
                    "lat": payload.location.latitude if payload.location else None,
                    "lon": payload.location.longitude if payload.location else None,
                    "accuracy_m": payload.location_accuracy_m,
                    "loc_captured_at": payload.location_captured_at,
                    "loc_source": payload.location_source,
                    "is_last_known": payload.is_last_known_location,
                    "loc_unavailable": payload.location_unavailable,
                    "req_loc_assist": payload.requires_location_assistance,
                    "loc_note": payload.location_uncertainty_note,
                    "address_text": payload.address_text,
                    "ward_or_zone": payload.ward_or_zone,
                    "is_guest": is_guest,
                    "guest_session_id": guest_session_id,
                    "reported_at": reported_at,
                },
            ).scalar_one()

            self._record_processing_event(
                conn,
                civilian_report_id=report_id,
                event_type="report_received",
                actor_profile_id=reporter_profile_id,
                processing_status="received",
                payload={
                    "is_sos": payload.is_sos,
                    "is_guest_submission": is_guest,
                    "location_unavailable": payload.location_unavailable,
                },
            )

        # Step 2: Geospatial validation (approximate Visakhapatnam prototype boundary)
        with engine.connect() as conn:
            policy = self._geo.load_active_policy(conn)
        geospatial = self._geo.assess_point_against_boundary(
            location=payload.location,
            location_accuracy_m=payload.location_accuracy_m,
            location_source=payload.location_source,
            is_last_known_location=payload.is_last_known_location,
            location_unavailable=payload.location_unavailable,
            requires_location_assistance=payload.requires_location_assistance,
            policy=policy,
        )

        # Step 3: Prioritized Incident Delivery (Section 4.3)
        # - One-Tap SOS and category-only already bypass external LLM.
        # - Reliable manual category + media/text dispatches provisional alert IMMEDIATELY and
        #   runs multimodal AI enrichment asynchronously via BackgroundTasks without delaying alerts.
        classification: MultimodalClassificationResult
        defer_llm_enrichment = False
        llm_input = LLMClassificationInput(
            incident_category_hint=payload.incident_category,
            text_description=payload.raw_description or payload.raw_title,
            image_bytes=uploaded_image_bytes,
            image_mime_type=uploaded_image_mime_type,
            image_filename_hint=uploaded_image_filename,
            is_sos=payload.is_sos,
        )
        try:
            with engine.begin() as conn:
                conn.execute(
                    text("UPDATE public.civilian_reports SET ingestion_status = 'processing', last_processed_at = :now WHERE id = :id"),
                    {"now": datetime.now(timezone.utc), "id": report_id},
                )
            if (
                background_tasks is not None
                and not payload.is_sos
                and payload.incident_category is not None
                and payload.incident_category != HazardType.OTHER
                and (uploaded_image_bytes is not None or bool((payload.raw_description or payload.raw_title or "").strip()))
            ):
                defer_llm_enrichment = True
                classification = MultimodalClassificationResult(
                    primary_category=payload.incident_category,
                    secondary_categories=[],
                    severity_hint=SeverityLevel.HIGH,
                    modality=ClassificationModality.HUMAN_OVERRIDE,
                    incident_summary=(
                        (payload.raw_description or payload.raw_title or "").strip()[:240]
                        or f"Provisional {payload.incident_category.value.replace('_', ' ')} alert awaiting optional AI enrichment."
                    ),
                    observed_evidence=["Citizen-selected manual hazard category prioritized for immediate alerting."],
                    evidence_conflicts=[],
                    suggested_capabilities=[],
                    suggested_departments=list(CATEGORY_PRIMARY_DEPARTMENTS.get(payload.incident_category, ())),
                    uncertainty_indicator=0.2,
                    uncertainty_reason="Provisional fast-path using reporter category; multimodal AI enrichment queued.",
                    requires_human_review=False,
                    review_status=ClassificationReviewStatus.AUTO_ACCEPTED,
                    classification_source="provisional_manual_fast_path",
                    provider_name="deterministic-policy",
                    model_name="category-fast-path-v1",
                    is_mock_provider=False,
                    fallback_used=False,
                    latency_ms=0,
                    processed_at=datetime.now(timezone.utc),
                )
            else:
                classification = classify_with_policy_fallback(
                    llm_input,
                    settings=self._settings,
                    provider_override=self._llm_override,
                )
        except Exception as exc:
            logger.exception("Unexpected classification failure for report %s", report_id)
            with engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        UPDATE public.civilian_reports
                        SET ingestion_status = 'processing_failed_recoverable',
                            processing_error = :err,
                            last_processed_at = :now
                        WHERE id = :id
                        """
                    ),
                    {"err": str(exc)[:300], "now": datetime.now(timezone.utc), "id": report_id},
                )
                self._record_processing_event(
                    conn,
                    civilian_report_id=report_id,
                    event_type="classification_failed_recoverable",
                    processing_status="failed_recoverable",
                    error_detail=str(exc)[:300],
                )
            report_row = self._get_report_checked(engine, report_id)
            return ReportSubmissionOutcomeResponse(
                report=report_row,
                geospatial=geospatial,
                classification=None,
                incident=None,
                clustering_decision="deferred_recoverable",
                notifications_created_count=0,
                processing_status=ReportIngestionStatus.PROCESSING_FAILED_RECOVERABLE,
                auto_deploy_triggered=False,
            )

        # Step 4: Transactionally cluster or create incident, then apply A01/A02 deterministic routing
        active_depts = self._active_departments()
        dept_by_code = {d.code: d for d in active_depts}

        with engine.begin() as conn:
            self._clustering.acquire_spatial_clustering_lock(
                conn,
                latitude=payload.location.latitude if payload.location else None,
                longitude=payload.location.longitude if payload.location else None,
            )
            cluster_decision = self._clustering.evaluate_incremental_match(
                conn,
                latitude=payload.location.latitude if payload.location else None,
                longitude=payload.location.longitude if payload.location else None,
                accuracy_m=payload.location_accuracy_m,
                reported_at=reported_at,
                primary_category=classification.primary_category.value,
                report_text=" ".join(
                    p for p in (payload.raw_title, payload.raw_description, classification.incident_summary) if p
                ),
                image_dhash=str(dhash_hex) if dhash_hex else None,
                policy=policy,
            )

            notifications_created = 0
            routing_summary = None

            if cluster_decision.matched_incident_id is not None:
                incident_id = cluster_decision.matched_incident_id
                clustering_label = "associated_existing_incident"
                existing_inc = self._fetch_incident_summary(conn, incident_id)
                assert existing_inc is not None

                conn.execute(
                    text(
                        """
                        INSERT INTO public.incident_report_associations (
                            incident_id, civilian_report_id, link_method,
                            is_primary_report, is_active, confidence_score,
                            provenance_metadata, linked_by_profile_id, linked_at
                        )
                        VALUES (
                            :incident_id, :report_id, 'st_dbscan',
                            FALSE, TRUE, :conf,
                            CAST(:meta AS jsonb), :actor_id, :now
                        )
                        """
                    ),
                    {
                        "incident_id": incident_id,
                        "report_id": report_id,
                        "conf": cluster_decision.compatibility_score,
                        "meta": json.dumps(
                            {
                                "distance_m": cluster_decision.matched_distance_m,
                                "policy_version": cluster_decision.policy_version,
                                "spatial_threshold_m": cluster_decision.spatial_threshold_m,
                                "temporal_window_minutes": cluster_decision.temporal_window_minutes,
                                "reason": cluster_decision.reason,
                            }
                        ),
                        "actor_id": reporter_profile_id,
                        "now": now,
                    },
                )

                # Merge supporting evidence hashes and update report count without re-sending initial alerts
                current_ev = conn.execute(
                    text("SELECT supporting_evidence, secondary_categories FROM public.incidents WHERE id = :id"),
                    {"id": incident_id},
                ).mappings().first()
                merged_ev = dict(current_ev["supporting_evidence"] or {}) if current_ev else {}
                hashes = list(merged_ev.get("image_dhashes", [])) if isinstance(merged_ev.get("image_dhashes"), list) else []
                if dhash_hex and dhash_hex not in hashes:
                    hashes.append(dhash_hex)
                if hashes:
                    merged_ev["image_dhashes"] = hashes
                merged_ev["latest_cluster_reason"] = cluster_decision.reason

                existing_secs = list(current_ev["secondary_categories"] or []) if current_ev else []
                for sec in classification.secondary_categories:
                    if sec.value not in existing_secs and sec.value != existing_inc.hazard_type.value:
                        existing_secs.append(sec.value)

                conn.execute(
                    text(
                        """
                        UPDATE public.incidents
                        SET report_count = report_count + 1,
                            last_reported_at = GREATEST(last_reported_at, :reported_at),
                            supporting_evidence = CAST(:evidence AS jsonb),
                            secondary_categories = CAST(:secondaries AS jsonb),
                            version = version + 1
                        WHERE id = :incident_id
                        """
                    ),
                    {
                        "reported_at": reported_at,
                        "evidence": json.dumps(merged_ev),
                        "secondaries": json.dumps(existing_secs),
                        "incident_id": incident_id,
                    },
                )

                # Persist classification linked to both report and consolidated incident
                self._insert_classification_record(
                    conn,
                    incident_id=incident_id,
                    civilian_report_id=report_id,
                    classification=classification,
                    is_current=False,
                )

                # Only notify NEW departments if the merged report introduces new departmental involvement
                existing_notified_codes = self._existing_notified_department_codes(conn, incident_id)
                candidate_codes = self._determine_initial_department_codes(
                    classification, is_sos=payload.is_sos, active_departments=active_depts
                )
                is_broadcast_mode = self._should_broadcast_all(classification, is_sos=payload.is_sos)
                new_codes = [c for c in candidate_codes if c not in existing_notified_codes]

                if new_codes or (is_broadcast_mode and len(existing_notified_codes) < len(dept_by_code)):
                    routing_summary = self._routing.evaluate(
                        DepartmentRoutingEvaluateRequest(
                            incident_id=incident_id,
                            trigger_source=(
                                RoutingTriggerSource.ONE_TAP_SOS_UNCLASSIFIED
                                if payload.is_sos and classification.primary_category == HazardType.OTHER
                                else (
                                    RoutingTriggerSource.UNIDENTIFIED_FALLBACK
                                    if is_broadcast_mode
                                    else RoutingTriggerSource.AI_CLASSIFICATION
                                )
                            ),
                            initial_department_codes=new_codes or candidate_codes,
                            existing_notified_department_codes=sorted(existing_notified_codes),
                            incident_unidentified=is_broadcast_mode,
                            is_sos_without_details=payload.is_sos and classification.primary_category == HazardType.OTHER,
                            requires_human_review=classification.requires_human_review,
                            reason=f"Additional report clustered with {existing_inc.incident_code}.",
                        ),
                        active_departments=active_depts,
                    )
                    res = persist_routed_notifications_and_audit(
                        conn,
                        routing_summary,
                        incident_title=existing_inc.title,
                        incident_category=classification.primary_category.value,
                        incident_summary=classification.incident_summary,
                        location_metadata=self._build_location_metadata(geospatial),
                        push_delivery_status=(
                            "push_enabled" if self._settings.push_notifications_enabled else "in_app_realtime_only"
                        ),
                    )
                    notifications_created = res["inserted_notifications"]

                self._record_processing_event(
                    conn,
                    incident_id=incident_id,
                    civilian_report_id=report_id,
                    event_type="report_clustered_into_existing",
                    actor_profile_id=reporter_profile_id,
                    provider_name=classification.provider_name,
                    is_mock_provider=classification.is_mock_provider,
                    latency_ms=classification.latency_ms,
                    payload={
                        "matched_incident_code": existing_inc.incident_code,
                        "distance_m": cluster_decision.matched_distance_m,
                        "compatibility_score": cluster_decision.compatibility_score,
                        "cluster_confirmed": cluster_decision.cluster_confirmed,
                    },
                )
            else:
                clustering_label = "created_new_incident"
                is_broadcast_mode = self._should_broadcast_all(classification, is_sos=payload.is_sos)
                initial_codes = self._determine_initial_department_codes(
                    classification, is_sos=payload.is_sos, active_departments=active_depts
                )

                primary_dept_id = (
                    dept_by_code[initial_codes[0]].id
                    if (not is_broadcast_mode and len(initial_codes) >= 1 and initial_codes[0] in dept_by_code)
                    else None
                )
                incident_code = (
                    f"INC-{now.strftime('%Y%m%d-%H%M%S')}-{str(report_id)[:6].upper()}"
                )
                inc_title = self._build_incident_title(payload, classification)
                inc_status = (
                    IncidentStatus.AWAITING_CLAIM
                    if is_broadcast_mode
                    else IncidentStatus.CLASSIFIED
                )
                supporting_evidence = {
                    "observed_evidence": classification.observed_evidence,
                    "suggested_capabilities": classification.suggested_capabilities,
                    "image_dhashes": [dhash_hex] if dhash_hex else [],
                }

                incident_id = conn.execute(
                    text(
                        """
                        INSERT INTO public.incidents (
                            incident_code, primary_department_id, title, summary,
                            hazard_type, secondary_categories, supporting_evidence,
                            severity_level, status,
                            initial_location, centroid_location,
                            location_uncertain, location_uncertainty_m,
                            location_assistance_required, outside_city_boundary,
                            city_boundary_status, is_all_department_broadcast,
                            requires_verification, affected_radius_m,
                            report_count, first_reported_at, last_reported_at
                        )
                        VALUES (
                            :code, :primary_dept_id, :title, :summary,
                            CAST(:hazard AS public.hazard_type),
                            CAST(:secondaries AS jsonb),
                            CAST(:evidence AS jsonb),
                            CAST(:severity AS public.severity_level),
                            CAST(:status AS public.incident_status),
                            CASE WHEN CAST(:lat AS double precision) IS NULL OR CAST(:lon AS double precision) IS NULL THEN NULL
                                 ELSE ST_SetSRID(ST_MakePoint(CAST(:lon AS double precision), CAST(:lat AS double precision)), 4326)::geography END,
                            CASE WHEN CAST(:lat AS double precision) IS NULL OR CAST(:lon AS double precision) IS NULL THEN NULL
                                 ELSE ST_SetSRID(ST_MakePoint(CAST(:lon AS double precision), CAST(:lat AS double precision)), 4326)::geography END,
                            :loc_uncertain, :loc_uncertainty_m,
                            :loc_assist, :outside_boundary,
                            :boundary_status, :is_broadcast,
                            :requires_verify, :radius_m,
                            1, :reported_at, :reported_at
                        )
                        RETURNING id
                        """
                    ),
                    {
                        "code": incident_code,
                        "primary_dept_id": primary_dept_id,
                        "title": inc_title,
                        "summary": classification.incident_summary,
                        "hazard": classification.primary_category.value,
                        "secondaries": json.dumps([s.value for s in classification.secondary_categories]),
                        "evidence": json.dumps(supporting_evidence),
                        "severity": classification.severity_hint.value,
                        "status": inc_status.value,
                        "lat": payload.location.latitude if payload.location else None,
                        "lon": payload.location.longitude if payload.location else None,
                        "loc_uncertain": geospatial.location_uncertain,
                        "loc_uncertainty_m": geospatial.location_uncertainty_m,
                        "loc_assist": geospatial.requires_location_assistance,
                        "outside_boundary": geospatial.outside_city_boundary,
                        "boundary_status": geospatial.city_boundary_status,
                        "is_broadcast": is_broadcast_mode,
                        "requires_verify": bool(
                            is_broadcast_mode
                            or classification.requires_human_review
                            or geospatial.outside_city_boundary
                            or geospatial.location_uncertain
                        ),
                        "radius_m": max(100.0, float(cluster_decision.spatial_threshold_m)),
                        "reported_at": reported_at,
                    },
                ).scalar_one()

                conn.execute(
                    text(
                        """
                        INSERT INTO public.incident_report_associations (
                            incident_id, civilian_report_id, link_method,
                            is_primary_report, is_active, confidence_score,
                            provenance_metadata, linked_by_profile_id, linked_at
                        )
                        VALUES (
                            :incident_id, :report_id, 'st_dbscan',
                            TRUE, TRUE, :conf,
                            CAST(:meta AS jsonb), :actor_id, :now
                        )
                        """
                    ),
                    {
                        "incident_id": incident_id,
                        "report_id": report_id,
                        "conf": round(1.0 - classification.uncertainty_indicator, 4),
                        "meta": json.dumps({"reason": cluster_decision.reason, "policy_version": cluster_decision.policy_version}),
                        "actor_id": reporter_profile_id,
                        "now": now,
                    },
                )

                self._insert_classification_record(
                    conn,
                    incident_id=incident_id,
                    civilian_report_id=report_id,
                    classification=classification,
                    is_current=True,
                )

                trigger_src = (
                    RoutingTriggerSource.ONE_TAP_SOS_UNCLASSIFIED
                    if payload.is_sos and (is_broadcast_mode or not initial_codes)
                    else (
                        RoutingTriggerSource.UNIDENTIFIED_FALLBACK
                        if is_broadcast_mode
                        else RoutingTriggerSource.AI_CLASSIFICATION
                    )
                )
                routing_summary = self._routing.evaluate(
                    DepartmentRoutingEvaluateRequest(
                        incident_id=incident_id,
                        trigger_source=trigger_src,
                        initial_department_codes=[] if is_broadcast_mode else initial_codes,
                        incident_unidentified=is_broadcast_mode,
                        is_sos_without_details=payload.is_sos and is_broadcast_mode,
                        requires_human_review=classification.requires_human_review,
                        reason=classification.incident_summary,
                    ),
                    active_departments=active_depts,
                )
                res = persist_routed_notifications_and_audit(
                    conn,
                    routing_summary,
                    incident_title=inc_title,
                    incident_category=classification.primary_category.value,
                    incident_summary=classification.incident_summary,
                    location_metadata=self._build_location_metadata(geospatial),
                    push_delivery_status=(
                        "push_enabled" if self._settings.push_notifications_enabled else "in_app_realtime_only"
                    ),
                )
                notifications_created = res["inserted_notifications"]

                ResourceInventoryService(self._settings).ensure_requirements_from_templates(
                    conn,
                    incident_id=incident_id,
                    hazard_type=classification.primary_category.value,
                    is_simulated=False,
                    actor_profile_id=reporter_profile_id,
                )

                self._record_processing_event(
                    conn,
                    incident_id=incident_id,
                    civilian_report_id=report_id,
                    event_type="incident_created",
                    actor_profile_id=reporter_profile_id,
                    provider_name=classification.provider_name,
                    is_mock_provider=classification.is_mock_provider,
                    latency_ms=classification.latency_ms,
                    payload={
                        "incident_code": incident_code,
                        "is_broadcast": is_broadcast_mode,
                        "police_auto_alert_applied": routing_summary.police_auto_alert_applied,
                        "final_departments": routing_summary.final_department_codes,
                        "outside_city_boundary": geospatial.outside_city_boundary,
                    },
                )

            final_report_status = (
                ReportIngestionStatus.MANUAL_REVIEW_REQUIRED
                if (classification.requires_human_review or geospatial.requires_location_assistance)
                else ReportIngestionStatus.ROUTED
            )
            conn.execute(
                text(
                    """
                    UPDATE public.civilian_reports
                    SET ingestion_status = CAST(:status AS public.report_ingestion_status),
                        last_processed_at = :now
                    WHERE id = :report_id
                    """
                ),
                {"status": final_report_status.value, "now": datetime.now(timezone.utc), "report_id": report_id},
            )
            self._record_processing_event(
                conn,
                incident_id=incident_id,
                civilian_report_id=report_id,
                event_type=(
                    "provisional_alert_dispatched"
                    if defer_llm_enrichment
                    else ("ai_classified" if not classification.fallback_used else "ai_fallback_classified")
                ),
                provider_name=classification.provider_name,
                is_mock_provider=classification.is_mock_provider,
                latency_ms=classification.latency_ms,
                payload={
                    "primary_category": classification.primary_category.value,
                    "uncertainty_indicator": classification.uncertainty_indicator,
                    "fallback_used": classification.fallback_used,
                    "source": classification.classification_source,
                    "ai_enrichment_deferred": defer_llm_enrichment,
                },
            )

            report_resp = self._fetch_report_by_id(conn, report_id)
            inc_resp = self._fetch_incident_summary(conn, incident_id)

        if defer_llm_enrichment and background_tasks is not None:
            background_tasks.add_task(
                self.enrich_manual_report_with_llm,
                report_id=report_id,
                incident_id=incident_id,
                llm_input=llm_input,
                location_metadata=self._build_location_metadata(geospatial),
            )

        assert report_resp is not None
        return ReportSubmissionOutcomeResponse(
            report=report_resp,
            geospatial=geospatial,
            classification=classification,
            incident=inc_resp,
            clustering_decision=clustering_label,  # type: ignore[arg-type]
            matched_candidate_distance_m=cluster_decision.matched_distance_m,
            routing_summary=routing_summary,
            notifications_created_count=notifications_created,
            processing_status=final_report_status,
            auto_deploy_triggered=False,
        )

    def enrich_manual_report_with_llm(
        self,
        *,
        report_id: UUID,
        incident_id: UUID,
        llm_input: LLMClassificationInput,
        location_metadata: dict[str, Any],
    ) -> None:
        """
        Post-alert multimodal AI enrichment for manual-category reports (Section 4.3).
        Runs without blocking initial department alerts and never removes already-delivered alerts.
        """
        try:
            enriched = classify_with_policy_fallback(
                llm_input,
                settings=self._settings,
                provider_override=self._llm_override,
            )
        except Exception as exc:
            logger.warning("Background AI enrichment failed for report %s: %s", report_id, exc)
            return

        engine = self._require_engine()
        active_depts = self._active_departments()
        with engine.begin() as conn:
            inc = self._fetch_incident_summary(conn, incident_id)
            if inc is None:
                return
            self._insert_classification_record(
                conn,
                incident_id=incident_id,
                civilian_report_id=report_id,
                classification=enriched,
                is_current=True,
            )
            cur_ev = conn.execute(
                text("SELECT supporting_evidence, secondary_categories FROM public.incidents WHERE id = :iid"),
                {"iid": incident_id},
            ).mappings().first()
            ev_dict = dict(cur_ev["supporting_evidence"] or {}) if cur_ev else {}
            ev_dict["ai_enrichment_summary"] = enriched.incident_summary
            if enriched.evidence_conflicts:
                ev_dict["ai_evidence_conflicts"] = enriched.evidence_conflicts

            sec_list = list(cur_ev["secondary_categories"] or []) if cur_ev else []
            for sec in enriched.secondary_categories:
                if sec.value not in sec_list and sec.value != inc.hazard_type.value:
                    sec_list.append(sec.value)

            needs_review = bool(
                enriched.requires_human_review
                or enriched.evidence_conflicts
                or inc.requires_verification
            )
            conn.execute(
                text(
                    """
                    UPDATE public.incidents
                    SET supporting_evidence = CAST(:ev AS jsonb),
                        secondary_categories = CAST(:sec AS jsonb),
                        requires_verification = :req_v,
                        version = version + 1
                    WHERE id = :iid
                    """
                ),
                {
                    "ev": json.dumps(ev_dict),
                    "sec": json.dumps(sec_list),
                    "req_v": needs_review,
                    "iid": incident_id,
                },
            )

            # Route only newly identified additional departments safely via A01/A02
            existing_codes = self._existing_notified_department_codes(conn, incident_id)
            candidate_codes = self._determine_initial_department_codes(
                enriched, is_sos=False, active_departments=active_depts
            )
            new_codes = [c for c in candidate_codes if c not in existing_codes]
            if new_codes:
                routing = self._routing.evaluate(
                    DepartmentRoutingEvaluateRequest(
                        incident_id=incident_id,
                        trigger_source=RoutingTriggerSource.AI_CLASSIFICATION,
                        initial_department_codes=new_codes,
                        existing_notified_department_codes=sorted(existing_codes),
                        requires_human_review=needs_review,
                        reason=f"Background AI enrichment update: {enriched.incident_summary}",
                    ),
                    active_departments=active_depts,
                )
                persist_routed_notifications_and_audit(
                    conn,
                    routing,
                    incident_title=inc.title,
                    incident_category=enriched.primary_category.value,
                    incident_summary=enriched.incident_summary,
                    location_metadata=location_metadata,
                    push_delivery_status=(
                        "push_enabled" if self._settings.push_notifications_enabled else "in_app_realtime_only"
                    ),
                )

            self._record_processing_event(
                conn,
                incident_id=incident_id,
                civilian_report_id=report_id,
                event_type="ai_enrichment_completed",
                provider_name=enriched.provider_name,
                is_mock_provider=enriched.is_mock_provider,
                latency_ms=enriched.latency_ms,
                payload={
                    "primary_category": enriched.primary_category.value,
                    "requires_human_review": needs_review,
                    "evidence_conflicts": enriched.evidence_conflicts,
                    "new_departments_added": new_codes,
                },
            )

    # ------------------------------------------------------------------
    # Civilian Report Queries (Strictly Caller-Scoped)
    # ------------------------------------------------------------------

    def list_my_reports(
        self,
        *,
        reporter: AuthenticatedPrincipal | GuestPrincipal,
        limit: int = 50,
        offset: int = 0,
    ) -> list[CivilianReportResponse]:
        engine = self._require_engine()
        with engine.connect() as conn:
            if isinstance(reporter, GuestPrincipal):
                rows = conn.execute(
                    text(
                        """
                        SELECT r.*, ST_Y(r.location::geometry) AS lat, ST_X(r.location::geometry) AS lon,
                               ira.incident_id AS linked_incident_id
                        FROM public.civilian_reports r
                        LEFT JOIN public.incident_report_associations ira
                          ON ira.civilian_report_id = r.id AND ira.is_active = TRUE
                        WHERE r.is_guest_submission = TRUE AND r.guest_session_id = :gsid
                        ORDER BY r.reported_at DESC
                        LIMIT :limit OFFSET :offset
                        """
                    ),
                    {"gsid": reporter.guest_session_id, "limit": limit, "offset": offset},
                ).mappings().all()
            else:
                rows = conn.execute(
                    text(
                        """
                        SELECT r.*, ST_Y(r.location::geometry) AS lat, ST_X(r.location::geometry) AS lon,
                               ira.incident_id AS linked_incident_id
                        FROM public.civilian_reports r
                        LEFT JOIN public.incident_report_associations ira
                          ON ira.civilian_report_id = r.id AND ira.is_active = TRUE
                        WHERE r.reporter_profile_id = :pid
                        ORDER BY r.reported_at DESC
                        LIMIT :limit OFFSET :offset
                        """
                    ),
                    {"pid": reporter.profile_id, "limit": limit, "offset": offset},
                ).mappings().all()
        return [self._row_to_report_response(dict(r)) for r in rows]

    def get_my_report(
        self,
        *,
        report_id: UUID,
        reporter: AuthenticatedPrincipal | GuestPrincipal,
    ) -> CivilianReportResponse:
        engine = self._require_engine()
        with engine.connect() as conn:
            report = self._fetch_report_by_id(conn, report_id)
        if report is None:
            raise NotFoundError("Civilian report not found.")
        self._assert_report_owner(report, reporter=reporter)
        return report

    # ------------------------------------------------------------------
    # Departmental Incident Inbox, Claiming, Verification, Correction
    # ------------------------------------------------------------------

    def list_department_inbox(
        self,
        *,
        principal: AuthenticatedPrincipal,
        status_filter: str | None = None,
        unclaimed_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> IncidentInboxResponse:
        engine = self._require_engine()
        self._require_department_or_admin(principal)
        dept_id = principal.department_id
        is_admin = principal.role_code == "system_admin"

        with engine.connect() as conn:
            where_clauses = ["i.status <> 'duplicate_merged'"]
            params: dict[str, Any] = {"limit": limit, "offset": offset}
            if not is_admin:
                where_clauses.append(
                    """
                    (
                        i.primary_department_id = :dept_id
                        OR i.is_all_department_broadcast = TRUE
                        OR EXISTS (
                            SELECT 1 FROM public.incident_department_states ids
                            WHERE ids.incident_id = i.id AND ids.department_id = :dept_id
                        )
                        OR EXISTS (
                            SELECT 1 FROM public.supporting_department_assignments sda
                            WHERE sda.incident_id = i.id AND sda.department_id = :dept_id
                        )
                        OR EXISTS (
                            SELECT 1 FROM public.incident_claims ic
                            WHERE ic.incident_id = i.id AND ic.department_id = :dept_id AND ic.claim_status = 'active'
                        )
                    )
                    """
                )
                params["dept_id"] = dept_id
            if status_filter:
                where_clauses.append("i.status::text = :status_filter")
                params["status_filter"] = status_filter
            if unclaimed_only:
                where_clauses.append(
                    "i.is_all_department_broadcast = TRUE AND NOT EXISTS (SELECT 1 FROM public.incident_claims ic2 WHERE ic2.incident_id = i.id AND ic2.claim_status = 'active')"
                )

            where_sql = " AND ".join(where_clauses)
            rows = conn.execute(
                text(
                    f"""
                    SELECT
                        i.*,
                        ST_Y(i.centroid_location::geometry) AS lat,
                        ST_X(i.centroid_location::geometry) AS lon,
                        ST_Y(i.initial_location::geometry) AS init_lat,
                        ST_X(i.initial_location::geometry) AS init_lon,
                        ic.id AS claim_id,
                        ic.department_id AS claim_dept_id,
                        ic.claimed_by_profile_id AS claim_profile_id,
                        ic.claim_status::text AS claim_status,
                        ic.claim_notes,
                        ic.claimed_at,
                        ic.released_at,
                        lead_d.code AS lead_dept_code,
                        lead_d.name AS lead_dept_name,
                        ids.id AS viewer_state_id,
                        ids.responsibility_role AS viewer_role,
                        ids.is_lead AS viewer_is_lead,
                        ids.is_auto_notified AS viewer_auto_notified,
                        ids.notification_reason AS viewer_reason,
                        ids.routing_rule_code AS viewer_rule_code,
                        ids.acknowledged_at AS viewer_ack_at,
                        ids.acknowledged_by_profile_id AS viewer_ack_by,
                        ids.created_at AS viewer_state_created_at,
                        ids.updated_at AS viewer_state_updated_at
                    FROM public.incidents i
                    LEFT JOIN public.incident_claims ic
                      ON ic.incident_id = i.id AND ic.claim_status = 'active'
                    LEFT JOIN public.departments lead_d
                      ON lead_d.id = COALESCE(ic.department_id, i.primary_department_id)
                    LEFT JOIN public.incident_department_states ids
                      ON ids.incident_id = i.id AND ids.department_id = :viewer_dept_id
                    WHERE {where_sql}
                    ORDER BY i.last_reported_at DESC
                    LIMIT :limit OFFSET :offset
                    """
                ),
                {**params, "viewer_dept_id": dept_id},
            ).mappings().all()

            items: list[IncidentInboxItem] = []
            unclaimed_broadcast = 0
            unacknowledged = 0
            for r in rows:
                inc = self._row_to_incident_summary(dict(r))
                claim = (
                    IncidentClaimResponse(
                        id=r["claim_id"],
                        incident_id=r["id"],
                        department_id=r["claim_dept_id"],
                        claimed_by_profile_id=r["claim_profile_id"],
                        claim_status=r["claim_status"],
                        claim_notes=r["claim_notes"],
                        claimed_at=r["claimed_at"],
                        released_at=r["released_at"],
                    )
                    if r["claim_id"] is not None
                    else None
                )
                dept_state = (
                    IncidentDepartmentStateResponse(
                        id=r["viewer_state_id"],
                        incident_id=r["id"],
                        department_id=dept_id,  # type: ignore[arg-type]
                        department_code=principal.department_code or "",
                        department_name=principal.department_name or "",
                        responsibility_role=r["viewer_role"],
                        is_lead=bool(r["viewer_is_lead"]),
                        is_auto_notified=bool(r["viewer_auto_notified"]),
                        notification_reason=r["viewer_reason"],
                        routing_rule_code=r["viewer_rule_code"],
                        acknowledged_at=r["viewer_ack_at"],
                        acknowledged_by_profile_id=r["viewer_ack_by"],
                        created_at=r["viewer_state_created_at"],
                        updated_at=r["viewer_state_updated_at"],
                    )
                    if r["viewer_state_id"] is not None and dept_id is not None
                    else None
                )
                clf = self._fetch_current_classification(conn, r["id"])
                needs_claim = bool(inc.is_all_department_broadcast and claim is None)
                if needs_claim:
                    unclaimed_broadcast += 1
                if dept_state is None or dept_state.acknowledged_at is None:
                    unacknowledged += 1
                items.append(
                    IncidentInboxItem(
                        incident=inc,
                        department_state=dept_state,
                        lead_department_id=(r["claim_dept_id"] or inc.primary_department_id),
                        lead_department_code=r["lead_dept_code"],
                        lead_department_name=r["lead_dept_name"],
                        active_claim=claim,
                        current_classification=clf,
                        notification_reason=r["viewer_reason"],
                        routing_rule_code=r["viewer_rule_code"],
                        is_auto_notified_to_viewer=bool(r["viewer_auto_notified"]),
                        requires_claim_action=needs_claim,
                        report_count=inc.report_count,
                        acknowledged_by_viewer=bool(dept_state and dept_state.acknowledged_at is not None),
                    )
                )

        return IncidentInboxResponse(
            items=items,
            total_count=len(items),
            unclaimed_broadcast_count=unclaimed_broadcast,
            unacknowledged_count=unacknowledged,
        )

    def get_incident_detail(
        self,
        *,
        incident_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> IncidentDetailResponse:
        engine = self._require_engine()
        self._require_department_or_admin(principal)
        with engine.connect() as conn:
            self._assert_department_can_access_incident(conn, incident_id=incident_id, principal=principal)
            incident = self._fetch_incident_summary(conn, incident_id)
            if incident is None:
                raise NotFoundError("Incident not found.")

            dept_states = self._fetch_department_states(conn, incident_id)
            claim = self._fetch_active_claim(conn, incident_id)
            support = self._fetch_supporting_assignments(conn, incident_id)
            clf = self._fetch_current_classification(conn, incident_id)
            events = self._fetch_processing_events(conn, incident_id=incident_id, limit=50)

            assoc_rows = conn.execute(
                text(
                    """
                    SELECT ira.*, r.*, ST_Y(r.location::geometry) AS lat, ST_X(r.location::geometry) AS lon,
                           ira.incident_id AS linked_incident_id
                    FROM public.incident_report_associations ira
                    JOIN public.civilian_reports r ON r.id = ira.civilian_report_id
                    WHERE ira.incident_id = :inc_id AND ira.is_active = TRUE
                    ORDER BY ira.is_primary_report DESC, ira.linked_at ASC
                    """
                ),
                {"inc_id": incident_id},
            ).mappings().all()

            associated: list[AssociatedReportDetail] = []
            for row in assoc_rows:
                rep = self._row_to_report_response(dict(row))
                signed_url = self._maybe_sign_report_photo(principal=principal, report=rep)
                meta = row["provenance_metadata"] or {}
                if isinstance(meta, str):
                    meta = json.loads(meta)
                associated.append(
                    AssociatedReportDetail(
                        report=rep,
                        link_method=row["link_method"],
                        is_primary_report=bool(row["is_primary_report"]),
                        is_active=bool(row["is_active"]),
                        confidence_score=float(row["confidence_score"]) if row["confidence_score"] is not None else None,
                        provenance_metadata=meta if isinstance(meta, dict) else {},
                        linked_at=row["linked_at"],
                        signed_photo_url=signed_url,
                    )
                )

        return IncidentDetailResponse(
            incident=incident,
            department_states=dept_states,
            active_claim=claim,
            supporting_assignments=support,
            current_classification=clf,
            associated_reports=associated,
            processing_events=events,
        )

    def claim_incident(
        self,
        *,
        incident_id: UUID,
        principal: AuthenticatedPrincipal,
        claim_notes: str | None = None,
    ) -> IncidentClaimResponse:
        engine = self._require_engine()
        self._require_department_or_admin(principal)
        if principal.department_id is None:
            raise ForbiddenError("Department membership is required to claim an incident.")

        with engine.begin() as conn:
            self._assert_department_can_access_incident(conn, incident_id=incident_id, principal=principal)
            inc = self._fetch_incident_summary(conn, incident_id)
            if inc is None:
                raise NotFoundError("Incident not found.")

            # Atomic race-safe claim using uq_active_incident_claim partial unique index
            claim_row = conn.execute(
                text(
                    """
                    INSERT INTO public.incident_claims (
                        incident_id, department_id, claimed_by_profile_id, claim_status, claim_notes
                    )
                    VALUES (:incident_id, :dept_id, :profile_id, 'active', :notes)
                    ON CONFLICT (incident_id) WHERE claim_status = 'active' DO NOTHING
                    RETURNING *
                    """
                ),
                {
                    "incident_id": incident_id,
                    "dept_id": principal.department_id,
                    "profile_id": principal.profile_id,
                    "notes": claim_notes,
                },
            ).mappings().first()

            if claim_row is None:
                existing = self._fetch_active_claim(conn, incident_id)
                raise ConflictError(
                    f"Incident is already claimed by department {existing.department_id if existing else 'another authority'}."
                )

            conn.execute(
                text(
                    """
                    UPDATE public.incidents
                    SET primary_department_id = :dept_id,
                        status = 'claimed',
                        version = version + 1
                    WHERE id = :incident_id
                    """
                ),
                {"dept_id": principal.department_id, "incident_id": incident_id},
            )

            # Promote claiming department to lead & acknowledge simultaneously
            conn.execute(
                text(
                    """
                    INSERT INTO public.incident_department_states (
                        incident_id, department_id, responsibility_role, is_lead,
                        notification_reason, routing_rule_code, acknowledged_at, acknowledged_by_profile_id
                    )
                    VALUES (
                        :incident_id, :dept_id, 'claimed_lead', TRUE,
                        'Department claimed operational lead ownership.', 'INCIDENT_CLAIM_OWNERSHIP',
                        :now, :profile_id
                    )
                    ON CONFLICT (incident_id, department_id)
                    DO UPDATE SET
                        responsibility_role = 'claimed_lead',
                        is_lead = TRUE,
                        acknowledged_at = COALESCE(public.incident_department_states.acknowledged_at, :now),
                        acknowledged_by_profile_id = COALESCE(public.incident_department_states.acknowledged_by_profile_id, :profile_id)
                    """
                ),
                {
                    "incident_id": incident_id,
                    "dept_id": principal.department_id,
                    "now": datetime.now(timezone.utc),
                    "profile_id": principal.profile_id,
                },
            )

            # Notify all other active/participating departments of the claim (Section 10 & 11)
            other_depts = self._departments_to_notify_after_claim(conn, incident_id, principal.department_id)
            claim_id = claim_row["id"]
            claimer_name = principal.department_name or principal.department_code or str(principal.department_id)
            for other_id in other_depts:
                dedup_key = build_notification_dedup_key(
                    incident_id=incident_id,
                    department_id=other_id,
                    stage=f"claimed:{claim_id}",
                )
                conn.execute(
                    text(
                        """
                        INSERT INTO public.notifications (
                            recipient_department_id, alert_scope, notification_type, severity,
                            title, body, entity_type, entity_id,
                            notification_reason, routing_rule_code,
                            triggered_by_department_id, deduplication_key,
                            auto_deploy_triggered, delivery_channel,
                            incident_category, incident_summary, push_delivery_status
                        )
                        VALUES (
                            :dept_id, 'claim_notification', 'incident.claimed', 'info',
                            :title, :body, 'incident', :incident_id,
                            :reason, 'INCIDENT_CLAIM_OWNERSHIP',
                            :by_dept, :dedup_key, FALSE, 'realtime',
                            :category, :summary, :push_status
                        )
                        ON CONFLICT (deduplication_key) WHERE deduplication_key IS NOT NULL DO NOTHING
                        """
                    ),
                    {
                        "dept_id": other_id,
                        "title": f"Incident {inc.incident_code} claimed by {claimer_name}",
                        "body": f"{claimer_name} claimed lead ownership of incident {inc.incident_code}.",
                        "incident_id": incident_id,
                        "reason": f"Incident claimed by {claimer_name}; other departments informed.",
                        "by_dept": principal.department_id,
                        "dedup_key": dedup_key,
                        "category": inc.hazard_type.value,
                        "summary": inc.summary,
                        "push_status": (
                            "push_enabled" if self._settings.push_notifications_enabled else "in_app_realtime_only"
                        ),
                    },
                )

            self._record_processing_event(
                conn,
                incident_id=incident_id,
                event_type="incident_responsibility_changed",
                actor_profile_id=principal.profile_id,
                department_id=principal.department_id,
                payload={"claimed_by_department_id": str(principal.department_id), "claim_id": str(claim_id)},
            )
            self._record_audit(
                conn,
                principal=principal,
                action="incident.claimed",
                entity_type="incident",
                entity_id=incident_id,
                after_state={"lead_department_id": str(principal.department_id), "status": "claimed"},
                metadata={"claim_id": str(claim_id), "claim_notes": claim_notes},
            )

        return IncidentClaimResponse(
            id=claim_row["id"],
            incident_id=claim_row["incident_id"],
            department_id=claim_row["department_id"],
            claimed_by_profile_id=claim_row["claimed_by_profile_id"],
            claim_status=claim_row["claim_status"],
            claim_notes=claim_row["claim_notes"],
            claimed_at=claim_row["claimed_at"],
            released_at=claim_row["released_at"],
        )

    def acknowledge_incident(
        self,
        *,
        incident_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> IncidentDepartmentStateResponse:
        engine = self._require_engine()
        self._require_department_or_admin(principal)
        if principal.department_id is None:
            raise ForbiddenError("Department membership is required to acknowledge an incident alert.")

        now = datetime.now(timezone.utc)
        with engine.begin() as conn:
            self._assert_department_can_access_incident(conn, incident_id=incident_id, principal=principal)
            row = conn.execute(
                text(
                    """
                    INSERT INTO public.incident_department_states (
                        incident_id, department_id, responsibility_role,
                        acknowledged_at, acknowledged_by_profile_id
                    )
                    VALUES (:incident_id, :dept_id, 'supporting', :now, :pid)
                    ON CONFLICT (incident_id, department_id)
                    DO UPDATE SET
                        acknowledged_at = COALESCE(public.incident_department_states.acknowledged_at, :now),
                        acknowledged_by_profile_id = COALESCE(public.incident_department_states.acknowledged_by_profile_id, :pid)
                    RETURNING id
                    """
                ),
                {"incident_id": incident_id, "dept_id": principal.department_id, "now": now, "pid": principal.profile_id},
            ).scalar_one()

            conn.execute(
                text(
                    """
                    UPDATE public.notifications
                    SET is_read = TRUE,
                        read_at = COALESCE(read_at, :now),
                        acknowledged_at = COALESCE(acknowledged_at, :now),
                        acknowledged_by_profile_id = COALESCE(acknowledged_by_profile_id, :pid)
                    WHERE entity_type = 'incident'
                      AND entity_id = :incident_id
                      AND recipient_department_id = :dept_id
                    """
                ),
                {"now": now, "pid": principal.profile_id, "incident_id": incident_id, "dept_id": principal.department_id},
            )
            self._record_audit(
                conn,
                principal=principal,
                action="incident.acknowledged",
                entity_type="incident",
                entity_id=incident_id,
                after_state={"acknowledged_by_department_id": str(principal.department_id)},
            )
            states = self._fetch_department_states(conn, incident_id)

        match = next((s for s in states if s.id == row), None)
        assert match is not None
        return match

    def verify_incident(
        self,
        *,
        incident_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: IncidentVerifyRequest,
    ) -> IncidentSummary:
        engine = self._require_engine()
        self._require_department_or_admin(principal)
        now = datetime.now(timezone.utc)
        with engine.begin() as conn:
            self._assert_department_can_access_incident(conn, incident_id=incident_id, principal=principal)
            conn.execute(
                text(
                    """
                    UPDATE public.incidents
                    SET requires_verification = FALSE,
                        verified_by_profile_id = :pid,
                        verified_at = :now,
                        verification_notes = :notes,
                        severity_level = COALESCE(CAST(:sev AS public.severity_level), severity_level),
                        estimated_affected_people = COALESCE(:affected, estimated_affected_people),
                        version = version + 1
                    WHERE id = :incident_id
                    """
                ),
                {
                    "pid": principal.profile_id,
                    "now": now,
                    "notes": payload.verification_notes,
                    "sev": payload.severity_level.value if payload.severity_level else None,
                    "affected": payload.estimated_affected_people,
                    "incident_id": incident_id,
                },
            )
            self._record_processing_event(
                conn,
                incident_id=incident_id,
                event_type="incident_verification_changed",
                actor_profile_id=principal.profile_id,
                department_id=principal.department_id,
                payload={
                    "verified": True,
                    "notes": payload.verification_notes,
                    "severity_level": payload.severity_level.value if payload.severity_level else None,
                    "estimated_affected_people": payload.estimated_affected_people,
                },
            )
            self._record_audit(
                conn,
                principal=principal,
                action="incident.verified",
                entity_type="incident",
                entity_id=incident_id,
                after_state={"requires_verification": False, "verification_notes": payload.verification_notes},
            )
            summary = self._fetch_incident_summary(conn, incident_id)
        assert summary is not None
        return summary

    def correct_incident_location(
        self,
        *,
        incident_id: UUID,
        principal: AuthenticatedPrincipal,
        corrected_location: GeoPoint,
        correction_reason: str,
    ) -> IncidentSummary:
        engine = self._require_engine()
        self._require_department_or_admin(principal)
        geo_eval = self._geo.assess_point_against_boundary(
            location=corrected_location,
            location_accuracy_m=5.0,
            location_source="dispatcher_correction",
            is_last_known_location=False,
            location_unavailable=False,
            requires_location_assistance=False,
        )
        now = datetime.now(timezone.utc)
        with engine.begin() as conn:
            self._assert_department_can_access_incident(conn, incident_id=incident_id, principal=principal)
            conn.execute(
                text(
                    """
                    UPDATE public.incidents
                    SET centroid_location = ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                        location_uncertain = FALSE,
                        location_assistance_required = FALSE,
                        location_uncertainty_m = 5.0,
                        outside_city_boundary = :outside_boundary,
                        city_boundary_status = :boundary_status,
                        location_corrected_by_profile_id = :pid,
                        location_corrected_at = :now,
                        location_correction_reason = :reason,
                        version = version + 1
                    WHERE id = :incident_id
                    """
                ),
                {
                    "lon": corrected_location.longitude,
                    "lat": corrected_location.latitude,
                    "outside_boundary": geo_eval.outside_city_boundary,
                    "boundary_status": geo_eval.city_boundary_status,
                    "pid": principal.profile_id,
                    "now": now,
                    "reason": correction_reason,
                    "incident_id": incident_id,
                },
            )
            self._record_processing_event(
                conn,
                incident_id=incident_id,
                event_type="incident_location_changed",
                actor_profile_id=principal.profile_id,
                department_id=principal.department_id,
                payload={
                    "latitude": corrected_location.latitude,
                    "longitude": corrected_location.longitude,
                    "reason": correction_reason,
                },
            )
            self._record_audit(
                conn,
                principal=principal,
                action="incident.location_corrected",
                entity_type="incident",
                entity_id=incident_id,
                after_state={"latitude": corrected_location.latitude, "longitude": corrected_location.longitude},
                metadata={"reason": correction_reason},
            )
            summary = self._fetch_incident_summary(conn, incident_id)
        assert summary is not None
        return summary

    def override_incident_classification(
        self,
        *,
        incident_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: IncidentClassificationOverrideRequest,
    ) -> IncidentSummary:
        engine = self._require_engine()
        self._require_department_or_admin(principal)
        active_depts = self._active_departments()
        with engine.begin() as conn:
            self._assert_department_can_access_incident(conn, incident_id=incident_id, principal=principal)
            conn.execute(
                text(
                    """
                    UPDATE public.incident_classifications
                    SET is_current = FALSE
                    WHERE incident_id = :incident_id AND is_current = TRUE
                    """
                ),
                {"incident_id": incident_id},
            )
            now = datetime.now(timezone.utc)
            conn.execute(
                text(
                    """
                    INSERT INTO public.incident_classifications (
                        incident_id, primary_category, hazard_type, secondary_categories,
                        severity_level, modality, confidence_score,
                        model_name, model_version, incident_summary,
                        supporting_evidence, recommended_departments,
                        review_status, requires_human_review,
                        classification_source, provider_name, is_mock_provider,
                        is_current, classified_by_profile_id, classified_at
                    )
                    VALUES (
                        :incident_id,
                        CAST(:primary_cat AS public.hazard_type),
                        CAST(:primary_cat AS public.hazard_type),
                        CAST(:secondaries AS jsonb),
                        CAST(:severity AS public.severity_level),
                        'human_override',
                        1.0,
                        'human-dispatcher', 'manual-v1', :summary,
                        CAST(:evidence AS jsonb),
                        CAST(:rec_depts AS jsonb),
                        'human_overridden', FALSE,
                        'human_override', 'human-dispatcher', FALSE,
                        TRUE, :pid, :now
                    )
                    """
                ),
                {
                    "incident_id": incident_id,
                    "primary_cat": payload.primary_category.value,
                    "secondaries": json.dumps([c.value for c in payload.secondary_categories]),
                    "severity": payload.severity_level.value,
                    "summary": f"Human classification override: {payload.reason}",
                    "evidence": json.dumps({"override_reason": payload.reason}),
                    "rec_depts": json.dumps(
                        self._codes_for_hazard_categories(
                            [payload.primary_category], active_departments=active_depts
                        )
                    ),
                    "pid": principal.profile_id,
                    "now": now,
                },
            )
            conn.execute(
                text(
                    """
                    UPDATE public.incidents
                    SET hazard_type = CAST(:primary_cat AS public.hazard_type),
                        secondary_categories = CAST(:secondaries AS jsonb),
                        severity_level = CAST(:severity AS public.severity_level),
                        status = CASE WHEN status = 'awaiting_claim' THEN 'classified'::public.incident_status ELSE status END,
                        version = version + 1
                    WHERE id = :incident_id
                    """
                ),
                {
                    "primary_cat": payload.primary_category.value,
                    "secondaries": json.dumps([c.value for c in payload.secondary_categories]),
                    "severity": payload.severity_level.value,
                    "incident_id": incident_id,
                },
            )

            if payload.re_evaluate_routing:
                existing_notified = self._existing_notified_department_codes(conn, incident_id)
                codes = self._codes_for_hazard_categories(
                    [payload.primary_category, *payload.secondary_categories],
                    active_departments=active_depts,
                )
                if codes:
                    plan = self._routing.evaluate(
                        DepartmentRoutingEvaluateRequest(
                            incident_id=incident_id,
                            trigger_source=RoutingTriggerSource.MANUAL_DEPARTMENT_ROUTING,
                            initial_department_codes=codes,
                            existing_notified_department_codes=sorted(existing_notified),
                            reason=f"Classification corrected to {payload.primary_category.value}: {payload.reason}",
                        ),
                        active_departments=active_depts,
                    )
                    persist_routed_notifications_and_audit(
                        conn,
                        plan,
                        incident_title=f"Classification Update — {payload.primary_category.value.replace('_', ' ').title()}",
                        incident_category=payload.primary_category.value,
                        incident_summary=payload.reason,
                    )

            self._record_processing_event(
                conn,
                incident_id=incident_id,
                event_type="incident_classification_changed",
                actor_profile_id=principal.profile_id,
                department_id=principal.department_id,
                payload={
                    "primary_category": payload.primary_category.value,
                    "severity_level": payload.severity_level.value,
                    "reason": payload.reason,
                },
            )
            self._record_audit(
                conn,
                principal=principal,
                action="incident.classification_overridden",
                entity_type="incident",
                entity_id=incident_id,
                after_state={"hazard_type": payload.primary_category.value, "severity_level": payload.severity_level.value},
                metadata={"reason": payload.reason},
            )
            summary = self._fetch_incident_summary(conn, incident_id)
        assert summary is not None
        return summary

    def request_supporting_department(
        self,
        *,
        incident_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: SupportingDepartmentNotifyRequest,
    ) -> dict[str, Any]:
        engine = self._require_engine()
        self._require_department_or_admin(principal)
        active_depts = self._active_departments()
        dept_by_id = {d.id: d for d in active_depts}
        target_dept = dept_by_id.get(payload.department_id)
        if target_dept is None:
            raise ValidationFailedError("Requested supporting department is not active or does not exist.")

        with engine.begin() as conn:
            self._assert_department_can_access_incident(conn, incident_id=incident_id, principal=principal)
            inc = self._fetch_incident_summary(conn, incident_id)
            if inc is None:
                raise NotFoundError("Incident not found.")
            existing_notified = self._existing_notified_department_codes(conn, incident_id)

            conn.execute(
                text(
                    """
                    INSERT INTO public.supporting_department_assignments (
                        incident_id, department_id, assigned_by_department_id,
                        assigned_by_profile_id, support_role, assignment_status,
                        is_auto_notified, notification_reason, routing_rule_code, notes
                    )
                    VALUES (
                        :incident_id, :dept_id, :by_dept_id, :by_profile_id,
                        :support_role, 'requested', FALSE, :reason,
                        'INTERDEPARTMENTAL_ASSISTANCE_ROUTING', :notes
                    )
                    ON CONFLICT (incident_id, department_id, support_role)
                        WHERE assignment_status IN ('requested', 'accepted', 'active')
                    DO NOTHING
                    """
                ),
                {
                    "incident_id": incident_id,
                    "dept_id": target_dept.id,
                    "by_dept_id": principal.department_id,
                    "by_profile_id": principal.profile_id,
                    "support_role": payload.support_role,
                    "reason": f"Supporting department requested for '{payload.support_role}'.",
                    "notes": payload.notes,
                },
            )

            # Evaluate through centralized A01/A02 deterministic routing policy!
            # Wait: requesting Fire or Transport MUST automatically notify Police too if not already notified.
            plan = self._routing.evaluate(
                DepartmentRoutingEvaluateRequest(
                    incident_id=incident_id,
                    trigger_source=RoutingTriggerSource.INTERDEPARTMENTAL_ASSISTANCE,
                    initial_department_codes=[target_dept.code],
                    existing_notified_department_codes=sorted(existing_notified),
                    requesting_department_code=principal.department_code,
                    assistance_request_id=uuid4(),
                    reason=f"Supporting assistance requested ({payload.support_role}): {payload.notes or ''}",
                ),
                active_departments=active_depts,
            )
            persist_stats = persist_routed_notifications_and_audit(
                conn,
                plan,
                incident_title=f"Support Request — {inc.incident_code}",
                incident_category=inc.hazard_type.value,
                incident_summary=inc.summary,
            )
            self._record_processing_event(
                conn,
                incident_id=incident_id,
                event_type="incident_responsibility_changed",
                actor_profile_id=principal.profile_id,
                department_id=principal.department_id,
                payload={
                    "requested_department_code": target_dept.code,
                    "support_role": payload.support_role,
                    "final_routed_codes": plan.final_department_codes,
                    "police_auto_alert_applied": plan.police_auto_alert_applied,
                },
            )
        return {
            "incident_id": str(incident_id),
            "routing_plan": plan,
            "persistence": persist_stats,
        }

    # ------------------------------------------------------------------
    # Clustering Corrections: Merge, Split, Reassociate
    # ------------------------------------------------------------------

    def merge_incidents(
        self,
        *,
        target_incident_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: IncidentMergeRequest,
    ) -> IncidentSummary:
        engine = self._require_engine()
        self._require_department_or_admin(principal)
        with engine.begin() as conn:
            self._assert_department_can_access_incident(conn, incident_id=target_incident_id, principal=principal)
            moved = self._clustering.merge_incidents(
                conn,
                target_incident_id=target_incident_id,
                source_incident_ids=payload.source_incident_ids,
                actor_profile_id=principal.profile_id,
                reason=payload.reason,
            )
            self._record_processing_event(
                conn,
                incident_id=target_incident_id,
                event_type="incident_merged",
                actor_profile_id=principal.profile_id,
                department_id=principal.department_id,
                payload={
                    "source_incident_ids": [str(s) for s in payload.source_incident_ids],
                    "moved_reports": moved,
                    "reason": payload.reason,
                },
            )
            self._record_audit(
                conn,
                principal=principal,
                action="incident.merged",
                entity_type="incident",
                entity_id=target_incident_id,
                after_state={"moved_reports": moved, "source_incident_ids": [str(s) for s in payload.source_incident_ids]},
                metadata={"reason": payload.reason},
            )
            summary = self._fetch_incident_summary(conn, target_incident_id)
        assert summary is not None
        return summary

    def split_incident(
        self,
        *,
        source_incident_id: UUID,
        principal: AuthenticatedPrincipal,
        payload: IncidentSplitRequest,
    ) -> IncidentSummary:
        engine = self._require_engine()
        self._require_department_or_admin(principal)
        with engine.begin() as conn:
            self._assert_department_can_access_incident(conn, incident_id=source_incident_id, principal=principal)
            new_inc_id = self._clustering.split_incident(
                conn,
                source_incident_id=source_incident_id,
                report_ids=payload.report_ids,
                actor_profile_id=principal.profile_id,
                reason=payload.reason,
                new_title=payload.new_title,
                new_primary_category=payload.new_primary_category.value if payload.new_primary_category else None,
            )
            self._record_processing_event(
                conn,
                incident_id=new_inc_id,
                event_type="incident_split",
                actor_profile_id=principal.profile_id,
                department_id=principal.department_id,
                payload={
                    "source_incident_id": str(source_incident_id),
                    "report_ids": [str(r) for r in payload.report_ids],
                    "reason": payload.reason,
                },
            )
            self._record_audit(
                conn,
                principal=principal,
                action="incident.split",
                entity_type="incident",
                entity_id=source_incident_id,
                after_state={"new_incident_id": str(new_inc_id)},
                metadata={"reason": payload.reason},
            )
            summary = self._fetch_incident_summary(conn, new_inc_id)
        assert summary is not None
        return summary

    def reassociate_report(
        self,
        *,
        principal: AuthenticatedPrincipal,
        payload: IncidentReassociateRequest,
    ) -> IncidentSummary:
        engine = self._require_engine()
        self._require_department_or_admin(principal)
        now = datetime.now(timezone.utc)
        with engine.begin() as conn:
            self._assert_department_can_access_incident(conn, incident_id=payload.target_incident_id, principal=principal)
            old_link = conn.execute(
                text(
                    """
                    SELECT id, incident_id FROM public.incident_report_associations
                    WHERE civilian_report_id = :rid AND is_active = TRUE
                    FOR UPDATE
                    """
                ),
                {"rid": payload.report_id},
            ).mappings().first()
            if old_link is None:
                raise NotFoundError("Active association for civilian report was not found.")
            old_inc_id = old_link["incident_id"]
            if old_inc_id == payload.target_incident_id:
                summary = self._fetch_incident_summary(conn, payload.target_incident_id)
                assert summary is not None
                return summary

            conn.execute(
                text("UPDATE public.incident_report_associations SET is_active = FALSE, unlinked_at = :now WHERE id = :id"),
                {"now": now, "id": old_link["id"]},
            )
            conn.execute(
                text(
                    """
                    INSERT INTO public.incident_report_associations (
                        incident_id, civilian_report_id, merged_from_incident_id,
                        link_method, is_primary_report, is_active,
                        provenance_metadata, linked_by_profile_id, linked_at
                    )
                    VALUES (
                        :target_id, :rid, :old_id, 'manual', FALSE, TRUE,
                        CAST(:meta AS jsonb), :pid, :now
                    )
                    """
                ),
                {
                    "target_id": payload.target_incident_id,
                    "rid": payload.report_id,
                    "old_id": old_inc_id,
                    "meta": json.dumps({"reason": payload.reason}),
                    "pid": principal.profile_id,
                    "now": now,
                },
            )
            for inc_id in (old_inc_id, payload.target_incident_id):
                cnt = int(
                    conn.execute(
                        text("SELECT COUNT(*) FROM public.incident_report_associations WHERE incident_id = :id AND is_active = TRUE"),
                        {"id": inc_id},
                    ).scalar_one()
                )
                conn.execute(
                    text("UPDATE public.incidents SET report_count = :cnt, version = version + 1 WHERE id = :id"),
                    {"cnt": cnt, "id": inc_id},
                )

            self._record_audit(
                conn,
                principal=principal,
                action="report.reassociated",
                entity_type="civilian_report",
                entity_id=payload.report_id,
                before_state={"incident_id": str(old_inc_id)},
                after_state={"incident_id": str(payload.target_incident_id)},
                metadata={"reason": payload.reason},
            )
            summary = self._fetch_incident_summary(conn, payload.target_incident_id)
        assert summary is not None
        return summary

    # ------------------------------------------------------------------
    # Phase 3 Integration Contract (Section 16)
    # ------------------------------------------------------------------

    def get_phase3_contract(
        self,
        *,
        incident_id: UUID,
        principal: AuthenticatedPrincipal,
    ) -> Phase3IncidentContractResponse:
        engine = self._require_engine()
        if principal.scope == RoleScope.DEPARTMENT:
            pass
        elif principal.role_code in {"developer_analyst", "developer_monitor", "system_admin"}:
            pass
        else:
            raise ForbiddenError("Authorized departmental, developer, or admin privileges are required.")

        with engine.connect() as conn:
            if principal.scope == RoleScope.DEPARTMENT:
                self._assert_department_can_access_incident(conn, incident_id=incident_id, principal=principal)
            inc = self._fetch_incident_summary(conn, incident_id)
            if inc is None:
                raise NotFoundError("Incident not found.")

            ev_raw = conn.execute(
                text("SELECT supporting_evidence FROM public.incidents WHERE id = :id"),
                {"id": incident_id},
            ).scalar_one()
            evidence = ev_raw if isinstance(ev_raw, dict) else {}

            report_ids = [
                UUID(str(r))
                for r in conn.execute(
                    text(
                        """
                        SELECT civilian_report_id FROM public.incident_report_associations
                        WHERE incident_id = :id AND is_active = TRUE
                        ORDER BY linked_at ASC
                        """
                    ),
                    {"id": incident_id},
                ).scalars().all()
            ]
            states = self._fetch_department_states(conn, incident_id)
            claim = self._fetch_active_claim(conn, incident_id)
            events = self._fetch_processing_events(conn, incident_id=incident_id, limit=50)

        lead_id = claim.department_id if claim else inc.primary_department_id
        lead_state = next((s for s in states if s.department_id == lead_id), None)
        supporting = [
            {
                "department_id": str(s.department_id),
                "department_code": s.department_code,
                "department_name": s.department_name,
                "responsibility_role": s.responsibility_role,
                "is_auto_notified": s.is_auto_notified,
            }
            for s in states
            if s.department_id != lead_id
        ]
        verification_state = (
            "verified"
            if inc.verified_at is not None
            else ("requires_verification" if inc.requires_verification else "pending_review")
        )
        return Phase3IncidentContractResponse(
            incident_id=inc.id,
            incident_code=inc.incident_code,
            primary_category=inc.hazard_type,
            secondary_categories=inc.secondary_categories,
            classification_state="verified" if inc.verified_at is not None else "provisional",
            incident_location=(
                None if principal.scope == RoleScope.DEVELOPER else inc.centroid_location
            ),
            location_uncertain=inc.location_uncertain,
            location_uncertainty_m=inc.location_uncertainty_m,
            location_assistance_required=inc.location_assistance_required,
            outside_city_boundary=inc.outside_city_boundary,
            city_boundary_status=inc.city_boundary_status,
            first_reported_at=inc.first_reported_at,
            last_reported_at=inc.last_reported_at,
            associated_report_ids=report_ids,
            supporting_evidence=(
                {"summary": inc.summary} if principal.scope == RoleScope.DEVELOPER else evidence
            ),
            lead_department_id=lead_id,
            lead_department_code=lead_state.department_code if lead_state else None,
            supporting_departments=supporting,
            verification_state=verification_state,  # type: ignore[arg-type]
            lifecycle_state=inc.status,
            human_reviewed_severity=inc.severity_level if inc.verified_at is not None else None,
            estimated_affected_people=inc.estimated_affected_people,
            lifecycle_events=events,
        )

    # ------------------------------------------------------------------
    # Persistent Notifications + Reconnect Sync + Acknowledgement
    # ------------------------------------------------------------------

    def list_notifications(
        self,
        *,
        principal: AuthenticatedPrincipal | GuestPrincipal,
        since_utc: datetime | None = None,
        unread_only: bool = False,
        limit: int = 50,
    ) -> NotificationListResponse:
        if isinstance(principal, GuestPrincipal):
            raise ForbiddenError("Guest reporting sessions cannot read departmental notifications.")
        engine = self._require_engine()
        with engine.connect() as conn:
            where_parts = []
            params: dict[str, Any] = {"limit": limit}
            if principal.scope == RoleScope.DEPARTMENT and principal.department_id is not None:
                where_parts.append(
                    "(n.recipient_profile_id = :pid OR n.recipient_department_id = :dept_id)"
                )
                params["pid"] = principal.profile_id
                params["dept_id"] = principal.department_id
            elif principal.role_code == "system_admin":
                where_parts.append("1=1")
            else:
                where_parts.append("n.recipient_profile_id = :pid")
                params["pid"] = principal.profile_id

            if since_utc is not None:
                where_parts.append("n.created_at >= :since_utc")
                params["since_utc"] = since_utc
            if unread_only:
                where_parts.append("n.is_read = FALSE")

            where_sql = " AND ".join(where_parts)
            rows = conn.execute(
                text(
                    f"""
                    SELECT * FROM public.notifications n
                    WHERE {where_sql}
                    ORDER BY n.created_at DESC
                    LIMIT :limit
                    """
                ),
                params,
            ).mappings().all()

        items = [self._row_to_notification(dict(r)) for r in rows]
        return NotificationListResponse(
            items=items,
            unread_count=sum(1 for n in items if not n.is_read),
            unacknowledged_count=sum(1 for n in items if n.acknowledged_at is None),
            external_push_configured=self._settings.push_notifications_enabled,
            sync_timestamp=datetime.now(timezone.utc),
        )

    def mark_notifications_read(
        self,
        *,
        principal: AuthenticatedPrincipal,
        notification_ids: list[UUID],
    ) -> int:
        engine = self._require_engine()
        now = datetime.now(timezone.utc)
        with engine.begin() as conn:
            updated = 0
            for nid in notification_ids:
                res = conn.execute(
                    text(
                        """
                        UPDATE public.notifications
                        SET is_read = TRUE, read_at = COALESCE(read_at, :now)
                        WHERE id = :nid
                          AND (
                                recipient_profile_id = :pid
                                OR (:is_dept AND recipient_department_id = :dept_id)
                                OR :is_admin
                              )
                        """
                    ),
                    {
                        "now": now,
                        "nid": nid,
                        "pid": principal.profile_id,
                        "is_dept": principal.scope == RoleScope.DEPARTMENT,
                        "dept_id": principal.department_id,
                        "is_admin": principal.role_code == "system_admin",
                    },
                )
                updated += int(res.rowcount or 0)
        return updated

    def acknowledge_notification(
        self,
        *,
        principal: AuthenticatedPrincipal,
        notification_id: UUID,
    ) -> NotificationResponse:
        engine = self._require_engine()
        now = datetime.now(timezone.utc)
        with engine.begin() as conn:
            row = conn.execute(
                text(
                    """
                    UPDATE public.notifications
                    SET is_read = TRUE,
                        read_at = COALESCE(read_at, :now),
                        acknowledged_at = COALESCE(acknowledged_at, :now),
                        acknowledged_by_profile_id = COALESCE(acknowledged_by_profile_id, :pid)
                    WHERE id = :nid
                      AND (
                            recipient_profile_id = :pid
                            OR (:is_dept AND recipient_department_id = :dept_id)
                            OR :is_admin
                          )
                    RETURNING *
                    """
                ),
                {
                    "now": now,
                    "pid": principal.profile_id,
                    "nid": notification_id,
                    "is_dept": principal.scope == RoleScope.DEPARTMENT,
                    "dept_id": principal.department_id,
                    "is_admin": principal.role_code == "system_admin",
                },
            ).mappings().first()
        if row is None:
            raise NotFoundError("Notification not found or access denied.")
        return self._row_to_notification(dict(row))

    # ------------------------------------------------------------------
    # Developer Monitoring Analytics (Aggregate Non-PII Metrics Only)
    # ------------------------------------------------------------------

    def get_phase2_analytics_summary(self) -> Phase2AnalyticsSummaryResponse:
        engine = self._require_engine()
        with engine.connect() as conn:
            total_reports = int(conn.execute(text("SELECT COUNT(*) FROM public.civilian_reports")).scalar_one())
            unique_incidents = int(
                conn.execute(text("SELECT COUNT(*) FROM public.incidents WHERE status <> 'duplicate_merged'")).scalar_one()
            )
            consolidated = int(
                conn.execute(
                    text(
                        """
                        SELECT COUNT(*)
                        FROM public.incident_report_associations
                        WHERE is_active = TRUE AND is_primary_report = FALSE
                        """
                    )
                ).scalar_one()
            )
            reduction_pct = round((consolidated / total_reports) * 100.0, 2) if total_reports > 0 else 0.0

            unidentified_cnt = int(
                conn.execute(text("SELECT COUNT(*) FROM public.incidents WHERE is_all_department_broadcast = TRUE AND status <> 'duplicate_merged'")).scalar_one()
            )
            claimed_cnt = int(
                conn.execute(text("SELECT COUNT(*) FROM public.incident_claims WHERE claim_status = 'active'")).scalar_one()
            )
            unclaimed_cnt = int(
                conn.execute(
                    text(
                        """
                        SELECT COUNT(*)
                        FROM public.incidents i
                        WHERE i.is_all_department_broadcast = TRUE
                          AND i.status <> 'duplicate_merged'
                          AND NOT EXISTS (
                              SELECT 1 FROM public.incident_claims ic
                              WHERE ic.incident_id = i.id AND ic.claim_status = 'active'
                          )
                        """
                    )
                ).scalar_one()
            )
            manual_review_cnt = int(
                conn.execute(text("SELECT COUNT(*) FROM public.civilian_reports WHERE ingestion_status = 'manual_review_required'")).scalar_one()
            )
            failure_cnt = int(
                conn.execute(text("SELECT COUNT(*) FROM public.civilian_reports WHERE ingestion_status = 'processing_failed_recoverable'")).scalar_one()
            )
            outside_cnt = int(
                conn.execute(text("SELECT COUNT(*) FROM public.incidents WHERE outside_city_boundary = TRUE")).scalar_one()
            )
            uncertain_loc_cnt = int(
                conn.execute(text("SELECT COUNT(*) FROM public.incidents WHERE location_uncertain = TRUE")).scalar_one()
            )

            clf_stats = conn.execute(
                text(
                    """
                    SELECT
                        AVG(latency_ms) AS avg_latency,
                        COUNT(*) FILTER (WHERE is_mock_provider = TRUE) AS mock_cnt,
                        COUNT(*) FILTER (WHERE is_mock_provider = FALSE AND provider_name IN ('groq', 'gemini')) AS real_cnt
                    FROM public.incident_classifications
                    """
                )
            ).mappings().first()

            cat_rows = conn.execute(
                text(
                    """
                    SELECT hazard_type::text AS category, COUNT(*) AS cnt
                    FROM public.incidents
                    WHERE status <> 'duplicate_merged'
                    GROUP BY hazard_type
                    ORDER BY cnt DESC
                    """
                )
            ).mappings().all()

            uncert_rows = conn.execute(
                text(
                    """
                    SELECT
                        CASE
                            WHEN requires_human_review = TRUE THEN 'needs_human_review'
                            WHEN confidence_score >= 0.75 THEN 'low_uncertainty'
                            ELSE 'moderate_uncertainty'
                        END AS bucket,
                        COUNT(*) AS cnt
                    FROM public.incident_classifications
                    GROUP BY bucket
                    ORDER BY cnt DESC
                    """
                )
            ).mappings().all()

            dept_rows = conn.execute(
                text(
                    """
                    SELECT
                        d.code,
                        d.name,
                        COUNT(n.id) AS total_n,
                        COUNT(n.id) FILTER (WHERE n.routing_rule_code IN ('A01_FIRE_POLICE_ALERT', 'A02_TRANSPORT_POLICE_ALERT', 'A01_A02_COMBINED_POLICE_ALERT')) AS auto_n,
                        COUNT(n.id) FILTER (WHERE n.acknowledged_at IS NOT NULL) AS ack_n
                    FROM public.departments d
                    LEFT JOIN public.notifications n ON n.recipient_department_id = d.id
                    WHERE d.is_active = TRUE
                    GROUP BY d.id, d.code, d.name
                    ORDER BY d.code ASC
                    """
                )
            ).mappings().all()

            recent_events = self._fetch_processing_events(conn, incident_id=None, limit=25)

        return Phase2AnalyticsSummaryResponse(
            total_reports_received=total_reports,
            unique_incidents_created=unique_incidents,
            reports_consolidated_into_existing=consolidated,
            duplicate_report_reduction_pct=reduction_pct,
            unidentified_incidents_count=unidentified_cnt,
            claimed_incidents_count=claimed_cnt,
            unclaimed_incidents_count=unclaimed_cnt,
            manual_review_required_count=manual_review_cnt,
            processing_failures_count=failure_cnt,
            outside_boundary_incidents_count=outside_cnt,
            location_uncertain_incidents_count=uncertain_loc_cnt,
            avg_ai_latency_ms=(
                round(float(clf_stats["avg_latency"]), 2)
                if clf_stats and clf_stats["avg_latency"] is not None
                else None
            ),
            mock_classifications_count=int(clf_stats["mock_cnt"] or 0) if clf_stats else 0,
            real_llm_classifications_count=int(clf_stats["real_cnt"] or 0) if clf_stats else 0,
            classification_distribution=[
                CategoryMetricItem(category=str(r["category"]), count=int(r["cnt"])) for r in cat_rows
            ],
            uncertainty_distribution=[
                CategoryMetricItem(category=str(r["bucket"]), count=int(r["cnt"])) for r in uncert_rows
            ],
            department_notifications=[
                DepartmentNotificationMetricItem(
                    department_code=str(r["code"]),
                    department_name=str(r["name"]),
                    notifications_count=int(r["total_n"]),
                    auto_notified_count=int(r["auto_n"]),
                    acknowledged_count=int(r["ack_n"]),
                )
                for r in dept_rows
            ],
            recent_clustering_events=recent_events,
            generated_at=datetime.now(timezone.utc),
        )

    def list_audit_records(
        self,
        *,
        principal: AuthenticatedPrincipal,
        limit: int = 50,
        offset: int = 0,
    ) -> list[AuditRecordResponse]:
        engine = self._require_engine()
        with engine.connect() as conn:
            where = "1=1"
            params: dict[str, Any] = {"limit": limit, "offset": offset}
            if principal.scope == RoleScope.DEPARTMENT and principal.department_id is not None:
                where = "actor_department_id = :dept_id"
                params["dept_id"] = principal.department_id

            rows = conn.execute(
                text(
                    f"""
                    SELECT id, actor_profile_id, actor_department_id, actor_role_code,
                           action, entity_type, entity_id, request_id, metadata, occurred_at
                    FROM public.audit_records
                    WHERE {where}
                    ORDER BY occurred_at DESC
                    LIMIT :limit OFFSET :offset
                    """
                ),
                params,
            ).mappings().all()

        out: list[AuditRecordResponse] = []
        for r in rows:
            meta = r["metadata"] or {}
            if isinstance(meta, str):
                meta = json.loads(meta)
            # Strip any incidental address/contact keys before returning to analytics roles
            sanitized_meta = {
                k: v for k, v in (meta.items() if isinstance(meta, dict) else [])
                if k not in {"address_text", "phone", "email", "photo_url"}
            }
            out.append(
                AuditRecordResponse(
                    id=r["id"],
                    actor_profile_id=None if principal.scope == RoleScope.DEVELOPER else r["actor_profile_id"],
                    actor_department_id=r["actor_department_id"],
                    actor_role_code=r["actor_role_code"],
                    action=str(r["action"]),
                    entity_type=str(r["entity_type"]),
                    entity_id=r["entity_id"],
                    request_id=r["request_id"],
                    metadata=sanitized_meta,
                    occurred_at=r["occurred_at"],
                )
            )
        return out

    # ------------------------------------------------------------------
    # Internal Helpers
    # ------------------------------------------------------------------

    def _enforce_rate_limit(
        self,
        conn: Connection,
        *,
        reporter_profile_id: UUID | None,
        guest_session_id: UUID | None,
        is_sos: bool,
    ) -> None:
        if is_sos:
            return
        since = datetime.now(timezone.utc) - timedelta(seconds=self._settings.report_rate_limit_window_seconds)
        if reporter_profile_id is not None:
            cnt = int(
                conn.execute(
                    text("SELECT COUNT(*) FROM public.civilian_reports WHERE reporter_profile_id = :pid AND created_at >= :since"),
                    {"pid": reporter_profile_id, "since": since},
                ).scalar_one()
            )
        elif guest_session_id is not None:
            cnt = int(
                conn.execute(
                    text("SELECT COUNT(*) FROM public.civilian_reports WHERE guest_session_id = :gid AND created_at >= :since"),
                    {"gid": guest_session_id, "since": since},
                ).scalar_one()
            )
        else:
            cnt = 0
        if cnt >= self._settings.report_rate_limit_max_requests:
            raise RateLimitExceededError()

    def _should_broadcast_all(
        self, classification: MultimodalClassificationResult, *, is_sos: bool
    ) -> bool:
        if is_sos and classification.primary_category == HazardType.OTHER:
            return True
        if classification.primary_category == HazardType.OTHER:
            return True
        if classification.requires_human_review and classification.classification_source in {
            "fallback_broadcast",
            "sos_broadcast",
        }:
            return True
        if classification.uncertainty_indicator >= 0.70:
            return True
        return False

    def _codes_for_hazard_categories(
        self,
        categories: list[HazardType],
        *,
        active_departments: list[DepartmentResponse],
    ) -> list[str]:
        active_codes = {d.code for d in active_departments if d.is_active}
        codes: list[str] = []
        for cat in categories:
            dynamic_matches = [
                d.code
                for d in active_departments
                if d.is_active and cat in (getattr(d, "assigned_hazard_categories", None) or [])
            ]
            candidates = (
                dynamic_matches
                if dynamic_matches
                else [
                    dc
                    for dc in CATEGORY_PRIMARY_DEPARTMENTS.get(cat, [])
                    if dc in active_codes
                ]
            )
            for dc in candidates:
                if dc not in codes:
                    codes.append(dc)
        return codes

    def _determine_initial_department_codes(
        self,
        classification: MultimodalClassificationResult,
        *,
        is_sos: bool,
        active_departments: list[DepartmentResponse] | None = None,
    ) -> list[str]:
        if self._should_broadcast_all(classification, is_sos=is_sos):
            return []
        categories = [classification.primary_category, *classification.secondary_categories]
        if active_departments is not None:
            codes = self._codes_for_hazard_categories(
                categories,
                active_departments=active_departments,
            )
            if not codes:
                eligible = [
                    d.code
                    for d in active_departments
                    if d.is_active and getattr(d, "is_emergency_response_eligible", True)
                ]
                return eligible or [d.code for d in active_departments if d.is_active]
            return codes
        codes = list(CATEGORY_PRIMARY_DEPARTMENTS.get(classification.primary_category, []))
        for sec in classification.secondary_categories:
            for dc in CATEGORY_PRIMARY_DEPARTMENTS.get(sec, []):
                if dc not in codes:
                    codes.append(dc)
        return codes

    def _build_incident_title(
        self, payload: CivilianReportCreateRequest, classification: MultimodalClassificationResult
    ) -> str:
        if payload.raw_title and payload.raw_title.strip():
            return payload.raw_title.strip()[:160]
        cat_label = classification.primary_category.value.replace("_", " ").title()
        if payload.is_sos:
            return f"One-Tap SOS — {cat_label}"
        return f"{cat_label} Alert"

    def _build_location_metadata(self, geo: GeospatialValidationResult) -> dict[str, Any]:
        return {
            "has_coordinates": geo.has_coordinates,
            "latitude": geo.location.latitude if geo.location else None,
            "longitude": geo.location.longitude if geo.location else None,
            "location_accuracy_m": geo.location_accuracy_m,
            "location_source": geo.location_source,
            "is_last_known_location": geo.is_last_known_location,
            "location_unavailable": geo.location_unavailable,
            "requires_location_assistance": geo.requires_location_assistance,
            "outside_city_boundary": geo.outside_city_boundary,
            "city_boundary_status": geo.city_boundary_status,
        }

    def _insert_classification_record(
        self,
        conn: Connection,
        *,
        incident_id: UUID,
        civilian_report_id: UUID,
        classification: MultimodalClassificationResult,
        is_current: bool,
    ) -> None:
        conf_score = round(max(0.0, min(1.0, 1.0 - classification.uncertainty_indicator)), 4)
        conn.execute(
            text(
                """
                INSERT INTO public.incident_classifications (
                    incident_id, civilian_report_id, primary_category, hazard_type,
                    secondary_categories, severity_level, modality, confidence_score,
                    model_name, model_version, incident_summary, supporting_evidence,
                    evidence_conflicts, suggested_capabilities, recommended_departments,
                    review_status, requires_human_review, uncertainty_reason,
                    classification_source, provider_name, is_mock_provider,
                    latency_ms, fallback_used, error_detail, is_current, classified_at
                )
                VALUES (
                    :inc_id, :rep_id,
                    CAST(:cat AS public.hazard_type),
                    CAST(:cat AS public.hazard_type),
                    CAST(:secondaries AS jsonb),
                    CAST(:sev AS public.severity_level),
                    CAST(:mod AS public.classification_modality),
                    :conf,
                    :model_name, 'phase2-v1', :summary,
                    CAST(:evidence AS jsonb),
                    CAST(:conflicts AS jsonb),
                    CAST(:capabilities AS jsonb),
                    CAST(:rec_depts AS jsonb),
                    CAST(:review_status AS public.classification_review_status),
                    :requires_review, :uncertainty_reason,
                    :source, :provider, :is_mock,
                    :latency_ms, :fallback_used, :err_detail, :is_current, :now
                )
                """
            ),
            {
                "inc_id": incident_id,
                "rep_id": civilian_report_id,
                "cat": classification.primary_category.value,
                "secondaries": json.dumps([s.value for s in classification.secondary_categories]),
                "sev": classification.severity_hint.value,
                "mod": classification.modality.value,
                "conf": conf_score,
                "model_name": classification.model_name,
                "summary": classification.incident_summary,
                "evidence": json.dumps({"observed": classification.observed_evidence}),
                "conflicts": json.dumps(classification.evidence_conflicts),
                "capabilities": json.dumps(classification.suggested_capabilities),
                "rec_depts": json.dumps(classification.suggested_departments),
                "review_status": classification.review_status.value,
                "requires_review": classification.requires_human_review,
                "uncertainty_reason": classification.uncertainty_reason,
                "source": classification.classification_source,
                "provider": classification.provider_name,
                "is_mock": classification.is_mock_provider,
                "latency_ms": classification.latency_ms,
                "fallback_used": classification.fallback_used,
                "err_detail": classification.error_detail,
                "is_current": is_current,
                "now": classification.processed_at,
            },
        )

    def _existing_notified_department_codes(self, conn: Connection, incident_id: UUID) -> set[str]:
        rows = conn.execute(
            text(
                """
                SELECT DISTINCT d.code
                FROM public.incident_department_states ids
                JOIN public.departments d ON d.id = ids.department_id
                WHERE ids.incident_id = :id
                UNION
                SELECT DISTINCT d2.code
                FROM public.notifications n
                JOIN public.departments d2 ON d2.id = n.recipient_department_id
                WHERE n.entity_type = 'incident' AND n.entity_id = :id
                """
            ),
            {"id": incident_id},
        ).scalars().all()
        return {str(c) for c in rows}

    def _departments_to_notify_after_claim(
        self, conn: Connection, incident_id: UUID, claimed_dept_id: UUID
    ) -> list[UUID]:
        rows = conn.execute(
            text(
                """
                SELECT DISTINCT department_id FROM (
                    SELECT department_id FROM public.incident_department_states WHERE incident_id = :id
                    UNION
                    SELECT recipient_department_id AS department_id FROM public.notifications
                    WHERE entity_type = 'incident' AND entity_id = :id AND recipient_department_id IS NOT NULL
                    UNION
                    SELECT id AS department_id FROM public.departments
                    WHERE is_active = TRUE
                      AND EXISTS (SELECT 1 FROM public.incidents i WHERE i.id = :id AND i.is_all_department_broadcast = TRUE)
                ) depts
                WHERE department_id <> :claimed_dept_id
                """
            ),
            {"id": incident_id, "claimed_dept_id": claimed_dept_id},
        ).scalars().all()
        return [UUID(str(r)) for r in rows]

    def _require_department_or_admin(self, principal: AuthenticatedPrincipal) -> None:
        if principal.scope == RoleScope.DEPARTMENT and principal.department_id is not None:
            return
        if principal.role_code == "system_admin":
            return
        raise ForbiddenError("Department workspace membership is required for this endpoint.")

    def _assert_department_can_access_incident(
        self, conn: Connection, *, incident_id: UUID, principal: AuthenticatedPrincipal
    ) -> None:
        if principal.role_code == "system_admin":
            return
        if principal.scope != RoleScope.DEPARTMENT or principal.department_id is None:
            raise ForbiddenError("Department workspace authorization required.")
        allowed = conn.execute(
            text("SELECT public.department_can_access_incident(:inc_id, :dept_id)"),
            {"inc_id": incident_id, "dept_id": principal.department_id},
        ).scalar_one_or_none()
        if not allowed:
            # Verify whether the incident even exists to avoid leaking cross-department incident IDs
            exists = conn.execute(
                text("SELECT 1 FROM public.incidents WHERE id = :id"),
                {"id": incident_id},
            ).scalar_one_or_none()
            if not exists:
                raise NotFoundError("Incident not found.")
            raise ForbiddenError("Your department is not authorized to view or modify this incident.")

    def _assert_report_owner(
        self, report: CivilianReportResponse, *, reporter: AuthenticatedPrincipal | GuestPrincipal
    ) -> None:
        if isinstance(reporter, GuestPrincipal):
            if not (report.is_guest_submission and report.guest_session_id == reporter.guest_session_id):
                raise ForbiddenError("You are not authorized to access this report.")
        elif reporter.role_code != "system_admin":
            if report.reporter_profile_id != reporter.profile_id:
                raise ForbiddenError("You can only view your own submitted reports.")

    def _maybe_sign_report_photo(
        self, *, principal: AuthenticatedPrincipal, report: CivilianReportResponse
    ) -> str | None:
        meta = report.media_metadata or {}
        bucket = meta.get("bucket")
        object_path = meta.get("object_path")
        if isinstance(bucket, str) and isinstance(object_path, str) and bucket and object_path:
            try:
                signed = self._storage.create_authorized_signed_url(
                    principal=principal,
                    bucket_name=bucket,
                    object_path=object_path,
                )
                return signed.signed_url
            except Exception as exc:
                logger.warning("Could not sign report image url: %s", exc)
        return None

    def _fetch_report_by_client_submission_id(
        self, conn: Connection, client_submission_id: UUID
    ) -> CivilianReportResponse | None:
        row = conn.execute(
            text(
                """
                SELECT r.*, ST_Y(r.location::geometry) AS lat, ST_X(r.location::geometry) AS lon,
                       ira.incident_id AS linked_incident_id
                FROM public.civilian_reports r
                LEFT JOIN public.incident_report_associations ira
                  ON ira.civilian_report_id = r.id AND ira.is_active = TRUE
                WHERE r.client_submission_id = :csid
                """
            ),
            {"csid": client_submission_id},
        ).mappings().first()
        return self._row_to_report_response(dict(row)) if row else None

    def _fetch_report_by_id(self, conn: Connection, report_id: UUID) -> CivilianReportResponse | None:
        row = conn.execute(
            text(
                """
                SELECT r.*, ST_Y(r.location::geometry) AS lat, ST_X(r.location::geometry) AS lon,
                       ira.incident_id AS linked_incident_id
                FROM public.civilian_reports r
                LEFT JOIN public.incident_report_associations ira
                  ON ira.civilian_report_id = r.id AND ira.is_active = TRUE
                WHERE r.id = :id
                """
            ),
            {"id": report_id},
        ).mappings().first()
        return self._row_to_report_response(dict(row)) if row else None

    def _get_report_checked(self, engine: Engine, report_id: UUID) -> CivilianReportResponse:
        with engine.connect() as conn:
            res = self._fetch_report_by_id(conn, report_id)
        if res is None:
            raise NotFoundError("Civilian report not found.")
        return res

    def _fetch_incident_summary(self, conn: Connection, incident_id: UUID) -> IncidentSummary | None:
        row = conn.execute(
            text(
                """
                SELECT i.*,
                       ST_Y(i.centroid_location::geometry) AS lat,
                       ST_X(i.centroid_location::geometry) AS lon,
                       ST_Y(i.initial_location::geometry) AS init_lat,
                       ST_X(i.initial_location::geometry) AS init_lon
                FROM public.incidents i
                WHERE i.id = :id
                """
            ),
            {"id": incident_id},
        ).mappings().first()
        return self._row_to_incident_summary(dict(row)) if row else None

    def _fetch_department_states(
        self, conn: Connection, incident_id: UUID
    ) -> list[IncidentDepartmentStateResponse]:
        rows = conn.execute(
            text(
                """
                SELECT ids.*, d.code AS dept_code, d.name AS dept_name
                FROM public.incident_department_states ids
                JOIN public.departments d ON d.id = ids.department_id
                WHERE ids.incident_id = :id
                ORDER BY ids.is_lead DESC, d.code ASC
                """
            ),
            {"id": incident_id},
        ).mappings().all()
        return [
            IncidentDepartmentStateResponse(
                id=r["id"],
                incident_id=r["incident_id"],
                department_id=r["department_id"],
                department_code=str(r["dept_code"]),
                department_name=str(r["dept_name"]),
                responsibility_role=str(r["responsibility_role"]),
                is_lead=bool(r["is_lead"]),
                is_auto_notified=bool(r["is_auto_notified"]),
                notification_reason=r["notification_reason"],
                routing_rule_code=r["routing_rule_code"],
                acknowledged_at=r["acknowledged_at"],
                acknowledged_by_profile_id=r["acknowledged_by_profile_id"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    def _fetch_active_claim(self, conn: Connection, incident_id: UUID) -> IncidentClaimResponse | None:
        r = conn.execute(
            text("SELECT * FROM public.incident_claims WHERE incident_id = :id AND claim_status = 'active' LIMIT 1"),
            {"id": incident_id},
        ).mappings().first()
        if r is None:
            return None
        return IncidentClaimResponse(
            id=r["id"],
            incident_id=r["incident_id"],
            department_id=r["department_id"],
            claimed_by_profile_id=r["claimed_by_profile_id"],
            claim_status=r["claim_status"],
            claim_notes=r["claim_notes"],
            claimed_at=r["claimed_at"],
            released_at=r["released_at"],
        )

    def _fetch_supporting_assignments(
        self, conn: Connection, incident_id: UUID
    ) -> list[SupportingDepartmentAssignmentResponse]:
        rows = conn.execute(
            text("SELECT * FROM public.supporting_department_assignments WHERE incident_id = :id ORDER BY assigned_at ASC"),
            {"id": incident_id},
        ).mappings().all()
        return [SupportingDepartmentAssignmentResponse.model_validate(dict(r)) for r in rows]

    def _fetch_current_classification(
        self, conn: Connection, incident_id: UUID
    ) -> IncidentClassificationResponse | None:
        r = conn.execute(
            text(
                """
                SELECT * FROM public.incident_classifications
                WHERE incident_id = :id AND is_current = TRUE
                ORDER BY classified_at DESC
                LIMIT 1
                """
            ),
            {"id": incident_id},
        ).mappings().first()
        if r is None:
            return None
        data = dict(r)
        if data.get("primary_category") is None:
            data["primary_category"] = data["hazard_type"]
        return IncidentClassificationResponse.model_validate(data)

    def _fetch_processing_events(
        self, conn: Connection, *, incident_id: UUID | None, limit: int = 50
    ) -> list[IncidentProcessingEventResponse]:
        if incident_id is not None:
            rows = conn.execute(
                text("SELECT * FROM public.incident_processing_events WHERE incident_id = :id ORDER BY created_at DESC LIMIT :limit"),
                {"id": incident_id, "limit": limit},
            ).mappings().all()
        else:
            rows = conn.execute(
                text("SELECT * FROM public.incident_processing_events ORDER BY created_at DESC LIMIT :limit"),
                {"limit": limit},
            ).mappings().all()
        out: list[IncidentProcessingEventResponse] = []
        for r in rows:
            p = r["payload"] or {}
            if isinstance(p, str):
                p = json.loads(p)
            out.append(
                IncidentProcessingEventResponse(
                    id=r["id"],
                    incident_id=r["incident_id"],
                    civilian_report_id=r["civilian_report_id"],
                    event_type=str(r["event_type"]),
                    actor_profile_id=r["actor_profile_id"],
                    department_id=r["department_id"],
                    provider_name=r["provider_name"],
                    is_mock_provider=bool(r["is_mock_provider"]),
                    latency_ms=r["latency_ms"],
                    processing_status=str(r["processing_status"]),
                    error_detail=r["error_detail"],
                    payload=p if isinstance(p, dict) else {},
                    created_at=r["created_at"],
                )
            )
        return out

    def _record_processing_event(
        self,
        conn: Connection,
        *,
        event_type: str,
        incident_id: UUID | None = None,
        civilian_report_id: UUID | None = None,
        actor_profile_id: UUID | None = None,
        department_id: UUID | None = None,
        provider_name: str | None = None,
        is_mock_provider: bool = False,
        latency_ms: int | None = None,
        processing_status: str = "completed",
        error_detail: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        conn.execute(
            text(
                """
                INSERT INTO public.incident_processing_events (
                    incident_id, civilian_report_id, event_type,
                    actor_profile_id, department_id, provider_name,
                    is_mock_provider, latency_ms, processing_status,
                    error_detail, payload
                )
                VALUES (
                    :inc_id, :rep_id, :event_type,
                    :actor_id, :dept_id, :provider,
                    :is_mock, :latency_ms, :status,
                    :err, CAST(:payload AS jsonb)
                )
                """
            ),
            {
                "inc_id": incident_id,
                "rep_id": civilian_report_id,
                "event_type": event_type,
                "actor_id": actor_profile_id,
                "dept_id": department_id,
                "provider": provider_name,
                "is_mock": is_mock_provider,
                "latency_ms": latency_ms,
                "status": processing_status,
                "err": error_detail,
                "payload": json.dumps(payload or {}),
            },
        )

    def _record_audit(
        self,
        conn: Connection,
        *,
        principal: AuthenticatedPrincipal,
        action: str,
        entity_type: str,
        entity_id: UUID | None,
        before_state: dict[str, Any] | None = None,
        after_state: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        conn.execute(
            text(
                """
                INSERT INTO public.audit_records (
                    actor_profile_id, actor_department_id, actor_role_code,
                    action, entity_type, entity_id,
                    before_state, after_state, metadata
                )
                VALUES (
                    :pid, :dept_id, :role_code,
                    :action, :entity_type, :entity_id,
                    CAST(:before_state AS jsonb),
                    CAST(:after_state AS jsonb),
                    CAST(:metadata AS jsonb)
                )
                """
            ),
            {
                "pid": principal.profile_id,
                "dept_id": principal.department_id,
                "role_code": principal.role_code,
                "action": action,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "before_state": json.dumps(before_state) if before_state else None,
                "after_state": json.dumps(after_state) if after_state else None,
                "metadata": json.dumps(metadata or {}),
            },
        )

    def _row_to_report_response(self, r: dict[str, Any]) -> CivilianReportResponse:
        loc = (
            GeoPoint(latitude=float(r["lat"]), longitude=float(r["lon"]))
            if r.get("lat") is not None and r.get("lon") is not None
            else None
        )
        media_urls = r.get("media_urls") or []
        if isinstance(media_urls, str):
            media_urls = json.loads(media_urls)
        media_meta = r.get("media_metadata") or {}
        if isinstance(media_meta, str):
            media_meta = json.loads(media_meta)
        return CivilianReportResponse(
            id=r["id"],
            reporter_profile_id=r.get("reporter_profile_id"),
            client_submission_id=r.get("client_submission_id"),
            is_sos=bool(r.get("is_sos", False)),
            is_guest_submission=bool(r.get("is_guest_submission", False)),
            guest_session_id=r.get("guest_session_id"),
            incident_category=r.get("reported_hazard_hint"),
            reported_hazard_hint=r.get("reported_hazard_hint"),
            raw_title=r.get("raw_title"),
            raw_description=r.get("raw_description"),
            photo_url=r.get("photo_url"),
            media_urls=list(media_urls),
            media_metadata=dict(media_meta),
            location=loc,
            location_accuracy_m=r.get("location_accuracy_m"),
            location_captured_at=r.get("location_captured_at"),
            location_source=r.get("location_source") or "gps",
            is_last_known_location=bool(r.get("is_last_known_location", False)),
            location_unavailable=bool(r.get("location_unavailable", False)),
            requires_location_assistance=bool(r.get("requires_location_assistance", False)),
            location_uncertainty_note=r.get("location_uncertainty_note"),
            address_text=r.get("address_text"),
            ward_or_zone=r.get("ward_or_zone"),
            ingestion_status=r["ingestion_status"],
            processing_error=r.get("processing_error"),
            last_processed_at=r.get("last_processed_at"),
            linked_incident_id=r.get("linked_incident_id"),
            reported_at=r["reported_at"],
            created_at=r["created_at"],
            updated_at=r["updated_at"],
        )

    def _row_to_incident_summary(self, r: dict[str, Any]) -> IncidentSummary:
        centroid = (
            GeoPoint(latitude=float(r["lat"]), longitude=float(r["lon"]))
            if r.get("lat") is not None and r.get("lon") is not None
            else None
        )
        initial = (
            GeoPoint(latitude=float(r["init_lat"]), longitude=float(r["init_lon"]))
            if r.get("init_lat") is not None and r.get("init_lon") is not None
            else None
        )
        secs = r.get("secondary_categories") or []
        if isinstance(secs, str):
            secs = json.loads(secs)
        return IncidentSummary(
            id=r["id"],
            incident_code=str(r["incident_code"]),
            primary_department_id=r.get("primary_department_id"),
            title=str(r["title"]),
            summary=r.get("summary"),
            hazard_type=r["hazard_type"],
            secondary_categories=[HazardType(str(c)) for c in secs],
            severity_level=r["severity_level"],
            status=r["status"],
            initial_location=initial,
            centroid_location=centroid,
            location_uncertain=bool(r.get("location_uncertain", False)),
            location_uncertainty_m=r.get("location_uncertainty_m"),
            location_assistance_required=bool(r.get("location_assistance_required", False)),
            outside_city_boundary=bool(r.get("outside_city_boundary", False)),
            city_boundary_status=str(r.get("city_boundary_status") or "inside_approximate_boundary"),
            is_all_department_broadcast=bool(r.get("is_all_department_broadcast", False)),
            requires_verification=bool(r.get("requires_verification", False)),
            verified_by_profile_id=r.get("verified_by_profile_id"),
            verified_at=r.get("verified_at"),
            verification_notes=r.get("verification_notes"),
            location_corrected_by_profile_id=r.get("location_corrected_by_profile_id"),
            location_corrected_at=r.get("location_corrected_at"),
            location_correction_reason=r.get("location_correction_reason"),
            affected_radius_m=float(r.get("affected_radius_m") or 100.0),
            report_count=int(r.get("report_count") or 0),
            estimated_affected_people=r.get("estimated_affected_people"),
            first_reported_at=r["first_reported_at"],
            last_reported_at=r["last_reported_at"],
            resolved_at=r.get("resolved_at"),
            version=int(r.get("version") or 1),
        )

    def _row_to_notification(self, r: dict[str, Any]) -> NotificationResponse:
        loc_meta = r.get("location_metadata")
        if isinstance(loc_meta, str):
            loc_meta = json.loads(loc_meta)
        return NotificationResponse(
            id=r["id"],
            recipient_profile_id=r.get("recipient_profile_id"),
            recipient_department_id=r.get("recipient_department_id"),
            alert_scope=r["alert_scope"],
            notification_type=str(r["notification_type"]),
            severity=r["severity"],
            title=str(r["title"]),
            body=str(r["body"]),
            entity_type=r.get("entity_type"),
            entity_id=r.get("entity_id"),
            notification_reason=r.get("notification_reason"),
            routing_rule_code=r.get("routing_rule_code"),
            triggered_by_department_id=r.get("triggered_by_department_id"),
            deduplication_key=r.get("deduplication_key"),
            auto_deploy_triggered=bool(r.get("auto_deploy_triggered", False)),
            delivery_channel=r["delivery_channel"],
            incident_category=r.get("incident_category"),
            incident_summary=r.get("incident_summary"),
            location_metadata=loc_meta if isinstance(loc_meta, dict) else None,
            acknowledged_at=r.get("acknowledged_at"),
            acknowledged_by_profile_id=r.get("acknowledged_by_profile_id"),
            push_delivery_status=str(r.get("push_delivery_status") or "in_app_realtime_only"),
            is_read=bool(r.get("is_read", False)),
            read_at=r.get("read_at"),
            created_at=r["created_at"],
        )
