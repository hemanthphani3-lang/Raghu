"""Department catalog service serving the eight Visakhapatnam response departments."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from app.core.config import Settings
from app.schemas.common import DepartmentCategory, GeoPoint, PaginationMeta
from app.schemas.department import DepartmentListResponse, DepartmentResponse

_SEED_TIMESTAMP = datetime(2026, 12, 22, 0, 0, 0, tzinfo=timezone.utc)

_REFERENCE_DEPARTMENTS: tuple[DepartmentResponse, ...] = (
    DepartmentResponse(
        id=UUID("11111111-1111-4111-8111-000000000001"),
        code="police",
        name="Visakhapatnam City Police",
        short_name="VSP Police",
        category=DepartmentCategory.LAW_ENFORCEMENT,
        description="Law and order, traffic corridor clearance, perimeter security, and crowd evacuation coordination.",
        headquarters_address="Police Commissionerate, Suryabagh, Visakhapatnam",
        headquarters_location=GeoPoint(latitude=17.7118, longitude=83.3025),
        is_active=True,
        created_at=_SEED_TIMESTAMP,
        updated_at=_SEED_TIMESTAMP,
    ),
    DepartmentResponse(
        id=UUID("11111111-1111-4111-8111-000000000002"),
        code="fire_rescue",
        name="AP State Disaster Response & Fire Services (Visakhapatnam)",
        short_name="Fire & Rescue",
        category=DepartmentCategory.FIRE_RESCUE,
        description="Fire suppression, industrial/structural search and rescue, and rapid extrication.",
        headquarters_address="District Fire Office, Marripalem, Visakhapatnam",
        headquarters_location=GeoPoint(latitude=17.7385, longitude=83.2584),
        is_active=True,
        created_at=_SEED_TIMESTAMP,
        updated_at=_SEED_TIMESTAMP,
    ),
    DepartmentResponse(
        id=UUID("11111111-1111-4111-8111-000000000003"),
        code="medical_health",
        name="District Medical & Health / 108 EMS",
        short_name="Medical & 108",
        category=DepartmentCategory.MEDICAL_HEALTH,
        description="Pre-hospital triage, 108 ambulance dispatch, mass casualty staging, and hospital bed routing.",
        headquarters_address="King George Hospital Campus, Maharanipeta, Visakhapatnam",
        headquarters_location=GeoPoint(latitude=17.7077, longitude=83.3069),
        is_active=True,
        created_at=_SEED_TIMESTAMP,
        updated_at=_SEED_TIMESTAMP,
    ),
    DepartmentResponse(
        id=UUID("11111111-1111-4111-8111-000000000004"),
        code="municipal_gvmc",
        name="Greater Visakhapatnam Municipal Corporation (GVMC) Engineering",
        short_name="GVMC",
        category=DepartmentCategory.MUNICIPAL,
        description="Urban flood pumping, storm-drain de-silting, fallen tree and debris clearance, and civic shelters.",
        headquarters_address="GVMC Main Office, Tenneti Bhavan, Asilmetta, Visakhapatnam",
        headquarters_location=GeoPoint(latitude=17.7267, longitude=83.3105),
        is_active=True,
        created_at=_SEED_TIMESTAMP,
        updated_at=_SEED_TIMESTAMP,
    ),
    DepartmentResponse(
        id=UUID("11111111-1111-4111-8111-000000000005"),
        code="ndr_sdrf",
        name="NDRF / SDRF Disaster Response Force",
        short_name="NDRF / SDRF",
        category=DepartmentCategory.DISASTER_FORCE,
        description="Specialized cyclone, flood boat rescue, collapsed structure urban search and rescue (USAR).",
        headquarters_address="Disaster Response Staging Base, Madhurawada, Visakhapatnam",
        headquarters_location=GeoPoint(latitude=17.8122, longitude=83.3568),
        is_active=True,
        created_at=_SEED_TIMESTAMP,
        updated_at=_SEED_TIMESTAMP,
    ),
    DepartmentResponse(
        id=UUID("11111111-1111-4111-8111-000000000006"),
        code="power_epdcl",
        name="APEPDCL Power & Electrical Utility Response",
        short_name="APEPDCL",
        category=DepartmentCategory.POWER_UTILITY,
        description="Emergency feeder isolation, downed high-voltage line safety, and hospital/shelter backup power.",
        headquarters_address="APEPDCL Corporate Office, Seethammadhara, Visakhapatnam",
        headquarters_location=GeoPoint(latitude=17.7413, longitude=83.3137),
        is_active=True,
        created_at=_SEED_TIMESTAMP,
        updated_at=_SEED_TIMESTAMP,
    ),
    DepartmentResponse(
        id=UUID("11111111-1111-4111-8111-000000000007"),
        code="revenue_civil",
        name="District Collectorate, Revenue & Civil Supplies",
        short_name="Revenue & Relief",
        category=DepartmentCategory.CIVIL_ADMINISTRATION,
        description="Evacuation directives, relief camp administration, food/water logistics, and inter-agency escalation.",
        headquarters_address="District Collectorate, Maharanipeta, Visakhapatnam",
        headquarters_location=GeoPoint(latitude=17.7058, longitude=83.3092),
        is_active=True,
        created_at=_SEED_TIMESTAMP,
        updated_at=_SEED_TIMESTAMP,
    ),
    DepartmentResponse(
        id=UUID("11111111-1111-4111-8111-000000000008"),
        code="coastal_industrial",
        name="Coastal Security, Port & Industrial Hazmat Response",
        short_name="Coastal & Hazmat",
        category=DepartmentCategory.COASTAL_INDUSTRIAL,
        description="Coastal/marine distress, port perimeter response, and industrial chemical/hazmat containment.",
        headquarters_address="Visakhapatnam Port & Coastal Response Hub, Harbour Area",
        headquarters_location=GeoPoint(latitude=17.6941, longitude=83.2856),
        is_active=True,
        created_at=_SEED_TIMESTAMP,
        updated_at=_SEED_TIMESTAMP,
    ),
)


class DepartmentService:
    """Provides department records from reference catalog (Subphase 1.1) or DB (Subphase 1.2+)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def list_departments(
        self,
        *,
        active_only: bool = True,
        category: DepartmentCategory | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> DepartmentListResponse:
        filtered = [
            dept
            for dept in _REFERENCE_DEPARTMENTS
            if (not active_only or dept.is_active)
            and (category is None or dept.category == category)
        ]
        sliced = filtered[offset : offset + limit]
        return DepartmentListResponse(
            source="reference_catalog",
            items=sliced,
            pagination=PaginationMeta(
                total=len(filtered),
                limit=limit,
                offset=offset,
            ),
        )
