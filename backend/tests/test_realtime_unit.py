"""Unit tests for Supabase Realtime channel authorization helpers."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.auth.types import AuthenticatedPrincipal
from app.core.exceptions import ForbiddenError
from app.schemas.common import RoleScope
from app.services.realtime_service import (
    REALTIME_ENABLED_TABLES,
    build_channel_messages_subscription,
    build_department_notifications_subscription,
    build_user_notifications_subscription,
)


def test_realtime_subscription_authorization_enforces_department_and_membership() -> None:
    dept_a = uuid4()
    dept_b = uuid4()
    officer = AuthenticatedPrincipal(
        profile_id=uuid4(),
        full_name="Dept A Officer",
        role_id=uuid4(),
        role_code="department_officer",
        role_name="Department Officer",
        scope=RoleScope.DEPARTMENT,
        is_active=True,
        department_id=dept_a,
    )

    spec = build_department_notifications_subscription(officer, department_id=dept_a)
    assert spec.table == "notifications"
    assert str(dept_a) in (spec.filter_expr or "")

    with pytest.raises(ForbiddenError):
        build_department_notifications_subscription(officer, department_id=dept_b)

    user_spec = build_user_notifications_subscription(officer)
    assert str(officer.profile_id) in (user_spec.filter_expr or "")

    with pytest.raises(ForbiddenError):
        build_channel_messages_subscription(channel_id=uuid4(), is_authorized_member=False)

    assert "notifications" in REALTIME_ENABLED_TABLES
    assert "messages" in REALTIME_ENABLED_TABLES
    assert "incidents" in REALTIME_ENABLED_TABLES
