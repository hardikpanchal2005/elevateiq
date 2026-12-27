import struct
import zlib
from io import BytesIO
from uuid import UUID

import pytest
from PIL import Image

from backend.app.services import projects as project_service


_ORIGIN = "http://localhost:5173"
_PASSWORD = "secure-password"
_MAX_UPLOAD_BYTES = 10 * 1024 * 1024


def _register(client, email: str) -> None:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": _PASSWORD},
        headers={"Origin": _ORIGIN},
    )
    assert response.status_code == 201


def _create_project(client, name: str):
    return client.post(
        "/api/projects",
        json={"name": name},
        headers={"Origin": _ORIGIN},
    )


def _image_bytes(
    size: tuple[int, int] = (800, 640),
    color: tuple[int, int, int] = (120, 120, 120),
    image_format: str = "PNG",
    exif: Image.Exif | None = None,
) -> bytes:
    image = Image.new("RGB", size, color)
    output = BytesIO()
    save_options = {"exif": exif} if exif is not None else {}
    image.save(output, format=image_format, **save_options)
    return output.getvalue()


def _oversized_dimensions_png() -> bytes:
    data = bytearray(_image_bytes(size=(1, 1)))
    struct.pack_into(">II", data, 16, 10_000, 6_000)
    crc = zlib.crc32(data[12:29]) & 0xFFFFFFFF
    struct.pack_into(">I", data, 29, crc)
    return bytes(data)


@pytest.fixture
def image_project(client, tmp_path, monkeypatch):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    _register(client, "owner@example.com")
    response = _create_project(client, "Exterior")
    assert response.status_code == 201
    return response.json(), storage_root


def test_upload_rotates_resizes_and_removes_metadata(client, image_project):
    project, storage_root = image_project
    exif = Image.Exif()
    exif[274] = 6
    response = client.post(
        f"/api/projects/{project['id']}/image",
        files={
            "file": (
                "ignored.jpg",
                _image_bytes((2400, 1600), exif=exif),
                "text/plain",
            )
        },
        headers={"Origin": _ORIGIN},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["width"] == 1365
    assert result["height"] == 2048
    assert result["warnings"] == ["blurry"]

    stored_files = list(storage_root.iterdir())
    assert len(stored_files) == 1
    assert UUID(stored_files[0].stem)
    assert stored_files[0].suffix == ".png"

    downloaded = client.get(f"/api/projects/{project['id']}/image")
    assert downloaded.status_code == 200
    with Image.open(BytesIO(downloaded.content)) as image:
        assert image.size == (1365, 2048)
        assert not image.getexif()


def test_upload_accepts_jpeg_at_minimum_dimensions(client, image_project):
    project, storage_root = image_project
    response = client.post(
        f"/api/projects/{project['id']}/image",
        files={
            "file": (
                "house.png",
                _image_bytes((640, 480), image_format="JPEG"),
                "image/png",
            )
        },
        headers={"Origin": _ORIGIN},
    )

    assert response.status_code == 200
    assert response.json()["width"] == 640
    assert response.json()["height"] == 480
    assert [path.suffix for path in storage_root.iterdir()] == [".jpg"]
    assert client.get(f"/api/projects/{project['id']}/image").headers[
        "content-type"
    ] == "image/jpeg"


@pytest.mark.parametrize(
    ("content", "filename", "content_type"),
    [
        pytest.param(b"not an image", "photo.png", "image/png", id="corrupt"),
        pytest.param(
            _image_bytes(image_format="GIF"),
            "photo.png",
            "image/png",
            id="unsupported-format",
        ),
    ],
)
def test_upload_rejects_corrupt_and_unsupported_images(
    client, image_project, content, filename, content_type
):
    project, _ = image_project

    response = client.post(
        f"/api/projects/{project['id']}/image",
        files={"file": (filename, content, content_type)},
        headers={"Origin": _ORIGIN},
    )

    assert response.status_code == 422


def test_upload_rejects_files_over_10_mib(client, image_project):
    project, _ = image_project
    response = client.post(
        f"/api/projects/{project['id']}/image",
        files={
            "file": (
                "oversized.jpg",
                b"x" * (_MAX_UPLOAD_BYTES + 1),
                "image/jpeg",
            )
        },
        headers={"Origin": _ORIGIN},
    )

    assert response.status_code == 413


def test_upload_rejects_images_over_50_megapixels(client, image_project):
    project, _ = image_project
    response = client.post(
        f"/api/projects/{project['id']}/image",
        files={"file": ("large.png", _oversized_dimensions_png(), "image/png")},
        headers={"Origin": _ORIGIN},
    )

    assert response.status_code == 422


def test_upload_rejects_images_smaller_than_640_by_480(client, image_project):
    project, _ = image_project
    response = client.post(
        f"/api/projects/{project['id']}/image",
        files={"file": ("small.png", _image_bytes((639, 480)), "image/png")},
        headers={"Origin": _ORIGIN},
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("color", "expected_warnings"),
    [
        ((10, 10, 10), ["dark", "blurry"]),
        ((250, 250, 250), ["overexposed", "blurry"]),
        ((120, 120, 120), ["blurry"]),
    ],
)
def test_upload_reports_image_quality_warnings(
    client, image_project, color, expected_warnings
):
    project, _ = image_project
    response = client.post(
        f"/api/projects/{project['id']}/image",
        files={"file": ("house.png", _image_bytes(color=color), "image/png")},
        headers={"Origin": _ORIGIN},
    )

    assert response.status_code == 200
    assert response.json()["warnings"] == expected_warnings


def test_upload_and_download_require_login(client):
    project_id = "00000000-0000-0000-0000-000000000000"

    assert (
        client.post(
            f"/api/projects/{project_id}/image",
            files={"file": ("house.png", _image_bytes(), "image/png")},
            headers={"Origin": _ORIGIN},
        ).status_code
        == 401
    )
    assert client.get(f"/api/projects/{project_id}/image").status_code == 401


def test_other_user_cannot_upload_or_download_project_image(
    client, image_project
):
    project, storage_root = image_project
    client.cookies.clear()
    _register(client, "other@example.com")

    upload = client.post(
        f"/api/projects/{project['id']}/image",
        files={"file": ("house.png", _image_bytes(), "image/png")},
        headers={"Origin": _ORIGIN},
    )
    download = client.get(f"/api/projects/{project['id']}/image")

    assert upload.status_code == 404
    assert download.status_code == 404
    assert list(storage_root.iterdir()) == []


def test_image_upload_is_rate_limited(client, image_project):
    project, _ = image_project
    statuses = [
        client.post(
            f"/api/projects/{project['id']}/image",
            files={"file": ("invalid.png", b"not an image", "image/png")},
            headers={"Origin": _ORIGIN},
        ).status_code
        for _ in range(11)
    ]

    assert statuses[:10] == [422] * 10
    assert statuses[10] == 429
