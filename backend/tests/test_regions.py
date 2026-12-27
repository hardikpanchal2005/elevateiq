from io import BytesIO
from pathlib import Path
from contextlib import nullcontext

import cv2
import numpy as np
from PIL import Image

from backend.app.core.config import get_settings
from backend.app.services import projects as project_service
from backend.app.services import sam as sam_service


_ORIGIN = "http://localhost:5173"
_PASSWORD = "secure-password"


def _register(client, email: str = "owner@example.com") -> None:
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": _PASSWORD},
        headers={"Origin": _ORIGIN},
    )
    assert response.status_code == 201


def _upload_image(client, project_id: str) -> None:
    image = Image.new("RGB", (640, 480), (120, 120, 120))
    output = BytesIO()
    image.save(output, format="PNG")
    response = client.post(
        f"/api/projects/{project_id}/image",
        files={"file": ("house.png", output.getvalue(), "image/png")},
        headers={"Origin": _ORIGIN},
    )
    assert response.status_code == 200


def _create_project(client, name: str = "Exterior") -> dict:
    response = client.post(
        "/api/projects",
        json={"name": name},
        headers={"Origin": _ORIGIN},
    )
    assert response.status_code == 201
    return response.json()


def _create_region(
    client, project_id: str, region_type: str, points: list
) -> dict:
    response = client.post(
        f"/api/projects/{project_id}/regions",
        json={"type": region_type, "points": points},
        headers={"Origin": _ORIGIN},
    )
    assert response.status_code == 201
    return response.json()


def _read_mask(storage_root: Path, project_id: str, region_id: str) -> np.ndarray:
    mask = cv2.imread(
        str(storage_root / "masks" / project_id / f"{region_id}.png"),
        cv2.IMREAD_GRAYSCALE,
    )
    assert mask is not None
    assert mask.shape == (480, 640)
    return mask


def test_sam_click_returns_simplified_polygon_from_best_mocked_mask(
    client, tmp_path, monkeypatch
):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    monkeypatch.setenv("SAM_ENABLED", "true")
    get_settings.cache_clear()
    _register(client)
    project = _create_project(client)
    _upload_image(client, project["id"])
    masks = np.zeros((1, 3, 480, 640), dtype=np.uint8)
    masks[0, 0, 50:70, 50:70] = 1
    masks[0, 1, 100:200, 120:240] = 1
    masks[0, 2, 300:320, 300:320] = 1
    processor = _FakeProcessor(masks)
    monkeypatch.setattr(
        sam_service,
        "_load_sam_components",
        lambda: _sam_components(processor),
    )

    response = client.post(
        f"/api/projects/{project['id']}/regions/sam-selection",
        json={"x": 150, "y": 150},
    )

    assert response.status_code == 200
    points = response.json()["points"]
    assert len(points) == 4
    assert {x for x, _ in points} == {120, 239}
    assert {y for _, y in points} == {100, 199}
    assert processor.call == (
        (640, 480),
        [[[[150, 150]]]],
        [[[1]]],
        "pt",
    )


def test_sam_selection_is_hidden_when_disabled_and_checks_ownership(
    client, tmp_path, monkeypatch
):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    _register(client)
    project = _create_project(client)
    _upload_image(client, project["id"])
    monkeypatch.setenv("SAM_ENABLED", "false")
    get_settings.cache_clear()
    project_url = f"/api/projects/{project['id']}/regions"
    assert client.get(f"{project_url}/sam-status").json() == {"enabled": False}
    disabled = client.post(
        f"{project_url}/sam-selection", json={"x": 10, "y": 10}
    )
    assert disabled.status_code == 404

    monkeypatch.setenv("SAM_ENABLED", "true")
    get_settings.cache_clear()
    client.cookies.clear()
    _register(client, "other@example.com")
    assert client.get(f"{project_url}/sam-status").status_code == 404
    assert (
        client.post(
            f"{project_url}/sam-selection", json={"x": 10, "y": 10}
        ).status_code
        == 404
    )


def test_sam_selection_endpoint_is_rate_limited(client, tmp_path, monkeypatch):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    monkeypatch.setenv("SAM_ENABLED", "true")
    get_settings.cache_clear()
    _register(client)
    project = _create_project(client)
    _upload_image(client, project["id"])
    monkeypatch.setattr(
        sam_service,
        "suggest_region_polygon",
        lambda db, project, x, y: [
            [10, 10],
            [20, 10],
            [20, 20],
            [10, 20],
        ],
    )
    url = f"/api/projects/{project['id']}/regions/sam-selection"

    responses = [
        client.post(url, json={"x": 15, "y": 15})
        for _ in range(11)
    ]

    assert [response.status_code for response in responses] == [
        *([200] * 5),
        *([429] * 6),
    ]


class _FakeInputs(dict):
    def to(self, device):
        assert device == "cpu"
        return self


class _FakeTensor:
    def cpu(self):
        return self


class _FakeProcessor:
    def __init__(self, masks):
        self.masks = masks
        self.call = None

    def __call__(
        self, *, images, input_points, input_labels, return_tensors
    ):
        self.call = (images.size, input_points, input_labels, return_tensors)
        return _FakeInputs(
            original_sizes=[(images.height, images.width)]
        )

    def post_process_masks(self, pred_masks, original_sizes):
        assert isinstance(pred_masks, _FakeTensor)
        assert original_sizes == [(480, 640)]
        return [self.masks]


class _FakeModel:
    def __call__(self, **inputs):
        from types import SimpleNamespace

        return SimpleNamespace(
            pred_masks=_FakeTensor(),
            iou_scores=np.asarray([[0.1, 0.9, 0.2]]),
        )


class _FakeTorch:
    @staticmethod
    def no_grad():
        return nullcontext()


def _sam_components(processor):
    return _FakeModel(), processor, _FakeTorch()


def test_region_masks_match_exact_pixels_and_window_is_removed_from_wall(
    client, tmp_path, monkeypatch
):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    _register(client)
    project = _create_project(client)
    _upload_image(client, project["id"])

    wall = _create_region(
        client,
        project["id"],
        "main_wall",
        [[1, 1], [5, 1], [5, 5], [1, 5]],
    )
    window = _create_region(
        client,
        project["id"],
        "window",
        [[2, 2], [3, 2], [3, 3], [2, 3]],
    )
    door = _create_region(
        client,
        project["id"],
        "door",
        [[4, 1], [5, 1], [5, 2], [4, 2]],
    )

    expected_wall = np.zeros((480, 640), dtype=np.uint8)
    expected_wall[1:6, 1:6] = 255
    expected_wall[2:4, 2:4] = 0
    expected_wall[1:3, 4:6] = 0
    expected_window = np.zeros((480, 640), dtype=np.uint8)
    expected_window[2:4, 2:4] = 255
    expected_door = np.zeros((480, 640), dtype=np.uint8)
    expected_door[1:3, 4:6] = 255
    assert wall["type"] == "main_wall"
    assert wall["confirmed"] is False
    assert np.array_equal(
        _read_mask(storage_root, project["id"], wall["id"]),
        expected_wall,
    )
    assert np.array_equal(
        _read_mask(storage_root, project["id"], window["id"]),
        expected_window,
    )
    assert np.array_equal(
        _read_mask(storage_root, project["id"], door["id"]),
        expected_door,
    )


def test_regions_can_be_updated_and_deleted_with_masks_regenerated(
    client, tmp_path, monkeypatch
):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    _register(client)
    project = _create_project(client)
    _upload_image(client, project["id"])
    wall = _create_region(
        client,
        project["id"],
        "main_wall",
        [[1, 1], [5, 1], [5, 5], [1, 5]],
    )
    window = _create_region(
        client,
        project["id"],
        "window",
        [[2, 2], [3, 2], [3, 3], [2, 3]],
    )
    mask_dir = storage_root / "masks" / project["id"]
    assert len(list(mask_dir.glob("*.png"))) == 2

    updated = client.put(
        f"/api/projects/{project['id']}/regions/{window['id']}",
        json={"confirmed": True, "points": [[6, 6], [7, 6], [7, 7], [6, 7]]},
        headers={"Origin": _ORIGIN},
    )
    assert updated.status_code == 200
    assert updated.json()["confirmed"] is True
    expected_wall = np.zeros((480, 640), dtype=np.uint8)
    expected_wall[1:6, 1:6] = 255
    assert np.array_equal(
        _read_mask(storage_root, project["id"], wall["id"]),
        expected_wall,
    )

    deleted = client.delete(
        f"/api/projects/{project['id']}/regions/{window['id']}",
        headers={"Origin": _ORIGIN},
    )
    assert deleted.status_code == 204
    assert not (mask_dir / f"{window['id']}.png").exists()
    assert len(list(mask_dir.glob("*.png"))) == 1
    assert client.get(f"/api/projects/{project['id']}/regions").json() == [wall]


def test_region_validation_rejects_unknown_type_invalid_points_and_out_of_bounds(
    client, tmp_path, monkeypatch
):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    _register(client)
    project = _create_project(client)
    _upload_image(client, project["id"])
    url = f"/api/projects/{project['id']}/regions"
    headers = {"Origin": _ORIGIN}

    invalid_regions = [
        {"type": "chimney", "points": [[1, 1], [5, 1], [5, 5]]},
        {"type": "window", "points": [[1, 1], [5, 1]]},
        {"type": "door", "points": [[1, 1], [5, 1], [9, 1]]},
        {"type": "balcony", "points": [[-1, 1], [5, 1], [5, 5]]},
        {"type": "roof_edge", "points": [[1, 1], [640, 1], [5, 5]]},
        {"type": "railing", "points": [[index, 1] for index in range(101)]},
    ]
    for payload in invalid_regions:
        response = client.post(url, json=payload, headers=headers)
        assert response.status_code == 422
    assert client.get(url).json() == []


def test_regions_require_authentication_and_project_ownership(
    client, tmp_path, monkeypatch
):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    _register(client, "owner@example.com")
    project = _create_project(client)
    _upload_image(client, project["id"])
    region = _create_region(
        client, project["id"], "door", [[1, 1], [5, 1], [5, 5]]
    )
    client.cookies.clear()
    _register(client, "other@example.com")

    project_url = f"/api/projects/{project['id']}/regions"
    assert client.get(project_url).status_code == 404
    assert (
        client.put(
            f"{project_url}/{region['id']}",
            json={"confirmed": True},
            headers={"Origin": _ORIGIN},
        ).status_code
        == 404
    )
    assert client.delete(f"{project_url}/{region['id']}").status_code == 404

    client.cookies.clear()
    assert client.get(project_url).status_code == 401
    assert (
        client.post(
            project_url,
            json={"type": "door", "points": [[1, 1], [5, 1], [5, 5]]},
            headers={"Origin": _ORIGIN},
        ).status_code
        == 401
    )


def test_replacing_image_clears_regions_and_mask_files(
    client, tmp_path, monkeypatch
):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    _register(client)
    project = _create_project(client)
    _upload_image(client, project["id"])
    region = _create_region(
        client, project["id"], "gate", [[1, 1], [5, 1], [5, 5]]
    )
    assert (storage_root / "masks" / project["id"] / f"{region['id']}.png").exists()

    _upload_image(client, project["id"])

    assert client.get(f"/api/projects/{project['id']}/regions").json() == []
    assert not (storage_root / "masks" / project["id"]).exists()


def test_deleting_project_removes_region_masks(client, tmp_path, monkeypatch):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    monkeypatch.setattr(project_service, "STORAGE_ROOT", storage_root)
    _register(client)
    project = _create_project(client)
    _upload_image(client, project["id"])
    region = _create_region(
        client, project["id"], "parapet", [[1, 1], [5, 1], [5, 5]]
    )
    mask_path = storage_root / "masks" / project["id"] / f"{region['id']}.png"
    assert mask_path.exists()

    response = client.delete(
        f"/api/projects/{project['id']}",
        headers={"Origin": _ORIGIN},
    )

    assert response.status_code == 204
    assert not mask_path.exists()
