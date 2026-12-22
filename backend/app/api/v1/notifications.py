"""Persistent notification inbox, reconnect synchronization, and acknowledgement endpoints."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_incident_intelligence_service
from app.auth.dependencies import require_authenticated_principal
from app.auth.types import AuthenticatedPrincipal
from app.schemas.coordination import (
    NotificationListResponse,
    NotificationMarkReadRequest,
    NotificationResponse,
)
from app.services.incident_pipeline import IncidentIntelligenceService

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get(
    "",
    response_model=NotificationListResponse,
    summary="Fetch caller/department persistent notifications (supports ?since reconnect recovery)",
)
def list_notifications(
    since: datetime | None = Query(default=None, description="UTC timestamp for reconnect catch-up"),
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> NotificationListResponse:
    return service.list_notifications(
        principal=principal,
        since_utc=since,
        unread_only=unread_only,
        limit=limit,
    )


@router.post(
    "/read",
    summary="Mark selected notifications as read for the caller/department",
)
def mark_notifications_read(
    payload: NotificationMarkReadRequest,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> dict[str, int]:
    updated = service.mark_notifications_read(
        principal=principal,
        notification_ids=payload.notification_ids,
    )
    return {"updated": updated}


@router.post(
    "/{notification_id}/acknowledge",
    response_model=NotificationResponse,
    summary="Acknowledge receipt of an incident notification",
)
def acknowledge_notification(
    notification_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
    service: IncidentIntelligenceService = Depends(get_incident_intelligence_service),
) -> NotificationResponse:
    return service.acknowledge_notification(
        principal=principal,
        notification_id=notification_id,
    )
