"""Phase 4 Interdepartmental Communication, Resource Assistance Transfers, and External Aid endpoints."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_phase4_operations_service
from app.auth.dependencies import require_any_capability, require_capability
from app.auth.types import AuthenticatedPrincipal
from app.schemas.coordination import MessageCreateRequest
from app.schemas.phase4 import (
    ChannelEnsureRequest,
    ChannelOverviewResponse,
    EnrichedMessageResponse,
    ExternalRequestConfirmRequest,
    ExternalRequestCreateRequest,
    ExternalRequestResponse,
    ResourceRequestCreateRequest,
    ResourceRequestRespondRequest,
    ResourceRequestResponse,
)
from app.services.phase4_operations_service import Phase4OperationsService

router = APIRouter(prefix="/coordination", tags=["coordination-phase4"])


@router.get(
    "/channels",
    response_model=list[ChannelOverviewResponse],
    summary="List authorized interdepartmental and mission tactical channels with unread counts",
)
def list_channels(
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("channel:participate", "channel:participate_assigned")
    ),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> list[ChannelOverviewResponse]:
    return service.list_channels(principal=principal)


@router.post(
    "/channels/ensure",
    response_model=ChannelOverviewResponse,
    summary="Open or retrieve an authorized interdepartmental, incident war-room, or mission channel",
)
def ensure_channel(
    payload: ChannelEnsureRequest,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("channel:participate", "channel:participate_assigned")
    ),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> ChannelOverviewResponse:
    return service.ensure_channel(principal=principal, payload=payload)


@router.get(
    "/channels/{channel_id}/messages",
    response_model=list[EnrichedMessageResponse],
    summary="Retrieve persistent channel message history (supports reconnect catch-up via since timestamp)",
)
def list_channel_messages(
    channel_id: UUID,
    since: datetime | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("channel:participate", "channel:participate_assigned")
    ),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> list[EnrichedMessageResponse]:
    return service.list_channel_messages(
        channel_id=channel_id,
        principal=principal,
        since=since,
        limit=limit,
    )


@router.post(
    "/channels/{channel_id}/messages",
    response_model=EnrichedMessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Send message or evidence/resource pin to authorized channel (realtime broadcast via Supabase Realtime)",
)
def send_channel_message(
    channel_id: UUID,
    payload: MessageCreateRequest,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("channel:participate", "channel:participate_assigned")
    ),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> EnrichedMessageResponse:
    return service.send_channel_message(
        channel_id=channel_id,
        principal=principal,
        body=payload.body,
        message_type=payload.message_type,
        metadata=payload.metadata,
    )


@router.post(
    "/channels/{channel_id}/read",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Mark messages read up to now for caller in channel",
)
def mark_channel_read(
    channel_id: UUID,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("channel:participate", "channel:participate_assigned")
    ),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> None:
    service.mark_channel_read(channel_id=channel_id, principal=principal)


@router.get(
    "/resource-requests",
    response_model=list[ResourceRequestResponse],
    summary="List interdepartmental assistance and temporary resource loan requests",
)
def list_resource_requests(
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("resource_request:manage_department", "resource:read_department")
    ),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> list[ResourceRequestResponse]:
    return service.list_resource_requests(principal=principal)


@router.post(
    "/resource-requests",
    response_model=ResourceRequestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Request compatible resources or field backup from another department",
)
def create_resource_request(
    payload: ResourceRequestCreateRequest,
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("resource_request:manage_department", "mission:update_assigned")
    ),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> ResourceRequestResponse:
    return service.create_resource_request(principal=principal, payload=payload)


@router.post(
    "/resource-requests/{request_id}/respond",
    response_model=ResourceRequestResponse,
    summary="Approve, partially approve (reserving loaned resource transactionally), or reject assistance request",
)
def respond_resource_request(
    request_id: UUID,
    payload: ResourceRequestRespondRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("resource_request:manage_department")),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> ResourceRequestResponse:
    return service.respond_resource_request(
        request_id=request_id,
        principal=principal,
        payload=payload,
    )


@router.post(
    "/resource-requests/{request_id}/release",
    response_model=ResourceRequestResponse,
    summary="Release a temporary interdepartmental resource loan back to its owning department",
)
def release_resource_transfer(
    request_id: UUID,
    principal: AuthenticatedPrincipal = Depends(require_capability("resource_request:manage_department")),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> ResourceRequestResponse:
    return service.release_resource_transfer(request_id=request_id, principal=principal)


@router.get(
    "/external-requests",
    response_model=list[ExternalRequestResponse],
    summary="List external agency mutual-aid assistance requests for unmet demands",
)
def list_external_requests(
    principal: AuthenticatedPrincipal = Depends(
        require_any_capability("resource_request:manage_department", "resource:read_department")
    ),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> list[ExternalRequestResponse]:
    return service.list_external_requests(principal=principal)


@router.post(
    "/external-requests",
    response_model=ExternalRequestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record an unconfirmed external assistance request when internal pools lack capacity",
)
def create_external_request(
    payload: ExternalRequestCreateRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("resource_request:manage_department")),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> ExternalRequestResponse:
    return service.create_external_request(principal=principal, payload=payload)


@router.post(
    "/external-requests/{external_id}/confirm",
    response_model=ExternalRequestResponse,
    summary="Confirm external mutual-aid resources into optimization pool and trigger dynamic reoptimization",
)
def confirm_external_request(
    external_id: UUID,
    payload: ExternalRequestConfirmRequest,
    principal: AuthenticatedPrincipal = Depends(require_capability("resource_request:manage_department")),
    service: Phase4OperationsService = Depends(get_phase4_operations_service),
) -> ExternalRequestResponse:
    return service.confirm_external_request(
        external_id=external_id,
        principal=principal,
        payload=payload,
    )
