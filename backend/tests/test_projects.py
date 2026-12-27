from io import BytesIO
from pathlib import Path
from uuid import UUID

import pytest
from PIL import Image
from sqlalchemy.orm import Session

from backend.app.core import database
from backend.app.models.project import Project
from backend.app.services import projects as project_service
from backend.app.services.projects import InvalidStoredPathError


_ORIGIN = "http://localhost:5173"
_PASSWORD = "secure-password"


def _register(client, email: str):
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": _PASSWORD},
        headers={"Origin": _ORIGIN},
    )
    assert response.status_code == 201


def _login(client, email: str):
    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": _PASSWORD},
        headers={"Origin": _ORIGIN},
    )
    assert response.status_code == 200


def _create_project(client, name: str, original_path: Path | None = None):
    payload = {"name": name}
    if original_path is not None:
        payload["original_path"] = str(original_path)
    return client.post(
        "/api/projects",
        json=payload,
        headers={"Origin": _ORIGIN},
    )


def _image_bytes():
    output = BytesIO()
    Image.new("RGB", (640, 480), (120, 120, 120)).save(output, format="PNG")
    return output.getvalue()


def test_project_crud_and_delete_removes_stored_file(client, tmp_path, monkeypatch):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    _register(client, "owner@example.com")

    created = _create_project(client, "Front exterior")

    assert created.status_code == 201
    project = created.json()
    assert project["name"] == "Front exterior"
    assert project["status"] == "draft"
    assert UUID(project["id"])
    assert UUID(project["user_id"])
    assert project["created_at"]
    assert "original_path" not in project
    assert client.get("/api/projects").json() == [project]
    assert client.get(f"/api/projects/{project['id']}").json() == project

    uploaded = client.post(
        f"/api/projects/{project['id']}/image",
        files={"file": ("house.png", _image_bytes(), "image/png")},
        headers={"Origin": _ORIGIN},
    )
    assert uploaded.status_code == 200
    image_path = next(storage_root.iterdir())

    updated = client.put(
        f"/api/projects/{project['id']}",
        json={"name": "Updated exterior"},
        headers={"Origin": _ORIGIN},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Updated exterior"

    deleted = client.delete(
        f"/api/projects/{project['id']}",
        headers={"Origin": _ORIGIN},
    )
    assert deleted.status_code == 204
    assert not image_path.exists()
    assert client.get("/api/projects").json() == []


def test_project_name_is_limited_by_pydantic(client, tmp_path, monkeypatch):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    _register(client, "owner@example.com")

    response = _create_project(
        client,
        "x" * 101,
        storage_root / "house.jpg",
    )

    assert response.status_code == 422


def test_projects_require_authentication(client):
    assert client.get("/api/projects").status_code == 401
    assert (
        client.post(
            "/api/projects",
            json={"name": "Project"},
            headers={"Origin": _ORIGIN},
        ).status_code
        == 401
    )
    assert client.get("/api/projects/00000000-0000-0000-0000-000000000000").status_code == 401
    assert (
        client.put(
            "/api/projects/00000000-0000-0000-0000-000000000000",
            json={"name": "Updated"},
            headers={"Origin": _ORIGIN},
        ).status_code
        == 401
    )
    assert (
        client.delete(
            "/api/projects/00000000-0000-0000-0000-000000000000",
            headers={"Origin": _ORIGIN},
        ).status_code
        == 401
    )


def test_user_cannot_access_another_users_projects(client, tmp_path, monkeypatch):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)

    _register(client, "user-a@example.com")
    user_a_project = _create_project(client, "User A")
    assert user_a_project.status_code == 201
    client.cookies.clear()

    _register(client, "user-b@example.com")
    user_b_project = _create_project(client, "User B")
    assert user_b_project.status_code == 201
    user_b_project_id = user_b_project.json()["id"]
    client.cookies.clear()

    _login(client, "user-a@example.com")

    listed = client.get("/api/projects")
    assert [item["id"] for item in listed.json()] == [user_a_project.json()["id"]]
    assert client.get(f"/api/projects/{user_b_project_id}").status_code == 404
    assert (
        client.put(
            f"/api/projects/{user_b_project_id}",
            json={"name": "Hijacked"},
            headers={"Origin": _ORIGIN},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/projects/{user_b_project_id}",
            headers={"Origin": _ORIGIN},
        ).status_code
        == 404
    )

    client.cookies.clear()
    _login(client, "user-b@example.com")
    assert client.get(f"/api/projects/{user_b_project_id}").status_code == 200


def test_create_rejects_path_outside_storage_and_keeps_file(client, tmp_path, monkeypatch):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    outside_file = tmp_path / "private.txt"
    outside_file.write_text("keep", encoding="utf-8")
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    _register(client, "owner@example.com")

    response = _create_project(client, "Unsafe", outside_file)

    assert response.status_code == 422
    assert outside_file.read_text(encoding="utf-8") == "keep"


def test_project_can_be_created_without_a_client_storage_path(client):
    _register(client, "owner@example.com")

    response = client.post(
        "/api/projects",
        json={"name": "Front exterior"},
        headers={"Origin": _ORIGIN},
    )

    assert response.status_code == 201
    assert response.json()["name"] == "Front exterior"
    assert "original_path" not in response.json()


def test_project_creation_is_rate_limited(client):
    _register(client, "owner@example.com")

    statuses = [
        _create_project(client, f"Project {index}").status_code
        for index in range(21)
    ]

    assert statuses[:20] == [201] * 20
    assert statuses[20] == 429


def test_create_rejects_client_storage_path_and_preserves_existing_file(
    client, tmp_path, monkeypatch
):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    victim_file = storage_root / "another-users-house.jpg"
    victim_file.write_bytes(b"private image")
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    _register(client, "attacker@example.com")

    response = client.post(
        "/api/projects",
        json={"name": "Alias", "original_path": str(victim_file)},
        headers={"Origin": _ORIGIN},
    )

    assert response.status_code == 422
    assert str(victim_file) not in response.text
    assert victim_file.read_bytes() == b"private image"
    assert client.get("/api/projects").json() == []


def test_legacy_shared_image_cannot_be_read_or_deleted_by_alias(
    client, tmp_path, monkeypatch
):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    _register(client, "owner@example.com")
    owner_project = _create_project(client, "Owner")
    owner_id = owner_project.json()["id"]
    uploaded = client.post(
        f"/api/projects/{owner_id}/image",
        files={"file": ("house.png", _image_bytes(), "image/png")},
        headers={"Origin": _ORIGIN},
    )
    assert uploaded.status_code == 200
    shared_file = next(storage_root.iterdir())
    client.cookies.clear()

    _register(client, "alias@example.com")
    alias_project = _create_project(client, "Alias")
    alias_id = alias_project.json()["id"]
    with Session(database.engine) as db:
        alias = db.get(Project, UUID(alias_id))
        alias.original_path = str(shared_file)
        db.commit()

    assert client.get(f"/api/projects/{alias_id}/image").status_code == 404
    client.cookies.clear()
    _login(client, "owner@example.com")
    assert client.get(f"/api/projects/{owner_id}/image").status_code == 404
    client.cookies.clear()
    _login(client, "alias@example.com")
    assert (
        client.delete(
            f"/api/projects/{alias_id}",
            headers={"Origin": _ORIGIN},
        ).status_code
        == 204
    )
    assert shared_file.exists()
    client.cookies.clear()
    _login(client, "owner@example.com")
    assert client.get(f"/api/projects/{owner_id}/image").status_code == 200


def test_stored_path_rejects_symlink_to_outside_storage(tmp_path, monkeypatch):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    outside_file = tmp_path / "private.jpg"
    outside_file.write_bytes(b"private")
    symlink = storage_root / "linked.jpg"
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    original_is_symlink = Path.is_symlink

    def is_symlink(path):
        return path == symlink or original_is_symlink(path)

    monkeypatch.setattr(Path, "is_symlink", is_symlink)

    with pytest.raises(InvalidStoredPathError):
        project_service.resolve_stored_path(str(symlink))

    assert outside_file.read_bytes() == b"private"
