"""Database-independent tests for the Visakhapatnam departments catalog endpoint."""

from __future__ import annotations

from uuid import UUID

from fastapi.testclient import TestClient


def test_list_departments_returns_eight_visakhapatnam_departments(client: TestClient) -> None:
    response = client.get("/api/v1/departments")
    assert response.status_code == 200

    data = response.json()
    assert data["source"] == "reference_catalog"
    assert data["pagination"] == {"total": 8, "limit": 20, "offset": 0}
    assert len(data["items"]) == 8

    codes = {item["code"] for item in data["items"]}
    assert codes == {
        "police",
        "fire_rescue",
        "medical_health",
        "municipal_gvmc",
        "ndr_sdrf",
        "power_epdcl",
        "revenue_civil",
        "coastal_industrial",
    }

    for item in data["items"]:
        UUID(item["id"])
        loc = item["headquarters_location"]
        assert 17.0 <= loc["latitude"] <= 18.5
        assert 82.5 <= loc["longitude"] <= 84.0


def test_list_departments_filters_by_category_and_paginates(client: TestClient) -> None:
    filtered = client.get("/api/v1/departments", params={"category": "fire_rescue"})
    assert filtered.status_code == 200
    filtered_data = filtered.json()
    assert filtered_data["pagination"]["total"] == 1
    assert len(filtered_data["items"]) == 1
    assert filtered_data["items"][0]["code"] == "fire_rescue"

    paged = client.get("/api/v1/departments", params={"limit": 3, "offset": 2})
    assert paged.status_code == 200
    paged_data = paged.json()
    assert paged_data["pagination"] == {"total": 8, "limit": 3, "offset": 2}
    assert len(paged_data["items"]) == 3
