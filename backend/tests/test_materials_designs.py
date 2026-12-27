from decimal import Decimal
from io import BytesIO
from uuid import UUID

import httpx
import numpy as np
from PIL import Image
import pytest
from reportlab.lib.styles import getSampleStyleSheet
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.core import database
from backend.app.core.config import get_settings
from backend.app.services import previews as preview_service
from backend.app.services import projects as project_service
from backend.app.services.materials import seed_materials
from backend.app.services.reports import _paragraph, _pdf_text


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


def _preview_url(project_id: str, design_id: str) -> str:
    return f"/api/projects/{project_id}/designs/{design_id}/preview"


def _decode_png(content: bytes) -> np.ndarray:
    with Image.open(BytesIO(content)) as image:
        return np.asarray(image.convert("RGB"))


def test_report_escapes_text_and_uses_rupee_fallback():
    assert _pdf_text("₹ <Exterior>") == "Rs. <Exterior>"
    paragraph = _paragraph(
        "₹ <Exterior> & Co.", getSampleStyleSheet()["BodyText"]
    )
    assert paragraph.text == "Rs. &lt;Exterior&gt; &amp; Co."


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
    wall_tiles = _material(first, "Wall Tiles")
    assert Decimal(str(wall_tiles["coverage"])) == Decimal("4")
    assert wall_tiles["description"].find("2 x 2") >= 0


def test_seed_materials_corrects_legacy_tile_area_units(client):
    with database.engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE materials SET coverage = '1', description = :description "
                "WHERE name = 'Wall Tiles'"
            ),
            {"description": "2 x 2 ft tile; material rate is per sq ft."},
        )

    with Session(database.engine) as db:
        seed_materials(db)

    tiles = _material(client.get("/api/materials").json(), "Wall Tiles")
    assert Decimal(str(tiles["coverage"])) == Decimal("4")
    assert "4 sq ft per tile" in tiles["description"]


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


def test_preview_preserves_unassigned_and_excluded_window_pixels(client):
    _register(client)
    project = _create_project(client)
    brightness = np.tile(np.arange(60, 80, dtype=np.uint8), (20, 1))
    y, x = np.indices((480, 640))
    gradient = np.stack(
        (80 + x % 100, 90 + y % 100, 100 + (x + y) % 100),
        axis=2,
    ).astype(np.uint8)
    gradient[1:21, 1:21] = np.repeat(brightness[:, :, np.newaxis], 3, axis=2)
    gradient_file = BytesIO()
    Image.fromarray(gradient).save(gradient_file, format="PNG")
    uploaded = client.post(
        f"/api/projects/{project['id']}/image",
        files={"file": ("gradient.png", gradient_file.getvalue(), "image/png")},
        headers={"Origin": _ORIGIN},
    )
    assert uploaded.status_code == 200
    wall = _create_region(client, project["id"], "main_wall")
    window = client.post(
        f"/api/projects/{project['id']}/regions",
        json={
            "type": "window",
            "points": [[5, 5], [10, 5], [10, 10], [5, 10]],
        },
        headers={"Origin": _ORIGIN},
    ).json()
    version = _create_version(client, project["id"])
    materials = client.get("/api/materials").json()
    paint = _material(materials, "Exterior Paint - Terracotta")
    assignment_url = (
        f"/api/projects/{project['id']}/design-versions/"
        f"{version['id']}/assignments"
    )
    assignment = client.post(
        assignment_url,
        json={"region_id": wall["id"], "material_id": paint["id"]},
        headers={"Origin": _ORIGIN},
    )
    assert assignment.status_code == 201

    source = _decode_png(client.get(f"/api/projects/{project['id']}/image").content)
    preview_url = _preview_url(project["id"], version["id"])
    assert client.get(preview_url).status_code == 404
    generated = client.post(preview_url, headers={"Origin": _ORIGIN})

    assert generated.status_code == 200
    assert generated.headers["content-type"] == "image/png"
    preview = _decode_png(generated.content)
    assert preview.shape == source.shape
    assigned = np.zeros(source.shape[:2], dtype=bool)
    assigned[1:21, 1:21] = True
    excluded_window = np.zeros(source.shape[:2], dtype=bool)
    excluded_window[5:11, 5:11] = True
    assigned &= ~excluded_window
    assert np.array_equal(preview[~assigned], source[~assigned])
    assert np.array_equal(preview[excluded_window], source[excluded_window])
    assert not np.array_equal(preview[assigned], source[assigned])
    assert np.array_equal(
        np.max(preview[assigned], axis=1),
        np.max(source[assigned], axis=1),
    )

    fetched = client.get(preview_url)
    assert fetched.status_code == 200
    assert fetched.content == generated.content


def test_ai_preview_requires_consent_and_composites_only_assigned_masks(
    client, monkeypatch
):
    _register(client)
    project = _create_project(client)
    wall = _create_region(client, project["id"], "main_wall")
    version = _create_version(client, project["id"])
    paint = _material(
        client.get("/api/materials").json(), "Exterior Paint - White"
    )
    assignment = client.post(
        f"/api/projects/{project['id']}/design-versions/"
        f"{version['id']}/assignments",
        json={"region_id": wall["id"], "material_id": paint["id"]},
        headers={"Origin": _ORIGIN},
    )
    assert assignment.status_code == 201
    monkeypatch.setenv("CF_ACCOUNT_ID", "test-account")
    monkeypatch.setenv("CF_API_TOKEN", "test-token")
    get_settings.cache_clear()
    generated = BytesIO()
    Image.new("RGB", (511, 383), (0, 255, 0)).save(generated, format="PNG")
    calls = []

    def mock_request_redesign(
        image_path, account_id, api_token, *, prompt, timeout
    ):
        calls.append(prompt)
        assert account_id == "test-account"
        assert api_token == "test-token"
        assert timeout == 30
        assert "Exterior Paint - White" in prompt
        assert "main wall" in prompt
        return generated.getvalue()

    monkeypatch.setattr(
        preview_service.trial_flux, "request_redesign", mock_request_redesign
    )
    url = _preview_url(project["id"], version["id"])

    missing_consent = client.post(url, json={"use_ai": True, "consent": False})
    assert missing_consent.status_code == 400
    assert calls == []

    response = client.post(url, json={"use_ai": True, "consent": True})
    assert response.status_code == 200
    assert response.headers["x-preview-mode"] == "ai"
    original = _decode_png(
        client.get(f"/api/projects/{project['id']}/image").content
    )
    preview = _decode_png(response.content)
    assigned_mask = np.zeros(original.shape[:2], dtype=bool)
    assigned_mask[1:21, 1:21] = True
    assert preview.shape == original.shape
    assert np.array_equal(preview[~assigned_mask], original[~assigned_mask])
    assert np.array_equal(preview[2:19, 2:19], np.full((17, 17, 3), (0, 255, 0)))

    cached = client.post(url, json={"use_ai": True, "consent": True})
    assert cached.content == response.content
    assert len(calls) == 1
    assert client.get(url).content == response.content
    cache_path = preview_service.get_ai_preview_cache_path(
        UUID(project["id"]), UUID(version["id"])
    )
    assert cache_path.is_file()
    terracotta = _material(
        client.get("/api/materials").json(), "Exterior Paint - Terracotta"
    )
    updated = client.put(
        f"/api/projects/{project['id']}/design-versions/"
        f"{version['id']}/assignments/{wall['id']}",
        json={"material_id": terracotta["id"]},
        headers={"Origin": _ORIGIN},
    )
    assert updated.status_code == 200
    assert not cache_path.exists()


def test_ai_preview_uses_opencv_fallback_for_provider_timeout(client, monkeypatch):
    _register(client)
    project = _create_project(client)
    wall = _create_region(client, project["id"], "main_wall")
    version = _create_version(client, project["id"])
    paint = _material(
        client.get("/api/materials").json(), "Exterior Paint - White"
    )
    client.post(
        f"/api/projects/{project['id']}/design-versions/"
        f"{version['id']}/assignments",
        json={"region_id": wall["id"], "material_id": paint["id"]},
        headers={"Origin": _ORIGIN},
    )
    monkeypatch.setenv("CF_ACCOUNT_ID", "test-account")
    monkeypatch.setenv("CF_API_TOKEN", "test-token")
    get_settings.cache_clear()

    def timeout(*args, **kwargs):
        raise httpx.TimeoutException("sensitive provider detail")

    monkeypatch.setattr(preview_service.trial_flux, "request_redesign", timeout)

    response = client.post(
        _preview_url(project["id"], version["id"]),
        json={"use_ai": True, "consent": True},
    )

    assert response.status_code == 200
    assert response.headers["x-preview-mode"] == "opencv"
    assert "AI preview unavailable" in response.headers["x-preview-notice"]
    assert b"sensitive provider detail" not in response.content


def test_ai_preview_daily_limit_is_enforced_per_user(client, monkeypatch):
    _register(client)
    project = _create_project(client)
    wall = _create_region(client, project["id"], "main_wall")
    paint = _material(
        client.get("/api/materials").json(), "Exterior Paint - White"
    )
    monkeypatch.setenv("CF_ACCOUNT_ID", "test-account")
    monkeypatch.setenv("CF_API_TOKEN", "test-token")
    get_settings.cache_clear()
    generated = BytesIO()
    Image.new("RGB", (511, 383), (0, 255, 0)).save(generated, format="PNG")
    calls = []

    def mock_request_redesign(*args, **kwargs):
        calls.append(kwargs["prompt"])
        return generated.getvalue()

    monkeypatch.setattr(
        preview_service.trial_flux,
        "request_redesign",
        mock_request_redesign,
    )
    responses = []
    for index in range(4):
        version = _create_version(client, project["id"], f"Design {index}")
        assignment = client.post(
            f"/api/projects/{project['id']}/design-versions/"
            f"{version['id']}/assignments",
            json={"region_id": wall["id"], "material_id": paint["id"]},
            headers={"Origin": _ORIGIN},
        )
        assert assignment.status_code == 201
        responses.append(
            client.post(
                _preview_url(project["id"], version["id"]),
                json={"use_ai": True, "consent": True},
            )
        )

    assert [response.status_code for response in responses] == [
        200,
        200,
        200,
        429,
    ]
    assert len(calls) == 3


@pytest.mark.parametrize(
    ("material_name", "region_type", "textured"),
    [
        ("Stone Cladding", "main_wall", True),
        ("Wall Tiles", "main_wall", True),
        ("Texture Finish", "main_wall", True),
        ("Panels", "main_wall", True),
        ("Glass Railing", "railing", False),
    ],
)
def test_preview_applies_generated_material_appearance(
    client, material_name, region_type, textured
):
    _register(client)
    project = _create_project(client)
    region = _create_region(client, project["id"], region_type)
    version = _create_version(client, project["id"])
    material = _material(client.get("/api/materials").json(), material_name)
    assignment_url = (
        f"/api/projects/{project['id']}/design-versions/"
        f"{version['id']}/assignments"
    )
    assignment = client.post(
        assignment_url,
        json={"region_id": region["id"], "material_id": material["id"]},
        headers={"Origin": _ORIGIN},
    )
    assert assignment.status_code == 201

    preview = client.post(
        _preview_url(project["id"], version["id"]),
        headers={"Origin": _ORIGIN},
    )
    assert preview.status_code == 200
    pixels = _decode_png(preview.content)[1:21, 1:21]
    assert not np.array_equal(pixels, np.full_like(pixels, 120))
    if textured:
        assert len(np.unique(pixels.reshape(-1, 3), axis=0)) > 1


def test_preview_cache_is_invalidated_by_design_changes(client):
    _register(client)
    project = _create_project(client)
    wall = _create_region(client, project["id"], "main_wall")
    version = _create_version(client, project["id"])
    materials = client.get("/api/materials").json()
    paint = _material(materials, "Exterior Paint - White")
    assignment_url = (
        f"/api/projects/{project['id']}/design-versions/"
        f"{version['id']}/assignments"
    )
    client.post(
        assignment_url,
        json={"region_id": wall["id"], "material_id": paint["id"]},
        headers={"Origin": _ORIGIN},
    )
    preview_url = _preview_url(project["id"], version["id"])
    assert client.post(preview_url).status_code == 200

    updated = client.put(
        f"{assignment_url}/{wall['id']}",
        json={
            "material_id": _material(materials, "Exterior Paint - Charcoal")[
                "id"
            ]
        },
        headers={"Origin": _ORIGIN},
    )
    assert updated.status_code == 200
    assert client.get(preview_url).status_code == 404
    assert client.post(preview_url).status_code == 200

    changed_region = client.put(
        f"/api/projects/{project['id']}/regions/{wall['id']}",
        json={"points": [[2, 2], [21, 2], [21, 21], [2, 21]]},
        headers={"Origin": _ORIGIN},
    )
    assert changed_region.status_code == 200
    assert client.get(preview_url).status_code == 404
    assert client.post(preview_url).status_code == 200

    replacement = BytesIO()
    Image.new("RGB", (640, 480), (80, 100, 120)).save(replacement, format="PNG")
    uploaded = client.post(
        f"/api/projects/{project['id']}/image",
        files={"file": ("replacement.png", replacement.getvalue(), "image/png")},
        headers={"Origin": _ORIGIN},
    )
    assert uploaded.status_code == 200
    assert client.get(preview_url).status_code == 404


def test_preview_requires_project_ownership(client):
    _register(client)
    project = _create_project(client)
    version = _create_version(client, project["id"])
    preview_url = _preview_url(project["id"], version["id"])
    client.cookies.clear()
    _register(client, "other@example.com")

    assert client.post(preview_url).status_code == 404
    assert client.get(preview_url).status_code == 404


def test_design_report_download_contains_both_images_and_requires_measurements(
    client,
):
    _register(client)
    project = _create_project(client)
    wall = _create_region(client, project["id"], "main_wall")
    version = _create_version(client, project["id"])
    material = _material(
        client.get("/api/materials").json(), "Exterior Paint - White"
    )
    assignments_url = (
        f"/api/projects/{project['id']}/design-versions/"
        f"{version['id']}/assignments"
    )
    assigned = client.post(
        assignments_url,
        json={"region_id": wall["id"], "material_id": material["id"]},
        headers={"Origin": _ORIGIN},
    )
    assert assigned.status_code == 201

    report_url = (
        f"/api/projects/{project['id']}/designs/{version['id']}/report"
    )
    missing_preview = client.get(report_url)
    assert missing_preview.status_code == 404
    assert "preview" in missing_preview.json()["detail"].lower()

    preview = client.post(
        _preview_url(project["id"], version["id"]),
        headers={"Origin": _ORIGIN},
    )
    assert preview.status_code == 200
    missing_measurements = client.get(report_url)
    assert missing_measurements.status_code == 422
    assert "measurement" in missing_measurements.json()["detail"].lower()

    estimate = client.post(
        f"/api/projects/{project['id']}/designs/{version['id']}/estimate",
        json={
            "measurements": [
                {
                    "region_id": wall["id"],
                    "width_ft": "20",
                    "height_ft": "10",
                }
            ],
            "assignment_overrides": [
                {
                    "region_id": wall["id"],
                    "material_rate": "400",
                    "labour_rate": "30",
                    "wastage_percentage": "0",
                }
            ],
        },
        headers={"Origin": _ORIGIN},
    )
    assert estimate.status_code == 200

    report = client.get(report_url)

    assert report.status_code == 200
    assert report.headers["content-type"] == "application/pdf"
    assert 'attachment; filename="elevateiq-report.pdf"' in report.headers[
        "content-disposition"
    ]
    assert report.content.startswith(b"%PDF")
    assert report.content.count(b"/Subtype /Image") >= 1


def test_design_report_requires_project_ownership(client):
    _register(client)
    project = _create_project(client)
    version = _create_version(client, project["id"])
    report_url = (
        f"/api/projects/{project['id']}/designs/{version['id']}/report"
    )
    client.cookies.clear()
    _register(client, "other@example.com")

    response = client.get(report_url)

    assert response.status_code == 404
