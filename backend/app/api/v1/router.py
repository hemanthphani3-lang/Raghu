"""Top-level /api/v1 router registry."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.allocations import router as allocations_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.auth import router as auth_router
from app.api.v1.coordination import router as coordination_router
from app.api.v1.departments import router as departments_router
from app.api.v1.health import router as health_router
from app.api.v1.incidents import router as incidents_router
from app.api.v1.map import router as map_router
from app.api.v1.missions import router as missions_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.reports import router as reports_router
from app.api.v1.resources import router as resources_router
from app.api.v1.routing import router as routing_router
from app.api.v1.storage import router as storage_router
from app.api.v1.urgency import router as urgency_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(departments_router)
api_v1_router.include_router(reports_router)
api_v1_router.include_router(incidents_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(urgency_router)
api_v1_router.include_router(resources_router)
api_v1_router.include_router(allocations_router)
api_v1_router.include_router(missions_router)
api_v1_router.include_router(coordination_router)
api_v1_router.include_router(analytics_router)
api_v1_router.include_router(storage_router)
api_v1_router.include_router(map_router)
api_v1_router.include_router(routing_router)
