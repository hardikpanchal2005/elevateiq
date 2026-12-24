import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


ProjectName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
]


class ProjectCreate(BaseModel):
    name: ProjectName
    original_path: str = Field(min_length=1, max_length=2048)


class ProjectUpdate(BaseModel):
    name: ProjectName


class ProjectResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    original_path: str
    status: str
    created_at: datetime
