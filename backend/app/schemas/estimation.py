import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator


MeasurementMethod = Literal[
    "user_measured",
    "reference_based",
    "assumption_based",
    "manual_correction",
]


class RegionMeasurementInput(BaseModel):
    region_id: uuid.UUID
    width_ft: Decimal | None = Field(default=None, gt=0)
    height_ft: Decimal | None = Field(default=None, gt=0)
    length_ft: Decimal | None = Field(default=None, gt=0)
    perimeter_ft: Decimal | None = Field(default=None, gt=0)
    method: MeasurementMethod = "user_measured"
    plane: str | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_measurement(self):
        if self.method == "reference_based":
            if any(
                value is not None
                for value in (
                    self.width_ft,
                    self.height_ft,
                    self.length_ft,
                    self.perimeter_ft,
                )
            ):
                raise ValueError(
                    "Reference-based measurements are derived from the reference."
                )
            if self.plane is None:
                raise ValueError("Reference-based measurements require a plane.")
        elif not any(
            value is not None
            for value in (
                self.width_ft,
                self.height_ft,
                self.length_ft,
                self.perimeter_ft,
            )
        ):
            raise ValueError("At least one measured dimension is required.")
        return self


class MeasurementReference(BaseModel):
    pixel_length: Decimal = Field(gt=0)
    real_feet: Decimal = Field(gt=0)
    plane: str = Field(min_length=1, max_length=100)


class AssignmentEstimateOverride(BaseModel):
    region_id: uuid.UUID
    coverage: Decimal | None = Field(default=None, gt=0)
    material_rate: Decimal | None = Field(default=None, ge=0)
    labour_rate: Decimal | None = Field(default=None, ge=0)
    wastage_percentage: Decimal | None = Field(default=None, ge=0)
    coats: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def require_changes(self):
        changed_fields = self.model_fields_set - {"region_id"}
        if not changed_fields:
            raise ValueError("At least one assignment override is required.")
        if any(getattr(self, field) is None for field in changed_fields):
            raise ValueError("Assignment overrides cannot be null.")
        return self


class EstimateRequest(BaseModel):
    measurements: list[RegionMeasurementInput] = Field(default_factory=list)
    reference: MeasurementReference | None = None
    assume_door_width: bool = False
    assignment_overrides: list[AssignmentEstimateOverride] = Field(
        default_factory=list
    )


class EstimateLine(BaseModel):
    region_id: uuid.UUID
    material_name: str
    category: str
    unit: str
    material_rate_unit: str
    measurement_method: MeasurementMethod
    area_sqft: Decimal
    length_ft: Decimal
    quantity: Decimal
    material_rate: Decimal
    labour_rate: Decimal
    material_cost: Decimal
    labour_cost: Decimal
    total_cost: Decimal


class EstimateResponse(BaseModel):
    lines: list[EstimateLine]
    category_totals: dict[str, Decimal]
    grand_total: Decimal
