"""Department catalog service supporting database-configurable department availability."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import literal_column, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db.session import get_session_factory
from app.models.identity import Department
from app.schemas.common import DepartmentCategory, GeoPoint, PaginationMeta
from app.schemas.department import DepartmentListResponse, DepartmentResponse

logger = logging.getLogger("pravah.departments")

_SEED_TIMESTAMP = datetime(2026, 12, 22, 0, 0, 0, tzinfo=timezone.utc)

# Five finalized active Visakhapatnam departments for database-independent Subphase 1.1 fallback.
# Existing UUIDs (.0001, .0002, .0003, .0006) are preserved; Transport Department uses .0009.
_REFERENCE_DEPARTMENTS: tuple[DepartmentResponse, ...] = (
    DepartmentResponse(
        id=UUID("11111111-1111-4111-8111-000000000001"),
        code="police",
        name="Police Department",
        short_name="Police",
        category=DepartmentCategory.LAW_ENFORCEMENT,
        description="Law and order, traffic corridor clearance, perimeter security, and crowd evacuation coordination in Visakhapatnam.",
        headquarters_address="Police Commissionerate, Suryabagh, Visakhapatnam",
        headquarters_location=GeoPoint(latitude=17.7118, longitude=83.3025),
        is_active=True,
        created_at=_SEED_TIMESTAMP,
        updated_at=_SEED_TIMESTAMP,
    ),
    DepartmentResponse(
        id=UUID("11111111-1111-4111-8111-000000000002"),
        code="fire_rescue",
        name="Fire and Emergency Services",
        short_name="Fire & Emergency",
        category=DepartmentCategory.FIRE_RESCUE,
        description="Fire suppression, structural/urban search and rescue, and rapid emergency extrication.",
        headquarters_address="District Fire Office, Marripalem, Visakhapatnam",
        headquarters_location=GeoPoint(latitude=17.7385, longitude=83.2584),
        is_active=True,
        created_at=_SEED_TIMESTAMP,
        updated_at=_SEED_TIMESTAMP,
    ),
    DepartmentResponse(
        id=UUID("11111111-1111-4111-8111-000000000003"),
        code="medical_health",
        name="Medical and Health Services",
        short_name="Medical & Health",
        category=DepartmentCategory.MEDICAL_HEALTH,
        description="Pre-hospital triage, emergency ambulance dispatch, casualty staging, and hospital bed routing.",
        headquarters_address="King George Hospital Campus, Maharanipeta, Visakhapatnam",
        headquarters_location=GeoPoint(latitude=17.7077, longitude=83.3069),
        is_active=True,
        created_at=_SEED_TIMESTAMP,
        updated_at=_SEED_TIMESTAMP,
    ),
    DepartmentResponse(
        id=UUID("11111111-1111-4111-8111-000000000009"),
        code="transport",
        name="Transport Department",
        short_name="Transport",
        category=DepartmentCategory.TRANSPORT,
        description="Emergency evacuation fleet mobilization, transit corridor rerouting, and heavy transport vehicle logistics.",
        headquarters_address="District Transport Office, Madhavadhara, Visakhapatnam",
        headquarters_location=GeoPoint(latitude=17.7445, longitude=83.2681),
        is_active=True,
        created_at=_SEED_TIMESTAMP,
        updated_at=_SEED_TIMESTAMP,
    ),
    DepartmentResponse(
        id=UUID("11111111-1111-4111-8111-000000000006"),
        code="power_epdcl",
        name="APEPDCL",
        short_name="APEPDCL",
        category=DepartmentCategory.POWER_UTILITY,
        description="Emergency feeder isolation, downed high-voltage line safety, and critical facility backup power restoration.",
        headquarters_address="APEPDCL Corporate Office, Seethammadhara, Visakhapatnam",
        headquarters_location=GeoPoint(latitude=17.7413, longitude=83.3137),
        is_active=True,
        created_at=_SEED_TIMESTAMP,
        updated_at=_SEED_TIMESTAMP,
    ),
)


class DepartmentService:
    """Queries active departments from PostgreSQL when configured, or from the fallback catalog."""

    def __init__(
        self,
        settings: Settings,
        *,
        catalog: Sequence[DepartmentResponse] | None = None,
        session_factory: sessionmaker[Session] | None = None,
    ) -> None:
        self._settings = settings
        self._catalog = tuple(catalog) if catalog is not None else _REFERENCE_DEPARTMENTS
        self._session_factory = session_factory

    def list_departments(
        self,
        *,
        active_only: bool = True,
        category: DepartmentCategory | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> DepartmentListResponse:
        factory = self._session_factory or (
            get_session_factory(self._settings) if self._settings.is_database_configured else None
        )
        if factory is not None:
            try:
                return self._list_from_database(
                    factory,
                    active_only=active_only,
                    category=category,
                    limit=limit,
                    offset=offset,
                )
            except SQLAlchemyError:
                logger.warning(
                    "Database department query failed; falling back to reference catalog."
                )

        return self._list_from_catalog(
            active_only=active_only,
            category=category,
            limit=limit,
            offset=offset,
        )

    def _list_from_catalog(
        self,
        *,
        active_only: bool,
        category: DepartmentCategory | None,
        limit: int,
        offset: int,
    ) -> DepartmentListResponse:
        filtered = [
            dept
            for dept in self._catalog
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

    def _list_from_database(
        self,
        factory: sessionmaker[Session],
        *,
        active_only: bool,
        category: DepartmentCategory | None,
        limit: int,
        offset: int,
    ) -> DepartmentListResponse:
        stmt = select(
            Department.id,
            Department.code,
            Department.name,
            Department.short_name,
            Department.category,
            Department.description,
            Department.contact_phone,
            Department.contact_email,
            Department.headquarters_address,
            Department.is_active,
            Department.is_emergency_response_eligible,
            Department.assigned_hazard_categories,
            Department.created_at,
            Department.updated_at,
            literal_column("ST_Y(headquarters_location::geometry)").label("hq_lat"),
            literal_column("ST_X(headquarters_location::geometry)").label("hq_lon"),
            literal_column(
                "(SELECT COALESCE(array_agg(p.email), ARRAY[]::text[]) "
                "FROM public.profiles p JOIN public.roles r ON r.id = p.role_id "
                "WHERE p.department_id = departments.id AND r.code = 'department_admin' "
                "AND p.is_active = TRUE AND p.email IS NOT NULL)"
            ).label("admin_emails"),
        )
        if active_only:
            stmt = stmt.where(Department.is_active.is_(True))
        if category is not None:
            stmt = stmt.where(Department.category == category)
        stmt = stmt.order_by(Department.code.asc())

        with factory() as session:
            rows = session.execute(stmt).all()

        records = [
            DepartmentResponse(
                id=row.id,
                code=row.code,
                name=row.name,
                short_name=row.short_name,
                category=DepartmentCategory(row.category),
                description=row.description,
                contact_phone=row.contact_phone,
                contact_email=row.contact_email,
                headquarters_address=row.headquarters_address,
                headquarters_location=(
                    GeoPoint(latitude=float(row.hq_lat), longitude=float(row.hq_lon))
                    if row.hq_lat is not None and row.hq_lon is not None
                    else None
                ),
                is_active=row.is_active,
                is_emergency_response_eligible=bool(row.is_emergency_response_eligible),
                assigned_hazard_categories=list(row.assigned_hazard_categories or []),
                admin_emails=list(row.admin_emails or []),
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
            for row in rows
        ]
        sliced = records[offset : offset + limit]
        return DepartmentListResponse(
            source="database",
            items=sliced,
            pagination=PaginationMeta(
                total=len(records),
                limit=limit,
                offset=offset,
            ),
        )
