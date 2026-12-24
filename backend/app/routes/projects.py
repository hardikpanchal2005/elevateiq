from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.models.project import Project
from backend.app.models.user import User
from backend.app.routes.auth import current_user
from backend.app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate
from backend.app.services.projects import (
    InvalidStoredPathError,
    create_project,
    delete_project,
    get_project,
    list_projects,
    update_project,
)

router = APIRouter(prefix="/projects", tags=["projects"])
DbSession = Annotated[Session, Depends(get_db)]
AuthenticatedUser = Annotated[User, Depends(current_user)]


def owned_project_or_404(db: Session, project_id: UUID, user_id: UUID) -> Project:
    project = get_project(db, project_id, user_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found",
        )
    return project


@router.get("", response_model=list[ProjectResponse])
def get_projects(db: DbSession, user: AuthenticatedUser) -> list[Project]:
    return list_projects(db, user.id)


@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_project(
    project_data: ProjectCreate,
    db: DbSession,
    user: AuthenticatedUser,
) -> Project:
    try:
        return create_project(
            db,
            user.id,
            project_data.name,
            project_data.original_path,
        )
    except InvalidStoredPathError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.get("/{project_id}", response_model=ProjectResponse)
def get_project_by_id(
    project_id: UUID,
    db: DbSession,
    user: AuthenticatedUser,
) -> Project:
    return owned_project_or_404(db, project_id, user.id)


@router.put("/{project_id}", response_model=ProjectResponse)
def put_project(
    project_id: UUID,
    project_data: ProjectUpdate,
    db: DbSession,
    user: AuthenticatedUser,
) -> Project:
    project = owned_project_or_404(db, project_id, user.id)
    return update_project(db, project, project_data.name)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_project(
    project_id: UUID,
    db: DbSession,
    user: AuthenticatedUser,
) -> Response:
    project = owned_project_or_404(db, project_id, user.id)
    try:
        delete_project(db, project)
    except InvalidStoredPathError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Project file could not be safely deleted.",
        ) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Project file could not be deleted.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
