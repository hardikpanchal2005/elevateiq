from decimal import Decimal
from io import BytesIO

from PIL import Image
import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core import database
from backend.app.services import projects as project_service
from backend.app.services.materials import seed_materials


_ORIGIN = "http://localhost:5173"
_PASSWORD = "secure-password"


@pytest.fixture(autouse=True)
def _storage_root(tmp_path, monkeypatch):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)


def _register(client, email: str = "owner@example.com") -> None:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": _PASSWORD},
        headers={"Origin": _ORIGIN},
    )
    assert response.status_code == 201


def _create_project(client) -> dict:
    response = client.post(
        "/api/projects",
        json={"name": "Exterior", "original_path": "placeholder.png"},
        headers={"Origin": _ORIGIN},
    )
    assert response.status_code == 201
    project = response.json()
    image = Image.new("RGB", (640, 480), (120, 120, 120))
    output = BytesIO()
    image.save(output, format="PNG")
    uploaded = client.post(
        f"/api/projects/{project['id']}/image",
        files={"file": ("house.png", output.getvalue(), "image/png")},
        headers={"Origin": _ORIGIN},
    )
    assert uploaded.status_code == 200
    return project


def _create_region(client, project_id: str, region_type: str) -> dict:
    response = client.post(
        f"/api/projects/{project_id}/regions",
        json={
            "type": region_type,
            "points": [[1, 1], [20, 1], [20, 20], [1, 20]],
        },
        headers={"Origin": _ORIGIN},
    )
    assert response.status_code == 201
    return response.json()


def _create_version(client, project_id: str, name: str = "Initial") -> dict:
    response = client.post(
        f"/api/projects/{project_id}/design-versions",
        json={"name": name},
        headers={"Origin": _ORIGIN},
    )
    assert response.status_code == 201
    return response.json()


def _material(materials: list[dict], name: str) -> dict:
    return next(material for material in materials if material["name"] == name)


def test_material_catalogue_is_seeded_idempotently_with_decimal_rates(client):
    with Session(database.engine) as db:
        seed_materials(db)
        seed_materials(db)

    first_response = client.get("/api/materials")
    second_response = client.get("/api/materials")

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    first, second = first_response.json(), second_response.json()
    assert len(first) == len(second)
    paint = _material(first, "Exterior Paint - White")
    assert paint["unit"] == "litre"
    assert Decimal(str(paint["coverage"])) == Decimal("100")
    assert Decimal(str(paint["material_rate"])) == Decimal("350")
    assert Decimal(str(paint["labour_rate"])) == Decimal("20")
    assert Decimal(str(paint["wastage_percentage"])) == Decimal("10")
    assert paint["colour"] == "White"
    assert len([item for item in first if item["category"] == "paint"]) >= 3
    expected = {
        "Stone Cladding": ("sq ft", "180", "50", "10"),
        "Wall Tiles": ("sq ft", "120", "40", "10"),
        "Texture Finish": ("sq ft", "90", "30", "10"),
        "Glass Railing": ("running ft", "1200", "200", "0"),
        "Metal Railing": ("running ft", "700", "150", "0"),
        "Panels": ("sq ft", "200", "60", "10"),
    }
    for name, (unit, material_rate, labour_rate, wastage) in expected.items():
        material = _material(first, name)
        assert material["unit"] == unit
        assert Decimal(str(material["material_rate"])) == Decimal(material_rate)
        assert Decimal(str(material["labour_rate"])) == Decimal(labour_rate)
        assert Decimal(str(material["wastage_percentage"])) == Decimal(wastage)
    assert _material(first, "Wall Tiles")["description"].find("2 x 2") >= 0


def test_design_versions_and_region_assignments_snapshot_catalogue_rates(client):
    _register(client)
    project = _create_project(client)
    wall = _create_region(client, project["id"], "main_wall")
    materials = client.get("/api/materials").json()
    paint = _material(materials, "Exterior Paint - White")
    version = _create_version(client, project["id"])
    version_url = (
        f"/api/projects/{project['id']}/design-versions/{version['id']}"
    )
    assignments_url = f"{version_url}/assignments"

    created = client.post(
        assignments_url,
        json={"region_id": wall["id"], "material_id": paint["id"]},
        headers={"Origin": _ORIGIN},
    )
    assert created.status_code == 201
    assignment = created.json()
    assert assignment["region_id"] == wall["id"]
    assert Decimal(str(assignment["material_rate"])) == Decimal("350")
    assert Decimal(str(assignment["labour_rate"])) == Decimal("20")
    assert Decimal(str(assignment["wastage_percentage"])) == Decimal("10")
    assert client.get(f"{assignments_url}/{wall['id']}").json()["id"] == (
        assignment["id"]
    )

    with database.engine.begin() as connection:
        connection.execute(
            text("UPDATE materials SET material_rate = :rate WHERE id = :id"),
            {"rate": "999", "id": paint["id"]},
        )

    fetched = client.get(version_url)
    assert fetched.status_code == 200
    assert Decimal(
        str(fetched.json()["assignments"][0]["material_rate"])
    ) == Decimal("350")
    assert client.get(assignments_url).json()[0]["id"] == assignment["id"]

    updated_assignment = client.put(
        f"{assignments_url}/{wall['id']}",
        json={"material_id": materials[-1]["id"]},
        headers={"Origin": _ORIGIN},
    )
    assert updated_assignment.status_code == 200
    assert updated_assignment.json()["material_id"] == materials[-1]["id"]
    assert client.delete(f"{assignments_url}/{wall['id']}").status_code == 204
    assert client.get(assignments_url).json() == []

    updated_version = client.put(
        version_url,
        json={"name": "Final"},
        headers={"Origin": _ORIGIN},
    )
    assert updated_version.status_code == 200
    assert updated_version.json()["name"] == "Final"
    assert client.get(
        f"/api/projects/{project['id']}/design-versions"
    ).json()[0]["id"] == version["id"]
    readded_assignment = client.post(
        assignments_url,
        json={"region_id": wall["id"], "material_id": paint["id"]},
        headers={"Origin": _ORIGIN},
    )
    assert readded_assignment.status_code == 201
    assert client.delete(version_url).status_code == 204
    assert client.get(version_url).status_code == 404
    assert client.get(assignments_url).status_code == 404


def test_assignments_reject_unsuitable_region_material_pairs(client):
    _register(client)
    project = _create_project(client)
    wall = _create_region(client, project["id"], "main_wall")
    window = _create_region(client, project["id"], "window")
    door = _create_region(client, project["id"], "door")
    railing = _create_region(client, project["id"], "railing")
    version = _create_version(client, project["id"])
    materials = client.get("/api/materials").json()
    paint = _material(materials, "Exterior Paint - White")
    glass_railing = _material(materials, "Glass Railing")
    assignments_url = (
        f"/api/projects/{project['id']}/design-versions/"
        f"{version['id']}/assignments"
    )

    for region in (window, door):
        response = client.post(
            assignments_url,
            json={"region_id": region["id"], "material_id": paint["id"]},
            headers={"Origin": _ORIGIN},
        )
        assert response.status_code == 422

    wrong_railing = client.post(
        assignments_url,
        json={"region_id": wall["id"], "material_id": glass_railing["id"]},
        headers={"Origin": _ORIGIN},
    )
    assert wrong_railing.status_code == 422
    valid_railing = client.post(
        assignments_url,
        json={"region_id": railing["id"], "material_id": glass_railing["id"]},
        headers={"Origin": _ORIGIN},
    )
    assert valid_railing.status_code == 201
    wall_assignment = client.post(
        assignments_url,
        json={"region_id": wall["id"], "material_id": paint["id"]},
        headers={"Origin": _ORIGIN},
    )
    assert wall_assignment.status_code == 201
    assert client.put(
        f"/api/projects/{project['id']}/regions/{wall['id']}",
        json={"type": "door"},
        headers={"Origin": _ORIGIN},
    ).status_code == 422
    assert client.put(
        f"/api/projects/{project['id']}/regions/{railing['id']}",
        json={"type": "main_wall"},
        headers={"Origin": _ORIGIN},
    ).status_code == 422

    duplicate = client.post(
        assignments_url,
        json={"region_id": railing["id"], "material_id": paint["id"]},
        headers={"Origin": _ORIGIN},
    )
    assert duplicate.status_code == 409


def test_design_versions_and_assignments_require_project_ownership(client):
    _register(client)
    project = _create_project(client)
    wall = _create_region(client, project["id"], "main_wall")
    materials = client.get("/api/materials").json()
    version = _create_version(client, project["id"])
    version_url = (
        f"/api/projects/{project['id']}/design-versions/{version['id']}"
    )
    assignments_url = f"{version_url}/assignments"
    assignment = client.post(
        assignments_url,
        json={
            "region_id": wall["id"],
            "material_id": _material(materials, "Exterior Paint - White")["id"],
        },
        headers={"Origin": _ORIGIN},
    )
    assert assignment.status_code == 201
    client.cookies.clear()
    _register(client, "other@example.com")

    assert client.get(
        f"/api/projects/{project['id']}/design-versions"
    ).status_code == 404
    assert client.post(
        f"/api/projects/{project['id']}/design-versions",
        json={"name": "Not mine"},
    ).status_code == 404
    assert client.get(version_url).status_code == 404
    assert client.put(version_url, json={"name": "Stolen"}).status_code == 404
    assert client.delete(version_url).status_code == 404
    assert client.get(assignments_url).status_code == 404
    assert client.put(
        f"{assignments_url}/{wall['id']}",
        json={"material_id": materials[0]["id"]},
    ).status_code == 404
    assert client.get(f"{assignments_url}/{wall['id']}").status_code == 404
    assert client.delete(f"{assignments_url}/{wall['id']}").status_code == 404
    assert client.post(
        assignments_url,
        json={"region_id": wall["id"], "material_id": materials[0]["id"]},
    ).status_code == 404

    client.cookies.clear()
    assert client.get(
        f"/api/projects/{project['id']}/design-versions"
    ).status_code == 401


def test_deleting_a_region_removes_its_version_assignments(client):
    _register(client)
    project = _create_project(client)
    wall = _create_region(client, project["id"], "main_wall")
    paint = _material(client.get("/api/materials").json(), "Exterior Paint - White")
    version = _create_version(client, project["id"])
    assignments_url = (
        f"/api/projects/{project['id']}/design-versions/"
        f"{version['id']}/assignments"
    )
    created = client.post(
        assignments_url,
        json={"region_id": wall["id"], "material_id": paint["id"]},
        headers={"Origin": _ORIGIN},
    )
    assert created.status_code == 201

    deleted = client.delete(
        f"/api/projects/{project['id']}/regions/{wall['id']}",
        headers={"Origin": _ORIGIN},
    )

    assert deleted.status_code == 204
    assert client.get(assignments_url).json() == []
