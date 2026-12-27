from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from uuid import UUID, uuid4

import cv2
import httpx
import numpy as np
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.models.ai_preview_usage import AIPreviewUsage
from backend.app.models.design_assignment import DesignAssignment
from backend.app.models.design_version import DesignVersion
from backend.app.models.project import Project
from backend.app.models.region import Region
from backend.app.services import images, projects
from backend.scripts import trial_flux

_PAINT_RGB = {
    "white": (245, 245, 245),
    "ivory": (255, 255, 240),
    "sand": (194, 178, 128),
    "light grey": (211, 211, 211),
    "charcoal": (54, 69, 79),
    "terracotta": (226, 114, 91),
}
AI_PREVIEW_DAILY_LIMIT = 3
AI_PREVIEW_TIMEOUT_SECONDS = 30


class ProjectImageMissingError(ValueError):
    pass


class PreviewMaskMissingError(ValueError):
    pass


class AIPreviewUnavailableError(RuntimeError):
    pass


class AIPreviewLimitError(ValueError):
    pass


def _preview_directory(project_id: UUID) -> Path:
    return (
        Path(projects.STORAGE_ROOT).resolve()
        / "previews"
        / str(project_id)
    )


def get_preview_path(project_id: UUID, design_id: UUID) -> Path:
    return _preview_directory(project_id) / f"{design_id}.png"


def get_ai_preview_cache_path(project_id: UUID, design_id: UUID) -> Path:
    return _preview_directory(project_id) / f"{design_id}.ai.png"


def invalidate_design_preview(project_id: UUID, design_id: UUID) -> None:
    preview_path = get_preview_path(project_id, design_id)
    ai_preview_path = get_ai_preview_cache_path(project_id, design_id)
    if preview_path.parent.is_symlink() or preview_path.parent.parent.is_symlink():
        raise OSError("Project preview storage must not be a symbolic link.")
    for path in (preview_path, ai_preview_path):
        if path.is_symlink():
            path.unlink()
        elif path.exists():
            path.unlink()
    directory = preview_path.parent
    if directory.exists() and not any(directory.iterdir()):
        directory.rmdir()


def invalidate_project_previews(project_id: UUID) -> None:
    directory = _preview_directory(project_id)
    if directory.parent.is_symlink():
        raise OSError("Project preview storage must not be a symbolic link.")
    if directory.is_symlink():
        directory.unlink()
    elif directory.exists():
        for path in directory.iterdir():
            if path.is_file() or path.is_symlink():
                path.unlink()
            else:
                raise OSError("Unexpected directory in project preview storage.")
        directory.rmdir()


def _region_mask(
    project_id: UUID, region_id: UUID, shape: tuple[int, int]
) -> np.ndarray:
    mask_directory = (
        Path(projects.STORAGE_ROOT).resolve() / "masks" / str(project_id)
    )
    if mask_directory.is_symlink() or mask_directory.parent.is_symlink():
        raise PreviewMaskMissingError("A region mask is missing or invalid.")
    mask_path = mask_directory / f"{region_id}.png"
    if mask_path.is_symlink():
        raise PreviewMaskMissingError("A region mask is missing or invalid.")
    mask = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)
    if mask is None or mask.shape != shape:
        raise PreviewMaskMissingError("A region mask is missing or invalid.")
    return mask > 0


def _texture(category: str, source: np.ndarray) -> np.ndarray:
    height, width = source.shape[:2]
    y, x = np.indices((height, width), dtype=np.int32)
    if category == "cladding":
        offset = (y // 12) % 2 * 9
        block_x = (x + offset) // 18
        block_y = y // 12
        tone = (block_x * 37 + block_y * 53) % 41 - 20
        seam = ((x + offset) % 18 < 2) | (y % 12 < 2)
        base = np.stack((125 + tone, 139 + tone, 153 + tone), axis=2)
        base[seam] = (base[seam] * 0.52).astype(base.dtype)
    elif category == "tile":
        tile = ((x // 24) * 17 + (y // 24) * 29) % 19 - 9
        seam = (x % 24 < 2) | (y % 24 < 2)
        base = np.stack((176 + tile, 188 + tile, 199 + tile), axis=2)
        base[seam] = (base[seam] * 0.62).astype(base.dtype)
    elif category == "texture":
        noise = ((x * 73 + y * 151 + x * y * 19) % 31) - 15
        base = np.stack((145 + noise, 157 + noise, 169 + noise), axis=2)
    elif category == "panel":
        tone = ((x // 30) % 2) * 18 - 9
        seam = x % 30 < 2
        base = np.stack((151 + tone, 165 + tone, 179 + tone), axis=2)
        base[seam] = (base[seam] * 0.55).astype(base.dtype)
    else:
        raise ValueError(f"Unsupported preview material category: {category}")

    source_bgr = source[:, :, :3].astype(np.float32)
    brightness = cv2.cvtColor(
        source_bgr.astype(np.uint8), cv2.COLOR_BGR2GRAY
    ).astype(np.float32)
    shading = np.clip(brightness / 128.0, 0.45, 1.5)[:, :, np.newaxis]
    textured = np.clip(base.astype(np.float32) * shading, 0, 255)
    return np.clip(source_bgr * 0.2 + textured * 0.8, 0, 255).astype(
        np.uint8
    )


def _apply_assignment(
    image: np.ndarray,
    mask: np.ndarray,
    category: str,
    colour: str | None,
) -> None:
    if not np.any(mask):
        return
    if category == "paint":
        rgb = _PAINT_RGB.get((colour or "").casefold())
        if rgb is None:
            raise ValueError(f"Unsupported paint colour: {colour}")
        selected = image[mask, :3]
        hsv = cv2.cvtColor(selected.reshape((-1, 1, 3)), cv2.COLOR_BGR2HSV)
        paint_hsv = cv2.cvtColor(
            np.asarray([[rgb[::-1]]], dtype=np.uint8),
            cv2.COLOR_BGR2HSV,
        )[0, 0]
        hsv[:, 0, 0] = paint_hsv[0]
        hsv[:, 0, 1] = (
            hsv[:, 0, 1].astype(np.float32) * 0.3
            + float(paint_hsv[1]) * 0.7
        ).astype(np.uint8)
        image[mask, :3] = cv2.cvtColor(
            hsv, cv2.COLOR_HSV2BGR
        ).reshape((-1, 3))
    elif category == "railing":
        source = image[mask, :3].astype(np.float32)
        tint = np.asarray([225, 235, 240], dtype=np.float32)
        image[mask, :3] = np.clip(source * 0.65 + tint * 0.35, 0, 255)
    else:
        texture = _texture(category, image)
        image[mask, :3] = texture[mask]


def _assignments_with_masks(
    db: Session,
    project: Project,
    version: DesignVersion,
    shape: tuple[int, int],
) -> list[tuple[DesignAssignment, Region, np.ndarray]]:
    assignments = list(
        db.execute(
            select(DesignAssignment, Region)
            .join(Region, Region.id == DesignAssignment.region_id)
            .where(DesignAssignment.design_version_id == version.id)
            .order_by(DesignAssignment.created_at, DesignAssignment.id)
        )
    )
    opening_regions = list(
        db.scalars(
            select(Region).where(
                Region.project_id == project.id,
                Region.region_type.in_(("window", "door")),
            )
        )
    )
    openings = [
        _region_mask(project.id, region.id, shape)
        for region in opening_regions
    ]
    result = []
    for assignment, region in assignments:
        if region.region_type in {"window", "door"}:
            continue
        mask = _region_mask(project.id, region.id, shape)
        if region.region_type == "main_wall":
            for opening in openings:
                mask &= ~opening
        result.append((assignment, region, mask))
    return result


def _load_source_image(db: Session, project: Project) -> tuple[Path, np.ndarray]:
    image_path = images.get_project_image_path(db, project)
    if image_path is None:
        raise ProjectImageMissingError("Project image not found.")
    source = cv2.imread(str(image_path), cv2.IMREAD_UNCHANGED)
    if source is None or source.ndim != 3 or source.shape[2] not in {3, 4}:
        raise ProjectImageMissingError("Project image could not be read.")
    return image_path, source


def _store_preview(
    project_id: UUID, design_id: UUID, content: bytes, *, ai_cache: bool = False
) -> Path:
    preview_path = (
        get_ai_preview_cache_path(project_id, design_id)
        if ai_cache
        else get_preview_path(project_id, design_id)
    )
    directory = preview_path.parent
    if directory.is_symlink() or directory.parent.is_symlink():
        raise OSError("Project preview storage must not be a symbolic link.")
    directory.mkdir(parents=True, exist_ok=True)
    temporary = directory / f".{preview_path.name}.{uuid4().hex}.tmp"
    try:
        with temporary.open("xb") as preview_file:
            preview_file.write(content)
        temporary.replace(preview_path)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise
    return preview_path


def _assignment_prompt(
    assignments: list[tuple[DesignAssignment, Region, np.ndarray]],
) -> str:
    lines = [
        f"- {region.region_type.replace('_', ' ')}: "
        f"{assignment.category} - {assignment.material_name}"
        + (f", colour {assignment.colour}" if assignment.colour else "")
        for assignment, region, _ in assignments
    ]
    if not lines:
        raise ValueError("Assign a material before generating an AI preview.")
    return (
        "Create a photorealistic exterior renovation preview. Apply only these "
        "materials to their corresponding marked regions:\n"
        + "\n".join(lines)
        + "\nPreserve the house structure, geometry, windows, doors, and every "
        "unassigned area exactly as shown."
    )


def _consume_ai_preview_quota(db: Session, user_id: UUID) -> bool:
    usage_date = datetime.now(timezone.utc).date()
    usage = db.get(AIPreviewUsage, (user_id, usage_date))
    if usage is not None:
        result = db.execute(
            update(AIPreviewUsage)
            .where(
                AIPreviewUsage.user_id == user_id,
                AIPreviewUsage.usage_date == usage_date,
                AIPreviewUsage.request_count < AI_PREVIEW_DAILY_LIMIT,
            )
            .values(request_count=AIPreviewUsage.request_count + 1)
        )
        db.commit()
        return result.rowcount == 1

    db.add(
        AIPreviewUsage(
            user_id=user_id,
            usage_date=usage_date,
            request_count=1,
        )
    )
    try:
        db.commit()
        return True
    except IntegrityError:
        db.rollback()

    result = db.execute(
        update(AIPreviewUsage)
        .where(
            AIPreviewUsage.user_id == user_id,
            AIPreviewUsage.usage_date == usage_date,
            AIPreviewUsage.request_count < AI_PREVIEW_DAILY_LIMIT,
        )
        .values(request_count=AIPreviewUsage.request_count + 1)
    )
    db.commit()
    return result.rowcount == 1


def _cached_ai_preview(path: Path) -> bytes | None:
    if path.parent.is_symlink() or path.parent.parent.is_symlink():
        raise OSError("Project preview storage must not be a symbolic link.")
    if path.is_symlink():
        raise OSError("Project preview storage must not be a symbolic link.")
    if not path.is_file():
        return None
    content = path.read_bytes()
    try:
        with Image.open(BytesIO(content)) as cached:
            cached.verify()
    except (
        Image.DecompressionBombError,
        OSError,
        UnidentifiedImageError,
        ValueError,
    ):
        path.unlink()
        return None
    return content


def generate_ai_preview(
    db: Session, project: Project, version: DesignVersion, user_id: UUID
) -> Path:
    image_path, source = _load_source_image(db, project)
    assignments = _assignments_with_masks(
        db, project, version, source.shape[:2]
    )
    prompt = _assignment_prompt(assignments)
    ai_cache_path = get_ai_preview_cache_path(project.id, version.id)
    cached = _cached_ai_preview(ai_cache_path)
    if cached is not None:
        return _store_preview(project.id, version.id, cached)

    settings = get_settings()
    account_id = (settings.cf_account_id or "").strip()
    api_token = (
        settings.cf_api_token.get_secret_value().strip()
        if settings.cf_api_token
        else ""
    )
    if not account_id or not api_token:
        raise AIPreviewUnavailableError
    if not _consume_ai_preview_quota(db, user_id):
        raise AIPreviewLimitError

    try:
        generated_bytes = trial_flux.request_redesign(
            image_path,
            account_id,
            api_token,
            prompt=prompt,
            timeout=AI_PREVIEW_TIMEOUT_SECONDS,
        )
        with Image.open(BytesIO(generated_bytes)) as generated:
            if generated.width * generated.height > images.MAX_IMAGE_PIXELS:
                raise AIPreviewUnavailableError
            generated_rgb = generated.convert("RGB").resize(
                (source.shape[1], source.shape[0]),
                Image.Resampling.LANCZOS,
            )
            generated_bgr = np.asarray(generated_rgb)[:, :, ::-1].copy()
    except AIPreviewUnavailableError:
        raise
    except (
        Image.DecompressionBombError,
        httpx.HTTPError,
        OSError,
        RuntimeError,
        UnidentifiedImageError,
        ValueError,
    ) as exc:
        raise AIPreviewUnavailableError from exc

    image = source.copy()
    for _, _, mask in assignments:
        image[mask, :3] = generated_bgr[mask]
    success, encoded = cv2.imencode(".png", image)
    if not success:
        raise AIPreviewUnavailableError

    content = encoded.tobytes()
    _store_preview(project.id, version.id, content, ai_cache=True)
    return _store_preview(project.id, version.id, content)


def generate_selected_preview(
    db: Session,
    project: Project,
    version: DesignVersion,
    user_id: UUID,
    *,
    use_ai: bool,
) -> tuple[Path, str, str | None]:
    if not use_ai:
        return generate_preview(db, project, version), "opencv", None
    try:
        return (
            generate_ai_preview(db, project, version, user_id),
            "ai",
            None,
        )
    except AIPreviewLimitError:
        raise
    except AIPreviewUnavailableError:
        return (
            generate_preview(db, project, version),
            "opencv",
            "AI preview unavailable; showing the material preview instead.",
        )


def generate_preview(
    db: Session, project: Project, version: DesignVersion
) -> Path:
    _, source = _load_source_image(db, project)
    image = source.copy()
    assignments = _assignments_with_masks(
        db, project, version, source.shape[:2]
    )
    for assignment, _, mask in assignments:
        _apply_assignment(image, mask, assignment.category, assignment.colour)

    success, encoded = cv2.imencode(".png", image)
    if not success:
        raise OSError("Design preview could not be encoded.")

    return _store_preview(project.id, version.id, encoded.tobytes())
