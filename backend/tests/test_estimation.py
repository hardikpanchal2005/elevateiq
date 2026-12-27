from decimal import Decimal
from io import BytesIO
from uuid import UUID

from PIL import Image
import pytest
from sqlalchemy.orm import Session

from backend.app.core import database
from backend.app.models.region import Region
from backend.app.models.region_measurement import RegionMeasurement
from backend.app.schemas.estimation import (
    EstimateRequest,
    RegionMeasurementInput,
)
from backend.app.services import projects as project_service
from backend.app.services.estimation import (
    calculate_cost,
    calculate_quantity,
    calculate_wall_net_area,
)
from backend.app.services.measurements import prepare_measurement

_ORIGIN = "http://localhost:5173"
_PASSWORD = "secure-password"


@pytest.fixture(autouse=True)
def _storage_root(tmp_path, monkeypatch):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)


def _register(client, email="owner@example.com"):
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": _PASSWORD},
        headers={"Origin": _ORIGIN},
    )
    assert response.status_code == 201


def _project(client):
    response = client.post(
        "/api/projects",
        json={"name": "Exterior", "original_path": "placeholder.png"},
        headers={"Origin": _ORIGIN},
    )
    assert response.status_code == 201
    project = response.json()
    image_data = BytesIO()
    Image.new("RGB", (640, 480)).save(image_data, format="PNG")
    uploaded = client.post(
        f"/api/projects/{project['id']}/image",
        files={"file": ("house.png", image_data.getvalue(), "image/png")},
        headers={"Origin": _ORIGIN},
    )
    assert uploaded.status_code == 200
    return project


def _region(client, project_id, region_type, points):
    response = client.post(
        f"/api/projects/{project_id}/regions",
        json={"type": region_type, "points": points},
        headers={"Origin": _ORIGIN},
    )
    assert response.status_code == 201
    return response.json()


def _design(client, project_id):
    response = client.post(
        f"/api/projects/{project_id}/design-versions",
        json={"name": "Estimate"},
        headers={"Origin": _ORIGIN},
    )
    assert response.status_code == 201
    return response.json()


def test_wall_net_area_subtracts_openings():
    wall = {
        "region_type": "main_wall",
        "points": [[0, 0], [20, 0], [20, 10], [0, 10]],
        "area_sqft": Decimal("200"),
    }
    windows = [
        {
            "region_type": "window",
            "points": [[1, 1], [5, 1], [5, 6], [1, 6]],
            "area_sqft": Decimal("20"),
        },
        {
            "region_type": "door",
            "points": [[7, 1], [10, 1], [10, 8], [7, 8]],
            "area_sqft": Decimal("21"),
        },
    ]

    assert calculate_wall_net_area(wall, windows) == Decimal("159")


def test_wall_net_area_subtracts_overlapping_regions_only_once():
    wall = {
        "region_type": "main_wall",
        "points": [[0, 0], [20, 0], [20, 10], [0, 10]],
        "area_sqft": Decimal("200"),
    }
    blockers = [
        {
            "region_type": "window",
            "points": [[1, 1], [5, 1], [5, 6], [1, 6]],
            "area_sqft": Decimal("20"),
        },
        {
            "region_type": "balcony",
            "points": [[4, 4], [7, 4], [7, 10], [4, 10]],
            "area_sqft": Decimal("18"),
        },
    ]

    assert calculate_wall_net_area(wall, blockers) == Decimal("164")


def test_paint_quantity_uses_decimal_coats_coverage_and_wastage():
    assert calculate_quantity(
        category="paint",
        area_sqft=Decimal("200"),
        length_ft=Decimal("0"),
        coverage=Decimal("100"),
        wastage_percentage=Decimal("10"),
        coats=2,
    ) == Decimal("4.4")


def test_tile_quantity_rounds_up_and_costs_purchased_tile_area():
    tiles = calculate_quantity(
        category="tile",
        area_sqft=Decimal("100"),
        length_ft=Decimal("0"),
        coverage=Decimal("4"),
        wastage_percentage=Decimal("10"),
        coats=1,
    )
    assert tiles == Decimal("28")
    assert calculate_cost(
        quantity=tiles,
        category="tile",
        coverage=Decimal("4"),
        material_rate=Decimal("10"),
        labour_basis=Decimal("100"),
        labour_rate=Decimal("0"),
    ) == Decimal("1120")


def test_other_material_quantity_applies_wastage():
    assert calculate_quantity(
        category="cladding",
        area_sqft=Decimal("100"),
        length_ft=Decimal("0"),
        coverage=Decimal("1"),
        wastage_percentage=Decimal("10"),
        coats=1,
    ) == Decimal("110")


def test_cost_combines_quantity_material_and_area_labour_without_float_drift():
    assert calculate_cost(
        quantity=Decimal("10"),
        category="other",
        coverage=Decimal("1"),
        material_rate=Decimal("200"),
        labour_basis=Decimal("100"),
        labour_rate=Decimal("30"),
    ) == Decimal("5000")
    assert calculate_cost(
        quantity=Decimal("0.1"),
        category="other",
        coverage=Decimal("1"),
        material_rate=Decimal("0.2"),
        labour_basis=Decimal("0.1"),
        labour_rate=Decimal("0.1"),
    ) == Decimal("0.03")


def test_estimation_rejects_non_positive_dimensions_and_coverage():
    with pytest.raises(ValueError):
        calculate_quantity(
            category="paint",
            area_sqft=Decimal("0"),
            length_ft=Decimal("0"),
            coverage=Decimal("100"),
            wastage_percentage=Decimal("10"),
            coats=1,
        )


def test_pillar_area_uses_exposed_perimeter_times_height():
    region_id = UUID("00000000-0000-0000-0000-000000000001")
    region = Region(
        id=region_id,
        project_id=UUID("00000000-0000-0000-0000-000000000002"),
        region_type="pillar",
        points=[[0, 0], [10, 0], [10, 10], [0, 10]],
    )
    measurement = RegionMeasurementInput(
        region_id=region_id,
        width_ft=Decimal("2"),
        length_ft=Decimal("3"),
        height_ft=Decimal("10"),
    )

    calculated = prepare_measurement(region, measurement, EstimateRequest())

    assert calculated["perimeter_ft"] == Decimal("10")
    assert calculated["area_sqft"] == Decimal("100")


def test_estimate_endpoint_saves_measurements_and_subtracts_openings(client):
    _register(client)
    project = _project(client)
    wall = _region(
        client,
        project["id"],
        "main_wall",
        [[0, 0], [20, 0], [20, 10], [0, 10]],
    )
    window = _region(
        client,
        project["id"],
        "window",
        [[1, 1], [5, 1], [5, 6], [1, 6]],
    )
    door = _region(
        client,
        project["id"],
        "door",
        [[7, 1], [10, 1], [10, 8], [7, 8]],
    )
    design = _design(client, project["id"])
    assignments = (
        f"/api/projects/{project['id']}/design-versions/"
        f"{design['id']}/assignments"
    )
    texture = next(
        item
        for item in client.get("/api/materials").json()
        if item["name"] == "Texture Finish"
    )
    assert client.post(
        assignments,
        json={"region_id": wall["id"], "material_id": texture["id"]},
        headers={"Origin": _ORIGIN},
    ).status_code == 201

    estimate_url = (
        f"/api/projects/{project['id']}/designs/{design['id']}/estimate"
    )
    estimate = client.post(
        estimate_url,
        json={
            "measurements": [
                {
                    "region_id": wall["id"],
                    "width_ft": "20",
                    "height_ft": "10",
                },
                {
                    "region_id": window["id"],
                    "width_ft": "4",
                    "height_ft": "5",
                },
                {
                    "region_id": door["id"],
                    "height_ft": "7",
                },
            ],
            "assume_door_width": True,
            "assignment_overrides": [
                {
                    "region_id": wall["id"],
                    "coverage": "1",
                    "material_rate": "200",
                    "labour_rate": "30",
                    "wastage_percentage": "0",
                }
            ],
        },
        headers={"Origin": _ORIGIN},
    )

    assert estimate.status_code == 200
    assert Decimal(str(estimate.json()["lines"][0]["area_sqft"])) == Decimal(
        "159"
    )
    assert Decimal(str(estimate.json()["grand_total"])) == Decimal("36570")
    repeated_estimate = client.post(
        estimate_url,
        json={},
        headers={"Origin": _ORIGIN},
    )
    assert repeated_estimate.status_code == 200
    assert Decimal(
        str(repeated_estimate.json()["lines"][0]["material_rate"])
    ) == Decimal("200")
    with Session(database.engine) as db:
        door_measurement = db.query(RegionMeasurement).filter_by(
            region_id=UUID(door["id"])
        ).one()
        assert door_measurement.method == "assumption_based"
        assert door_measurement.width_ft == Decimal("3.0000")

    client.cookies.clear()
    _register(client, "other@example.com")
    assert client.post(estimate_url, json={}).status_code == 404


def test_reference_measurements_are_limited_to_the_selected_plane(client):
    _register(client)
    project = _project(client)
    wall = _region(
        client,
        project["id"],
        "main_wall",
        [[0, 0], [20, 0], [20, 10], [0, 10]],
    )
    door = _region(
        client,
        project["id"],
        "door",
        [[1, 1], [4, 1], [4, 6], [1, 6]],
    )
    design = _design(client, project["id"])
    texture = next(
        item
        for item in client.get("/api/materials").json()
        if item["name"] == "Texture Finish"
    )
    assignments = (
        f"/api/projects/{project['id']}/design-versions/"
        f"{design['id']}/assignments"
    )
    assert client.post(
        assignments,
        json={"region_id": wall["id"], "material_id": texture["id"]},
        headers={"Origin": _ORIGIN},
    ).status_code == 201
    estimate_url = (
        f"/api/projects/{project['id']}/designs/{design['id']}/estimate"
    )

    response = client.post(
        estimate_url,
        json={
            "reference": {
                "pixel_length": "10",
                "real_feet": "20",
                "plane": "front",
            },
            "measurements": [
                {
                    "region_id": wall["id"],
                    "method": "reference_based",
                    "plane": "front",
                }
            ],
        },
        headers={"Origin": _ORIGIN},
    )
    assert response.status_code == 200
    assert Decimal(str(response.json()["lines"][0]["area_sqft"])) == Decimal(
        "800"
    )
    assert response.json()["lines"][0]["measurement_method"] == "reference_based"

    selected_door = client.post(
        estimate_url,
        json={
            "reference": {
                "pixel_length": "10",
                "real_feet": "20",
                "plane": "front",
            },
            "measurements": [
                {
                    "region_id": wall["id"],
                    "method": "reference_based",
                    "plane": "front",
                },
                {
                    "region_id": door["id"],
                    "method": "reference_based",
                    "plane": "front",
                },
            ],
        },
        headers={"Origin": _ORIGIN},
    )
    assert selected_door.status_code == 200
    assert Decimal(
        str(selected_door.json()["lines"][0]["area_sqft"])
    ) == Decimal("740")

    wrong_plane = client.post(
        estimate_url,
        json={
            "reference": {
                "pixel_length": "10",
                "real_feet": "20",
                "plane": "front",
            },
            "measurements": [
                {
                    "region_id": wall["id"],
                    "method": "reference_based",
                    "plane": "side",
                }
            ],
        },
        headers={"Origin": _ORIGIN},
    )
    assert wrong_plane.status_code == 422


def test_tile_estimate_returns_rounded_tiles_and_prices_purchased_area(client):
    _register(client)
    project = _project(client)
    wall = _region(
        client,
        project["id"],
        "main_wall",
        [[0, 0], [100, 0], [100, 1], [0, 1]],
    )
    design = _design(client, project["id"])
    tile_material = next(
        item
        for item in client.get("/api/materials").json()
        if item["name"] == "Wall Tiles"
    )
    assignments = (
        f"/api/projects/{project['id']}/design-versions/"
        f"{design['id']}/assignments"
    )
    assert client.post(
        assignments,
        json={"region_id": wall["id"], "material_id": tile_material["id"]},
        headers={"Origin": _ORIGIN},
    ).status_code == 201

    response = client.post(
        f"/api/projects/{project['id']}/designs/{design['id']}/estimate",
        json={
            "measurements": [
                {
                    "region_id": wall["id"],
                    "width_ft": "100",
                    "height_ft": "1",
                }
            ],
            "assignment_overrides": [
                {
                    "region_id": wall["id"],
                    "wastage_percentage": "10",
                }
            ],
        },
        headers={"Origin": _ORIGIN},
    )

    assert response.status_code == 200
    line = response.json()["lines"][0]
    assert Decimal(str(line["quantity"])) == Decimal("28")
    assert line["unit"] == "tile"
    assert line["material_rate_unit"] == "sq ft"
    assert Decimal(str(line["material_cost"])) == Decimal("13440")
    with pytest.raises(ValueError):
        calculate_quantity(
            category="paint",
            area_sqft=Decimal("10"),
            length_ft=Decimal("0"),
            coverage=Decimal("0"),
            wastage_percentage=Decimal("10"),
            coats=1,
        )
    with pytest.raises(ValueError):
        calculate_quantity(
            category="paint",
            area_sqft=Decimal("-1"),
            length_ft=Decimal("0"),
            coverage=Decimal("100"),
            wastage_percentage=Decimal("10"),
            coats=1,
        )
