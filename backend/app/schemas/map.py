"""Role-based GIS map foundation, analytics aggregate, and GPS independence contracts (Amendment A03)."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from pydantic import Field

from app.schemas.auth import RescueTeamSummary
from app.schemas.common import GeoPoint, PRAVAHBaseSchema, UTCDatetime
from app.schemas.department import DepartmentResponse


class DepartmentMapContextResponse(PRAVAHBaseSchema):
    map_engine: Literal["maplibre"] = "maplibre"
    access_scope: Literal["departmental"] = "departmental"
    authorized_department_id: UUID
    authorized_department_code: str
    authorized_department_name: str
    viewport_center: GeoPoint
    permitted_layers: list[str] = Field(default_factory=list)
    department_anchor: DepartmentResponse | None = None
    live_layers_status: Literal["pending_phase_2"] = "pending_phase_2"
    auto_deployment_enabled: Literal[False] = False


class RescueMapContextResponse(PRAVAHBaseSchema):
    map_engine: Literal["maplibre"] = "maplibre"
    access_scope: Literal["rescue"] = "rescue"
    authorized_department_id: UUID
    authorized_department_code: str | None = None
    authorized_department_name: str
    assigned_rescue_team: RescueTeamSummary
    viewport_center: GeoPoint
    permitted_layers: list[str] = Field(default_factory=list)
    mission_restricted_only: Literal[True] = True
    citywide_browsing_permitted: Literal[False] = False
    live_layers_status: Literal["pending_phase_2"] = "pending_phase_2"


class GeospatialCategoryAggregate(PRAVAHBaseSchema):
    category: str
    active_departments_count: int


class GeospatialAnalyticsSummaryResponse(PRAVAHBaseSchema):
    access_scope: Literal["analytics_aggregate"] = "analytics_aggregate"
    interactive_map_permitted: Literal[False] = False
    live_location_records_exposed: Literal[False] = False
    active_departments_count: int
    spatial_index_engine: str = "PostgreSQL + PostGIS (SRID 4326 GIST)"
    cluster_metrics_status: Literal["pending_phase_2"] = "pending_phase_2"
    category_distribution: list[GeospatialCategoryAggregate] = Field(default_factory=list)
    generated_at: UTCDatetime


class CivilianGpsDraftValidationResponse(PRAVAHBaseSchema):
    accepted_for_contract: bool = True
    caller_scope: Literal["civilian", "guest"]
    has_map_access: Literal[False] = False
    submission_mode: Literal["validation_foundation_pending_phase_2"] = "validation_foundation_pending_phase_2"
    latitude: float
    longitude: float
    location_accuracy_m: float | None = None
    location_captured_at: UTCDatetime | None = None
    is_sos: bool = False
