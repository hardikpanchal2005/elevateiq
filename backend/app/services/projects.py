from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.project import Project

STORAGE_ROOT = Path(__file__).resolve().parents[2] / "storage"


class InvalidStoredPathError(ValueError):
    pass


def resolve_stored_path(original_path: str) -> Path:
    storage_root = Path(STORAGE_ROOT).resolve()
    path = Path(original_path)
    if not path.is_absolute():
        path = storage_root / path

    try:
        parent = path.parent.resolve()
        parent.relative_to(storage_root)
        target = parent / path.name
        if target == storage_root:
            raise InvalidStoredPathError
        if target.is_symlink():
            return target
        if target.is_dir():
            raise InvalidStoredPathError(
                "The stored project path must refer to a file."
            )
        resolved_target = target.resolve()
        resolved_target.relative_to(storage_root)
    except InvalidStoredPathError:
        raise
    except (OSError, RuntimeError, ValueError) as exc:
        raise InvalidStoredPathError(
            "Stored project files must be inside backend/storage."
        ) from exc
    return resolved_target


def list_projects(db: Session, user_id: UUID) -> list[Project]:
    return list(
        db.scalars(
            select(Project)
            .where(Project.user_id == user_id)
            .order_by(Project.created_at.desc())
        )
    )


def get_project(db: Session, project_id: UUID, user_id: UUID) -> Project | None:
    return db.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.user_id == user_id,
        )
    )


def create_project(
    db: Session,
    user_id: UUID,
    name: str,
    original_path: str,
) -> Project:
    stored_path = resolve_stored_path(original_path)
    project = Project(
        user_id=user_id,
        name=name,
        original_path=str(stored_path),
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def update_project(db: Session, project: Project, name: str) -> Project:
    project.name = name
    db.commit()
    db.refresh(project)
    return project


def delete_project(db: Session, project: Project) -> None:
    stored_path = resolve_stored_path(project.original_path)
    if stored_path.is_dir():
        raise InvalidStoredPathError(
            "The stored project path must refer to a file."
        )
    from backend.app.services import regions

    regions.clear_project_regions(db, project.id)
    regions.delete_project_masks(project.id)
    if stored_path.exists() or stored_path.is_symlink():
        stored_path.unlink()
    from backend.app.services import designs

    designs.clear_project_designs(db, project.id)
    from backend.app.services.previews import invalidate_project_previews

    invalidate_project_previews(project.id)
    db.delete(project)
    db.commit()
