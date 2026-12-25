import uuid
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class MaterialResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    category: str
    unit: str
    coverage: Decimal
    material_rate: Decimal
    labour_rate: Decimal
    wastage_percentage: Decimal
    colour: str | None
    description: str
