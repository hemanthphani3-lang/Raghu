"""Lightweight SQLAlchemy PostGIS Geography column type."""

from __future__ import annotations

from typing import Any

from sqlalchemy.types import UserDefinedType


class Geography(UserDefinedType[str]):
    """Represents a PostgreSQL PostGIS GEOGRAPHY(geometry_type, srid) column."""

    cache_ok = True

    def __init__(self, geometry_type: str = "Point", srid: int = 4326) -> None:
        self.geometry_type = geometry_type
        self.srid = srid

    def get_col_spec(self, **kw: Any) -> str:
        return f"GEOGRAPHY({self.geometry_type}, {self.srid})"
