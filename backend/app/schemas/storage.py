"""Protected Supabase Storage upload and signed URL retrieval contracts."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import Field

from app.schemas.common import PRAVAHBaseSchema, UTCDatetime

StorageBucketKind = Literal["incident_media", "incident_documents"]


class StorageUploadResponse(PRAVAHBaseSchema):
    object_id: UUID
    bucket: str
    object_path: str
    original_filename: str
    content_type: str
    size_bytes: int = Field(..., gt=0)
    sha256: str
    uploaded_by_profile_id: UUID
    uploaded_at: UTCDatetime
    is_private: bool = True


class StorageSignedUrlResponse(PRAVAHBaseSchema):
    bucket: str
    object_path: str
    signed_url: str
    expires_in_seconds: int = Field(..., ge=30, le=3600)
    expires_at: UTCDatetime
