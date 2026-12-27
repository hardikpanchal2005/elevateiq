from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, HTTPException, Request, Response, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.models.design_version import DesignVersion
from backend.app.models.project import Project
from backend.app.models.user import User
from backend.app.routes.auth import current_user, limiter
from backend.app.schemas.estimation import EstimateRequest, EstimateResponse
from backend.app.schemas.image import PreviewRequest
from backend.app.services import designs as design_service
from backend.app.services import estimation as estimation_service
from backend.app.services import previews as preview_service
from backend.app.services import reports as report_service
from backend.app.services.projects import get_project

router = APIRouter(prefix="/projects/{project_id}/designs", tags=["previews"])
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


def _design_or_404(
    db: Session, project_id: UUID, design_id: UUID
) -> DesignVersion:
    version = design_service.get_design_version(db, project_id, design_id)
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Design version not found",
        )
    return version


@router.post("/{design_id}/estimate", response_model=EstimateResponse)
@limiter.limit("30/minute")
def post_design_estimate(
    request: Request,
    project_id: UUID,
    design_id: UUID,
    estimate_data: EstimateRequest,
    db: DbSession,
    user: AuthenticatedUser,
) -> dict:
    project = _owned_project_or_404(db, project_id, user.id)
    design = _design_or_404(db, project.id, design_id)
    try:
        return estimation_service.estimate_design(
            db, project.id, design, estimate_data
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.post("/{design_id}/preview")
@limiter.limit("5/minute")
def post_design_preview(
    request: Request,
    project_id: UUID,
    design_id: UUID,
    db: DbSession,
    user: AuthenticatedUser,
    preview_request: PreviewRequest = Body(default=PreviewRequest()),
) -> FileResponse:
    project = _owned_project_or_404(db, project_id, user.id)
    version = _design_or_404(db, project.id, design_id)
    if preview_request.use_ai and not preview_request.consent:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit consent is required before sending the project photo for AI processing.",
        )
    try:
        preview_path, preview_mode, notice = (
            preview_service.generate_selected_preview(
                db,
                project,
                version,
                user.id,
                use_ai=preview_request.use_ai,
            )
        )
    except preview_service.AIPreviewLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="The daily AI preview limit has been reached. Try again after the daily reset.",
        ) from exc
    except preview_service.ProjectImageMissingError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except preview_service.PreviewMaskMissingError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="A region mask could not be read.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Design preview could not be stored.",
        ) from exc
    response_headers = {"X-Preview-Mode": preview_mode}
    if notice:
        response_headers["X-Preview-Notice"] = notice
    return FileResponse(
        preview_path,
        media_type="image/png",
        headers=response_headers,
    )


@router.get("/{design_id}/preview")
def get_design_preview(
    project_id: UUID,
    design_id: UUID,
    db: DbSession,
    user: AuthenticatedUser,
) -> FileResponse:
    project = _owned_project_or_404(db, project_id, user.id)
    _design_or_404(db, project.id, design_id)
    preview_path = preview_service.get_preview_path(project.id, design_id)
    if (
        preview_path.is_symlink()
        or preview_path.parent.is_symlink()
        or preview_path.parent.parent.is_symlink()
        or not preview_path.is_file()
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Design preview not found",
        )
    return FileResponse(preview_path, media_type="image/png")


@router.get("/{design_id}/report")
@limiter.limit("10/minute")
def get_design_report(
    request: Request,
    project_id: UUID,
    design_id: UUID,
    db: DbSession,
    user: AuthenticatedUser,
) -> Response:
    project = _owned_project_or_404(db, project_id, user.id)
    design = _design_or_404(db, project.id, design_id)
    try:
        content = report_service.generate_design_report(db, project, design)
    except report_service.MissingReportPreviewError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Design preview not found. Generate a preview before downloading the report.",
        ) from exc
    except report_service.MissingReportImageError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Original project image not found.",
        ) from exc
    except report_service.MissingReportMeasurementsError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except OSError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="PDF report could not be generated.",
        ) from exc
    return Response(
        content=content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="elevateiq-report.pdf"'
        },
    )
