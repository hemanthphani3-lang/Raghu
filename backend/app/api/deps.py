"""Shared FastAPI request dependencies."""

from __future__ import annotations

from fastapi import Depends, Request

from app.core.config import Settings, get_settings
from app.services.allocation_service import AllocationOptimizationService
from app.services.auth_service import AuthService
from app.services.department_service import DepartmentService
from app.services.health_service import HealthService
from app.services.incident_pipeline import IncidentIntelligenceService
from app.services.org_management_service import OrgManagementService
from app.services.osrm_service import OSRMRoutingService
from app.services.phase4_operations_service import Phase4OperationsService
from app.services.resource_service import ResourceInventoryService
from app.services.storage_service import StorageService
from app.services.urgency_service import UrgencyAssessmentService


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


def get_auth_service(settings: Settings = Depends(get_app_settings)) -> AuthService:
    return AuthService(settings)


def get_storage_service(settings: Settings = Depends(get_app_settings)) -> StorageService:
    return StorageService(settings)


def get_incident_intelligence_service(
    settings: Settings = Depends(get_app_settings),
) -> IncidentIntelligenceService:
    return IncidentIntelligenceService(settings)


def get_urgency_service(
    settings: Settings = Depends(get_app_settings),
) -> UrgencyAssessmentService:
    return UrgencyAssessmentService(settings)


def get_resource_service(
    settings: Settings = Depends(get_app_settings),
) -> ResourceInventoryService:
    return ResourceInventoryService(settings)


def get_osrm_service(
    settings: Settings = Depends(get_app_settings),
) -> OSRMRoutingService:
    return OSRMRoutingService(settings)


def get_allocation_service(
    settings: Settings = Depends(get_app_settings),
) -> AllocationOptimizationService:
    return AllocationOptimizationService(settings)


def get_phase4_operations_service(
    settings: Settings = Depends(get_app_settings),
) -> Phase4OperationsService:
    return Phase4OperationsService(settings)


def get_org_management_service(
    settings: Settings = Depends(get_app_settings),
) -> OrgManagementService:
    return OrgManagementService(settings)

