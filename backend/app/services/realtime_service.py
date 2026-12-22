"""Supabase Realtime channel specification and authorization metadata helpers.

Uses Supabase Realtime as the single client-facing real-time transport; official
state is always validated by FastAPI and persisted in PostgreSQL first.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from app.auth.types import AuthenticatedPrincipal
from app.core.exceptions import ForbiddenError
from app.schemas.common import RoleScope

# Authoritative tables registered in the PostgreSQL `supabase_realtime` publication
REALTIME_ENABLED_TABLES: tuple[str, ...] = (
    "incidents",
    "incident_claims",
    "supporting_department_assignments",
    "notifications",
    "messages",
    "resources",
    "resource_availability_records",
    "resource_requests",
    "rescue_missions",
    "mission_updates",
    "location_updates",
    "allocation_plans",
)


@dataclass(frozen=True)
class RealtimeSubscriptionSpec:
    channel_name: str
    schema: str
    table: str
    event: str
    filter_expr: str | None


def build_department_notifications_subscription(
    principal: AuthenticatedPrincipal,
    *,
    department_id: UUID,
) -> RealtimeSubscriptionSpec:
    """Build an authorized Realtime Postgres Changes subscription for a department."""
    if principal.role_code != "system_admin" and (
        principal.scope != RoleScope.DEPARTMENT or principal.department_id != department_id
    ):
        raise ForbiddenError("Not authorized to subscribe to another department's alert stream.")

    return RealtimeSubscriptionSpec(
        channel_name=f"pravah:department:{department_id}:notifications",
        schema="public",
        table="notifications",
        event="INSERT",
        filter_expr=f"recipient_department_id=eq.{department_id}",
    )


def build_user_notifications_subscription(
    principal: AuthenticatedPrincipal,
) -> RealtimeSubscriptionSpec:
    """Build an authorized Realtime Postgres Changes subscription for the signed-in user."""
    return RealtimeSubscriptionSpec(
        channel_name=f"pravah:user:{principal.profile_id}:notifications",
        schema="public",
        table="notifications",
        event="INSERT",
        filter_expr=f"recipient_profile_id=eq.{principal.profile_id}",
    )


def build_channel_messages_subscription(
    *,
    channel_id: UUID,
    is_authorized_member: bool,
) -> RealtimeSubscriptionSpec:
    """Build an authorized Realtime subscription for an interdepartmental or mission channel."""
    if not is_authorized_member:
        raise ForbiddenError("User is not an authorized member of this communication channel.")

    return RealtimeSubscriptionSpec(
        channel_name=f"pravah:channel:{channel_id}:messages",
        schema="public",
        table="messages",
        event="INSERT",
        filter_expr=f"channel_id=eq.{channel_id}",
    )
