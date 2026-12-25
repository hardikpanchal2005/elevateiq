from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.models.design_assignment import DesignAssignment
from backend.app.models.design_version import DesignVersion
from backend.app.models.project import Project
from backend.app.models.user import User
from backend.app.routes.auth import current_user
from backend.app.schemas.design import (
    DesignAssignmentCreate,
    DesignAssignmentResponse,
    DesignAssignmentUpdate,
    DesignVersionCreate,
    DesignVersionResponse,
    DesignVersionUpdate,
)
from backend.app.services import designs as design_service
from backend.app.services.projects import get_project

router = APIRouter(prefix="/projects/{project_id}/design-versions", tags=["designs"])
DbSession = Annotated[Session, Depends(get_db)]
AuthenticatedUser = Annotated[User, Depends(current_user)]


def _owned_project_or_404(
    db: Session, project_id: UUID, user_id: UUID
) -> Project:
    project = get_project(db, project_id, user_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )
    return project


def _version_or_404(
    db: Session, project_id: UUID, version_id: UUID
) -> DesignVersion:
    version = design_service.get_design_version(db, project_id, version_id)
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Design version not found",
        )
    return version


def _assignment_or_404(
    db: Session, version_id: UUID, region_id: UUID
) -> DesignAssignment:
    assignment = design_service.get_assignment(db, version_id, region_id)
    if assignment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Design assignment not found",
        )
    return assignment


@router.get("", response_model=list[DesignVersionResponse])
def get_design_versions(
    project_id: UUID, db: DbSession, user: AuthenticatedUser
) -> list[DesignVersion]:
    project = _owned_project_or_404(db, project_id, user.id)
    return design_service.list_design_versions(db, project.id)


@router.post(
    "",
    response_model=DesignVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_design_version(
    project_id: UUID,
    version_data: DesignVersionCreate,
    db: DbSession,
    user: AuthenticatedUser,
) -> DesignVersion:
    project = _owned_project_or_404(db, project_id, user.id)
    return design_service.create_design_version(db, project, version_data.name)


@router.get("/{version_id}", response_model=DesignVersionResponse)
def get_design_version_by_id(
    project_id: UUID,
    version_id: UUID,
    db: DbSession,
    user: AuthenticatedUser,
) -> DesignVersion:
    _owned_project_or_404(db, project_id, user.id)
    return _version_or_404(db, project_id, version_id)


@router.put("/{version_id}", response_model=DesignVersionResponse)
def put_design_version(
    project_id: UUID,
    version_id: UUID,
    version_data: DesignVersionUpdate,
    db: DbSession,
    user: AuthenticatedUser,
) -> DesignVersion:
    _owned_project_or_404(db, project_id, user.id)
    version = _version_or_404(db, project_id, version_id)
    return design_service.update_design_version(
        db, version, version_data.name
    )


@router.delete("/{version_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_design_version(
    project_id: UUID,
    version_id: UUID,
    db: DbSession,
    user: AuthenticatedUser,
) -> Response:
    _owned_project_or_404(db, project_id, user.id)
    version = _version_or_404(db, project_id, version_id)
    design_service.delete_design_version(db, version)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{version_id}/assignments",
    response_model=list[DesignAssignmentResponse],
)
def get_design_assignments(
    project_id: UUID,
    version_id: UUID,
    db: DbSession,
    user: AuthenticatedUser,
) -> list[DesignAssignment]:
    _owned_project_or_404(db, project_id, user.id)
    version = _version_or_404(db, project_id, version_id)
    return design_service.list_assignments(db, version.id)


@router.post(
    "/{version_id}/assignments",
    response_model=DesignAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_design_assignment(
    project_id: UUID,
    version_id: UUID,
    assignment_data: DesignAssignmentCreate,
    db: DbSession,
    user: AuthenticatedUser,
) -> DesignAssignment:
    _owned_project_or_404(db, project_id, user.id)
    version = _version_or_404(db, project_id, version_id)
    try:
        return design_service.create_assignment(
            db,
            project_id,
            version,
            assignment_data.region_id,
            assignment_data.material_id,
        )
    except design_service.DesignConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except design_service.InvalidDesignAssignmentError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.get(
    "/{version_id}/assignments/{region_id}",
    response_model=DesignAssignmentResponse,
)
def get_design_assignment(
    project_id: UUID,
    version_id: UUID,
    region_id: UUID,
    db: DbSession,
    user: AuthenticatedUser,
) -> DesignAssignment:
    _owned_project_or_404(db, project_id, user.id)
    version = _version_or_404(db, project_id, version_id)
    return _assignment_or_404(db, version.id, region_id)


@router.put(
    "/{version_id}/assignments/{region_id}",
    response_model=DesignAssignmentResponse,
)
def put_design_assignment(
    project_id: UUID,
    version_id: UUID,
    region_id: UUID,
    assignment_data: DesignAssignmentUpdate,
    db: DbSession,
    user: AuthenticatedUser,
) -> DesignAssignment:
    _owned_project_or_404(db, project_id, user.id)
    version = _version_or_404(db, project_id, version_id)
    assignment = _assignment_or_404(db, version.id, region_id)
    try:
        return design_service.update_assignment(
            db,
            project_id,
            version,
            assignment,
            assignment_data.material_id,
        )
    except design_service.InvalidDesignAssignmentError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.delete(
    "/{version_id}/assignments/{region_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_design_assignment(
    project_id: UUID,
    version_id: UUID,
    region_id: UUID,
    db: DbSession,
    user: AuthenticatedUser,
) -> Response:
    _owned_project_or_404(db, project_id, user.id)
    version = _version_or_404(db, project_id, version_id)
    assignment = _assignment_or_404(db, version.id, region_id)
    design_service.delete_assignment(db, assignment)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
