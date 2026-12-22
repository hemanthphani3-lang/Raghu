"""Database-independent and configurable tests for the Visakhapatnam departments catalog."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.schemas.common import DepartmentCategory
from app.schemas.department import DepartmentResponse
from app.services.department_service import DepartmentService


def test_list_departments_returns_five_finalized_departments_with_retained_ids(
    client: TestClient,
) -> None:
    response = client.get("/api/v1/departments")
    assert response.status_code == 200

    data = response.json()
    assert data["source"] == "reference_catalog"
    assert data["pagination"] == {"total": 5, "limit": 20, "offset": 0}
    assert len(data["items"]) == 5

    by_code = {item["code"]: item for item in data["items"]}
    assert set(by_code.keys()) == {
        "police",
        "fire_rescue",
        "medical_health",
        "transport",
        "power_epdcl",
    }

    # Retained UUIDs must remain stable across the amendment
    assert by_code["police"]["id"] == "11111111-1111-4111-8111-000000000001"
    assert by_code["fire_rescue"]["id"] == "11111111-1111-4111-8111-000000000002"
    assert by_code["medical_health"]["id"] == "11111111-1111-4111-8111-000000000003"
    assert by_code["power_epdcl"]["id"] == "11111111-1111-4111-8111-000000000006"
    assert by_code["transport"]["id"] == "11111111-1111-4111-8111-000000000009"

    # Excluded departments must not appear in the active catalog
    for excluded_code in ("municipal_gvmc", "ndr_sdrf", "revenue_civil", "coastal_industrial"):
        assert excluded_code not in by_code

    for item in data["items"]:
        UUID(item["id"])
        loc = item["headquarters_location"]
        assert 17.0 <= loc["latitude"] <= 18.5
        assert 82.5 <= loc["longitude"] <= 84.0


def test_list_departments_filters_by_category_and_paginates(client: TestClient) -> None:
    filtered = client.get("/api/v1/departments", params={"category": "transport"})
    assert filtered.status_code == 200
    filtered_data = filtered.json()
    assert filtered_data["pagination"]["total"] == 1
    assert len(filtered_data["items"]) == 1
    assert filtered_data["items"][0]["code"] == "transport"

    paged = client.get("/api/v1/departments", params={"limit": 2, "offset": 1})
    assert paged.status_code == 200
    paged_data = paged.json()
    assert paged_data["pagination"] == {"total": 5, "limit": 2, "offset": 1}
    assert len(paged_data["items"]) == 2


def test_department_service_supports_arbitrary_configurable_department_counts(
    test_settings: Settings,
) -> None:
    now = datetime.now(timezone.utc)
    custom_catalog = [
        DepartmentResponse(
            id=uuid4(),
            code=f"custom_dept_{idx}",
            name=f"Custom Dept {idx}",
            short_name=f"CD{idx}",
            category=DepartmentCategory.LAW_ENFORCEMENT,
            is_active=(idx != 2),
            created_at=now,
            updated_at=now,
        )
        for idx in range(3)
    ]
    service = DepartmentService(test_settings, catalog=custom_catalog)

    active_result = service.list_departments(active_only=True)
    assert active_result.pagination.total == 2
    assert len(active_result.items) == 2

    all_result = service.list_departments(active_only=False)
    assert all_result.pagination.total == 3
    assert len(all_result.items) == 3
