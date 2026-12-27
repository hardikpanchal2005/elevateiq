from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.region import Region
from backend.app.models.region_measurement import RegionMeasurement
from backend.app.schemas.estimation import (
    EstimateRequest,
    RegionMeasurementInput,
)


class InvalidMeasurementError(ValueError):
    pass


def polygon_area(points: list[list[int]]) -> Decimal:
    twice_area = sum(
        points[index][0] * points[(index + 1) % len(points)][1]
        - points[(index + 1) % len(points)][0] * points[index][1]
        for index in range(len(points))
    )
    return Decimal(abs(twice_area)) / Decimal(2)


def polygon_perimeter(points: list[list[int]]) -> Decimal:
    from decimal import localcontext

    with localcontext() as context:
        context.prec = 28
        perimeter = Decimal(0)
        for index, point in enumerate(points):
            next_point = points[(index + 1) % len(points)]
            dx = Decimal(next_point[0] - point[0])
            dy = Decimal(next_point[1] - point[1])
            perimeter += (dx * dx + dy * dy).sqrt()
        return perimeter


def prepare_measurement(
    region: Region,
    measurement: RegionMeasurementInput,
    request: EstimateRequest,
) -> dict:
    if measurement.method == "reference_based":
        reference = request.reference
        if reference is None:
            raise InvalidMeasurementError(
                "A marked reference is required for reference-based measurements."
            )
        if measurement.plane != reference.plane:
            raise InvalidMeasurementError(
                "A reference can only be applied to regions on the same plane."
            )
        scale = reference.real_feet / reference.pixel_length
        xs = [point[0] for point in region.points]
        ys = [point[1] for point in region.points]
        width = Decimal(max(xs) - min(xs)) * scale
        height = Decimal(max(ys) - min(ys)) * scale
        perimeter = polygon_perimeter(region.points) * scale
        area = polygon_area(region.points) * scale * scale
        if region.region_type == "pillar":
            area = perimeter * height
        return {
            "region_id": region.id,
            "width_ft": width if width > 0 else None,
            "height_ft": height if height > 0 else None,
            "length_ft": perimeter / Decimal(2),
            "perimeter_ft": perimeter,
            "area_sqft": area,
            "method": "reference_based",
            "plane": measurement.plane,
        }

    width = measurement.width_ft
    height = measurement.height_ft
    length = measurement.length_ft
    perimeter = measurement.perimeter_ft
    method = measurement.method
    if method == "assumption_based" and (
        region.region_type != "door" or width != Decimal("3")
    ):
        raise InvalidMeasurementError(
            "Assumption-based measurements use a 3 ft door width."
        )
    if (
        region.region_type == "door"
        and width is None
        and request.assume_door_width
    ):
        width = Decimal("3")
        method = "assumption_based"
        if height is None:
            xs = [point[0] for point in region.points]
            ys = [point[1] for point in region.points]
            pixel_width = max(xs) - min(xs)
            pixel_height = max(ys) - min(ys)
            if pixel_width > 0:
                height = width * Decimal(pixel_height) / Decimal(pixel_width)
    if region.region_type == "door" and width is None and height is not None:
        raise InvalidMeasurementError(
            "Door width is required unless the 3 ft assumption is enabled."
        )
    area = width * height if width is not None and height is not None else None
    if region.region_type == "pillar":
        if perimeter is None and width is not None and length is not None:
            perimeter = Decimal(2) * (width + length)
        if height is None or perimeter is None:
            raise InvalidMeasurementError(
                "Pillars require height and exposed perimeter measurements."
            )
        area = perimeter * height
    return {
        "region_id": region.id,
        "width_ft": width,
        "height_ft": height,
        "length_ft": length,
        "perimeter_ft": perimeter,
        "area_sqft": area,
        "method": method,
        "plane": measurement.plane,
    }


def save_measurements(
    db: Session, regions: dict[UUID, Region], request: EstimateRequest
) -> dict[UUID, RegionMeasurement]:
    inputs = {entry.region_id: entry for entry in request.measurements}
    if len(inputs) != len(request.measurements):
        raise InvalidMeasurementError("A region can only be measured once.")
    if not set(inputs).issubset(regions):
        raise InvalidMeasurementError(
            "Measurements can only be applied to regions in this project."
        )

    saved: dict[UUID, RegionMeasurement] = {}
    for region_id, entry in inputs.items():
        region = regions[region_id]
        measurement_values = prepare_measurement(region, entry, request)
        current = db.scalar(
            select(RegionMeasurement).where(
                RegionMeasurement.region_id == region_id
            )
        )
        if current is None:
            current = RegionMeasurement(**measurement_values)
            db.add(current)
        else:
            for key, value in measurement_values.items():
                setattr(current, key, value)
        saved[region_id] = current
    db.flush()
    return saved
