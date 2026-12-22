"""Shared FastAPI request dependencies."""

from __future__ import annotations

from fastapi import Depends, Request

from app.core.config import Settings, get_settings
from app.services.department_service import DepartmentService
from app.services.health_service import HealthService


def get_app_settings(request: Request) -> Settings:
    """Return app-scoped settings if attached during app creation, else cached settings."""
    app_settings = getattr(request.app.state, "settings", None)
    if isinstance(app_settings, Settings):
        return app_settings
    return get_settings()


def get_health_service(settings: Settings = Depends(get_app_settings)) -> HealthService:
    return HealthService(settings)


def get_department_service(settings: Settings = Depends(get_app_settings)) -> DepartmentService:
    return DepartmentService(settings)
