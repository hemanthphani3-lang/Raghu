"""Health check response contracts."""

from __future__ import annotations

from typing import Literal

from app.schemas.common import PRAVAHBaseSchema, UTCDatetime


class AppHealthResponse(PRAVAHBaseSchema):
    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: str
    database_configured: bool
    timestamp: UTCDatetime


class DatabaseHealthResponse(PRAVAHBaseSchema):
    status: Literal["unconfigured", "healthy", "unhealthy"]
    configured: bool
    reachable: bool
    backend: Literal["postgresql+psycopg"] = "postgresql+psycopg"
    message: str
    timestamp: UTCDatetime
