from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.models.material import Material
from backend.app.schemas.material import MaterialResponse
from backend.app.services import materials as material_service

router = APIRouter(prefix="/materials", tags=["materials"])
DbSession = Annotated[Session, Depends(get_db)]


@router.get("", response_model=list[MaterialResponse])
def get_materials(db: DbSession) -> list[Material]:
    return material_service.list_materials(db)
