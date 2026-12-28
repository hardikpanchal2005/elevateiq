from __future__ import annotations

import argparse
import base64
import binascii
import os
from datetime import datetime
from io import BytesIO
from pathlib import Path

import httpx
from dotenv import dotenv_values
from PIL import Image, ImageOps

BACKEND_DIR = Path(__file__).resolve().parents[1]
MODEL = "@cf/black-forest-labs/flux-2-klein-9b"
PROMPT = (
    "Repaint the main walls light beige, keeping structure, windows and "
    "geometry unchanged."
)
MAX_IMAGE_SIZE = (511, 511)


def resize_image(
    image: Image.Image, max_size: tuple[int, int] = MAX_IMAGE_SIZE
) -> Image.Image:
    if any(dimension < 1 for dimension in max_size):
        raise ValueError("Image dimensions must be positive")

    resized = image.copy()
    resized.thumbnail(max_size, Image.Resampling.LANCZOS)
    return resized


def load_and_resize_image(image_path: Path) -> Image.Image:
    with Image.open(image_path) as source:
        oriented = ImageOps.exif_transpose(source).convert("RGB")
        return resize_image(oriented)


def request_redesign(
    image_path: Path,
    account_id: str,
    api_token: str,
    *,
    prompt: str = PROMPT,
    timeout: float = 30.0,
) -> bytes:
    image = load_and_resize_image(image_path)
    image_buffer = BytesIO()
    image.save(image_buffer, format="PNG")

    endpoint = (
        f"https://api.cloudflare.com/client/v4/accounts/{account_id}"
        f"/ai/run/{MODEL}"
    )
    response = httpx.post(
        endpoint,
        headers={"Authorization": f"Bearer {api_token}"},
        data={"prompt": prompt},
        files={
            "input_image_0": (
                f"{image_path.stem}.png",
                image_buffer.getvalue(),
                "image/png",
            )
        },
        timeout=timeout,
    )
    response.raise_for_status()

    try:
        payload = response.json()
    except ValueError as error:
        raise RuntimeError("Cloudflare returned invalid JSON") from error

    result = payload.get("result") if isinstance(payload, dict) else None
    encoded_image = result.get("image") if isinstance(result, dict) else None
    if not isinstance(encoded_image, str) or not encoded_image:
        raise RuntimeError("Cloudflare response did not contain result.image")

    try:
        return base64.b64decode(encoded_image, validate=True)
    except (binascii.Error, ValueError) as error:
        raise RuntimeError("Cloudflare returned invalid base64 image data") from error


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Redesign a house exterior photo with Cloudflare FLUX.2 klein."
    )
    parser.add_argument("image", type=Path, help="Path to the input house photo")
    args = parser.parse_args()

    credentials = dotenv_values(BACKEND_DIR / ".env")
    account_id = os.environ.get("CF_ACCOUNT_ID") or credentials.get(
        "CF_ACCOUNT_ID"
    )
    api_token = os.environ.get("CF_API_TOKEN") or credentials.get("CF_API_TOKEN")
    missing = [
        name
        for name, value in (
            ("CF_ACCOUNT_ID", account_id),
            ("CF_API_TOKEN", api_token),
        )
        if not value
    ]
    if missing:
        raise SystemExit(
            f"Missing required value(s): {', '.join(missing)} "
            "(set environment variables or backend/.env)"
        )

    output = request_redesign(args.image, account_id, api_token)
    storage_dir = BACKEND_DIR / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    output_path = storage_dir / f"{args.image.stem}_redesign_{timestamp}.png"
    output_path.write_bytes(output)
    print(f"Redesigned image saved to: {output_path}")


if __name__ == "__main__":
    main()
