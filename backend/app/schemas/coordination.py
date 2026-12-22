"""Interdepartmental messaging, targeted/broadcast alerts, and notification API contracts."""

from __future__ import annotations

from uuid import UUID
from typing import Any

from pydantic import Field, model_validator

from app.schemas.common import (
    AlertScope,
    ChannelType,
    DeliveryChannel,
    MessageType,
    NotificationSeverity,
    PRAVAHBaseSchema,
    UTCDatetime,
)


class ChannelSummary(PRAVAHBaseSchema):
    id: UUID
    channel_code: str
    name: str
    channel_type: ChannelType
    incident_id: UUID | None = None
    mission_id: UUID | None = None
    is_archived: bool = False
    created_at: UTCDatetime


class MessageCreateRequest(PRAVAHBaseSchema):
    channel_id: UUID
    reply_to_message_id: UUID | None = None
    message_type: MessageType = MessageType.TEXT
    body: str = Field(..., min_length=1, max_length=4000)
    metadata: dict[str, Any] = Field(default_factory=dict)


class MessageResponse(PRAVAHBaseSchema):
    id: UUID
    channel_id: UUID
    sender_profile_id: UUID | None = None
    sender_department_id: UUID | None = None
    reply_to_message_id: UUID | None = None
    message_type: MessageType
    body: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    sent_at: UTCDatetime
    edited_at: UTCDatetime | None = None


class DepartmentAlertCreateRequest(PRAVAHBaseSchema):
    alert_scope: AlertScope
    target_department_ids: list[UUID] = Field(default_factory=list)
    notification_type: str = Field(..., min_length=2, max_length=120)
    severity: NotificationSeverity = NotificationSeverity.HIGH
    title: str = Field(..., min_length=2, max_length=200)
    body: str = Field(..., min_length=2, max_length=2000)
    entity_type: str | None = Field(default="incident", max_length=64)
    entity_id: UUID | None = None
    notification_reason: str | None = Field(default=None, max_length=256)
    routing_rule_code: str | None = Field(default=None, max_length=120)
    triggered_by_department_id: UUID | None = None
    deduplication_key: str | None = Field(default=None, max_length=256)
    delivery_channel: DeliveryChannel = DeliveryChannel.REALTIME

    @model_validator(mode="after")
    def _validate_target_scope(self) -> "DepartmentAlertCreateRequest":
        if self.alert_scope == AlertScope.TARGETED and not self.target_department_ids:
            raise ValueError("target_department_ids must be provided for targeted alerts.")
        return self


class NotificationResponse(PRAVAHBaseSchema):
    id: UUID
    recipient_profile_id: UUID | None = None
    recipient_department_id: UUID | None = None
    alert_scope: AlertScope = AlertScope.TARGETED
    notification_type: str
    severity: NotificationSeverity
    title: str
    body: str
    entity_type: str | None = None
    entity_id: UUID | None = None
    notification_reason: str | None = None
    routing_rule_code: str | None = None
    triggered_by_department_id: UUID | None = None
    deduplication_key: str | None = None
    auto_deploy_triggered: bool = False
    delivery_channel: DeliveryChannel
    incident_category: str | None = None
    incident_summary: str | None = None
    location_metadata: dict[str, Any] | None = None
    acknowledged_at: UTCDatetime | None = None
    acknowledged_by_profile_id: UUID | None = None
    push_delivery_status: str = "in_app_realtime_only"
    is_read: bool = False
    read_at: UTCDatetime | None = None
    created_at: UTCDatetime


class NotificationMarkReadRequest(PRAVAHBaseSchema):
    notification_ids: list[UUID] = Field(..., min_length=1, max_length=100)


class NotificationListResponse(PRAVAHBaseSchema):
    items: list[NotificationResponse]
    unread_count: int = 0
    unacknowledged_count: int = 0
    external_push_configured: bool = False
    external_push_note: str = (
        "External push notification credentials unavailable; in-app Supabase Realtime and PostgreSQL inbox active."
    )
    sync_timestamp: UTCDatetime
