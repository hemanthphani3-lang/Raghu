"""Protected Supabase Storage service for private incident media and documents."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timedelta, timezone
from pathlib import PurePosixPath
from uuid import UUID, uuid4

from supabase import Client

from app.auth.types import AuthenticatedPrincipal
from app.core.config import Settings
from app.core.exceptions import (
    ForbiddenError,
    NotFoundError,
    ServiceUnavailableError,
    ValidationFailedError,
)
from app.schemas.common import ErrorDetail, RoleScope
from app.schemas.storage import (
    StorageBucketKind,
    StorageSignedUrlResponse,
    StorageUploadResponse,
)
from app.services.supabase_client import create_supabase_admin_client

logger = logging.getLogger("pravah.storage")

_MIME_EXTENSIONS: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "application/pdf": ".pdf",
    "text/plain": ".txt",
    "application/json": ".json",
}


def _detect_magic_mime(data: bytes, declared_mime: str) -> str:
    """Validate binary signatures so spoofed Content-Types cannot bypass bucket rules."""
    if declared_mime == "image/jpeg" and data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if declared_mime == "image/png" and data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if declared_mime == "image/webp" and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    if declared_mime == "application/pdf" and data.startswith(b"%PDF-"):
        return "application/pdf"
    if declared_mime in {"text/plain", "application/json"}:
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValidationFailedError(
                "Text/JSON file must be valid UTF-8.",
                details=[ErrorDetail(field="file", message="Invalid UTF-8 content.")],
            ) from exc
        return declared_mime
    raise ValidationFailedError(
        "File content signature does not match declared content type.",
        details=[
            ErrorDetail(
                field="content_type",
                message=f"Content signature mismatch for '{declared_mime}'.",
                issue_type="invalid_file_signature",
            )
        ],
    )


class StorageService:
    """Manages private Supabase Storage uploads and RBAC-enforced signed URLs."""

    def __init__(self, settings: Settings, *, client: Client | None = None) -> None:
        self._settings = settings
        self._client = client

    def _get_client(self) -> Client:
        return self._client or create_supabase_admin_client(self._settings)

    def resolve_bucket_name(self, bucket_kind: StorageBucketKind) -> str:
        if bucket_kind == "incident_media":
            return self._settings.supabase_storage_incident_bucket
        return self._settings.supabase_storage_document_bucket

    def allowed_mime_types_for_bucket(self, bucket_name: str) -> set[str]:
        if bucket_name == self._settings.supabase_storage_incident_bucket:
            return set(self._settings.storage_allowed_image_mime_types)
        if bucket_name == self._settings.supabase_storage_document_bucket:
            return set(self._settings.storage_allowed_document_mime_types)
        raise ValidationFailedError(
            "Unsupported storage bucket.",
            details=[ErrorDetail(field="bucket", message=f"Unknown bucket '{bucket_name}'.")],
        )

    def upload_private_object(
        self,
        *,
        principal: AuthenticatedPrincipal,
        bucket_kind: StorageBucketKind,
        filename: str,
        content_type: str,
        data: bytes,
    ) -> StorageUploadResponse:
        return self._upload_validated_object(
            owner_prefix=str(principal.profile_id),
            uploaded_by_profile_id=principal.profile_id,
            bucket_kind=bucket_kind,
            filename=filename,
            content_type=content_type,
            data=data,
        )

    def upload_guest_incident_image(
        self,
        *,
        guest_session_id: UUID,
        filename: str,
        content_type: str,
        data: bytes,
    ) -> StorageUploadResponse:
        return self._upload_validated_object(
            owner_prefix=f"guest-{guest_session_id}",
            uploaded_by_profile_id=guest_session_id,
            bucket_kind="incident_media",
            filename=filename,
            content_type=content_type,
            data=data,
        )

    def _upload_validated_object(
        self,
        *,
        owner_prefix: str,
        uploaded_by_profile_id: UUID,
        bucket_kind: StorageBucketKind,
        filename: str,
        content_type: str,
        data: bytes,
    ) -> StorageUploadResponse:
        bucket_name = self.resolve_bucket_name(bucket_kind)
        allowed_mimes = self.allowed_mime_types_for_bucket(bucket_name)

        normalized_mime = content_type.split(";")[0].strip().lower()
        if normalized_mime not in allowed_mimes:
            raise ValidationFailedError(
                "Unsupported file format for target private bucket.",
                details=[
                    ErrorDetail(
                        field="content_type",
                        message=f"'{normalized_mime}' is not allowed in bucket '{bucket_name}'.",
                        issue_type="unsupported_media_type",
                    )
                ],
            )

        if not data:
            raise ValidationFailedError(
                "Uploaded file cannot be empty.",
                details=[ErrorDetail(field="file", message="File size must be greater than 0 bytes.")],
            )

        if len(data) > self._settings.storage_max_file_size_bytes:
            raise ValidationFailedError(
                "Uploaded file exceeds maximum allowed size.",
                details=[
                    ErrorDetail(
                        field="file",
                        message=f"Maximum allowed size is {self._settings.storage_max_file_size_bytes} bytes.",
                        issue_type="file_too_large",
                    )
                ],
            )

        verified_mime = _detect_magic_mime(data, normalized_mime)
        ext = _MIME_EXTENSIONS.get(verified_mime, "")
        object_id = uuid4()
        safe_original_name = PurePosixPath(filename or "upload").name
        object_path = f"{owner_prefix}/{object_id}{ext}"
        digest = hashlib.sha256(data).hexdigest()

        client = self._get_client()
        try:
            client.storage.from_(bucket_name).upload(
                path=object_path,
                file=data,
                file_options={"content-type": verified_mime, "upsert": "false"},
            )
        except Exception as exc:
            logger.warning("Supabase Storage upload failed for bucket=%s", bucket_name)
            raise ServiceUnavailableError("Storage upload failed.") from exc

        return StorageUploadResponse(
            object_id=object_id,
            bucket=bucket_name,
            object_path=object_path,
            original_filename=safe_original_name,
            content_type=verified_mime,
            size_bytes=len(data),
            sha256=digest,
            uploaded_by_profile_id=uploaded_by_profile_id,
            uploaded_at=datetime.now(timezone.utc),
            is_private=True,
        )

    def authorize_object_access(
        self,
        *,
        principal: AuthenticatedPrincipal,
        bucket_name: str,
        object_path: str,
    ) -> str:
        """Enforce least-privilege private storage access in FastAPI before signing URLs."""
        # Reject unknown buckets or directory traversal attempts
        self.allowed_mime_types_for_bucket(bucket_name)
        cleaned = object_path.strip().lstrip("/")
        if not cleaned or ".." in PurePosixPath(cleaned).parts:
            raise ValidationFailedError(
                "Invalid object path.",
                details=[ErrorDetail(field="object_path", message="Invalid storage object path.")],
            )

        owner_prefix = PurePosixPath(cleaned).parts[0]
        is_owner = owner_prefix == str(principal.profile_id)
        is_authorized_responder = principal.scope == RoleScope.DEPARTMENT
        is_admin = principal.role_code == "system_admin"

        if not (is_owner or is_authorized_responder or is_admin):
            raise ForbiddenError("You are not authorized to access this protected storage object.")

        return cleaned

    def create_authorized_signed_url(
        self,
        *,
        principal: AuthenticatedPrincipal,
        bucket_name: str,
        object_path: str,
        expires_in_seconds: int | None = None,
    ) -> StorageSignedUrlResponse:
        cleaned_path = self.authorize_object_access(
            principal=principal,
            bucket_name=bucket_name,
            object_path=object_path,
        )
        ttl = expires_in_seconds or self._settings.storage_signed_url_ttl_seconds
        client = self._get_client()
        try:
            res = client.storage.from_(bucket_name).create_signed_url(cleaned_path, ttl)
        except Exception as exc:
            logger.warning("Signed URL generation failed for bucket=%s", bucket_name)
            raise NotFoundError("Requested storage object was not found.") from exc

        signed_url = res.get("signedURL") or res.get("signedUrl") or res.get("signed_url")
        if not signed_url:
            raise NotFoundError("Requested storage object was not found.")

        return StorageSignedUrlResponse(
            bucket=bucket_name,
            object_path=cleaned_path,
            signed_url=signed_url,
            expires_in_seconds=ttl,
            expires_at=datetime.now(timezone.utc) + timedelta(seconds=ttl),
        )

    def delete_object(
        self,
        *,
        principal: AuthenticatedPrincipal,
        bucket_name: str,
        object_path: str,
    ) -> None:
        cleaned_path = self.authorize_object_access(
            principal=principal,
            bucket_name=bucket_name,
            object_path=object_path,
        )
        owner_prefix = PurePosixPath(cleaned_path).parts[0]
        if owner_prefix != str(principal.profile_id) and principal.role_code != "system_admin":
            raise ForbiddenError("Only the uploader or system admin may delete this object.")

        client = self._get_client()
        try:
            client.storage.from_(bucket_name).remove([cleaned_path])
        except Exception as exc:
            logger.warning("Storage object deletion failed for bucket=%s", bucket_name)
            raise ServiceUnavailableError("Storage deletion failed.") from exc
