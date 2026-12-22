"""Unit tests for StorageService validation, magic-byte inspection, and access policies."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.auth.types import AuthenticatedPrincipal
from app.core.config import Settings
from app.core.exceptions import ForbiddenError, ValidationFailedError
from app.schemas.common import RoleScope
from app.services.storage_service import StorageService


def _make_principal(scope: RoleScope, role_code: str, dept_id=None) -> AuthenticatedPrincipal:
    return AuthenticatedPrincipal(
        profile_id=uuid4(),
        full_name="Test User",
        role_id=uuid4(),
        role_code=role_code,
        role_name=role_code,
        scope=scope,
        is_active=True,
        department_id=dept_id,
    )


def test_storage_validation_rejects_empty_oversized_and_spoofed_files() -> None:
    settings = Settings(_env_file=None, storage_max_file_size_bytes=1024)
    service = StorageService(settings)
    civilian = _make_principal(RoleScope.CIVILIAN, "civilian")

    with pytest.raises(ValidationFailedError):
        service.upload_private_object(
            principal=civilian,
            bucket_kind="incident_media",
            filename="empty.png",
            content_type="image/png",
            data=b"",
        )

    with pytest.raises(ValidationFailedError):
        service.upload_private_object(
            principal=civilian,
            bucket_kind="incident_media",
            filename="huge.png",
            content_type="image/png",
            data=b"\x89PNG\r\n\x1a\n" + (b"x" * 2048),
        )

    # Spoofed image/png carrying plain script bytes
    with pytest.raises(ValidationFailedError):
        service.upload_private_object(
            principal=civilian,
            bucket_kind="incident_media",
            filename="evil.png",
            content_type="image/png",
            data=b"<script>alert(1)</script>",
        )

    # Disallowed executable MIME
    with pytest.raises(ValidationFailedError):
        service.upload_private_object(
            principal=civilian,
            bucket_kind="incident_documents",
            filename="shell.sh",
            content_type="application/x-sh",
            data=b"#!/bin/sh",
        )


def test_storage_authorization_enforces_owner_department_and_denies_unrelated_users() -> None:
    settings = Settings(_env_file=None)
    service = StorageService(settings)
    owner = _make_principal(RoleScope.CIVILIAN, "civilian")
    other_civilian = _make_principal(RoleScope.CIVILIAN, "civilian")
    analyst = _make_principal(RoleScope.DEVELOPER, "developer_analyst")
    dept_officer = _make_principal(RoleScope.DEPARTMENT, "department_officer", dept_id=uuid4())

    obj_path = f"{owner.profile_id}/{uuid4()}.png"
    bucket = settings.supabase_storage_incident_bucket

    assert (
        service.authorize_object_access(principal=owner, bucket_name=bucket, object_path=obj_path)
        == obj_path
    )
    assert (
        service.authorize_object_access(
            principal=dept_officer, bucket_name=bucket, object_path=obj_path
        )
        == obj_path
    )

    with pytest.raises(ForbiddenError):
        service.authorize_object_access(
            principal=other_civilian, bucket_name=bucket, object_path=obj_path
        )

    with pytest.raises(ForbiddenError):
        service.authorize_object_access(
            principal=analyst, bucket_name=bucket, object_path=obj_path
        )

    with pytest.raises(ValidationFailedError):
        service.authorize_object_access(
            principal=owner, bucket_name=bucket, object_path="../secret/file.png"
        )
