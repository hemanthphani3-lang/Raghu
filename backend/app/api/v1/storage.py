"""Version 1 protected Supabase Storage foundation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile

from app.api.deps import get_storage_service
from app.auth.dependencies import require_authenticated_principal, require_capability
from app.auth.types import AuthenticatedPrincipal
from app.schemas.common import ErrorResponse
from app.schemas.storage import (
    StorageBucketKind,
    StorageSignedUrlResponse,
    StorageUploadResponse,
)
from app.services.storage_service import StorageService

router = APIRouter(prefix="/storage", tags=["Storage"])


@router.post(
    "/objects",
    response_model=StorageUploadResponse,
    status_code=201,
    summary="Upload a validated file to a private Supabase Storage bucket",
    description=(
        "Validates file size, MIME type, and binary header signature, then uploads to a "
        "private Supabase bucket under `<profile_id>/<uuid>.<ext>`."
    ),
    responses={
        201: {"model": StorageUploadResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def upload_protected_object(
    bucket_kind: StorageBucketKind = Form(..., description="Target private bucket kind."),
    file: UploadFile = File(..., description="Image or document file."),
    principal: AuthenticatedPrincipal = Depends(require_capability("storage:upload_own")),
    storage_service: StorageService = Depends(get_storage_service),
) -> StorageUploadResponse:
    data = await file.read()
    return storage_service.upload_private_object(
        principal=principal,
        bucket_kind=bucket_kind,
        filename=file.filename or "upload",
        content_type=file.content_type or "application/octet-stream",
        data=data,
    )


@router.get(
    "/objects/{bucket}/{object_path:path}/signed-url",
    response_model=StorageSignedUrlResponse,
    summary="Create an authorized short-lived signed URL for a private object",
    description=(
        "Verifies ownership or departmental responder authorization before generating a "
        "short-lived signed URL for a private Supabase Storage object."
    ),
    responses={
        200: {"model": StorageSignedUrlResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
)
def get_signed_object_url(
    bucket: str,
    object_path: str,
    expires_in_seconds: int | None = Query(default=None, ge=30, le=3600),
    principal: AuthenticatedPrincipal = Depends(require_authenticated_principal),
    storage_service: StorageService = Depends(get_storage_service),
) -> StorageSignedUrlResponse:
    return storage_service.create_authorized_signed_url(
        principal=principal,
        bucket_name=bucket,
        object_path=object_path,
        expires_in_seconds=expires_in_seconds,
    )
