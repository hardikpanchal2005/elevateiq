import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StrictInt, model_validator


RegionType = Literal[
    "main_wall",
    "window",
    "door",
    "balcony",
    "pillar",
    "parapet",
    "gate",
    "roof_edge",
    "railing",
]
Point = tuple[StrictInt, StrictInt]
Points = Annotated[list[Point], Field(min_length=3, max_length=100)]


class RegionCreate(BaseModel):
    type: RegionType
    points: Points
    confirmed: bool = False


class RegionUpdate(BaseModel):
    type: RegionType | None = None
    points: Points | None = None
    confirmed: bool | None = None

    @model_validator(mode="after")
    def require_changes(self):
        if not self.model_fields_set:
            raise ValueError("At least one region field must be provided.")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Updated region fields cannot be null.")
        return self


class SAMSelectionRequest(BaseModel):
    x: Annotated[StrictInt, Field(ge=0)]
    y: Annotated[StrictInt, Field(ge=0)]


class SAMSelectionResponse(BaseModel):
    points: Points


class SAMStatusResponse(BaseModel):
    enabled: bool


class RegionResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    project_id: uuid.UUID
    region_type: RegionType = Field(serialization_alias="type")
    points: list[Point]
    confirmed: bool
