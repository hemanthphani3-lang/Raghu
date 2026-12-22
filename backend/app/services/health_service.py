"""Health and database readiness diagnostic service."""

from __future__ import annotations

from datetime import datetime, timezone

from app.core.config import Settings
from app.db.session import check_database_health
from app.schemas.health import AppHealthResponse, DatabaseHealthResponse


class HealthService:
    """Computes sanitized application and database health snapshots."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def get_app_health(self) -> AppHealthResponse:
        return AppHealthResponse(
            status="ok",
            service="pravah-api",
            version=self._settings.app_version,
            environment=self._settings.environment,
            database_configured=self._settings.is_database_configured,
            timestamp=datetime.now(timezone.utc),
        )

    def get_database_health(self) -> tuple[int, DatabaseHealthResponse]:
        result = check_database_health(self._settings)
        http_status = 503 if result.status == "unhealthy" else 200
        payload = DatabaseHealthResponse(
            status=result.status,
            configured=result.configured,
            reachable=result.reachable,
            backend="postgresql+psycopg",
            message=result.message,
            timestamp=datetime.now(timezone.utc),
        )
        return http_status, payload
