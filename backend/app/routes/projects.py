from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.database import get_db
from backend.app.models.project import Project
from backend.app.models.region import Region
from backend.app.models.user import User
from backend.app.routes.auth import current_user, limiter
from backend.app.schemas.image import ProjectImageResponse
from backend.app.schemas.project import ProjectCreate, ProjectResponse, ProjectUpdate
from backend.app.schemas.region import (
    RegionCreate,
    RegionResponse,
    RegionUpdate,
    SAMSelectionRequest,
    SAMSelectionResponse,
    SAMStatusResponse,
)
from backend.app.services.images import (
    ImageTooLargeError,
    InvalidImageError,
    MAX_UPLOAD_BYTES,
    get_project_image_media_type,
    get_project_image_path,
    save_project_image,
)
from backend.app.services.projects import (
    InvalidStoredPathError,
    create_project,
    delete_project,
    get_project,
    list_projects,
    update_project,
)
from backend.app.services import regions as region_service
from backend.app.services import sam as sam_service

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


@router.post(
    "/{project_id}/image",
    response_model=ProjectImageResponse,
)
async def upload_project_image(
    project_id: UUID,
    db: DbSession,
    user: AuthenticatedUser,
    file: UploadFile = File(...),
) -> ProjectImageResponse:
    project = owned_project_or_404(db, project_id, user.id)
    if file.size is not None and file.size > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Image files must be 10 MB or smaller.",
        )
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    try:
        image = save_project_image(db, project, content)
    except ImageTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except InvalidImageError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The uploaded image could not be stored.",
        ) from exc
    return ProjectImageResponse(
        width=image.width,
        height=image.height,
        warnings=image.warnings,
    )


@router.get("/{project_id}/image")
def get_project_image(
    project_id: UUID,
    db: DbSession,
    user: AuthenticatedUser,
) -> FileResponse:
    project = owned_project_or_404(db, project_id, user.id)
    image_path = get_project_image_path(project)
    if image_path is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project image not found",
        )
    return FileResponse(
        image_path,
        media_type=get_project_image_media_type(image_path),
    )


@router.get(
    "/{project_id}/regions",
    response_model=list[RegionResponse],
)
def get_project_regions(
    project_id: UUID,
    db: DbSession,
    user: AuthenticatedUser,
) -> list[Region]:
    project = owned_project_or_404(db, project_id, user.id)
    return region_service.list_regions(db, project.id)


@router.get(
    "/{project_id}/regions/sam-status",
    response_model=SAMStatusResponse,
)
def get_sam_status(
    project_id: UUID,
    db: DbSession,
    user: AuthenticatedUser,
) -> SAMStatusResponse:
    owned_project_or_404(db, project_id, user.id)
    return SAMStatusResponse(enabled=get_settings().sam_enabled)


@router.post(
    "/{project_id}/regions/sam-selection",
    response_model=SAMSelectionResponse,
)
@limiter.limit("5/minute")
def post_sam_selection(
    request: Request,
    project_id: UUID,
    selection: SAMSelectionRequest,
    db: DbSession,
    user: AuthenticatedUser,
) -> SAMSelectionResponse:
    project = owned_project_or_404(db, project_id, user.id)
    if not get_settings().sam_enabled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="SAM region assistance is disabled.",
        )
    try:
        points = sam_service.suggest_region_polygon(
            project, selection.x, selection.y
        )
    except sam_service.SAMImageMissingError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except sam_service.SAMSelectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except sam_service.SAMModelUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SAM assistance is unavailable. You can draw the region manually.",
        ) from exc
    return SAMSelectionResponse(points=points)


@router.post(
    "/{project_id}/regions",
    response_model=RegionResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_project_region(
    project_id: UUID,
    region_data: RegionCreate,
    db: DbSession,
    user: AuthenticatedUser,
) -> Region:
    project = owned_project_or_404(db, project_id, user.id)
    try:
        return region_service.create_region(
            db,
            project,
            region_data.type,
            region_data.points,
            region_data.confirmed,
        )
    except region_service.ProjectImageMissingError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except region_service.InvalidRegionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Region masks could not be stored.",
        ) from exc


@router.put(
    "/{project_id}/regions/{region_id}",
    response_model=RegionResponse,
)
def put_project_region(
    project_id: UUID,
    region_id: UUID,
    region_data: RegionUpdate,
    db: DbSession,
    user: AuthenticatedUser,
) -> Region:
    project = owned_project_or_404(db, project_id, user.id)
    region = region_service.get_region(db, project.id, region_id)
    if region is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Region not found",
        )
    try:
        return region_service.update_region(
            db,
            project,
            region,
            region_data.type,
            region_data.points,
            region_data.confirmed,
        )
    except region_service.ProjectImageMissingError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except region_service.InvalidRegionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Region masks could not be stored.",
        ) from exc


@router.delete(
    "/{project_id}/regions/{region_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_project_region(
    project_id: UUID,
    region_id: UUID,
    db: DbSession,
    user: AuthenticatedUser,
) -> Response:
    project = owned_project_or_404(db, project_id, user.id)
    region = region_service.get_region(db, project.id, region_id)
    if region is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Region not found",
        )
    try:
        region_service.delete_region(db, project, region)
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Region masks could not be deleted.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
