from pathlib import Path
from uuid import UUID

from backend.app.services import projects as project_service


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


def _create_project(client, name: str, original_path: Path):
    return client.post(
        "/api/projects",
        json={"name": name, "original_path": str(original_path)},
        headers={"Origin": _ORIGIN},
    )


def test_project_crud_and_delete_removes_stored_file(client, tmp_path, monkeypatch):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    image_path = storage_root / "house.jpg"
    image_path.write_bytes(b"image")
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    _register(client, "owner@example.com")

    created = _create_project(client, "Front exterior", image_path)

    assert created.status_code == 201
    project = created.json()
    assert project["name"] == "Front exterior"
    assert project["original_path"] == str(image_path)
    assert project["status"] == "draft"
    assert UUID(project["id"])
    assert UUID(project["user_id"])
    assert project["created_at"]
    assert client.get("/api/projects").json() == [project]
    assert client.get(f"/api/projects/{project['id']}").json() == project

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
            json={
                "name": "Project",
                "original_path": str(
                    Path(__file__).resolve().parents[1]
                    / "storage"
                    / "not-uploaded.jpg"
                ),
            },
        ).status_code
        == 401
    )
    assert client.get("/api/projects/00000000-0000-0000-0000-000000000000").status_code == 401
    assert (
        client.put(
            "/api/projects/00000000-0000-0000-0000-000000000000",
            json={"name": "Updated"},
        ).status_code
        == 401
    )
    assert (
        client.delete(
            "/api/projects/00000000-0000-0000-0000-000000000000"
        ).status_code
        == 401
    )


def test_user_cannot_access_another_users_projects(client, tmp_path, monkeypatch):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    user_a_file = storage_root / "user-a.jpg"
    user_b_file = storage_root / "user-b.jpg"
    user_a_file.write_bytes(b"a")
    user_b_file.write_bytes(b"b")

    _register(client, "user-a@example.com")
    user_a_project = _create_project(client, "User A", user_a_file)
    assert user_a_project.status_code == 201
    client.cookies.clear()

    _register(client, "user-b@example.com")
    user_b_project = _create_project(client, "User B", user_b_file)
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
    assert user_b_file.exists()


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
