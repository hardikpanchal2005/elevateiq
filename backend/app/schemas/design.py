import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


DesignName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
]


class DesignVersionCreate(BaseModel):
    name: DesignName


class DesignVersionUpdate(BaseModel):
    name: DesignName


class DesignAssignmentCreate(BaseModel):
    region_id: uuid.UUID
    material_id: uuid.UUID


class DesignAssignmentUpdate(BaseModel):
    material_id: uuid.UUID


class DesignAssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    design_version_id: uuid.UUID
    region_id: uuid.UUID
    material_id: uuid.UUID
    material_name: str
    category: str
    unit: str
    coverage: Decimal
    material_rate: Decimal
    labour_rate: Decimal
    wastage_percentage: Decimal
    colour: str | None
    description: str
    created_at: datetime


class DesignVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_id: uuid.UUID
    name: str
    created_at: datetime
    assignments: list[DesignAssignmentResponse] = Field(default_factory=list)
