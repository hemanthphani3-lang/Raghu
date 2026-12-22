"""Interdepartmental messaging and notification API contracts."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import Field

from app.schemas.common import (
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


class NotificationResponse(PRAVAHBaseSchema):
    id: UUID
    recipient_profile_id: UUID | None = None
    recipient_department_id: UUID | None = None
    notification_type: str
    severity: NotificationSeverity
    title: str
    body: str
    entity_type: str | None = None
    entity_id: UUID | None = None
    delivery_channel: DeliveryChannel
    is_read: bool = False
    read_at: UTCDatetime | None = None
    created_at: UTCDatetime


class NotificationMarkReadRequest(PRAVAHBaseSchema):
    notification_ids: list[UUID] = Field(..., min_length=1, max_length=100)
