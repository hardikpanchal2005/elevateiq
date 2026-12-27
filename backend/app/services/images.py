from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from uuid import uuid4
import warnings

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.models.project import Project
from backend.app.services import projects

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 50_000_000
MIN_IMAGE_WIDTH = 640
MIN_IMAGE_HEIGHT = 480
MAX_IMAGE_SIDE = 2048


class ImageTooLargeError(ValueError):
    pass


class InvalidImageError(ValueError):
    pass


@dataclass(frozen=True)
class ProcessedImage:
    content: bytes
    extension: str
    width: int
    height: int
    warnings: list[str]


def process_image(content: bytes) -> ProcessedImage:
    if len(content) > MAX_UPLOAD_BYTES:
        raise ImageTooLargeError("Image files must be 10 MB or smaller.")

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(content)) as source:
                image_format = source.format
                if image_format not in {"JPEG", "PNG"}:
                    raise InvalidImageError(
                        "Only JPEG and PNG images are supported."
                    )
                if source.width * source.height > MAX_IMAGE_PIXELS:
                    raise InvalidImageError(
                        "Images must not exceed 50 megapixels."
                    )

                image = ImageOps.exif_transpose(source)
                if image.width < MIN_IMAGE_WIDTH or image.height < MIN_IMAGE_HEIGHT:
                    raise InvalidImageError(
                        "Images must be at least 640 by 480 pixels."
                    )

                image.thumbnail(
                    (MAX_IMAGE_SIDE, MAX_IMAGE_SIDE),
                    Image.Resampling.LANCZOS,
                )
                has_alpha = "A" in image.getbands() or "transparency" in image.info
                mode = "RGBA" if image_format == "PNG" and has_alpha else "RGB"
                normalized = Image.new(mode, image.size)
                normalized.paste(image.convert(mode))

                gray = cv2.cvtColor(
                    np.asarray(normalized.convert("RGB")),
                    cv2.COLOR_RGB2GRAY,
                )
                average_brightness = float(cv2.mean(gray)[0])
                warnings_found = []
                if average_brightness < 50:
                    warnings_found.append("dark")
                elif average_brightness > 205:
                    warnings_found.append("overexposed")
                if cv2.Laplacian(gray, cv2.CV_64F).var() < 100:
                    warnings_found.append("blurry")

                output = BytesIO()
                save_options = (
                    {"quality": 90, "optimize": True}
                    if image_format == "JPEG"
                    else {}
                )
                normalized.save(
                    output,
                    format=image_format,
                    **save_options,
                )
                extension = ".jpg" if image_format == "JPEG" else ".png"
                return ProcessedImage(
                    content=output.getvalue(),
                    extension=extension,
                    width=normalized.width,
                    height=normalized.height,
                    warnings=warnings_found,
                )
    except InvalidImageError:
        raise
    except (
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        OSError,
        UnidentifiedImageError,
        ValueError,
    ) as exc:
        raise InvalidImageError(
            "The uploaded file is not a valid JPEG or PNG image."
        ) from exc


def save_project_image(
    db: Session,
    project: Project,
    content: bytes,
) -> ProcessedImage:
    processed = process_image(content)
    storage_root = Path(projects.STORAGE_ROOT).resolve()
    storage_root.mkdir(parents=True, exist_ok=True)
    target_path = storage_root / f"{uuid4()}{processed.extension}"
    previous_path = (
        projects.resolve_stored_path(project.original_path)
        if project.original_path
        else None
    )
    previous_path_is_shared = projects.has_shared_project_image(db, project)

    try:
        with target_path.open("xb") as stored_file:
            stored_file.write(processed.content)
    except OSError:
        target_path.unlink(missing_ok=True)
        raise

    project.original_path = str(target_path)
    from backend.app.services import regions as region_service

    region_service.clear_project_regions(db, project.id)
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        target_path.unlink(missing_ok=True)
        raise
    region_service.delete_project_masks(project.id)
    from backend.app.services.previews import invalidate_project_previews

    invalidate_project_previews(project.id)
    if (
        previous_path is not None
        and not previous_path_is_shared
        and previous_path != target_path
        and previous_path.exists()
    ):
        previous_path.unlink()
    return processed


def get_project_image_path(db: Session, project: Project) -> Path | None:
    if projects.has_shared_project_image(db, project):
        return None
    try:
        image_path = projects.resolve_stored_path(project.original_path)
    except projects.InvalidStoredPathError:
        return None
    if not image_path.is_file() or image_path.suffix.casefold() not in {
        ".jpg",
        ".jpeg",
        ".png",
    }:
        return None
    return image_path


def get_project_image_media_type(image_path: Path) -> str:
    return "image/png" if image_path.suffix.casefold() == ".png" else "image/jpeg"
