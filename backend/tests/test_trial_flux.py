import base64
import sys
from io import BytesIO

import httpx
from PIL import Image

from backend.scripts import trial_flux
from backend.scripts.trial_flux import (
    MODEL,
    load_and_resize_image,
    request_redesign,
    resize_image,
)


def test_resize_image_fits_inside_512_pixels_without_changing_aspect_ratio():
    image = Image.new("RGB", (1024, 768))

    resized = resize_image(image)

    assert resized.size == (511, 383)
    assert resized.width < 512
    assert resized.height < 512


def test_resize_image_does_not_enlarge_smaller_images():
    image = Image.new("RGB", (320, 240))

    resized = resize_image(image)

    assert resized.size == (320, 240)


def test_load_and_resize_image_applies_exif_orientation(tmp_path):
    image_path = tmp_path / "rotated.jpg"
    image = Image.new("RGB", (40, 20))
    exif = image.getexif()
    exif[274] = 6
    image.save(image_path, exif=exif)

    loaded = load_and_resize_image(image_path)

    assert loaded.size == (20, 40)


def test_request_redesign_uses_design_prompt_and_sub_512_image(
    tmp_path, monkeypatch
):
    image_path = tmp_path / "exterior.png"
    Image.new("RGB", (1024, 768), "white").save(image_path)
    generated = BytesIO()
    Image.new("RGB", (511, 383), "green").save(generated, format="PNG")
    calls = {}

    class MockResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"result": {"image": base64.b64encode(generated.getvalue()).decode()}}

    def mock_post(url, **kwargs):
        calls["url"] = url
        calls.update(kwargs)
        return MockResponse()

    monkeypatch.setattr(httpx, "post", mock_post)

    result = request_redesign(
        image_path,
        "account",
        "token",
        prompt="Apply ivory paint to the main wall.",
    )

    uploaded = Image.open(BytesIO(calls["files"]["input_image_0"][1]))
    assert calls["url"].endswith(f"/ai/run/{MODEL}")
    assert calls["data"]["prompt"] == "Apply ivory paint to the main wall."
    assert uploaded.width < 512
    assert uploaded.height < 512
    assert calls["timeout"] <= 30
    assert result == generated.getvalue()


def test_main_reads_cloudflare_credentials_from_environment_without_env_file(
    tmp_path, monkeypatch, capsys
):
    backend_dir = tmp_path / "backend"
    backend_dir.mkdir()
    image_path = tmp_path / "exterior.png"
    Image.new("RGB", (20, 20)).save(image_path)
    calls = {}

    def mock_request_redesign(image, account_id, api_token):
        calls.update(
            image=image, account_id=account_id, api_token=api_token
        )
        return b"redesigned image"

    monkeypatch.setattr(trial_flux, "BACKEND_DIR", backend_dir)
    monkeypatch.setattr(trial_flux, "request_redesign", mock_request_redesign)
    monkeypatch.setattr(sys, "argv", ["trial_flux", str(image_path)])
    monkeypatch.setenv("CF_ACCOUNT_ID", "environment-account")
    monkeypatch.setenv("CF_API_TOKEN", "environment-token")

    assert not (backend_dir / ".env").exists()
    trial_flux.main()

    assert calls == {
        "image": image_path,
        "account_id": "environment-account",
        "api_token": "environment-token",
    }
    output_files = list((backend_dir / "storage").iterdir())
    assert len(output_files) == 1
    assert output_files[0].read_bytes() == b"redesigned image"
    assert "Redesigned image saved to:" in capsys.readouterr().out
