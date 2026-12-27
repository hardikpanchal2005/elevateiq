from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.app.models.assignment_estimate_setting import (
    AssignmentEstimateSetting,
)
from backend.app.models.design_assignment import DesignAssignment
from backend.app.models.design_version import DesignVersion
from backend.app.models.material import Material
from backend.app.models.project import Project
from backend.app.models.region import Region
from backend.app.services import previews


class DesignConflictError(ValueError):
    pass


class InvalidDesignAssignmentError(ValueError):
    pass


def list_design_versions(db: Session, project_id: UUID) -> list[DesignVersion]:
    return list(
        db.scalars(
            select(DesignVersion)
            .options(selectinload(DesignVersion.assignments))
            .where(DesignVersion.project_id == project_id)
            .order_by(DesignVersion.created_at, DesignVersion.id)
        )
    )


def get_design_version(
    db: Session, project_id: UUID, version_id: UUID
) -> DesignVersion | None:
    return db.scalar(
        select(DesignVersion)
        .options(selectinload(DesignVersion.assignments))
        .where(
            DesignVersion.project_id == project_id,
            DesignVersion.id == version_id,
        )
    )


def create_design_version(
    db: Session, project: Project, name: str
) -> DesignVersion:
    version = DesignVersion(project_id=project.id, name=name)
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


def update_design_version(
    db: Session, version: DesignVersion, name: str
) -> DesignVersion:
    version.name = name
    db.commit()
    db.refresh(version)
    return version


def get_assignment(
    db: Session, version_id: UUID, region_id: UUID
) -> DesignAssignment | None:
    return db.scalar(
        select(DesignAssignment).where(
            DesignAssignment.design_version_id == version_id,
            DesignAssignment.region_id == region_id,
        )
    )


def delete_design_version(db: Session, version: DesignVersion) -> None:
    project_id = version.project_id
    version_id = version.id
    assignment_ids = select(DesignAssignment.id).where(
        DesignAssignment.design_version_id == version_id
    )
    db.execute(
        delete(AssignmentEstimateSetting).where(
            AssignmentEstimateSetting.assignment_id.in_(assignment_ids)
        )
    )
    db.delete(version)
    db.commit()
    previews.invalidate_design_preview(project_id, version_id)


def clear_project_designs(db: Session, project_id: UUID) -> None:
    version_ids = select(DesignVersion.id).where(
        DesignVersion.project_id == project_id
    )
    assignment_ids = select(DesignAssignment.id).where(
        DesignAssignment.design_version_id.in_(version_ids)
    )
    db.execute(
        delete(AssignmentEstimateSetting).where(
            AssignmentEstimateSetting.assignment_id.in_(assignment_ids)
        )
    )
    db.execute(
        delete(DesignAssignment).where(
            DesignAssignment.design_version_id.in_(version_ids)
        )
    )
    db.execute(
        delete(DesignVersion).where(DesignVersion.project_id == project_id)
    )


def list_assignments(
    db: Session, version_id: UUID
) -> list[DesignAssignment]:
    return list(
        db.scalars(
            select(DesignAssignment)
            .where(DesignAssignment.design_version_id == version_id)
            .order_by(DesignAssignment.created_at, DesignAssignment.id)
        )
    )


def _assignment_values(
    db: Session,
    project_id: UUID,
    version_id: UUID,
    region_id: UUID,
    material_id: UUID,
) -> dict:
    region = db.scalar(
        select(Region).where(
            Region.id == region_id,
            Region.project_id == project_id,
        )
    )
    material = db.get(Material, material_id)
    if region is None or material is None:
        raise InvalidDesignAssignmentError(
            "The region or material does not exist in this project."
        )
    if region.region_type in {"window", "door"}:
        raise InvalidDesignAssignmentError(
            "Materials cannot be assigned to windows or doors."
        )
    if material.category == "railing" and region.region_type != "railing":
        raise InvalidDesignAssignmentError(
            "Railing materials can only be assigned to railing regions."
        )
    return {
        "region_id": region.id,
        "material_id": material.id,
        "material_name": material.name,
        "category": material.category,
        "unit": material.unit,
        "coverage": material.coverage,
        "material_rate": material.material_rate,
        "labour_rate": material.labour_rate,
        "wastage_percentage": material.wastage_percentage,
        "colour": material.colour,
        "description": material.description,
    }


def create_assignment(
    db: Session,
    project_id: UUID,
    version: DesignVersion,
    region_id: UUID,
    material_id: UUID,
) -> DesignAssignment:
    values = _assignment_values(
        db, project_id, version.id, region_id, material_id
    )
    assignment = DesignAssignment(
        design_version_id=version.id,
        **values,
    )
    db.add(assignment)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if get_assignment(db, version.id, region_id) is not None:
            raise DesignConflictError(
                "This region already has an assignment in this design version."
            ) from exc
        raise
    db.refresh(assignment)
    previews.invalidate_design_preview(project_id, version.id)
    return assignment


def update_assignment(
    db: Session,
    project_id: UUID,
    version: DesignVersion,
    assignment: DesignAssignment,
    material_id: UUID,
) -> DesignAssignment:
    values = _assignment_values(
        db,
        project_id,
        version.id,
        assignment.region_id,
        material_id,
    )
    for key, value in values.items():
        setattr(assignment, key, value)
    db.execute(
        delete(AssignmentEstimateSetting).where(
            AssignmentEstimateSetting.assignment_id == assignment.id
        )
    )
    db.commit()
    db.refresh(assignment)
    previews.invalidate_design_preview(project_id, version.id)
    return assignment


def delete_assignment(db: Session, assignment: DesignAssignment) -> None:
    version = assignment.design_version
    project_id = version.project_id
    version_id = version.id
    db.execute(
        delete(AssignmentEstimateSetting).where(
            AssignmentEstimateSetting.assignment_id == assignment.id
        )
    )
    db.delete(assignment)
    db.commit()
    previews.invalidate_design_preview(project_id, version_id)
