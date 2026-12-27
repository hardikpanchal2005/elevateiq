from pathlib import Path
from uuid import UUID, uuid4

import cv2
import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.models.assignment_estimate_setting import (
    AssignmentEstimateSetting,
)
from backend.app.models.design_assignment import DesignAssignment
from backend.app.models.project import Project
from backend.app.models.region import Region
from backend.app.models.region_measurement import RegionMeasurement
from backend.app.services import images, projects
from backend.app.services.previews import invalidate_project_previews


class InvalidRegionError(ValueError):
    pass


class ProjectImageMissingError(ValueError):
    pass


def _mask_directory(project_id: UUID) -> Path:
    return Path(projects.STORAGE_ROOT).resolve() / "masks" / str(project_id)


def delete_project_masks(project_id: UUID) -> None:
    mask_directory = _mask_directory(project_id)
    if mask_directory.is_symlink():
        mask_directory.unlink()
    elif mask_directory.exists():
        for path in mask_directory.iterdir():
            if path.is_file() or path.is_symlink():
                path.unlink()
            else:
                raise OSError("Unexpected directory in project mask storage.")
        mask_directory.rmdir()


def clear_project_regions(db: Session, project_id: UUID) -> None:
    region_ids = select(Region.id).where(Region.project_id == project_id)
    assignment_ids = select(DesignAssignment.id).where(
        DesignAssignment.region_id.in_(region_ids)
    )
    db.execute(
        delete(AssignmentEstimateSetting).where(
            AssignmentEstimateSetting.assignment_id.in_(assignment_ids)
        )
    )
    db.execute(
        delete(DesignAssignment).where(DesignAssignment.region_id.in_(region_ids))
    )
    db.execute(
        delete(RegionMeasurement).where(RegionMeasurement.region_id.in_(region_ids))
    )
    db.execute(delete(Region).where(Region.project_id == project_id))


def list_regions(db: Session, project_id: UUID) -> list[Region]:
    return list(
        db.scalars(
            select(Region)
            .where(Region.project_id == project_id)
            .order_by(Region.id)
        )
    )


def get_region(db: Session, project_id: UUID, region_id: UUID) -> Region | None:
    return db.scalar(
        select(Region).where(
            Region.project_id == project_id,
            Region.id == region_id,
        )
    )


def _image_dimensions(db: Session, project: Project) -> tuple[int, int]:
    image_path = images.get_project_image_path(db, project)
    if image_path is None:
        raise ProjectImageMissingError("Project image not found.")
    image = cv2.imread(str(image_path), cv2.IMREAD_UNCHANGED)
    if image is None:
        raise ProjectImageMissingError("Project image could not be read.")
    height, width = image.shape[:2]
    return width, height


def _validate_points(
    points: list[tuple[int, int]], width: int, height: int
) -> None:
    if any(x < 0 or y < 0 or x >= width or y >= height for x, y in points):
        raise InvalidRegionError(
            "Region points must be inside the stored project image."
        )
    contour = np.asarray(points, dtype=np.int32)
    if cv2.contourArea(contour) == 0:
        raise InvalidRegionError("Region points must enclose a non-zero area.")


def _build_masks(
    regions: list[Region], width: int, height: int
) -> dict[UUID, bytes]:
    masks: dict[UUID, np.ndarray] = {}
    for region in regions:
        mask = np.zeros((height, width), dtype=np.uint8)
        polygon = np.asarray(region.points, dtype=np.int32)
        cv2.fillPoly(mask, [polygon], 255)
        masks[region.id] = mask

    openings = [
        masks[region.id]
        for region in regions
        if region.region_type in {"window", "door"}
    ]
    encoded: dict[UUID, bytes] = {}
    for region in regions:
        mask = masks[region.id]
        if region.region_type == "main_wall":
            for opening in openings:
                mask[opening > 0] = 0
        success, png = cv2.imencode(".png", mask)
        if not success:
            raise OSError("Region mask could not be encoded.")
        encoded[region.id] = png.tobytes()
    return encoded


def _commit_with_masks(
    db: Session, project: Project, regions: list[Region]
) -> None:
    project_id = project.id
    width, height = _image_dimensions(db, project)
    mask_contents = _build_masks(regions, width, height)
    mask_directory = _mask_directory(project_id)
    staged: dict[Path, Path] = {}
    try:
        mask_directory.mkdir(parents=True, exist_ok=True)
        for region_id, content in mask_contents.items():
            target = mask_directory / f"{region_id}.png"
            temporary = mask_directory / f".{region_id}.{uuid4().hex}.tmp"
            temporary.write_bytes(content)
            staged[temporary] = target
    except OSError:
        db.rollback()
        for temporary in staged:
            temporary.unlink(missing_ok=True)
        raise
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        for temporary in staged:
            temporary.unlink(missing_ok=True)
        raise

    for temporary, target in staged.items():
        temporary.replace(target)
    current_names = {target.name for target in staged.values()}
    for path in mask_directory.glob("*.png"):
        if path.name not in current_names:
            path.unlink()
    if not current_names:
        mask_directory.rmdir()


def create_region(
    db: Session,
    project: Project,
    region_type: str,
    points: list[tuple[int, int]],
    confirmed: bool,
) -> Region:
    width, height = _image_dimensions(db, project)
    _validate_points(points, width, height)
    region = Region(
        project_id=project.id,
        region_type=region_type,
        points=[list(point) for point in points],
        confirmed=confirmed,
    )
    db.add(region)
    db.flush()
    _commit_with_masks(db, project, list_regions(db, project.id))
    invalidate_project_previews(project.id)
    db.refresh(region)
    return region


def update_region(
    db: Session,
    project: Project,
    region: Region,
    region_type: str | None,
    points: list[tuple[int, int]] | None,
    confirmed: bool | None,
) -> Region:
    next_type = region_type if region_type is not None else region.region_type
    next_points = points if points is not None else region.points
    assignments = list(
        db.scalars(
            select(DesignAssignment).where(
                DesignAssignment.region_id == region.id
            )
        )
    )
    if next_type in {"window", "door"} and assignments:
        raise InvalidRegionError(
            "A region with a material assignment cannot become a window or door."
        )
    if next_type != "railing" and any(
        assignment.category == "railing"
        for assignment in assignments
    ):
        raise InvalidRegionError(
            "A region with a railing assignment must remain a railing."
        )
    width, height = _image_dimensions(db, project)
    _validate_points(next_points, width, height)
    region.region_type = next_type
    region.points = [list(point) for point in next_points]
    if confirmed is not None:
        region.confirmed = confirmed
    _commit_with_masks(db, project, list_regions(db, project.id))
    invalidate_project_previews(project.id)
    db.refresh(region)
    return region


def delete_region(db: Session, project: Project, region: Region) -> None:
    project_id = project.id
    assignment_ids = select(DesignAssignment.id).where(
        DesignAssignment.region_id == region.id
    )
    db.execute(
        delete(AssignmentEstimateSetting).where(
            AssignmentEstimateSetting.assignment_id.in_(assignment_ids)
        )
    )
    db.execute(
        delete(DesignAssignment).where(
            DesignAssignment.region_id == region.id
        )
    )
    db.execute(
        delete(RegionMeasurement).where(
            RegionMeasurement.region_id == region.id
        )
    )
    db.delete(region)
    db.flush()
    regions = list_regions(db, project_id)
    if regions:
        _commit_with_masks(db, project, regions)
    else:
        db.commit()
        delete_project_masks(project_id)
    invalidate_project_previews(project_id)
